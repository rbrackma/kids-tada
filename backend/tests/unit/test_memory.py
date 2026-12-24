"""Memory figures written down every few minutes, kept as long as the parent wants, summarised for Admin (ADR-0054)."""
from datetime import UTC, datetime, timedelta

from app.models import MemoryHour, MemorySample
from app.services import memory
from app.services.memory import (
    BACKEND,
    NAS_AVAILABLE,
    history,
    set_keep_days,
    summarise,
    take_sample,
)

NOW = datetime(2026, 12, 13, 12, 0)


def test_reads_own_figures_and_each_module(monkeypatch):
    monkeypatch.setattr(memory, "own_memory_mib", lambda: 190)
    monkeypatch.setattr(memory, "nas_available_mib", lambda: 1900)
    monkeypatch.setattr(memory, "memory_urls", lambda: {"kids-tada-steam": "u1", "kids-tada-familylink": "u2"})
    figures = memory.read_all(fetch=lambda url: 63 if url == "u1" else None)
    # A module that doesn't answer (down, or an older image) is simply left out.
    assert figures == {BACKEND: 190, NAS_AVAILABLE: 1900, "kids-tada-steam": 63}


def test_memory_urls_sit_next_to_health():
    urls = memory.memory_urls()
    assert all(url.endswith("/memory") for url in urls.values())
    assert "kids-tada-kiosk-ui" not in urls  # nginx: no /health, nothing to ask


def test_forgets_after_ninety_days_or_what_the_parent_chose(db):
    for days in (91, 89, 20):
        take_sample(db, {BACKEND: days}, now=NOW - timedelta(days=days))
    take_sample(db, {BACKEND: 0}, now=NOW)
    assert [s.mib for s in db.query(MemorySample).all()] == [89, 20, 0]
    set_keep_days(db, 14)
    take_sample(db, {BACKEND: 1}, now=NOW)
    assert [s.mib for s in db.query(MemorySample).all()] == [0, 1]


def test_summary_typical_and_highest(db):
    for hours, mib in [(0, 100), (1, 110), (2, 300), (3, 105)]:
        take_sample(db, {BACKEND: mib, NAS_AVAILABLE: 2000 - mib}, now=NOW - timedelta(hours=3 - hours))
    take_sample(db, {BACKEND: 500}, now=NOW - timedelta(days=10))  # outside the 7-day window

    (backend,) = [s for s in summarise(db, now=NOW) if s.container == BACKEND]
    assert backend.latest_mib == 105
    assert backend.typical_mib == 108  # median of 100, 105, 110, 300
    assert (backend.lowest_mib, backend.highest_mib) == (100, 300)


def test_old_reading_is_not_shown_as_current(db):
    take_sample(db, {"kids-tada-steam": 60}, now=NOW - timedelta(hours=2))
    (steam,) = summarise(db, now=NOW)
    assert steam.latest_mib is None and steam.highest_mib == 60


def test_after_ninety_days_one_line_per_hour_with_its_peak(db):
    set_keep_days(db, 365)
    old = NOW - timedelta(days=100)
    for minutes, mib in [(0, 100), (10, 400), (20, 130), (60, 90)]:
        take_sample(db, {BACKEND: mib}, now=old + timedelta(minutes=minutes))
    for _ in range(2):  # a second time changes nothing
        take_sample(db, {BACKEND: 110}, now=NOW)
    assert [(h.hour, h.lowest_mib, h.average_mib, h.highest_mib) for h in db.query(MemoryHour).order_by(MemoryHour.hour)] == [
        (old, 100, 210, 400), (old + timedelta(hours=1), 90, 90, 90)]
    assert [s.mib for s in db.query(MemorySample).all()] == [110, 110]
    # Everything together, in one line; and 90 days leave the old ones out.
    assert [p[1:] for p in history(db, 0, now=NOW).points[BACKEND]] == [(90, 180 - 30, 400), (110, 110, 110)]
    assert [p[1:] for p in history(db, 90, now=NOW).points[BACKEND]] == [(110, 110, 110)]
    set_keep_days(db, 7)
    take_sample(db, {BACKEND: 1}, now=NOW)
    assert db.query(MemoryHour).count() == 0


def test_an_hour_is_only_thinned_out_once_it_is_over(db):
    set_keep_days(db, 365)
    edge = NOW - timedelta(days=90)
    take_sample(db, {BACKEND: 100}, now=edge + timedelta(minutes=5))
    take_sample(db, {BACKEND: 1}, now=NOW + timedelta(minutes=30))
    assert db.query(MemoryHour).count() == 0
    take_sample(db, {BACKEND: 1}, now=NOW + timedelta(minutes=60))
    assert db.query(MemoryHour).count() == 1


def test_history_has_about_as_many_points_for_every_period(db):
    for days, step in [(1, 600), (7, 3600), (30, 4 * 3600), (90, 12 * 3600), (365, 2 * 86400)]:
        past = history(db, days, now=NOW)
        assert past.step_seconds == step and (past.end - past.start) / step <= memory.MAX_POINTS
    assert history(db, 0, now=NOW).points == {}


def test_history_steps_begin_at_the_households_midnight(db, monkeypatch):
    monkeypatch.setattr(memory.settings, "timezone", "Europe/Paris")
    take_sample(db, {BACKEND: 100}, now=datetime(2026, 12, 12, 22, 30))
    take_sample(db, {BACKEND: 200}, now=datetime(2026, 12, 12, 23, 30))  # already the 13th in Paris
    first, second = history(db, 90, now=NOW).points[BACKEND]
    assert datetime.fromtimestamp(second[0], UTC) == datetime(2026, 12, 12, 23, 0, tzinfo=UTC)
    assert (first[1:], second[1:]) == ((100, 100, 100), (200, 200, 200))
