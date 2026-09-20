import subprocess
from pathlib import Path

import pytest

from app.scanner import DeviceUnavailable, Scanner, parse_button, parse_device_list

# Verbatim from the real iX500 (`scanimage -d ... -A`), trimmed to the sensor lines.
IDLE = """\
    --page-loaded[=(yes|no)] [yes] [hardware]
    --cover-open[=(yes|no)] [no] [hardware]
    --email[=(yes|no)] [no] [hardware]
    --scan[=(yes|no)] [no] [hardware]
        Requires black background for scanning
"""
PRESSED = IDLE.replace("--scan[=(yes|no)] [no]", "--scan[=(yes|no)] [yes]")


def completed(returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess([], returncode, stdout, stderr)


def test_parse_button_reads_the_scan_sensor_not_its_neighbours():
    assert parse_button(IDLE) is False
    assert parse_button(PRESSED) is True
    # `--email` being yes must not read as a scan press
    assert (
        parse_button(IDLE.replace("--email[=(yes|no)] [no]", "--email[=(yes|no)] [yes]")) is False
    )


def test_parse_button_is_none_when_the_sensor_is_absent():
    assert parse_button("    --source ADF Front|ADF Back|ADF Duplex [ADF Front]\n") is None


def test_parse_device_list_takes_the_first_device():
    assert (
        parse_device_list("\nfujitsu:ScanSnap iX500:1204885\n") == "fujitsu:ScanSnap iX500:1204885"
    )
    assert parse_device_list("") is None


def test_find_device_returns_none_when_the_scanner_is_off(settings):
    scanner = Scanner(settings, runner=lambda *a, **k: completed(stdout=""))
    assert scanner.find_device() is None


def test_find_device_prefers_the_pinned_device_without_running_anything(settings):
    pinned = settings.__class__.from_env({"SCAN_DEVICE": "fujitsu:pinned"})
    scanner = Scanner(pinned, runner=lambda *a, **k: pytest.fail("must not enumerate"))
    assert scanner.find_device() == "fujitsu:pinned"


def test_button_pressed_reads_state(settings):
    assert Scanner(settings, runner=lambda *a, **k: completed(stdout=PRESSED)).button_pressed("d")
    assert not Scanner(settings, runner=lambda *a, **k: completed(stdout=IDLE)).button_pressed("d")


def test_a_scanner_that_cannot_be_opened_is_unavailable_not_unpressed(settings):
    scanner = Scanner(settings, runner=lambda *a, **k: completed(1, stderr="open of device failed"))
    with pytest.raises(DeviceUnavailable, match="open of device failed"):
        scanner.button_pressed("d")


def test_a_hung_probe_is_unavailable(settings):
    def hang(*a, **k):
        raise subprocess.TimeoutExpired("scanimage", 20)

    with pytest.raises(DeviceUnavailable):
        Scanner(settings, runner=hang).button_pressed("d")


def _scan_runner(tmp_path: Path, pages: int, returncode: int, stderr: str):
    def run(command, **kwargs):
        for n in range(1, pages + 1):
            (tmp_path / f"page-{n:03d}.pnm").write_bytes(b"P6")
        return completed(returncode, stderr=stderr)

    return run


def test_feeder_running_empty_is_the_normal_end_of_a_batch(settings, tmp_path):
    # The real iX500 run: two pages, then "Document feeder out of documents", exit != 0.
    runner = _scan_runner(tmp_path, 2, 1, "scanimage: sane_start: Document feeder out of documents")
    result = Scanner(settings, runner).scan_pages("d", tmp_path)
    assert result.complete and len(result.pages) == 2


def test_pages_come_back_in_scan_order(settings, tmp_path):
    result = Scanner(settings, _scan_runner(tmp_path, 12, 0, "")).scan_pages("d", tmp_path)
    assert [p.name for p in result.pages] == [f"page-{n:03d}.pnm" for n in range(1, 13)]


def test_a_jam_keeps_the_pages_scanned_so_far_and_says_so(settings, tmp_path):
    runner = _scan_runner(tmp_path, 3, 1, "scanimage: sane_start: Document feeder jammed")
    result = Scanner(settings, runner).scan_pages("d", tmp_path)
    assert len(result.pages) == 3
    assert not result.complete and "jammed" in result.message


def test_empty_feeder_yields_no_pages_without_being_an_error(settings, tmp_path):
    runner = _scan_runner(tmp_path, 0, 1, "scanimage: sane_start: Document feeder out of documents")
    result = Scanner(settings, runner).scan_pages("d", tmp_path)
    assert result.pages == [] and result.complete


def test_scan_command_uses_the_configured_settings(settings, tmp_path):
    seen = {}

    def run(command, **kwargs):
        seen["command"] = command
        return completed()

    Scanner(settings, run).scan_pages("dev", tmp_path)
    command = seen["command"]
    assert command[:3] == ["scanimage", "-d", "dev"]
    assert command[command.index("--source") + 1] == "ADF Duplex"
    assert command[command.index("--resolution") + 1] == "300"
    assert any(part.startswith("--batch=") for part in command)
