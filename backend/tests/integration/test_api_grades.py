"""GET/POST /children/{id}/grades and /admin/grade-settings — degrading
behaviour (ADR-0028).

Mirrors homework's and the timetable's own degrading policy (ADR-0023/0026):
no provider configured, no coverage/capability, or an unreachable provider
must never surface as an error to the kiosk. The service layer itself is
covered in tests/unit/test_grades.py; these are endpoint-shape tests.
"""

from datetime import date
from types import SimpleNamespace

import pytest

from app.core.config import ChildConfig, settings
from app.services.grades import (
    GradeItem,
    GradeNotEligibleError,
    InvalidGradeSettingsError,
    ProviderUnavailableError,
)


@pytest.fixture(autouse=True)
def child(monkeypatch):
    monkeypatch.setitem(
        settings.__pydantic_private__,
        "_children",
        [
            ChildConfig(
                id="child1",
                name="Lina",
                task_list_prefix="Lina - ",
                color="#f6bf26",
                credentials_file="c.json",
                token_file="t.json",
            )
        ],
    )


def test_no_provider_configured_is_simply_disabled(client, monkeypatch):
    monkeypatch.setattr(settings, "homework_provider_url", "")

    body = client.get("/children/child1/grades").json()

    assert body == {"enabled": False, "available": False, "items": []}


def test_unknown_child_is_a_404(client, monkeypatch):
    monkeypatch.setattr(settings, "homework_provider_url", "http://pronote:8001")
    assert client.get("/children/unknown/grades").status_code == 404


def test_a_child_the_provider_does_not_cover_gets_no_section(client, monkeypatch):
    monkeypatch.setattr(settings, "homework_provider_url", "http://pronote:8001")
    monkeypatch.setattr("app.api.grades.provider_covers_child", lambda _id: False)
    monkeypatch.setattr("app.api.grades.provider_supports_grades", lambda: True)

    body = client.get("/children/child1/grades").json()

    assert body["enabled"] is False


def test_a_module_that_never_added_the_capability_gets_no_section(client, monkeypatch):
    monkeypatch.setattr(settings, "homework_provider_url", "http://pronote:8001")
    monkeypatch.setattr("app.api.grades.provider_covers_child", lambda _id: True)
    monkeypatch.setattr("app.api.grades.provider_supports_grades", lambda: False)

    body = client.get("/children/child1/grades").json()

    assert body["enabled"] is False


def test_an_unreachable_provider_keeps_the_section_enabled_but_unavailable(client, monkeypatch):
    monkeypatch.setattr(settings, "homework_provider_url", "http://pronote:8001")
    monkeypatch.setattr("app.api.grades.provider_covers_child", lambda _id: True)
    monkeypatch.setattr("app.api.grades.provider_supports_grades", lambda: True)

    def boom(_db, _child_id):
        raise ProviderUnavailableError("down")

    monkeypatch.setattr("app.api.grades.list_grades", boom)

    body = client.get("/children/child1/grades").json()

    assert body["enabled"] is True
    assert body["available"] is False


def test_a_working_provider_returns_eligible_grades(client, monkeypatch):
    monkeypatch.setattr(settings, "homework_provider_url", "http://pronote:8001")
    monkeypatch.setattr("app.api.grades.provider_covers_child", lambda _id: True)
    monkeypatch.setattr("app.api.grades.provider_supports_grades", lambda: True)

    item = GradeItem(
        id="g1", subject="FRANCAIS", color="#4EC2EE",
        grade_value=18, out_of=20, date=date(2026, 9, 15), coin_value=1,
    )
    monkeypatch.setattr("app.api.grades.list_grades", lambda _db, _id: [item])

    body = client.get("/children/child1/grades").json()

    assert body["enabled"] is True
    assert body["available"] is True
    assert body["items"][0]["subject"] == "FRANCAIS"


def test_acknowledging_awards_a_coin(client, monkeypatch):
    monkeypatch.setattr(settings, "homework_provider_url", "http://pronote:8001")
    monkeypatch.setattr("app.api.grades.acknowledge_grade", lambda _db, _cid, _gid: (1, 5, 1, 0))

    body = client.post("/children/child1/grades/g1/acknowledge").json()

    assert body == {"coins_awarded": 1, "balance": 5, "coins_gained_today": 1, "coins_lost_today": 0}


def test_acknowledging_a_no_longer_eligible_grade_is_a_409(client, monkeypatch):
    monkeypatch.setattr(settings, "homework_provider_url", "http://pronote:8001")

    def boom(_db, _cid, _gid):
        raise GradeNotEligibleError("g1")

    monkeypatch.setattr("app.api.grades.acknowledge_grade", boom)

    assert client.post("/children/child1/grades/g1/acknowledge").status_code == 409


def test_grade_settings_reads_through_the_service_layer(client, monkeypatch):
    # Persistence and defaults are covered against a real (in-memory) DB in
    # tests/unit/test_grades.py — this only pins the endpoint's own shape.
    row = SimpleNamespace(scale_max=20, scale_worst=None, coin_threshold_min=14, coin_threshold_max=18)
    monkeypatch.setattr("app.api.grades.get_grade_settings", lambda _db: row)

    body = client.get("/admin/grade-settings").json()

    assert body == {"scale_max": 20, "scale_worst": 0, "coin_threshold_min": 14, "coin_threshold_max": 18}


def test_grade_settings_update_round_trips_through_the_endpoint(client, monkeypatch):
    row = SimpleNamespace(scale_max=20, scale_worst=None, coin_threshold_min=14, coin_threshold_max=18)
    monkeypatch.setattr(
        "app.api.grades.update_grade_settings", lambda _db, *_args: row
    )

    body = client.put(
        "/admin/grade-settings",
        json={"scale_max": 20, "coin_threshold_min": 14, "coin_threshold_max": 18},
    ).json()

    assert body == {"scale_max": 20, "scale_worst": 0, "coin_threshold_min": 14, "coin_threshold_max": 18}


def test_grade_settings_rejects_an_inverted_range(client, monkeypatch):
    def boom(_db, *_args, **_kwargs):
        raise InvalidGradeSettingsError("min > max")

    monkeypatch.setattr("app.api.grades.update_grade_settings", boom)

    res = client.put(
        "/admin/grade-settings",
        json={"scale_max": 20, "coin_threshold_min": 18, "coin_threshold_max": 14},
    )
    assert res.status_code == 422
