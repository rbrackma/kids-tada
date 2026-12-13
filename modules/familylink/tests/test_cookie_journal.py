"""The session journal: how long each pasted Google session lived, and why it ended (ADR-0052)."""

from datetime import datetime, timedelta

from app.models import CookieEvent, CookieSession
from app.services import cookie_journal as journal

T0 = datetime(2026, 12, 13, 8, 0)
FULL = "SID=a; HSID=b; SAPISID=c; __Secure-1PSID=d; __Secure-1PSIDTS=e; __Secure-3PSIDTS=f"


def paste(db, tmp_path, text=FULL, at=T0):
    f = tmp_path / "cookie.txt"
    f.write_text(text, encoding="utf-8")
    return journal.start(db, f, "paste", now=at)


def test_a_session_lives_until_a_check_fails(db, tmp_path):
    paste(db, tmp_path)
    journal.checked(db, True, now=T0 + timedelta(minutes=5))
    journal.rotation(db, "rotated", ["__Secure-1PSIDTS"], now=T0 + timedelta(minutes=10))
    journal.checked(db, False, "401", now=T0 + timedelta(minutes=42))

    (s,) = journal.report(db, now=T0 + timedelta(hours=3))
    assert s["lasted_minutes"] == 42 and s["end_reason"] == "check-failed"
    assert s["rotated"] == 1 and s["refreshable"] is True
    assert [e["kind"] for e in s["events"]] == ["pasted", "check-ok", "rotated", "check-failed"]
    # Ended: later checks write nothing more.
    journal.checked(db, True, now=T0 + timedelta(hours=1))
    assert db.query(CookieEvent).count() == 4


def test_google_refusing_the_refresh_ends_it(db, tmp_path):
    paste(db, tmp_path)
    journal.rotation(db, "refused", [], now=T0 + timedelta(minutes=10))
    (s,) = journal.report(db, now=T0 + timedelta(hours=1))
    assert (s["end_reason"], s["lasted_minutes"], s["refused"]) == ("rotation-refused", 10, 1)


def test_a_new_paste_replaces_the_open_session(db, tmp_path):
    paste(db, tmp_path)
    paste(db, tmp_path, at=T0 + timedelta(hours=2))
    newest, older = journal.report(db, now=T0 + timedelta(hours=3))
    assert older["end_reason"] == "replaced" and older["lasted_minutes"] == 120
    assert newest["ended_at"] is None and newest["lasted_minutes"] == 60


def test_an_export_without_the_refresh_cookies_is_flagged(db, tmp_path):
    paste(db, tmp_path, text="SID=a; HSID=b")
    (s,) = journal.report(db, now=T0)
    assert s["refreshable"] is False
    assert s["events"][0]["detail"] == "missing __Secure-1PSIDTS, __Secure-3PSIDTS"


def test_routine_events_are_thinned_out(db, tmp_path):
    paste(db, tmp_path)
    for i in range(1, 25):
        journal.checked(db, True, now=T0 + timedelta(minutes=5 * i))
        journal.rotation(db, "unchanged", [], now=T0 + timedelta(minutes=5 * i))
    kinds = [e.kind for e in db.query(CookieEvent).all()]
    assert kinds.count("check-ok") == 2  # once an hour
    assert kinds.count("unchanged") == 3  # every 10th
    assert db.query(CookieSession).one().unchanged == 24


def test_a_cookie_found_at_startup_gets_a_session_once(db, tmp_path):
    f = tmp_path / "cookie.txt"
    f.write_text(FULL, encoding="utf-8")
    journal.ensure_started(db, f, pasted_at=T0)
    journal.ensure_started(db, f, pasted_at=T0)
    (s,) = journal.report(db, now=T0 + timedelta(minutes=30))
    assert s["source"] == "found" and s["lasted_minutes"] == 30


def test_nothing_recorded_without_a_session_and_no_values_ever(db, tmp_path):
    journal.checked(db, True)
    journal.rotation(db, "rotated", ["x"])
    assert db.query(CookieEvent).count() == 0
    paste(db, tmp_path)
    assert "e" not in db.query(CookieSession).one().cookie_names.split(",")  # names, not values


def test_refreshes_without_psidts_are_told_apart(db, tmp_path):
    # What the NAS showed: only SIDCC cookies came back, never __Secure-1PSIDTS.
    paste(db, tmp_path)
    for i in range(1, 12):
        journal.rotation(db, "rotated", ["SIDCC", "__Secure-1PSIDCC", "__Secure-3PSIDCC"], now=T0 + timedelta(minutes=10 * i))
    journal.rotation(db, "rotated", ["__Secure-1PSIDTS", "SIDCC"], now=T0 + timedelta(minutes=125))
    (s,) = journal.report(db, now=T0 + timedelta(hours=3))
    assert (s["rotated"], s["psidts_renewed"]) == (12, 1)
