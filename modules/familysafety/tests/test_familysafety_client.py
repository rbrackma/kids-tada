"""The sign-in, and how Microsoft's answers are read."""

import json
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest

from app.services import familysafety_client as fsc
from app.services.familysafety_client import (
    Credentials,
    FamilySafetyAuthError,
    FamilySafetyError,
    parse_override,
    parse_schedule,
    parse_time,
)
from app.services.secret_file import read_secret
from tests.conftest import CHILD, PARENT
from tests.fakes import FakeMicrosoft

NOW = datetime(2026, 12, 14, 17, 0, tzinfo=UTC)


def test_the_sign_in_address_asks_for_family_safety_only():
    q = parse_qs(urlparse(fsc.authorize_url()).query)
    assert q["scope"] == ["service::familymobile.microsoft.com::MBI_SSL"]
    assert q["redirect_uri"] == ["https://login.live.com/oauth20_desktop.srf"]


def test_the_code_comes_out_of_the_pasted_address():
    assert fsc.code_from_address(" https://login.live.com/oauth20_desktop.srf?code=M.C5_x&lc=1036 ") == "M.C5_x"


@pytest.mark.parametrize("text", [
    "", "M.C5_x", "https://example.test/oauth20_desktop.srf?code=x",
    "https://login.live.com/oauth20_desktop.srf?error=access_denied",
])
def test_any_other_address_is_refused(text):
    with pytest.raises(ValueError):
        fsc.code_from_address(text)


def test_an_expired_token_is_refreshed_and_the_new_one_saved(tmp_path):
    ms, path = FakeMicrosoft(), tmp_path / "creds.json"
    ms.client(path, expired=True).get_members()
    saved = json.loads(read_secret(path))
    assert saved["refresh_token"] == ms.refresh == "refresh-1"
    # The next client starts from the file, so the chain goes on.
    ms.client(expired=True)
    fsc.FamilySafetyClient(path, ms).get_members()
    assert ms.refresh == "refresh-1"  # still valid: not refreshed again


def test_a_401_refreshes_once_then_works():
    ms = FakeMicrosoft()
    client = ms.client()
    ms.access = "changed-on-their-side"
    client.get_members()
    assert ms.refresh == "refresh-1"


def test_a_refused_refresh_is_an_auth_error_and_keeps_the_file(tmp_path):
    ms, path = FakeMicrosoft(), tmp_path / "creds.json"
    client = ms.client(path, expired=True)
    ms.refresh = "someone-else-used-it-5"
    with pytest.raises(FamilySafetyAuthError):
        client.get_members()
    assert path.exists()


def test_a_server_error_while_refreshing_is_not_a_verdict_on_the_sign_in():
    ms = FakeMicrosoft()
    ms.fail[("POST", "token")] = [503]
    with pytest.raises(FamilySafetyError) as exc:
        ms.client(expired=True).get_members()
    assert not isinstance(exc.value, FamilySafetyAuthError)


def test_a_read_is_tried_twice_but_a_write_never_is():
    ms = FakeMicrosoft()
    ms.fail[("GET", "roster")] = [500]
    client = ms.client()
    assert len(client.get_members()) == 2
    ms.fail[("PATCH", "schedules")] = [500]
    with pytest.raises(FamilySafetyError):
        client.set_day(CHILD, client.get_schedule(CHILD), 1, 75)
    assert len(ms.writes()) == 1


def test_no_token_in_errors_or_repr():
    assert "secret" not in repr(Credentials("secret-refresh", "secret-access"))


@pytest.mark.parametrize("text,minutes", [
    ("07:30:00", 450), ("1.00:00:00", 1440), ("00:00:00", 0), ("23:59:59", 1439),
])
def test_times(text, minutes):
    assert parse_time(text) == minutes


def test_a_range_ending_at_midnight_written_as_zero():
    ms = FakeMicrosoft(intervals=[{"begin": "14:00:00", "end": "00:00:00"}])
    day = ms.client().get_schedule(CHILD).days[1]
    assert day.hours == ((840, 1440),)
    assert day.usable_after(900) == 540


def test_no_windows_schedule_is_an_error_not_a_guess():
    with pytest.raises(FamilySafetyError):
        parse_schedule({"mode": "Combined", "schedules": [{"appliesTo": "Xbox"}]})
    with pytest.raises(FamilySafetyError):
        parse_schedule({"schedules": [{"appliesTo": "Windows", "dailyRestrictions": {"monday": {}}}]})


def _doc(*overrides, platform="Desktop"):
    return {"lockablePlatforms": [{"appliesTo": platform, "overrides": list(overrides)}]}


def test_overrides():
    later, before = (NOW + timedelta(hours=1)).isoformat(), (NOW - timedelta(hours=1)).isoformat()
    assert parse_override(_doc({"overrideType": "BlockUntil", "validUntil": later}), NOW).locked
    assert parse_override(_doc({"overrideType": "BlockUntil"}), NOW).locked  # no end: still locked
    assert not parse_override(_doc({"overrideType": "BlockUntil", "validUntil": before}), NOW).locked
    running = parse_override(_doc({"overrideType": "AllowUntil", "validUntil": later}), NOW)
    assert (running.target, running.locked) == ("Desktop", False)
    assert running.allowed_until == NOW + timedelta(hours=1)


def test_an_unreadable_lock_state_is_never_read_as_unlocked():
    for answer in (None, {}, {"lockablePlatforms": []}):
        with pytest.raises(FamilySafetyError):
            parse_override(answer, NOW)


def test_a_write_keeps_the_hours_exactly_as_microsoft_sent_them():
    odd = [{"begin": "14:00:00", "end": "18:00:00", "somethingNew": 1}]
    ms = FakeMicrosoft(intervals=odd)
    client = ms.client()
    client.set_day(CHILD, client.get_schedule(CHILD), 1, 75)
    [(_, _, body)] = ms.writes()
    assert body["dailyRestrictions"] == {"monday": {"allowance": 75 * 60_000, "allottedIntervals": odd}}
    assert body["mode"] == "PerDeviceType"


def test_a_late_read_back_is_waited_for():
    ms = FakeMicrosoft()
    client = ms.client()
    schedule = client.get_schedule(CHILD)
    ms.stale_reads = 2
    client.set_day(CHILD, schedule, 1, 75)
    assert ms.minutes(1) == 75


def test_a_write_microsoft_ignores_is_an_error():
    ms = FakeMicrosoft()
    ms.ignore_writes = True
    client = ms.client()
    with pytest.raises(FamilySafetyError, match="doesn't show it"):
        client.set_day(CHILD, client.get_schedule(CHILD), 1, 75)
    with pytest.raises(FamilySafetyError, match="doesn't show it"):
        client.allow_until(CHILD, "Windows", datetime.now(UTC) + timedelta(minutes=15))


def test_whose_sign_in_is_kept():
    ms = FakeMicrosoft()
    client = ms.client()

    def verdict(user):
        return client.check_parent(Credentials("r", user_id=user), [CHILD])

    assert verdict(PARENT) is None
    assert verdict("an-id-the-family-list-does-not-use") is None
    assert "child" in verdict(CHILD)
    ms.fail[("GET", "schedules")] = [403]
    assert "may not manage" in verdict(PARENT)
    ms.members = ms.members[:1]
    assert "doesn't contain" in verdict(PARENT)
