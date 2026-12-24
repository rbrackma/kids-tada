"""GET /health: what Admin's Modules panel shows about the scanner."""

import json
import urllib.error
import urllib.request

import pytest
from test_watcher import DEVICE, FakeScanner

from app.health import ScanStatus, serve
from app.scanner import DeviceUnavailable
from app.watcher import Watcher


def get(port: int, path: str = "/health"):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as response:
        return response.status, json.loads(response.read())


@pytest.fixture
def server():
    status = ScanStatus()
    httpd = serve(status, port=0)
    yield status, httpd.server_address[1]
    httpd.shutdown()
    httpd.server_close()


def test_health_answers_with_the_version_and_no_scanner_yet(server):
    _, port = server
    code, body = get(port)
    assert code == 200
    assert body["status"] == "ok" and body["provider"] == "scan"
    assert {"version", "git_sha", "started_at", "memory_mib"} <= body.keys()
    assert body["scanner_connected"] is False and body["last_scan"] is None


def test_any_other_path_is_404_and_nothing_is_writable(server):
    _, port = server
    with pytest.raises(urllib.error.HTTPError) as err:
        get(port, "/scans")
    assert err.value.code == 404
    request = urllib.request.Request(f"http://127.0.0.1:{port}/health", data=b"{}", method="POST")
    with pytest.raises(urllib.error.HTTPError) as err:
        urllib.request.urlopen(request, timeout=5)
    assert err.value.code == 501  # http.server: no do_POST


def test_a_connected_scanner_and_a_saved_scan_show_up(server, settings):
    status, port = server
    Watcher(settings, FakeScanner(button=[True], sheets=2), status=status).step()

    _, body = get(port)
    assert body["scanner_connected"] is True and body["device"] == DEVICE
    assert body["scanning_since"] is None
    scan = body["last_scan"]
    assert scan["result"] == "saved" and scan["pages"] == 2 and scan["file"].endswith(".pdf")
    assert body["scans_since_start"] == 1


def test_disk_space_beside_the_health(server, monkeypatch):
    # Counting the whole disk of the computer the tests run on takes minutes on a big one.
    monkeypatch.setattr("app.disk.program_bytes", lambda: 200)
    _, port = server
    assert set(get(port, "/disk")[1]) == {"databases", "files_bytes", "program_bytes"}  # ADR-0086


def test_a_closed_cover_reads_as_not_connected(settings):
    status = ScanStatus()
    Watcher(settings, FakeScanner(button=[DeviceUnavailable]), status=status).step()
    assert status.snapshot()["scanner_connected"] is False


def test_an_empty_feeder_and_a_failed_scan_are_told_apart(settings):
    status = ScanStatus()
    Watcher(settings, FakeScanner(button=[True], sheets=0), status=status).step()
    assert status.snapshot()["last_scan"]["result"] == "empty"

    failing = FakeScanner(button=[True])
    failing.fail_next_scan = True
    Watcher(settings, failing, status=status).step()
    last = status.snapshot()["last_scan"]
    assert last["result"] == "failed" and "usb hiccup" in last["message"]
