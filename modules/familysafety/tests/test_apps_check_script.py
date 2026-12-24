"""scripts/familysafety_apps_check.py: it must never write, renew the sign-in or print a name."""

import importlib.util
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.services import familysafety_client as fs

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "familysafety_apps_check.py"
SECRETS = ("Lina", "Blocks", "member-9", "tok-1", "ref-1", "secret-id")


@pytest.fixture
def script(monkeypatch):
    spec = importlib.util.spec_from_file_location("apps_check", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sent = []

    def microsoft(method, url, body, headers):
        sent.append((method, url, headers.get("Plat-Info")))
        if "/v2/roster" in url:
            return 200, json.dumps({"members": [
                {"id": "member-9", "user": {"firstName": "Lina"}, "isDigitalSafetyEnabled": True},
                {"id": "parent", "user": {"firstName": "Parent"}, "isDigitalSafetyEnabled": False},
            ]}).encode()
        if headers["Plat-Info"] == "Xbox":
            return 400, b"{}"
        if "/settings/" in url:
            return 200, b'{"enabled": true}'
        day = {"allowance": 1800000, "intervalsEnabled": False, "intervals": [{"start": "07:00:00", "end": "22:00:00"}]}
        return 200, json.dumps({"appActivity": [
            {"appId": "x:secret-id", "displayName": "Blocks", "usage": 5, "blockState": "NotBlocked",
             "policy": {"id": "secret-id", "displayName": "Blocks", "monday": day}},
            {"appId": "secret-id", "displayName": "Other", "usage": 0, "blockState": "NotBlocked", "policy": None},
        ]}).encode()

    monkeypatch.setattr(module.only_reads, "__defaults__", (microsoft,))
    monkeypatch.setattr(module.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(OSError()))
    return module, sent


def signed_in(monkeypatch, minutes):
    creds = fs.Credentials(refresh_token="ref-1", access_token="tok-1", expires_at=(datetime.now(UTC) + timedelta(minutes=minutes)).isoformat())
    monkeypatch.setattr(fs.Credentials, "load", classmethod(lambda cls, path: creds))


def test_it_only_reads_and_prints_no_name(script, monkeypatch, capsys):
    module, sent = script
    signed_in(monkeypatch, 50)
    module.main(names=False)
    out = capsys.readouterr().out
    assert {method for method, _, _ in sent} == {"GET"}
    assert not [s for s in SECRETS if s in out]
    assert "2 apps, 1 used, 1 with a limit or rule" in out and "1800000" in out
    assert "Family Safety answered HTTP 400" in out  # one platform's refusal doesn't end the check


def test_names_only_when_asked(script, monkeypatch, capsys):
    module, _ = script
    signed_in(monkeypatch, 50)
    module.main(names=True)
    out = capsys.readouterr().out
    assert "Lina" in out and "Blocks" in out and "tok-1" not in out


def test_an_old_sign_in_is_not_renewed_here(script, monkeypatch):
    module, sent = script
    signed_in(monkeypatch, 1)
    with pytest.raises(SystemExit):
        module.main(names=False)
    assert sent == []


@pytest.mark.parametrize("method,url,body", [
    ("PATCH", f"{fs.API_BASE}/v3/AppLimits/policies/x", b"{}"), ("POST", fs.TOKEN_URL, b"x"), ("GET", "https://example.test/", None),
])
def test_anything_but_a_read_is_stopped(script, method, url, body):
    module, sent = script
    with pytest.raises(fs.FamilySafetyError):
        module.only_reads(method, url, body, {})
    assert sent == []
