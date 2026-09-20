"""The only place that talks to SANE, by shelling out to `scanimage`.

The command line is what was proven against the real iX500 on the NAS, and it keeps
this module free of native Python bindings. Everything above this file works with
plain paths and booleans, so swapping in scanbd or python-sane later touches only here.
"""

import logging
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .config import Settings

log = logging.getLogger(__name__)

Runner = Callable[..., subprocess.CompletedProcess]

# Reading the button is a quick open/read/close; enumeration and scanning are not.
PROBE_TIMEOUT_SECONDS = 20
SCAN_TIMEOUT_SECONDS = 30 * 60

# `scanimage -A` prints the sensor as e.g.
#     --scan[=(yes|no)] [no] [hardware]
_BUTTON_LINE = re.compile(r"^\s*--scan\S*\s+\[(yes|no)\]", re.MULTILINE)

# SANE's normal way of ending an automatic-document-feeder batch — not a failure.
_FEEDER_EMPTY = "out of documents"


class DeviceUnavailable(Exception):
    """The scanner cannot be opened — typically its cover is closed, so it is powered off."""


@dataclass
class ScanResult:
    pages: list[Path]
    # False when scanimage stopped for a reason other than an empty feeder (a jam, a
    # USB drop). The pages that did arrive are still returned so nothing scanned is lost.
    complete: bool = True
    message: str = field(default="")


def parse_button(scanimage_options: str) -> bool | None:
    """True/False for the button's state, or None if this output has no `scan` sensor."""
    match = _BUTTON_LINE.search(scanimage_options)
    if match is None:
        return None
    return match.group(1) == "yes"


def parse_device_list(scanimage_listing: str) -> str | None:
    for line in scanimage_listing.splitlines():
        line = line.strip()
        if line:
            return line
    return None


class Scanner:
    def __init__(self, settings: Settings, runner: Runner = subprocess.run) -> None:
        self._settings = settings
        self._run = runner

    def find_device(self) -> str | None:
        """The configured device, or the first one SANE can see (None if it is powered off)."""
        if self._settings.device:
            return self._settings.device
        try:
            result = self._run(
                ["scanimage", "-f", "%d\n", "-L"],
                capture_output=True,
                text=True,
                timeout=PROBE_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired:
            log.warning("Listing scanners timed out")
            return None
        if result.returncode != 0:
            return None
        return parse_device_list(result.stdout)

    def button_pressed(self, device: str) -> bool:
        """Whether the scan button was pressed since the last read.

        Raises DeviceUnavailable when the scanner cannot be opened, so the caller can
        go back to waiting for it instead of treating "off" as "not pressed".
        """
        try:
            result = self._run(
                ["scanimage", "-d", device, "-A"],
                capture_output=True,
                text=True,
                timeout=PROBE_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired:
            raise DeviceUnavailable(f"{device} did not answer") from None
        if result.returncode != 0:
            raise DeviceUnavailable(result.stderr.strip() or f"{device} could not be opened")
        state = parse_button(result.stdout)
        if state is None:
            raise DeviceUnavailable(f"{device} reports no `scan` button sensor")
        return state

    def scan_pages(self, device: str, workdir: Path) -> ScanResult:
        """Feed every sheet in the feeder through and return the page images in order."""
        settings = self._settings
        try:
            result = self._run(
                [
                    "scanimage",
                    "-d",
                    device,
                    "--source",
                    settings.source,
                    "--mode",
                    settings.mode,
                    "--resolution",
                    str(settings.resolution),
                    "--format=pnm",
                    f"--batch={workdir / 'page-%03d.pnm'}",
                ],
                capture_output=True,
                text=True,
                timeout=SCAN_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired:
            pages = sorted(workdir.glob("page-*.pnm"))
            return ScanResult(pages, complete=False, message="scanimage timed out")

        pages = sorted(workdir.glob("page-*.pnm"))
        stderr = result.stderr.strip()
        if result.returncode == 0 or _FEEDER_EMPTY in stderr.lower():
            return ScanResult(pages)
        return ScanResult(pages, complete=False, message=stderr or f"exit {result.returncode}")
