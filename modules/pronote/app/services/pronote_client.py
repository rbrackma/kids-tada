"""Pronote login through Atrium Sud's EduConnect delegation.

pronotepy cannot do this on its own -- two separate problems get in the way.

**The ENT.** pronotepy ships an ``atrium_sud`` function, but the Atrium Sud CAS
page carries two forms: ``id="fm1"`` for a *local* Atrium account, and a
delegation form (``client_name=Educonnect``) for the "EduConnect" button a
human clicks. ``pronotepy.ent.atrium_sud`` submits to ``fm1``, so EduConnect
credentials sent through it come back as invalid.

**EduConnect.** Its login is now a 3-step flow that pronotepy's ``_educonnect``
predates -- pronotepy posts credentials straight to ``e1s1``, which only
accepts a local-storage probe, so logins fail with a misleading "probably
wrong login information". See https://github.com/bain3/pronotepy/issues/341
(open, unfixed). The real steps are:

1. ``e1s1`` -- local-storage probe; submit its hidden fields, no credentials.
2. ``e1s2`` -- the real form: hidden ``csrf_token`` plus ``j_username``,
   ``j_password``, ``_eventId_proceed`` and a ``typeUser`` field
   (``eleve`` / ``responsable``) that pronotepy never sends.
3. POST the resulting ``SAMLResponse`` back to the CAS, which issues a ticket
   and redirects to Pronote.

The flow starts at the Pronote URL rather than a hardcoded CAS URL so that the
CAS ``service`` parameter is whatever Pronote itself asks for; guessing it
makes the CAS reject the assertion with HTTP 401.

Two things matter when handing the session back to pronotepy:

* The Atrium Sud CAS binds its SSO cookie to the User-Agent, so the whole chain
  has to use the *same* one pronotepy will later send -- hence importing
  pronotepy's ``HEADERS`` rather than declaring our own. With a different
  User-Agent the CAS quietly serves its login page instead of issuing a ticket.
* pronotepy authenticates from the ``e``/``f`` token pair on the page, and only
  takes that branch when an ``ent`` is set, so ``create_client`` passes one.
"""

import re
from urllib.parse import urljoin

import pronotepy
import requests
from bs4 import BeautifulSoup
from pronotepy.exceptions import ENTLoginError
from pronotepy.pronoteAPI import HEADERS

# Guard against a redirect loop if one of the SSO hops stops auto-submitting.
_MAX_HOPS = 5


class CredentialsRefusedError(ENTLoginError):
    """EduConnect itself said no: a wrong username, password or profile."""


def _form_inputs(form) -> dict:
    return {i.get("name"): i.get("value", "") for i in form.find_all("input") if i.get("name")}


def _submit(session: requests.Session, response: requests.Response, form, extra=None):
    payload = _form_inputs(form)
    if extra:
        payload.update(extra)
    action = urljoin(response.url, form.get("action") or "")
    return session.post(action, headers=HEADERS, data=payload, timeout=30)


def _sso_login(pronote_url: str, username: str, password: str, type_user: str):
    """Walk the Pronote -> Atrium Sud -> EduConnect chain.

    Returns the session cookies and the authenticated Pronote URL (the one
    carrying the ``identifiant`` token that identifies the session).
    """
    session = requests.Session()

    # Let Pronote redirect us to its CAS so the service parameter is set for us.
    response = session.get(pronote_url, headers=HEADERS, timeout=30)
    soup = BeautifulSoup(response.text, "html.parser")

    delegation = next(
        (f for f in soup.find_all("form") if _form_inputs(f).get("client_name") == "Educonnect"),
        None,
    )
    if delegation is None:
        raise ENTLoginError("No EduConnect option on the Atrium Sud login page")

    response = _submit(session, response, delegation)
    soup = BeautifulSoup(response.text, "html.parser")

    # Walk the auto-submitting SSO hops (SAML redirect, local-storage probe)
    # until EduConnect shows the credentials form.
    for _ in range(_MAX_HOPS):
        if soup.find("input", {"name": "j_username"}):
            break
        form = soup.find("form")
        if form is None:
            break
        response = _submit(session, response, form)
        soup = BeautifulSoup(response.text, "html.parser")

    login_form = soup.find("form")
    if login_form is None or not soup.find("input", {"name": "j_username"}):
        raise ENTLoginError("Could not reach the EduConnect credentials form")

    response = _submit(
        session,
        response,
        login_form,
        {
            "j_username": username,
            "j_password": password,
            "_eventId_proceed": "",
            "typeUser": type_user,
        },
    )
    soup = BeautifulSoup(response.text, "html.parser")

    if not soup.find("input", {"name": "SAMLResponse"}):
        raise CredentialsRefusedError("EduConnect rejected the credentials")

    # Hand the assertion back to the CAS, which issues a ticket and redirects
    # on to Pronote.
    for _ in range(_MAX_HOPS):
        form = soup.find("form")
        if form is None or not soup.find("input", {"name": "SAMLResponse"}):
            break
        response = _submit(session, response, form)
        soup = BeautifulSoup(response.text, "html.parser")

    if not response.ok:
        raise ENTLoginError(
            f"EduConnect authenticated, but the CAS rejected the assertion: "
            f"HTTP {response.status_code} at {response.url}"
        )
    if not re.search(r"Start ?\({", response.text):
        raise ENTLoginError(f"Did not land on an authenticated Pronote page ({response.url})")

    return session.cookies, response.url


def create_client(
    pronote_url: str,
    username: str,
    password: str,
    type_user: str = "eleve",
) -> pronotepy.Client:
    """Return a logged-in pronotepy client for an EduConnect account.

    ``type_user`` selects the EduConnect profile: ``"eleve"`` for a student
    account, ``"responsable"`` for a parent one.
    """
    cookies, authenticated_url = _sso_login(pronote_url, username, password, type_user)

    # A truthy ent makes pronotepy authenticate from the page's own token pair
    # rather than replaying the password, which is what an ENT session needs.
    return pronotepy.Client(
        authenticated_url,
        username=username,
        password=password,
        ent=lambda *_args, **_kwargs: cookies,
    )
