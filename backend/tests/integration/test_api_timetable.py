"""GET /children/{id}/timetable — degrading behaviour (ADR-0026).

Mirrors homework's own degrading policy (ADR-0023): no provider configured,
no coverage/capability, or an unreachable provider must never surface as an
error to the kiosk.
"""

import pytest

from app.core.config import ChildConfig, settings
from app.services.timetable import LessonItem, ProviderUnavailableError, TimetableView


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

    body = client.get("/children/child1/timetable").json()

    assert body == {
        "enabled": False,
        "available": False,
        "today": [],
        "next_school_day": [],
        "next_school_day_date": None,
    }


def test_unknown_child_is_a_404(client, monkeypatch):
    monkeypatch.setattr(settings, "homework_provider_url", "http://pronote:8001")
    assert client.get("/children/unknown/timetable").status_code == 404


def test_a_child_the_provider_does_not_cover_gets_no_section(client, monkeypatch):
    monkeypatch.setattr(settings, "homework_provider_url", "http://pronote:8001")
    monkeypatch.setattr("app.api.timetable.provider_covers_child", lambda _id: False)
    monkeypatch.setattr("app.api.timetable.provider_supports_timetable", lambda: True)

    body = client.get("/children/child1/timetable").json()

    assert body["enabled"] is False


def test_a_module_that_never_added_the_capability_gets_no_section(client, monkeypatch):
    """An older module image that only ever implemented homework is still a
    valid, honest implementation — the kiosk hides the strip, not an error."""
    monkeypatch.setattr(settings, "homework_provider_url", "http://pronote:8001")
    monkeypatch.setattr("app.api.timetable.provider_covers_child", lambda _id: True)
    monkeypatch.setattr("app.api.timetable.provider_supports_timetable", lambda: False)

    body = client.get("/children/child1/timetable").json()

    assert body["enabled"] is False


def test_an_unreachable_provider_keeps_the_section_enabled_but_unavailable(client, monkeypatch):
    monkeypatch.setattr(settings, "homework_provider_url", "http://pronote:8001")
    monkeypatch.setattr("app.api.timetable.provider_covers_child", lambda _id: True)
    monkeypatch.setattr("app.api.timetable.provider_supports_timetable", lambda: True)

    def boom(_child_id):
        raise ProviderUnavailableError("down")

    monkeypatch.setattr("app.api.timetable.get_timetable", boom)

    body = client.get("/children/child1/timetable").json()

    assert body["enabled"] is True
    assert body["available"] is False


def test_a_working_provider_returns_todays_and_the_next_school_days_lessons(client, monkeypatch):
    monkeypatch.setattr(settings, "homework_provider_url", "http://pronote:8001")
    monkeypatch.setattr("app.api.timetable.provider_covers_child", lambda _id: True)
    monkeypatch.setattr("app.api.timetable.provider_supports_timetable", lambda: True)

    view = TimetableView(
        today=[
            LessonItem(
                id="l1", subject="FRANCAIS", color="#4EC2EE",
                start="2026-09-11T08:00:00", end="2026-09-11T08:55:00",
                room="B12", teacher="Mme Durand", canceled=False,
            )
        ],
        next_school_day=[],
        next_school_day_date=None,
    )
    monkeypatch.setattr("app.api.timetable.get_timetable", lambda _id: view)

    body = client.get("/children/child1/timetable").json()

    assert body["enabled"] is True
    assert body["available"] is True
    assert body["today"][0]["subject"] == "FRANCAIS"
