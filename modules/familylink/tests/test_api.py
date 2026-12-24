"""Contract tests for the HTTP endpoints (ADR-0046 step 3): the provider
contract (POST /grant, GET /health) and this module's own admin endpoints.
"""


import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_client
from app.core.config import FamilyLinkChildConfig, Settings
from app.db.session import get_db
from app.services import grants as grants_module
from app.services.secret_file import read_secret


class FakeClient:
    def __init__(self, healthy: bool = True):
        self.healthy = healthy
        self.set_limit_calls = []
        self.bonus_calls = []

    def health_check(self) -> bool:
        if not self.healthy:
            from app.services.familylink_client import FamilyLinkAuthError

            raise FamilyLinkAuthError("expired")
        return True

    def get_app_usage_limit(self, child_id, package_name):
        return {"dailyUsageLimitMins": 20, "enabled": True}

    def set_app_limit(self, child_id, package_name, minutes):
        self.set_limit_calls.append((child_id, package_name, minutes))

    def grant_bonus_time(self, child_id, device_id, minutes):
        self.bonus_calls.append((child_id, device_id, minutes))
        return "override-1"

    def get_catalog(self, child_id):
        if not self.healthy:
            from app.services.familylink_client import FamilyLinkAuthError

            raise FamilyLinkAuthError("expired")
        return {
            "devices": [{"id": "device-1", "label": "Tablette"}],
            "apps": [{"package": "com.example.minecraft", "label": "Minecraft"}],
        }


CHILD = FamilyLinkChildConfig(
    id="child1", person_id="person-1",
    devices={"tablette": "device-1"}, apps={"minecraft": "com.example.minecraft"},
)


@pytest.fixture
def fake_client():
    return FakeClient()


@pytest.fixture
def api(db, fake_client, monkeypatch, tmp_path):
    from app import main

    # One singleton `settings` object is shared by every module that imports it,
    # so patching it once here covers grants.py's and admin.py's own uses too.
    # `children` has no setter (it's a read-only property), so it's patched at
    # the class level rather than the instance.
    monkeypatch.setattr(Settings, "child", lambda self, cid: CHILD if cid == "child1" else None)
    monkeypatch.setattr(Settings, "children", property(lambda self: [CHILD]))
    monkeypatch.setattr(grants_module.settings, "familylink_timezone", "Europe/Paris")

    main.app.dependency_overrides[get_db] = lambda: db
    main.app.dependency_overrides[get_client] = lambda: fake_client
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()


def test_grant_an_app_reward_raises_the_limit(api, fake_client):
    response = api.post("/grant", json={
        "reward_id": "r1", "child": "child1", "device": "Tablette", "app": "Minecraft", "minutes": 15,
    })

    assert response.status_code == 200
    assert response.json() == {"reward_id": "r1", "granted": True}
    assert fake_client.set_limit_calls == [("person-1", "com.example.minecraft", 35)]


def test_grant_a_device_reward_uses_bonus_time(api, fake_client):
    response = api.post("/grant", json={
        "reward_id": "r2", "child": "child1", "device": "Tablette", "minutes": 20,
    })

    assert response.status_code == 200
    assert fake_client.bonus_calls == [("person-1", "device-1", 20)]


def test_granting_the_same_reward_id_twice_is_still_a_single_grant(api, fake_client):
    api.post("/grant", json={"reward_id": "r3", "child": "child1", "device": "Tablette", "minutes": 5})
    api.post("/grant", json={"reward_id": "r3", "child": "child1", "device": "Tablette", "minutes": 5})

    assert len(fake_client.bonus_calls) == 1


def test_grant_for_an_unconfigured_child_is_a_422(api):
    response = api.post("/grant", json={
        "reward_id": "r4", "child": "no-such-child", "device": "Tablette", "minutes": 5,
    })

    assert response.status_code == 422


def test_grant_with_an_explicit_device_id_bypasses_label_resolution(api, fake_client):
    response = api.post("/grant", json={
        "reward_id": "r10", "child": "child1", "device": "Not Configured", "minutes": 5,
        "device_id": "device-xyz",
    })

    assert response.status_code == 200
    assert fake_client.bonus_calls == [("person-1", "device-xyz", 5)]


def test_catalog_returns_the_childs_devices_and_apps(api):
    response = api.get("/people/child1/catalog")

    assert response.status_code == 200
    assert response.json() == {
        "devices": [{"id": "device-1", "label": "Tablette"}],
        "apps": [{"package": "com.example.minecraft", "label": "Minecraft"}],
    }


def test_catalog_for_an_unconfigured_child_is_a_422(api):
    response = api.get("/people/no-such-child/catalog")

    assert response.status_code == 422


def test_catalog_reports_502_when_the_session_has_expired(api, fake_client):
    fake_client.healthy = False

    response = api.get("/people/child1/catalog")

    assert response.status_code == 502


def test_health_reports_cookie_valid_true_when_signed_in(api, tmp_path, monkeypatch):
    cookie_file = tmp_path / "cookie.txt"
    cookie_file.write_text("SID=x", encoding="utf-8")
    monkeypatch.setattr("app.main.settings.familylink_module_cookie_file", str(cookie_file))

    response = api.get("/health")

    assert response.status_code == 200
    assert response.json()["cookie_valid"] is True


def test_health_reports_cookie_valid_false_when_expired(api, fake_client, tmp_path, monkeypatch):
    fake_client.healthy = False
    cookie_file = tmp_path / "cookie.txt"
    cookie_file.write_text("SID=x", encoding="utf-8")
    monkeypatch.setattr("app.main.settings.familylink_module_cookie_file", str(cookie_file))

    response = api.get("/health")

    assert response.status_code == 200
    assert response.json()["cookie_valid"] is False


def test_health_reports_cookie_valid_none_when_never_configured(api, monkeypatch):
    monkeypatch.setattr("app.main.settings.familylink_module_cookie_file", "/no/such/file.txt")

    response = api.get("/health")

    assert response.json()["cookie_valid"] is None


def test_admin_cookie_paste_writes_the_file(api, tmp_path, monkeypatch):
    cookie_file = tmp_path / "pasted.txt"
    monkeypatch.setattr("app.api.admin.settings.familylink_module_cookie_file", str(cookie_file))

    response = api.post("/admin/cookie", json={"cookie": "SID=abc; SAPISID=def"})

    assert response.status_code == 200
    assert read_secret(cookie_file) == "SID=abc; SAPISID=def"


def test_admin_status_before_any_cookie_is_pasted(api, monkeypatch):
    monkeypatch.setattr("app.api.admin.settings.familylink_module_cookie_file", "/no/such/file.txt")

    response = api.get("/admin/status")

    assert response.json() == {
        "configured_children": ["child1"],
        "cookie_file_present": False,
        "cookie_valid": None,
        "detail": "No cookie pasted yet.",
    }


def test_admin_status_after_a_valid_cookie(api, tmp_path, monkeypatch):
    cookie_file = tmp_path / "cookie.txt"
    cookie_file.write_text("SID=x", encoding="utf-8")
    monkeypatch.setattr("app.api.admin.settings.familylink_module_cookie_file", str(cookie_file))

    response = api.get("/admin/status")

    body = response.json()
    assert body["cookie_file_present"] is True
    assert body["cookie_valid"] is True


def test_memory_is_cheap_and_reports_its_own_figure(api):
    # An int in the container (Linux /proc), None elsewhere — ADR-0054.
    body = api.get("/memory").json()
    assert set(body) == {"memory_mib"}
    assert set(api.get("/disk").json()) == {"databases", "files_bytes", "program_bytes"}  # ADR-0086
    assert body["memory_mib"] is None or body["memory_mib"] > 0


def test_a_paste_opens_a_session_in_the_journal(api, tmp_path, monkeypatch):
    monkeypatch.setattr("app.api.admin.settings.familylink_module_cookie_file", str(tmp_path / "pasted.txt"))
    api.post("/admin/cookie", json={"cookie": "SID=abc; __Secure-1PSIDTS=x; __Secure-3PSIDTS=y"})

    body = api.get("/admin/sessions").json()
    (session,) = body["sessions"]
    assert session["source"] == "paste" and session["ended_at"] is None and session["refreshable"] is True
    assert "abc" not in str(body)  # never a cookie value


def test_the_journal_can_be_emptied_but_keeps_the_session_in_use(api, tmp_path, monkeypatch):
    monkeypatch.setattr("app.api.admin.settings.familylink_module_cookie_file", str(tmp_path / "pasted.txt"))
    for _ in range(3):
        api.post("/admin/cookie", json={"cookie": "SID=abc"})
    current, _, first = api.get("/admin/sessions").json()["sessions"]

    assert api.delete(f"/admin/sessions/{first['id']}").json() == {"deleted": 1}
    assert api.delete(f"/admin/sessions/{current['id']}").status_code == 404
    assert api.delete("/admin/sessions/history").json() == {"deleted": 1}
    assert [s["id"] for s in api.get("/admin/sessions").json()["sessions"]] == [current["id"]]
