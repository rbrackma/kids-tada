from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from PIL import Image, ImageDraw

from app import watcher as watcher_module
from app.scanner import DeviceUnavailable, ScanResult
from app.watcher import ABSENT_RECHECK_SECONDS, Watcher

DEVICE = "fujitsu:ScanSnap iX500:1204885"


def write_text_page(path: Path) -> Path:
    image = Image.new("RGB", (600, 800), (250, 250, 250))
    draw = ImageDraw.Draw(image)
    for row in range(10):
        draw.rectangle((100, 150 + row * 40, 500, 162 + row * 40), fill=(20, 20, 20))
    image.save(path, "PPM")
    return path


class FakeScanner:
    """Scripted stand-in: `button` is consumed one read at a time."""

    def __init__(self, device=DEVICE, button=(), sheets=1):
        self.device = device
        self.button = list(button)
        self.sheets = sheets
        self.button_reads = 0
        self.scans = 0
        self.fail_next_scan = False

    def find_device(self):
        return self.device

    def button_pressed(self, device):
        self.button_reads += 1
        if not self.button:
            return False
        value = self.button.pop(0)
        if value is DeviceUnavailable:
            raise DeviceUnavailable("cover closed")
        return value

    def scan_pages(self, device, workdir):
        self.scans += 1
        if self.fail_next_scan:
            self.fail_next_scan = False
            raise RuntimeError("usb hiccup")
        pages = [write_text_page(workdir / f"page-{n:03d}.pnm") for n in range(1, self.sheets + 1)]
        return ScanResult(pages)


def outputs(settings):
    return sorted(p.name for p in settings.output_dir.iterdir())


def test_waits_quietly_while_the_scanner_is_powered_off(settings):
    scanner = FakeScanner(device=None)
    assert Watcher(settings, scanner).step() == ABSENT_RECHECK_SECONDS
    assert scanner.button_reads == 0


def test_polls_at_the_configured_rate_when_idle(settings):
    scanner = FakeScanner(button=[False])
    assert Watcher(settings, scanner).step() == settings.poll_interval
    assert outputs(settings) == []


def test_a_button_press_leaves_one_finished_pdf_and_no_temp_files(settings):
    scanner = FakeScanner(button=[True], sheets=2)

    Watcher(settings, scanner).step()

    files = outputs(settings)
    assert len(files) == 1 and files[0].endswith(".pdf") and not files[0].startswith(".")
    assert (settings.output_dir / files[0]).read_bytes().startswith(b"%PDF")


def test_a_press_that_arrives_mid_scan_does_not_trigger_a_second_empty_scan(settings):
    scanner = FakeScanner(button=[True, True])  # press, then a press latched during the scan
    w = Watcher(settings, scanner)

    w.step()  # scans, then drains the latched press
    w.step()  # so this poll sees an idle button

    assert scanner.scans == 1


def test_pressing_with_an_empty_feeder_writes_nothing_and_keeps_watching(settings):
    scanner = FakeScanner(button=[True], sheets=0)
    w = Watcher(settings, scanner)

    assert w.step() == settings.poll_interval

    assert outputs(settings) == []


def test_a_failed_scan_does_not_stop_the_watcher(settings):
    scanner = FakeScanner(button=[True, True])
    scanner.fail_next_scan = True
    w = Watcher(settings, scanner)

    w.step()  # fails, logged
    assert outputs(settings) == []
    scanner.button = [True]
    w.step()  # the next press still works
    assert len(outputs(settings)) == 1


def test_a_corrupt_page_leaves_no_partial_files_behind(settings, monkeypatch):
    class Corrupt(FakeScanner):
        def scan_pages(self, device, workdir):
            bad = workdir / "page-001.pnm"
            bad.write_bytes(b"not an image")
            return ScanResult([bad])

    w = Watcher(settings, Corrupt(button=[True]))
    w.step()
    assert outputs(settings) == []


def test_scanner_going_away_sends_the_watcher_back_to_waiting_and_it_recovers(settings):
    scanner = FakeScanner(button=[DeviceUnavailable, True])
    w = Watcher(settings, scanner)

    # Connects, but the very first read finds it powered off.
    assert w.step() == ABSENT_RECHECK_SECONDS
    # The device is forgotten and re-detected on the next step.
    assert w._device is None
    w.step()  # reconnects, sees the press...
    assert len(outputs(settings)) == 1  # ...and scans


def test_a_pinned_device_is_not_forgotten_when_it_goes_away(settings):
    pinned = replace(settings, device="fujitsu:pinned")
    w = Watcher(pinned, FakeScanner(device="fujitsu:pinned", button=[DeviceUnavailable]))

    assert w.step() == ABSENT_RECHECK_SECONDS
    assert w._device == "fujitsu:pinned"


def test_two_scans_in_the_same_second_do_not_overwrite_each_other(settings):
    w = Watcher(settings, FakeScanner())
    moment = datetime(2026, 9, 20, 9, 40, 0, tzinfo=UTC)

    first = w._unused_path(moment)
    first.write_bytes(b"x")
    second = w._unused_path(moment)

    assert first.name == "2026-09-20_09-40-00.pdf"
    assert second.name == "2026-09-20_09-40-00-2.pdf"


def test_ocr_output_replaces_the_plain_pdf(settings, monkeypatch):
    def fake_ocr(source, dest, languages):
        dest.write_bytes(source.read_bytes() + b"%OCR")
        return True

    monkeypatch.setattr(watcher_module.pdf, "ocr_pdf", fake_ocr)
    ocr_on = replace(settings, ocr=True)

    Watcher(ocr_on, FakeScanner(button=[True])).step()

    (name,) = outputs(settings)
    assert (settings.output_dir / name).read_bytes().endswith(b"%OCR")


def test_failed_ocr_still_delivers_the_plain_pdf(settings, monkeypatch):
    monkeypatch.setattr(watcher_module.pdf, "ocr_pdf", lambda *a, **k: False)
    ocr_on = replace(settings, ocr=True)

    Watcher(ocr_on, FakeScanner(button=[True])).step()

    (name,) = outputs(settings)
    assert (settings.output_dir / name).read_bytes().startswith(b"%PDF")
