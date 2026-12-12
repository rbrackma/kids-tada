"""The Steam client: settings decoding, today's limit, sign-in, and the HTTP it sends."""

import base64
import urllib.parse
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.services import protobuf_lite as pb
from app.services import steam_client
from app.services.steam_client import (
    Credentials,
    QRChallenge,
    QRLoginExpired,
    SteamAuthError,
    SteamClient,
    SteamError,
    next_midnight,
    parse_playtime,
    steam_weekday,
    today_limit,
    with_temporary,
    with_weekly_day,
)
from tests.conftest import CHILD, PARENT, make_jwt
from tests.fakes import ALL_DAY, OTHER_SETTING, settings_fields

PARIS = ZoneInfo("Europe/Paris")
MONDAY_5PM = datetime(2026, 12, 14, 17, 0, tzinfo=PARIS)


# ─── settings ────────────────────────────────────────────────────────────────


def test_weekday_index_is_sunday_first():
    assert steam_weekday(datetime(2026, 12, 13)) == 0  # a Sunday
    assert steam_weekday(datetime(2026, 12, 14)) == 1  # a Monday


def test_decodes_the_weekly_schedule():
    p = parse_playtime(settings_fields(per_day=[10, 60, 20, 30, 40, 50, 70]))
    assert p.apply and [d.minutes for d in p.days] == [10, 60, 20, 30, 40, 50, 70]
    assert today_limit(p, MONDAY_5PM) == steam_client.DayLimit(60, ALL_DAY, temporary=False)


def test_a_running_override_wins_and_an_expired_one_is_ignored():
    p = parse_playtime(settings_fields(daily=60))
    running = parse_playtime(with_temporary(p, 80, ALL_DAY, MONDAY_5PM + timedelta(hours=7)))
    assert today_limit(running, MONDAY_5PM) == steam_client.DayLimit(80, ALL_DAY, temporary=True)
    expired = parse_playtime(with_temporary(p, 80, ALL_DAY, MONDAY_5PM - timedelta(hours=1)))
    assert today_limit(expired, MONDAY_5PM).minutes == 60


def test_no_restrictions_or_1440_means_no_limit():
    assert today_limit(parse_playtime(settings_fields(limited=False)), MONDAY_5PM).minutes is None
    assert today_limit(parse_playtime(settings_fields(daily=1440)), MONDAY_5PM).minutes is None
    assert today_limit(parse_playtime([]), MONDAY_5PM).minutes is None


def test_writes_keep_every_other_setting():
    p = parse_playtime(settings_fields(daily=60))
    after_temp = with_temporary(p, 80, ALL_DAY, MONDAY_5PM)
    after_week = with_weekly_day(p, 1, 75)
    for fields in (after_temp, after_week):
        assert OTHER_SETTING in fields and pb.get_int(fields, 9) == 1
    assert [d.minutes for d in parse_playtime(after_week).days] == [60, 75, 60, 60, 60, 60, 60]
    assert parse_playtime(after_week).days[1].windows == ALL_DAY


def test_next_midnight_is_local():
    now = datetime(2026, 12, 14, 22, 30, tzinfo=UTC)  # already 23:30 in Paris
    assert next_midnight("Europe/Paris", now) == datetime(2026, 12, 15, tzinfo=PARIS)


# ─── HTTP ────────────────────────────────────────────────────────────────────


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, url, body, headers):
        self.calls.append((method, url, body, headers))
        status, payload, *rest = self.responses.pop(0)
        raw = payload if isinstance(payload, bytes) else pb.encode(payload)
        return status, rest[0] if rest else {"x-eresult": "1"}, raw


def request_fields(call):
    method, url, body, _ = call
    source = urllib.parse.urlsplit(url).query if method == "GET" else body.decode()
    return pb.decode(base64.b64decode(urllib.parse.parse_qs(source)["input_protobuf_encoded"][0]))


@pytest.fixture(autouse=True)
def _clear_access_cache():
    steam_client._access_cache.clear()


def _client(tmp_path, responses, refresh=None):
    path = tmp_path / "credentials.json"
    Credentials(refresh or make_jwt(("web", "mobile", "renew", "derive")), PARENT, "parent").save(path)
    transport = FakeTransport(responses)
    return SteamClient(path, transport=transport), transport


ACCESS = [pb.string(1, make_jwt())]
SETTINGS_RESPONSE = [pb.message(1, settings_fields(daily=60))]


def test_reads_settings_with_a_derived_access_token_cached_across_calls(tmp_path):
    client, transport = _client(tmp_path, [(200, ACCESS), (200, SETTINGS_RESPONSE), (200, SETTINGS_RESPONSE)])
    assert client.get_playtime(CHILD).days[0].minutes == 60
    client.get_playtime(CHILD)
    assert len(transport.calls) == 3  # one token exchange, two reads
    exchange = request_fields(transport.calls[0])
    assert pb.get_int(exchange, 2) == int(PARENT)
    assert "GenerateAccessTokenForApp" in transport.calls[0][1]
    assert transport.calls[0][3]["Cookie"].startswith("mobileClient=android")
    read = request_fields(transport.calls[1])
    assert pb.first(read, 10).wire_type == pb.FIXED64 and pb.get_int(read, 10) == int(CHILD)


def test_set_settings_sends_pin_settings_and_steamid(tmp_path):
    client, transport = _client(tmp_path, [(200, ACCESS), (200, b"")])
    client.set_settings(CHILD, settings_fields(daily=60), pin="1234")
    sent = request_fields(transport.calls[1])
    assert pb.get_str(sent, 1) == "1234"
    assert pb.get_message(sent, 2) == settings_fields(daily=60)
    assert pb.get_int(sent, 10) == int(CHILD)


def test_a_refused_write_is_an_error_even_with_http_200(tmp_path):
    client, _ = _client(tmp_path, [(200, ACCESS), (200, b"", {"x-eresult": "15"})])
    with pytest.raises(SteamError, match="PIN"):
        client.set_settings(CHILD, [])


def test_401_is_an_auth_error(tmp_path):
    client, _ = _client(tmp_path, [(200, ACCESS), (401, b"")])
    with pytest.raises(SteamAuthError):
        client.get_playtime(CHILD)


def test_a_refused_renewal_means_sign_in_again(tmp_path):
    client, _ = _client(tmp_path, [(200, b"", {"x-eresult": "15"})])
    with pytest.raises(SteamAuthError, match="Sign in again"):
        client.get_playtime(CHILD)


def test_no_or_expired_sign_in_is_an_auth_error(tmp_path):
    with pytest.raises(SteamAuthError):
        SteamClient(tmp_path / "missing.json").credentials()
    client, _ = _client(tmp_path, [], refresh=make_jwt(exp=datetime.now(UTC) - timedelta(days=1)))
    with pytest.raises(SteamAuthError, match="expired"):
        client.credentials()


def test_qr_sign_in_start_poll_rotate_done(tmp_path):
    refresh = make_jwt(("web", "mobile", "renew", "derive"), sub=PARENT)
    client, transport = _client(tmp_path, [
        (200, [pb.varint(1, 11), pb.string(2, "https://s.team/q/1/11"), pb.string(3, b"\x01\x02")]),
        (200, []),  # not approved yet
        (200, [pb.varint(1, 12), pb.string(2, "https://s.team/q/1/12")]),  # rotated
        (200, [pb.string(3, refresh), pb.string(6, "parent_account")]),
    ])
    challenge = client.begin_qr_login()
    assert (challenge.client_id, challenge.url) == (11, "https://s.team/q/1/11")
    begin = request_fields(transport.calls[0])
    assert pb.get_int(begin, 2) == 3  # MobileApp: the only platform whose token can be renewed
    assert client.poll_qr_login(challenge) == (None, challenge)
    creds, rotated = client.poll_qr_login(challenge)
    assert creds is None and rotated.url.endswith("/12")
    creds, _ = client.poll_qr_login(rotated)
    assert (creds.steamid, creds.account_name) == (PARENT, "parent_account")
    assert pb.get_int(request_fields(transport.calls[3]), 1) == 12


def test_qr_sign_in_expired(tmp_path):
    client, _ = _client(tmp_path, [(200, b"", {"x-eresult": "27"})])
    with pytest.raises(QRLoginExpired):
        client.poll_qr_login(QRChallenge(1, b"x", "u", 5.0))


def test_family_is_a_get(tmp_path):
    """Steam answers a POST to GetFamilyGroupForUser with HTTP 405 (seen in the spike)."""
    client, transport = _client(tmp_path, [(200, ACCESS), (200, b'{"response": {"family_groupid": "1"}}')])
    assert client.get_family() == {"family_groupid": "1"}
    method, url, _body, _headers = transport.calls[1]
    assert method == "GET" and "include_family_group_response=1" in url and "format=json" in url


def _family(*members):
    import json
    return json.dumps({"response": {"family_group": {"members": [{"steamid": s, "role": r} for s, r in members]}}}).encode()


@pytest.mark.parametrize("members, approver, verdict", [
    ([(PARENT, 1), (CHILD, 2)], PARENT, None),
    ([(PARENT, 1), (CHILD, 2)], CHILD, "not an adult"),           # the child approved it
    ([(PARENT, 1)], PARENT, "does not hold"),                       # an adult of some other family
])
def test_check_parent(tmp_path, members, approver, verdict):
    client, _ = _client(tmp_path, [(200, ACCESS), (200, _family(*members))])
    creds = Credentials(make_jwt(("web", "mobile", "renew", "derive"), sub=approver), approver, "x")
    result = client.check_parent(creds, [CHILD])
    assert result is None if verdict is None else verdict in result
