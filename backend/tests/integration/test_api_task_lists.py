"""Admin → Listes API (ADR-0063): the source, switching it, editing built-in lists, and what
the kiosk reads."""
from unittest.mock import patch

import pytest

from app.core.config import ChildConfig, settings
from app.services import task_lists

LINA = ChildConfig("child1", "Lina", "Lina", "#f6bf26", "creds.json", "token.json")


@pytest.fixture
def api(client, monkeypatch, _own_task_lists_database):
    """The app's own `get_db` pointed at the same in-memory database the providers use."""
    from app.db.session import get_db
    from app.main import app

    monkeypatch.setitem(settings.__pydantic_private__, "_children", [LINA])

    def same_db():
        session = task_lists.open_session()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = same_db
    yield client
    app.dependency_overrides.clear()


def _switch_to_builtin(api):
    with patch("app.api.task_lists.connection_state", return_value="token_invalid"):
        assert api.put("/admin/task-source", json={"source": "builtin"}).json()["source"] == "builtin"


def test_a_google_household_sees_a_read_only_editor(api):
    assert api.get("/admin/task-source").json()["source"] == "google"
    body = api.get("/admin/task-lists").json()
    assert body["editable"] is False

    refused = api.post("/admin/task-lists", json={"child_id": "child1", "label": "Matin"})
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "google_is_the_source"


def test_built_in_lists_are_edited_and_reach_the_kiosk(api):
    _switch_to_builtin(api)
    list_id = api.post("/admin/task-lists", json={"child_id": "child1", "label": "Matin"}).json()["id"]
    first = api.post(f"/admin/task-lists/{list_id}/items", json={"title": "Dents", "time": "7:30"}).json()["id"]
    second = api.post(f"/admin/task-lists/{list_id}/items", json={"title": "Habits"}).json()["id"]
    assert api.put(f"/admin/task-lists/{list_id}/items/order", json={"ids": [second, first]}).status_code == 200
    assert api.patch(f"/admin/task-items/{second}", json={"title": "S'habiller"}).status_code == 200

    lists = api.get("/admin/task-lists").json()["lists"]
    assert [(i["title"], i["time"]) for i in lists[0]["items"]] == [("S'habiller", None), ("Dents", "07:30")]

    kiosk = api.get("/children/child1/tasks").json()
    assert [(t["summary"], t["order"], t["section_label"]) for t in kiosk["tasks"]] == [
        ("S'habiller", 0, "Matin"), ("Dents", 1, "Matin")]
    assert kiosk["tasks"][1]["start_iso"].endswith("T07:30:00")
    assert kiosk["google_connection"] is None

    assert api.patch(f"/admin/task-items/{first}", json={"time": None}).status_code == 200
    assert api.delete(f"/admin/task-items/{second}").status_code == 204
    assert api.delete(f"/admin/task-lists/{list_id}").status_code == 204
    assert api.get("/admin/task-lists").json()["lists"] == []


def test_bad_input_comes_back_as_a_code(api):
    _switch_to_builtin(api)
    response = api.post("/admin/task-lists", json={"child_id": "child1", "label": "X", "days": "abc"})
    assert response.status_code == 422 and response.json()["detail"]["code"] == "invalid_days"
    assert api.delete("/admin/task-lists/nope").status_code == 404


def test_switching_to_google_needs_a_working_connection(api):
    _switch_to_builtin(api)
    with patch("app.api.task_lists.connection_state", return_value="token_invalid"):
        response = api.put("/admin/task-source", json={"source": "google"})
    assert response.status_code == 409
    assert response.json()["detail"] == {"code": "google_not_working", "states": {"child1": "token_invalid"}}
    assert api.get("/admin/task-source").json()["source"] == "builtin"


def test_switching_to_google_creates_the_built_in_lists_there(api):
    _switch_to_builtin(api)
    list_id = api.post("/admin/task-lists", json={"child_id": "child1", "label": "Matin", "days": "1111100"}).json()["id"]
    api.post(f"/admin/task-lists/{list_id}/items", json={"title": "Dents"})

    with patch("app.api.task_lists.connection_state", return_value="ok"), \
         patch("app.api.task_lists.create_google_list", return_value="g-new") as create, \
         patch("app.api.task_lists.fetch_child_lists_with_tasks",
               return_value=[{"id": "g-new", "title": "LMMJV-- - Lina - Matin", "tasks": [{"id": "gt", "title": "Dents"}]}]):
        response = api.put("/admin/task-source", json={"source": "google", "builtin_lists": "create_in_google"})

    assert response.status_code == 200, response.text
    assert response.json() == {"source": "google", "created": 1, "set_aside": 0}
    create.assert_called_once_with("token.json", "LMMJV-- - Lina - Matin", ["Dents"])
    lists = api.get("/admin/task-lists").json()["lists"]
    assert [(lst["id"], lst["origin"]) for lst in lists] == [("g-new", "google")]
    assert api.get("/admin/task-source").json()["children"][0]["copied_at"] is not None


def test_the_kiosk_hears_about_a_broken_google_connection(api):
    with task_lists.open_session() as db:
        task_lists.mirror_all(db, "child1", [{"id": "g", "title": "LMMJVSD - Lina - Soir",
                                              "tasks": [{"id": "t1", "title": "Lire"}]}])
    from google.auth.exceptions import RefreshError

    with patch("app.services.task_provider.fetch_tasks_for_token", side_effect=RefreshError("revoked")), \
         patch("app.services.task_provider.diagnose_child_setup", return_value={"state": "token_invalid"}):
        body = api.get("/children/child1/tasks").json()

    assert [t["summary"] for t in body["tasks"]] == ["Lire"]
    assert body["google_connection"]["state"] == "token_invalid"
    assert body["google_connection"]["alert"] is True
