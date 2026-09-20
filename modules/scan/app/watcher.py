"""Wait for the scanner's button, then turn what is in the feeder into a PDF on the NAS."""

import logging
import os
import signal
import tempfile
import threading
from datetime import datetime
from pathlib import Path

from . import pdf
from .config import ConfigError, Settings
from .scanner import DeviceUnavailable, Scanner

log = logging.getLogger(__name__)

# How long to wait between looking for a scanner that is not there. The iX500 powers
# off when its cover closes and shows up again when it is opened, so this is the normal
# resting state, not an error — and enumerating is heavier than reading the button.
ABSENT_RECHECK_SECONDS = 2.0
HEARTBEAT_EVERY_SECONDS = 10


class Watcher:
    def __init__(self, settings: Settings, scanner: Scanner | None = None) -> None:
        self._settings = settings
        self._scanner = scanner or Scanner(settings)
        self._device: str | None = None

    def step(self) -> float:
        """One poll. Returns how many seconds to wait before the next one."""
        if self._device is None:
            self._device = self._scanner.find_device()
            if self._device is None:
                return ABSENT_RECHECK_SECONDS
            log.info("Scanner connected: %s", self._device)

        try:
            pressed = self._scanner.button_pressed(self._device)
        except DeviceUnavailable as exc:
            log.info("Scanner not available (%s); waiting for it", exc)
            # A pinned SCAN_DEVICE stays pinned; an auto-detected one is re-detected,
            # because its name can change when it is powered back on.
            if not self._settings.device:
                self._device = None
            return ABSENT_RECHECK_SECONDS

        if not pressed:
            return self._settings.poll_interval

        try:
            self.scan_to_nas(self._device)
        except Exception:
            # A bad scan must never stop the watcher — the next press should still work.
            log.exception("Scan failed")
        # A press made while scanning is latched by the scanner; read it once so it does
        # not start a second, empty scan the moment this one ends.
        try:
            self._scanner.button_pressed(self._device)
        except DeviceUnavailable:
            pass
        return self._settings.poll_interval

    def scan_to_nas(self, device: str) -> Path | None:
        settings = self._settings
        log.info("Scan button pressed; scanning")
        with tempfile.TemporaryDirectory(prefix="scan-") as workdir:
            result = self._scanner.scan_pages(device, Path(workdir))
            if not result.complete:
                log.error("Scan did not finish cleanly: %s", result.message)
            if not result.pages:
                log.warning("Nothing was scanned — is a document loaded in the feeder?")
                return None

            final = self._unused_path(datetime.now().astimezone())
            # Built under dot-names and renamed into place at the end, so a
            # folder-watching tool (or someone browsing the share) never sees a
            # half-written PDF.
            plain = final.with_name(f".{final.name}.plain")
            finished = final.with_name(f".{final.name}.part")
            try:
                built = pdf.build_pdf(result.pages, plain, settings)
                if not (settings.ocr and pdf.ocr_pdf(plain, finished, settings.ocr_languages)):
                    plain.replace(finished)  # OCR off or failed: the plain PDF is the result
                self._publish(finished, final)
            finally:
                for leftover in (plain, finished):
                    leftover.unlink(missing_ok=True)

        log.info(
            "Saved %s (%d page%s%s)",
            final,
            built.kept,
            "" if built.kept == 1 else "s",
            f", {built.skipped_blank} blank skipped" if built.skipped_blank else "",
        )
        return final

    def _unused_path(self, when: datetime) -> Path:
        stem = when.strftime("%Y-%m-%d_%H-%M-%S")
        candidate = self._settings.output_dir / f"{stem}.pdf"
        suffix = 2
        while candidate.exists():
            candidate = self._settings.output_dir / f"{stem}-{suffix}.pdf"
            suffix += 1
        return candidate

    def _publish(self, partial: Path, final: Path) -> None:
        # Readable and writable by the share's users, not just root (the container's user).
        partial.chmod(0o664)
        uid, gid = self._settings.output_uid, self._settings.output_gid
        if uid is not None or gid is not None:
            os.chown(partial, -1 if uid is None else uid, -1 if gid is None else gid)
        partial.replace(final)

    def run(self, stop: threading.Event) -> None:
        while not stop.is_set():
            try:
                delay = self.step()
            except Exception:
                log.exception("Unexpected error while polling the scanner")
                delay = ABSENT_RECHECK_SECONDS
            stop.wait(delay)


def _heartbeat(path: Path, stop: threading.Event) -> None:
    # A separate thread on purpose: a long scan plus OCR can occupy the main loop for
    # minutes, and that must not look like a hung container to the healthcheck.
    while not stop.is_set():
        try:
            path.touch()
        except OSError:
            log.warning("Cannot write heartbeat file %s", path)
        stop.wait(HEARTBEAT_EVERY_SECONDS)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        settings = Settings.from_env()
    except ConfigError as exc:
        raise SystemExit(f"Invalid configuration: {exc}") from None

    if not settings.output_dir.is_dir():
        raise SystemExit(
            f"Output folder {settings.output_dir} does not exist. On Synology, create the "
            "host folder before starting the container (see docs/how-to/enable-scanning.md)."
        )

    stop = threading.Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: stop.set())
    threading.Thread(target=_heartbeat, args=(settings.heartbeat_file, stop), daemon=True).start()

    log.info("kids-tada scan module %s", os.environ.get("APP_VERSION", "dev"))
    log.info(
        "Watching for the scan button (source=%s, mode=%s, %d dpi, blank-skip=%s, ocr=%s) -> %s",
        settings.source,
        settings.mode,
        settings.resolution,
        settings.skip_blank_pages,
        f"on ({settings.ocr_languages})" if settings.ocr else "off",
        settings.output_dir,
    )
    Watcher(settings).run(stop)
    log.info("Stopped")


if __name__ == "__main__":
    main()
