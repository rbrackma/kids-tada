"""Keeping the pasted Google session alive (ADR-0052): RotateCookies, write-back, lifetime."""
import io
import urllib.error
from datetime import UTC, datetime, timedelta
from email.message import Message

from app.services.cookie_keeper import age_text, mark_pasted, parse_set_cookies, rotate
from app.services.familylink_client import load_cookies


class FakeResponse:
    def __init__(self, set_cookies):
        self.headers = Message()
        for line in set_cookies:
            self.headers["Set-Cookie"] = line

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def opener_returning(set_cookies, seen=None):
    def opener(request, timeout):
        if seen is not None:
            seen.append(request)
        return FakeResponse(set_cookies)
    return opener


def cookie_file(tmp_path, text="SAPISID=abc; __Secure-1PSIDTS=old1; __Secure-3PSIDTS=old3; SID=s"):
    path = tmp_path / "cookie.txt"
    path.write_text(text, encoding="utf-8")
    return path


def test_parse_keeps_new_values_and_skips_deletions():
    fresh = parse_set_cookies([
        "__Secure-1PSIDTS=new1; Domain=.google.com; Path=/; Secure; HttpOnly; Expires=Wed, 01 Jan 2031 00:00:00 GMT",
        "NID=; Domain=.google.com; Expires=Thu, 01 Jan 1970 00:00:00 GMT",
        "OTHER=x; Max-Age=0",
    ])
    assert fresh == {"__Secure-1PSIDTS": "new1"}


def test_a_rotation_writes_the_fresh_values_back_and_keeps_the_rest(tmp_path):
    path = cookie_file(tmp_path)
    seen = []
    result = rotate(path, opener_returning([
        "__Secure-1PSIDTS=new1; Domain=.google.com; Path=/; Secure",
        "__Secure-3PSIDTS=new3; Domain=.google.com; Path=/; Secure",
    ], seen))

    assert result.outcome == "rotated"
    assert result.renewed == ["__Secure-1PSIDTS", "__Secure-3PSIDTS"]
    assert load_cookies(path) == {
        "SAPISID": "abc", "__Secure-1PSIDTS": "new1", "__Secure-3PSIDTS": "new3", "SID": "s",
    }
    assert seen[0].full_url == "https://accounts.google.com/RotateCookies"
    assert "__Secure-1PSIDTS=old1" in seen[0].get_header("Cookie")


def test_nothing_new_leaves_the_file_alone(tmp_path):
    path = cookie_file(tmp_path)
    before = path.read_text(encoding="utf-8")
    assert rotate(path, opener_returning([])).outcome == "unchanged"
    assert path.read_text(encoding="utf-8") == before


def test_a_refused_session_is_reported_and_not_touched(tmp_path):
    path = cookie_file(tmp_path)
    before = path.read_text(encoding="utf-8")

    def refuse(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", Message(), io.BytesIO(b""))

    assert rotate(path, refuse).outcome == "refused"
    assert path.read_text(encoding="utf-8") == before


def test_google_unreachable_is_a_failure_not_a_verdict(tmp_path):
    def down(request, timeout):
        raise urllib.error.URLError("no route")

    assert rotate(cookie_file(tmp_path), down).outcome == "failed"


def test_no_cookie_file_means_nothing_to_do(tmp_path):
    assert rotate(tmp_path / "missing.txt", opener_returning([])).outcome == "no-cookie"


def test_a_netscape_export_is_rotated_too(tmp_path):
    path = cookie_file(tmp_path, ".google.com\tTRUE\t/\tTRUE\t0\tSAPISID\tabc\n"
                                 ".google.com\tTRUE\t/\tTRUE\t0\t__Secure-1PSIDTS\told1\n")
    assert rotate(path, opener_returning(["__Secure-1PSIDTS=new1; Path=/"])).outcome == "rotated"
    assert load_cookies(path) == {"SAPISID": "abc", "__Secure-1PSIDTS": "new1"}


def test_age_of_a_pasted_cookie(tmp_path):
    path = cookie_file(tmp_path)
    assert age_text(path) == ""
    pasted = datetime(2026, 12, 13, 10, 0, tzinfo=UTC)
    mark_pasted(path, pasted)
    assert age_text(path, pasted + timedelta(minutes=34)) == " (pasted 34 min ago)"
    assert age_text(path, pasted + timedelta(hours=2, minutes=5)) == " (pasted 2 h 05 min ago)"
