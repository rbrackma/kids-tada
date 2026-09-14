"""Timetable display policy: today + next school day, no calendar (ADR-0026).

Read-only, so unlike test_homework.py there is no completion/coin behaviour
to cover here — just what is visible and how "next school day" resolves.
"""

from datetime import date

import pytest

from app.core.config import settings
from app.services import timetable as timetable_service
from app.services.timetable import ProviderUnavailableError, get_timetable, provider_covers_child

TODAY = date(2026, 9, 11)  # a Friday


@pytest.fixture(autouse=True)
def config(monkeypatch):
    monkeypatch.setattr(settings, "homework_provider_url", "http://pronote:8001")
    monkeypatch.setattr(timetable_service, "_today_local", lambda: TODAY)


def lesson(day: date, start: str, subject: str = "FRANCAIS", canceled: bool = False, id_: str | None = None):
    return {
        "id": id_ or f"lesson-{subject}-{day.isoformat()}-{start}",
        "subject": subject,
        "color": "#4EC2EE",
        "day": day.isoformat(),
        "start": f"{day.isoformat()}T{start}:00",
        "end": f"{day.isoformat()}T{start}:55",
        "room": "B12",
        "teacher": "Mme Durand",
        "canceled": canceled,
    }


@pytest.fixture
def provider(monkeypatch):
    state = {"lessons": []}
    monkeypatch.setattr(timetable_service, "_get", lambda path, params=None: state["lessons"])
    return state


class TestNextSchoolDay:
    def test_tomorrow_is_used_when_it_has_lessons(self, provider):
        tomorrow = date(2026, 9, 12)
        provider["lessons"] = [lesson(TODAY, "08:00"), lesson(tomorrow, "08:00")]

        view = get_timetable("child1")

        assert view.next_school_day_date == tomorrow
        assert len(view.next_school_day) == 1

    def test_an_empty_saturday_is_skipped_in_favour_of_monday(self, provider):
        """TODAY is a Friday: Saturday has no lessons, so the next school day
        found is Monday — the same trick ADR-0023 uses for homework."""
        monday = date(2026, 9, 14)
        provider["lessons"] = [lesson(TODAY, "08:00"), lesson(monday, "08:00")]

        view = get_timetable("child1")

        assert view.next_school_day_date == monday

    def test_nothing_upcoming_leaves_the_next_day_empty(self, provider):
        provider["lessons"] = [lesson(TODAY, "08:00")]

        view = get_timetable("child1")

        assert view.next_school_day_date is None
        assert view.next_school_day == []

    def test_todays_own_lessons_are_returned_too(self, provider):
        provider["lessons"] = [lesson(TODAY, "08:00"), lesson(TODAY, "09:00", "MATHS")]

        view = get_timetable("child1")

        assert [i.subject for i in view.today] == ["FRANCAIS", "MATHS"]


class TestOrdering:
    def test_lessons_are_sorted_by_start_time_regardless_of_fetch_order(self, provider):
        provider["lessons"] = [
            lesson(TODAY, "10:00", "ANGLAIS"),
            lesson(TODAY, "08:00", "FRANCAIS"),
            lesson(TODAY, "09:00", "MATHS"),
        ]

        view = get_timetable("child1")

        assert [i.subject for i in view.today] == ["FRANCAIS", "MATHS", "ANGLAIS"]


class TestCancellation:
    def test_a_cancelled_lesson_is_still_returned_not_dropped(self, provider):
        """Cancelled lessons stay visible (struck through on the kiosk) rather
        than disappearing — the same "never silently hide a change" principle
        as a revoked bonus or an undone homework tick."""
        provider["lessons"] = [lesson(TODAY, "08:00", canceled=True)]

        view = get_timetable("child1")

        assert len(view.today) == 1
        assert view.today[0].canceled is True


class TestCoverageAndCapability:
    def test_provider_covers_child_reads_the_children_list(self, monkeypatch):
        monkeypatch.setattr(
            timetable_service,
            "_get",
            lambda *_a, **_k: {"children": [{"id": "child1", "name": "Lina"}]},
        )
        assert provider_covers_child("child1") is True
        assert provider_covers_child("child2") is False

    def test_provider_supports_timetable_reads_the_capability(self, monkeypatch):
        from app.services.timetable import provider_supports_timetable

        monkeypatch.setattr(
            timetable_service,
            "_get",
            lambda *_a, **_k: {"capabilities": ["read_homework", "write_completion"]},
        )
        assert provider_supports_timetable() is False

        monkeypatch.setattr(
            timetable_service,
            "_get",
            lambda *_a, **_k: {"capabilities": ["read_homework", "read_timetable"]},
        )
        assert provider_supports_timetable() is True


class TestUnavailability:
    def test_an_unreachable_provider_raises_rather_than_returning_stale_data(self, monkeypatch):
        def boom(*_a, **_k):
            raise ProviderUnavailableError("down")

        monkeypatch.setattr(timetable_service, "_get", boom)

        with pytest.raises(ProviderUnavailableError):
            get_timetable("child1")
