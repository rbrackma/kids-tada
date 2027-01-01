"""A small client for Schulmanager Online's (unofficial) JSON API.

Schulmanager publishes no API. What is here follows what its own web app sends,
as documented by two MIT-licensed Home Assistant integrations
(rwunsch/schulmanager-online-hass and MrIcemanLE/Schulmanager-homeassistant).
**None of it has been checked against a real account yet** — the tests run on
sample responses built from those projects. Where the two disagree, this
client tries both:

* **Login.** ``POST /api/login`` with ``emailOrUsername`` and ``password``
  returns a ``jwt`` and the ``user`` (with the parent's linked students). The
  older documentation also sends a PBKDF2-SHA512 ``hash`` of the password,
  salted by ``POST /api/get-salt``; the newer integration sends none. We try
  the plain login first and fall back to the hashed one on a 401.
* **Data.** Everything else is one endpoint, ``POST /api/calls``, taking a
  batch of ``{moduleName, endpointName, parameters}`` requests and answering
  ``{"results": [{"status": 200, "data": ...}, ...]}`` in the same order. Each
  result has its own status: the HTTP answer can be 200 while one inner call
  failed.
* **bundleVersion.** Each batch carries the web app's build id. It is read out
  of the site's JavaScript; when that fails, ``"0000000000"`` is sent, which
  the newer integration reports as accepted.

The token lasts 45 minutes. A refused token is answered with HTTP 200 and a
401 *inside* the results (seen on the real server, January 2027), not with an
HTTP 401; either one triggers one fresh login. Nothing here writes to
Schulmanager: it has no "homework done" state, so a tick on the kiosk stays in
this module's own database.
"""

import hashlib
import logging
import re
from datetime import date
from typing import Any

import httpx

logger = logging.getLogger("uvicorn.error")

_TIMEOUT_SECONDS = 30.0
FALLBACK_BUNDLE_VERSION = "0000000000"
_BUNDLE_RE = re.compile(r"bundleVersion\s*:\s*[\"']([a-f0-9]{10})[\"']")
_SCRIPT_RE = re.compile(
    r"""<(?:script|link)[^>]+(?:src|href)=["']([^"']+\.js)["']""", re.IGNORECASE
)
# What the site's own client uses for the salted password hash.
_PBKDF2_ITERATIONS = 99999
_PBKDF2_LENGTH = 512


class SchulmanagerError(Exception):
    """Schulmanager answered, but not with what we needed.

    `code` names the reason for Admin, which has the words for it; `options` is what a parent can
    choose from when the login covers several schools or several children.
    """

    def __init__(self, message: str, code: str = "unreachable", options: list[dict] | None = None):
        super().__init__(message)
        self.code = code
        self.options = options or []


class SchulmanagerLoginError(SchulmanagerError):
    """The login was refused, or needs a step this module cannot do."""


def hash_password(password: str, salt: str) -> str:
    """The salted hash the older login flow sends next to the password."""
    return hashlib.pbkdf2_hmac(
        "sha512",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        _PBKDF2_ITERATIONS,
        dklen=_PBKDF2_LENGTH,
    ).hex()


class SchulmanagerClient:
    """One logged-in Schulmanager account (usually a parent's)."""

    def __init__(
        self,
        email: str,
        password: str,
        institution_id: int | None = None,
        *,
        base_url: str = "https://login.schulmanager-online.de",
        http: httpx.Client | None = None,
    ):
        self.email = email
        self._password = password
        self.institution_id = institution_id
        self.base_url = base_url.rstrip("/")
        self._http = http or httpx.Client(timeout=_TIMEOUT_SECONDS, follow_redirects=True)
        self._jwt: str | None = None
        self._bundle_version: str | None = None
        self.user: dict = {}

    # ── Login ────────────────────────────────────────────────────────────────

    def _login_body(self, **extra) -> dict:
        return {
            "emailOrUsername": self.email,
            "password": self._password,
            "mobileApp": False,
            "institutionId": None,
            **self._picked_account(),
            **extra,
        }

    def _picked_account(self) -> dict:
        """The id picked from `multipleAccounts` is an account's, not a school's: the web app
        sends it back as userId, and sends no userId when nothing was picked."""
        return {} if self.institution_id is None else {"userId": self.institution_id}

    def _post_login(self, body: dict) -> httpx.Response:
        return self._http.post(f"{self.base_url}/api/login", json=body)

    def login(self) -> None:
        response = self._post_login(self._login_body())
        if response.status_code == 401:
            # The older flow: the same request plus a salted hash.
            salt = self._salt()
            if salt:
                response = self._post_login(
                    self._login_body(hash=hash_password(self._password, salt))
                )
        if response.status_code == 401:
            raise SchulmanagerLoginError(
                "Schulmanager rejected the email or password", "refused"
            )
        if response.status_code >= 400:
            raise SchulmanagerLoginError(f"Schulmanager login failed: HTTP {response.status_code}")

        data = response.json()
        if data.get("multipleAccounts"):
            accounts = ", ".join(
                f"{a.get('id')} ({a.get('label', '')})" for a in data["multipleAccounts"]
            )
            raise SchulmanagerLoginError(
                f"This login belongs to several schools, choose one in Admin: {accounts}",
                "choose_school",
                [
                    {"id": str(a.get("id")), "label": str(a.get("label") or a.get("id"))}
                    for a in data["multipleAccounts"]
                ],
            )
        if data.get("requireTwoFactorEmailCode") or data.get("requireTOTP"):
            raise SchulmanagerLoginError(
                "This account has two-factor login switched on, which this module cannot do",
                "two_factor",
            )
        if not data.get("jwt"):
            raise SchulmanagerLoginError("Schulmanager's login answer carried no token")

        self._jwt = data["jwt"]
        self.user = data.get("user") or {}

    def _salt(self) -> str | None:
        response = self._http.post(
            f"{self.base_url}/api/get-salt",
            json={
                "emailOrUsername": self.email,
                "mobileApp": False,
                "institutionId": None,
                **self._picked_account(),
            },
        )
        if response.status_code >= 400:
            return None
        data = response.json()
        if isinstance(data, str):
            return data
        if isinstance(data, dict) and isinstance(data.get("salt"), str):
            return data["salt"]
        return None

    @property
    def logged_in(self) -> bool:
        return self._jwt is not None

    # ── Students ─────────────────────────────────────────────────────────────

    def students(self) -> list[dict]:
        """Every student this account can see: a parent's children, or the
        student themself."""
        found: list[dict] = []
        for link in self.user.get("associatedParents") or []:
            if isinstance(link, dict) and isinstance(link.get("student"), dict):
                found.append(link["student"])
        if isinstance(self.user.get("associatedStudent"), dict):
            found.append(self.user["associatedStudent"])
        for student in self.user.get("associatedStudents") or []:
            if isinstance(student, dict):
                found.append(student)
        unique: dict[Any, dict] = {}
        for student in found:
            unique.setdefault(student.get("id"), student)
        return list(unique.values())

    def find_student(self, wanted: str) -> dict:
        """The student a child's config names: a numeric id, a first name, or
        nothing at all when the account has exactly one student."""
        students = self.students()
        if not students:
            raise SchulmanagerError(
                "This Schulmanager account has no student linked to it", "no_student"
            )
        wanted = wanted.strip()
        if not wanted:
            if len(students) == 1:
                return students[0]
            raise SchulmanagerError(
                "This account has several students, choose one in Admin: "
                + ", ".join(_first_name(s) or str(s.get("id")) for s in students),
                "choose_student",
                [
                    {"id": str(s.get("id")), "label": _first_name(s) or str(s.get("id"))}
                    for s in students
                ],
            )
        for student in students:
            if str(student.get("id")) == wanted:
                return student
        matches = [s for s in students if _first_name(s).casefold() == wanted.casefold()]
        if len(matches) == 1:
            return matches[0]
        raise SchulmanagerError(f"No student '{wanted}' on this Schulmanager account")

    # ── Data calls ───────────────────────────────────────────────────────────

    def bundle_version(self) -> str:
        if self._bundle_version is None:
            self._bundle_version = self._discover_bundle_version()
        return self._bundle_version

    def _discover_bundle_version(self) -> str:
        try:
            page = self._http.get(f"{self.base_url}/")
            for script in _SCRIPT_RE.findall(page.text):
                url = (
                    script if script.startswith("http") else f"{self.base_url}/{script.lstrip('/')}"
                )
                match = _BUNDLE_RE.search(self._http.get(url).text)
                if match:
                    return match.group(1)
        except httpx.HTTPError:
            logger.warning("Schulmanager: could not read the web app's bundle version")
        return FALLBACK_BUNDLE_VERSION

    def calls(self, requests: list[dict]) -> list[Any]:
        """Run one batch and return each call's ``data``, in order. A call that
        failed comes back as an exception *in its slot*, so one module the
        school has switched off (say, grades) does not lose the others."""
        if not self.logged_in:
            self.login()
        response = self._post_calls(requests)
        if _token_refused(response):
            # The token lasts 45 minutes; one fresh login, then give up.
            self.login()
            response = self._post_calls(requests)
        if response.status_code >= 400:
            raise SchulmanagerError(f"Schulmanager /api/calls failed: HTTP {response.status_code}")

        results = response.json().get("results")
        if not isinstance(results, list) or len(results) != len(requests):
            raise SchulmanagerError(
                "Schulmanager answered a batch with the wrong number of results"
            )
        out: list[Any] = []
        for request, result in zip(requests, results, strict=True):
            status = result.get("status") if isinstance(result, dict) else None
            if status != 200:
                out.append(
                    SchulmanagerError(
                        f"{request['moduleName']}/{request['endpointName']} answered {status}"
                    )
                )
            else:
                out.append(result.get("data"))
        return out

    def _post_calls(self, requests: list[dict]) -> httpx.Response:
        return self._http.post(
            f"{self.base_url}/api/calls",
            json={"bundleVersion": self.bundle_version(), "requests": requests},
            headers={"Authorization": f"Bearer {self._jwt}"},
        )

    # ── The four reads this module needs ─────────────────────────────────────

    def fetch(self, student: dict, start: date, end: date, year_start: date, year_end: date):
        """Homework, timetable and grades for one student in one batch.

        Returns ``(homework, lessons, class_hours, grades, subjects)``; any of
        them may be an exception (see `calls`).
        """
        student_ref = _student_ref(student)
        return self.calls(
            [
                {
                    "moduleName": "classbook",
                    "endpointName": "get-homework",
                    "parameters": {"student": {"id": student.get("id")}},
                },
                {
                    "moduleName": "schedules",
                    "endpointName": "get-actual-lessons",
                    "parameters": {
                        "student": student_ref,
                        "start": start.isoformat(),
                        "end": end.isoformat(),
                    },
                },
                {"moduleName": "schedules", "endpointName": "get-class-hours", "parameters": {}},
                {
                    "moduleName": "grades",
                    "endpointName": "get-grading-information-for-student",
                    "parameters": {
                        "studentId": student.get("id"),
                        "start": year_start.isoformat(),
                        "end": year_end.isoformat(),
                        "gradingPeriodType": "entireYear",
                    },
                },
                {
                    "moduleName": "grades",
                    "endpointName": "poqa",
                    "parameters": {
                        "action": {
                            "model": "main/subject",
                            "action": "findAll",
                            "parameters": [{"attributes": ["id", "name", "abbreviation"]}],
                        },
                        "uiState": "main.modules.grades.student",
                    },
                },
            ]
        )


def _token_refused(response: httpx.Response) -> bool:
    """A 401 on the whole batch or on any call in it: the web app logs in again on either."""
    if response.status_code == 401:
        return True
    if response.status_code >= 400:
        return False
    results = response.json().get("results")
    return isinstance(results, list) and any(
        isinstance(result, dict) and result.get("status") == 401 for result in results
    )


def _first_name(student: dict) -> str:
    return str(student.get("firstname") or student.get("firstName") or "")


def _student_ref(student: dict) -> dict:
    """The student object get-actual-lessons expects (the web app's shape)."""
    class_id = student.get("classId") or (student.get("class") or {}).get("id")
    return {
        "id": student.get("id"),
        "firstname": _first_name(student),
        "lastname": student.get("lastname") or student.get("lastName") or "",
        "classId": class_id,
        "class": {"id": class_id, "name": None, "gradeLevels": None, "isCourseSystem": None},
    }
