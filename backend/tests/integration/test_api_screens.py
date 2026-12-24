"""Each screen gets its own children's data and nothing else (ADR-0079, part 2)."""
import re

import pytest

from app.api.admin_code import KIOSK, OPEN
from app.services.screens import OWN_SCREEN
from tests.integration.test_api_household import LINA, api, db, show  # noqa: F401 - fixtures

WALL = {"X-Kids-TaDa-Page": "kiosk"}
ADMIN = {"X-Kids-TaDa-Page": "admin"}


@pytest.fixture
def home(api):  # noqa: F811
    for name in ("Lina", "Hugo"):
        api.post("/admin/household/children", json={**LINA, "name": name, "coin_pool": True})
    return api


def filled(path: str, child_id: str) -> str:
    return re.sub(r"\{\w+\}", "1", path.replace("{child_id}", child_id))


def names(answer):
    return [c["name"] for c in answer.json()["children"]]


def test_a_childs_screen_knows_that_child_only(home):
    assert names(home.get("/for/lina/config", headers=WALL)) == ["Lina"]
    assert names(home.get("/for/HUGO/config", headers=WALL)) == ["Hugo"]
    assert names(home.get("/for/hugo-lina/config", headers=WALL)) == ["Lina", "Hugo"]
    assert names(home.get("/config", headers=WALL)) == ["Lina", "Hugo"]
    for nobody in ("max", "lina-max", "", "child1"):
        assert names(home.get(f"/for/{nobody}/config", headers=WALL)) == []


def test_every_address_about_another_child_is_refused(home):
    about_a_child = [(method, path) for method, path in KIOSK if "{child_id}" in path]
    assert len(about_a_child) > 20
    for method, path in about_a_child:
        # Also without the web server's word for it: the address says enough.
        for headers in (WALL, ADMIN, {}):
            answer = home.request(method, "/for/lina" + filled(path, "child2"), headers=headers)
            assert answer.status_code == 403, (method, path)
        own = home.request(method, "/for/lina" + filled(path, "child1"), headers=WALL)
        assert own.json() is None or "Not on this screen." not in own.text, (method, path)


def test_what_is_for_parents_stays_on_the_main_screen(home):
    for method, path in KIOSK - OWN_SCREEN:
        if "{child_id}" not in path:
            assert home.request(method, "/for/lina" + path, headers=WALL).status_code == 403, path
    for method, path in OWN_SCREEN - {("POST", "/countdowns")}:
        assert home.request(method, "/for/lina" + path, headers=WALL).status_code == 200, path
    assert OPEN >= OWN_SCREEN


def test_the_kiosks_address_does_not_lead_to_admin(home):
    """Even while Admin has no code: a child knows the kiosk's address."""
    from tests.integration.test_api_admin_code import routes

    for method, path in sorted(routes() - KIOSK):
        assert home.request(method, filled(path, "child1"), headers=WALL).status_code == 403, (method, path)
    for path in ("/docs", "/openapi.json", "/redoc"):
        assert home.get(path, headers=WALL).status_code == 404
        assert home.get("/for/lina" + path).status_code == 404
    assert names(home.get("/admin/household/children", headers=ADMIN)) == ["Lina", "Hugo"]


def test_a_hidden_child_is_on_their_own_screen_only(home):
    show(home, "child1", False)
    assert names(home.get("/config", headers=WALL)) == ["Hugo"]
    assert home.get("/children/child1/bonuses", headers=WALL).status_code == 403
    assert names(home.get("/for/lina/config", headers=WALL)) == ["Lina"]
    assert home.get("/for/lina/children/child1/bonuses", headers=WALL).status_code == 200
    assert names(home.get("/config", headers=ADMIN)) == ["Lina", "Hugo"]
    assert home.get("/config", headers=WALL).json()["nobody_here"] is False
    show(home, "child2", False)
    assert home.get("/config", headers=WALL).json()["nobody_here"] is True


def test_without_any_child_it_is_a_first_start(api):  # noqa: F811
    from app.core.config import settings

    settings._children = []
    assert api.get("/config", headers=WALL).json()["nobody_here"] is False


def test_the_checklist_and_the_pot_say_nothing_about_the_others(home):
    found = home.get("/for/lina/setup/status", headers=WALL).json()
    assert ([c["name"] for c in found["per_child"]], found["children"]) == (["Lina"], 1)
    assert home.get("/setup/status", headers=WALL).json()["children"] == 2
    home.post("/rewards/common", json={"title": "Pizza", "coin_cost": 5})
    assert len(home.get("/for/lina/rewards/common", headers=WALL).json()) == 1
    home.put("/admin/household/children/child1", json={**LINA, "coin_pool": False})
    assert home.get("/for/lina/rewards/common", headers=WALL).json() == []


def test_a_mission_for_everybody_hides_the_others_tasks(home):
    task = {"list_label": "Soir"}
    tasks = [{**task, "child_id": "child1", "task_id": "a", "summary": "Douche"},
             {**task, "child_id": "child2", "task_id": "b", "summary": "Dents"}]
    body = {"label": "", "duration_seconds": 600, "penalty_coins": 3, "mode": "listen", "pool": True, "listen_tasks": tasks}
    assert home.post("/countdowns", json=body, headers=WALL).status_code == 200

    mine = home.get("/for/lina/children/child1/countdowns", headers=WALL).json()[0]
    assert ([t["summary"] for t in mine["listen_tasks"]], mine["tasks_elsewhere"]) == (["Douche"], 1)
    wall = home.get("/children/child1/countdowns", headers=WALL).json()[0]
    assert (len(wall["listen_tasks"]), wall["tasks_elsewhere"]) == (2, 0)


def test_a_childs_screen_starts_missions_for_that_child_only(home):
    body = {"label": "tablette", "duration_seconds": 600, "penalty_coins": 3, "mode": "stop"}

    def start(**target):
        return home.post("/for/lina/countdowns", json={**body, **target}, headers=WALL).status_code

    assert start(child_id="child1") == 200
    assert start(child_id="child2") == 403
    assert start(pool=True) == 403
    others = [{"child_id": "child2", "task_id": "b", "summary": "Dents"}]
    assert start(child_id="child1", mode="listen", listen_tasks=others) == 403
    for child_id in ("child1", "child2"):
        home.post("/super-stop-options", json={"child_id": child_id, "label": child_id})
    assert [o["label"] for o in home.get("/for/lina/super-stop-options", headers=WALL).json()] == ["child1"]


def test_an_address_inside_an_address_leads_nowhere(home):
    for path in ("/for/lina/for/hugo/config", "/for/lina/%2e%2e/children/child2/tasks", "/for/lina", "/for/"):
        assert home.get(path, headers=WALL).status_code in (403, 404), path
