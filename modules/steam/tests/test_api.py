"""HTTP contract: POST /grant, GET /health, and the admin endpoints."""

import re
import urllib.parse
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.api import admin as admin_module
from app.api import login_page
from app.api.deps import get_client
from app.core.config import SteamChildConfig
from app.db.session import get_db
from app.main import app
from app.services import grants as grants_module
from app.services.steam_client import Credentials, QRChallenge, SteamAuthError
from tests.conftest import CHILD, PARENT, make_jwt, use_children
from tests.fakes import FakeSteam


class FakeClient(FakeSteam):
    def __init__(self, healthy=True, **kw):
        super().__init__(**kw)
        self.healthy = healthy
        self.polls = []

    def _check(self):
        if not self.healthy:
            raise SteamAuthError("expired")

    def credentials(self):
        self._check()
        return Credentials(make_jwt(exp=datetime.now(UTC) + timedelta(days=30, hours=1)), PARENT, "parent")

    def health_check(self):
        self._check()
        return True

    def get_playtime(self, steamid):
        self._check()
        return super().get_playtime(steamid)

    def get_family(self):
        self._check()
        return {"family_groupid": "42", "family_group": {"name": "Fam", "members": [
            {"steamid": PARENT, "role": 1}, {"steamid": CHILD, "role": 2}]}}

    def begin_qr_login(self, name="Kids-TaDa"):
        return QRChallenge(11, b"r", "https://s.team/q/1/11", 5.0)

    approver_is_parent = True

    def check_parent(self, creds, child_steamids):
        return None if self.approver_is_parent else "this account is not an adult of a Steam Family"

    def poll_qr_login(self, challenge):
        self.polls.append(challenge.client_id)
        if len(self.polls) == 1:
            return None, challenge
        return Credentials(make_jwt(sub=PARENT), PARENT, "parent_account"), challenge


@pytest.fixture
def fake():
    return FakeClient()


@pytest.fixture
def client(db, fake, monkeypatch, tmp_path):
    use_children(monkeypatch, SteamChildConfig(id="child1", steamid=CHILD))
    s = grants_module.settings
    monkeypatch.setattr(s, "steam_timezone", "Europe/Paris")
    monkeypatch.setattr(s, "steam_module_credentials_file", str(tmp_path / "credentials.json"))
    monkeypatch.setattr(s, "steam_module_pin_file", str(tmp_path / "pin.txt"))
    admin_module._pending.clear()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_client] = lambda: fake
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_grant(client):
    response = client.post("/grant", json={"reward_id": "1", "child": "child1", "device": "PC", "minutes": 20})
    assert response.status_code == 200
    assert response.json() == {"reward_id": "1", "granted": True, "base_minutes": 60, "new_minutes": 80}


def test_grant_passes_the_stored_pin(client, fake, tmp_path):
    assert client.post("/admin/pin", json={"pin": "1234"}).json() == {"status": "saved"}
    client.post("/grant", json={"reward_id": "1", "child": "child1", "minutes": 20})
    assert fake.writes[0][2] == "1234"
    assert client.post("/admin/pin", json={"pin": ""}).json() == {"status": "removed"}


def test_grant_ignores_the_family_link_only_fields(client):
    body = {"reward_id": "1", "child": "child1", "minutes": 20, "device_id": None, "app_package": None}
    assert client.post("/grant", json=body).status_code == 200


def test_grant_unknown_child_is_422(client):
    assert client.post("/grant", json={"reward_id": "1", "child": "x", "minutes": 20}).status_code == 422


def test_grant_with_expired_sign_in_is_502(client, fake):
    fake.healthy = False
    response = client.post("/grant", json={"reward_id": "1", "child": "child1", "minutes": 20})
    assert response.status_code == 502 and "expired" in response.json()["detail"]


def test_playtime(client):
    assert client.get("/people/child1/playtime").json()["minutes_today"] == 60


def test_health_before_and_after_sign_in(client, tmp_path):
    assert client.get("/health").json()["sign_in_valid"] is None
    (tmp_path / "credentials.json").write_text("{}")
    body = client.get("/health").json()
    assert body["sign_in_valid"] is True and body["sign_in_days_left"] == 30


def test_qr_sign_in_flow_saves_credentials_and_never_returns_them(client, tmp_path):
    assert client.post("/admin/login/poll").json()["status"] == "idle"
    start = client.post("/admin/login/start").json()
    assert start["url"] == "https://s.team/q/1/11" and start["qr_svg"].startswith("data:image/svg+xml")
    assert "xmlns" in urllib.parse.unquote(start["qr_svg"])  # without it an <img> draws nothing
    assert client.post("/admin/login/poll").json()["status"] == "pending"
    done = client.post("/admin/login/poll")
    assert done.json()["status"] == "done" and done.json()["account_name"] == "parent_account"
    assert "refresh" not in done.text and "eyJ" not in done.text
    assert Credentials.load(tmp_path / "credentials.json").steamid == PARENT


def test_login_page_is_served(client):
    assert "QR code" in client.get("/admin/login").text


def test_status_never_shows_the_pin(client, tmp_path):
    client.post("/admin/pin", json={"pin": "9876"})
    (tmp_path / "credentials.json").write_text("{}")
    response = client.get("/admin/status")
    assert response.json()["pin_set"] is True and "9876" not in response.text


def test_family_maps_members_to_kiosk_children(client):
    members = client.get("/admin/family").json()["members"]
    assert {"steamid": CHILD, "role": "child", "configured_as": "child1"} in members
    assert {"steamid": PARENT, "role": "adult", "configured_as": None} in members


def test_grant_on_a_day_with_no_hours_is_a_409_with_a_code(client, fake):
    from tests.fakes import settings_fields

    fake.fields = settings_fields(windows=[0] * 7)  # Steam's "None" every day
    response = client.post("/grant", json={"reward_id": "1", "child": "child1", "minutes": 20})
    assert response.status_code == 409 and response.json()["detail"]["code"] == "not_playable_today"
    body = {"reward_id": "1", "child": "child1", "minutes": 20, "allow_outside_hours": True}
    assert client.post("/grant", json=body).status_code == 200


def test_a_childs_approval_is_refused_and_never_saved(client, fake, tmp_path):
    """The QR can be shown on the kiosk: a child approving it with their own Steam app
    must not replace the parent's sign-in."""
    fake.approver_is_parent = False
    client.post("/admin/login/start")
    client.post("/admin/login/poll")  # pending
    body = client.post("/admin/login/poll").json()
    assert body["status"] == "refused" and "adult" in body["detail"]
    assert not (tmp_path / "credentials.json").exists()


def test_memory_is_cheap_and_reports_its_own_figure(client):
    # An int in the container (Linux /proc), None elsewhere — ADR-0054.
    body = client.get("/memory").json()
    assert set(body) == {"memory_mib"}
    assert body["memory_mib"] is None or body["memory_mib"] > 0


@pytest.mark.parametrize("query, header, words", [
    ("?lang=de", "", "Steam-Anmeldung"),  # Admin's link
    ("?lang=xx", "en-GB,en;q=0.9", "Steam sign-in"),
    ("", "it, de-DE;q=0.8", "Steam-Anmeldung"),  # opened by hand: the browser's first known language
    ("", "", "Connexion Steam"),
])
def test_the_sign_in_page_speaks_the_households_language(client, query, header, words):
    page = client.get(f"/admin/login{query}", headers={"Accept-Language": header}).text
    assert f"<h1>{words}</h1>" in page
    assert re.findall(r"%\w+%", page) == []


def test_the_page_has_every_text_in_every_language():
    fr, *others = login_page.TEXTS.values()
    assert all(texts.keys() == fr.keys() for texts in others)


def test_failures_carry_a_code_for_admin(client, fake, tmp_path):
    assert client.get("/people/nobody/playtime").headers["X-Error-Code"] == "not_linked"
    fake.healthy = False
    assert client.get("/people/child1/playtime").headers["X-Error-Code"] == "signed_out"
    assert client.get("/admin/status").json()["problem"] == "never"
    (tmp_path / "credentials.json").write_text("{}")
    assert client.get("/admin/status").json()["problem"] == "expired"


def test_disk_names_each_database_file(client):
    body = client.get("/disk").json()  # what the backend writes down a few times a day (ADR-0086)
    assert set(body) == {"databases", "files_bytes", "program_bytes"}
