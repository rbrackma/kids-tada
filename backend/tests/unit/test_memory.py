"""Memory figures written down every few minutes, kept 30 days, summarised for Admin (ADR-0054)."""
from datetime import datetime, timedelta

from app.models import MemorySample
from app.services import memory
from app.services.memory import BACKEND, NAS_AVAILABLE, summarise, take_sample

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


def test_forgets_after_thirty_days(db):
    take_sample(db, {BACKEND: 100}, now=NOW - timedelta(days=31))
    take_sample(db, {BACKEND: 120}, now=NOW)
    assert [s.mib for s in db.query(MemorySample).all()] == [120]


def test_summary_typical_highest_and_daily(db):
    for hours, mib in [(0, 100), (1, 110), (2, 300), (3, 105)]:
        take_sample(db, {BACKEND: mib, NAS_AVAILABLE: 2000 - mib}, now=NOW - timedelta(hours=3 - hours))
    take_sample(db, {BACKEND: 500}, now=NOW - timedelta(days=10))  # outside the 7-day window

    (backend,) = [s for s in summarise(db, now=NOW) if s.container == BACKEND]
    assert backend.latest_mib == 105
    assert backend.typical_mib == 108  # median of 100, 105, 110, 300
    assert (backend.lowest_mib, backend.highest_mib) == (100, 300)
    assert [mib for _, mib in backend.daily_max] == [500, 300]


def test_old_reading_is_not_shown_as_current(db):
    take_sample(db, {"kids-tada-steam": 60}, now=NOW - timedelta(hours=2))
    (steam,) = summarise(db, now=NOW)
    assert steam.latest_mib is None and steam.highest_mib == 60
