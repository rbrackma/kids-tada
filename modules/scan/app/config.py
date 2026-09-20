"""Settings for the scan module, read from environment variables.

Deliberately plain os.environ rather than pydantic-settings: this container has no
`.env` mount and receives only the SCAN_* values compose.yml hands it, so it never
sees the household's Google or Pronote secrets that live in the shared `.env`.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

# The iX500's SANE names. "ADF Duplex" scans both sides of every sheet; the blank
# backs of single-sided sheets are then dropped by pdf.py.
SOURCES = ("ADF Front", "ADF Back", "ADF Duplex")
MODES = ("Lineart", "Halftone", "Gray", "Color")

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


class ConfigError(ValueError):
    """An environment variable holds a value this module cannot use."""


@dataclass(frozen=True)
class Settings:
    output_dir: Path
    device: str | None
    source: str
    mode: str
    resolution: int
    jpeg_quality: int
    poll_interval: float
    skip_blank_pages: bool
    blank_page_threshold: float
    ocr: bool
    ocr_languages: str
    output_uid: int | None
    output_gid: int | None
    heartbeat_file: Path

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        env = os.environ if env is None else env

        def text(name: str, default: str) -> str:
            value = env.get(name, "").strip()
            return value or default

        def number(name: str, default: str, cast: type, minimum: float, maximum: float):
            raw = text(name, default)
            try:
                value = cast(raw)
            except ValueError:
                raise ConfigError(f"{name}={raw!r} is not a valid {cast.__name__}") from None
            if not minimum <= value <= maximum:
                raise ConfigError(f"{name}={raw} must be between {minimum} and {maximum}")
            return value

        def flag(name: str, default: bool) -> bool:
            raw = env.get(name, "").strip().lower()
            if not raw:
                return default
            if raw in _TRUE:
                return True
            if raw in _FALSE:
                return False
            raise ConfigError(f"{name}={raw!r} must be true or false")

        def choice(name: str, default: str, allowed: tuple[str, ...]) -> str:
            raw = text(name, default)
            # Case-insensitive match, but always hand SANE its own spelling.
            for option in allowed:
                if option.lower() == raw.lower():
                    return option
            raise ConfigError(f"{name}={raw!r} must be one of: {', '.join(allowed)}")

        def optional_id(name: str) -> int | None:
            raw = env.get(name, "").strip()
            return int(number(name, raw, int, 0, 2**31)) if raw else None

        return cls(
            output_dir=Path(text("SCAN_OUTPUT_DIR", "/scans")),
            device=text("SCAN_DEVICE", "") or None,
            source=choice("SCAN_SOURCE", "ADF Duplex", SOURCES),
            mode=choice("SCAN_MODE", "Color", MODES),
            resolution=number("SCAN_RESOLUTION", "300", int, 75, 1200),
            jpeg_quality=number("SCAN_JPEG_QUALITY", "85", int, 30, 100),
            poll_interval=number("SCAN_POLL_INTERVAL_SECONDS", "0.5", float, 0.1, 10),
            skip_blank_pages=flag("SCAN_SKIP_BLANK_PAGES", True),
            blank_page_threshold=number("SCAN_BLANK_PAGE_THRESHOLD", "0.0005", float, 0, 1),
            ocr=flag("SCAN_OCR", True),
            ocr_languages=text("SCAN_OCR_LANGUAGES", "fra+eng"),
            output_uid=optional_id("SCAN_OUTPUT_UID"),
            output_gid=optional_id("SCAN_OUTPUT_GID"),
            heartbeat_file=Path(text("SCAN_HEARTBEAT_FILE", "/tmp/scan-heartbeat")),
        )
