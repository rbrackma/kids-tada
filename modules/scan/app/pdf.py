"""Turn the scanner's page images into one PDF, optionally with a searchable text layer."""

import logging
import os
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import img2pdf
from PIL import Image

from .config import Settings

log = logging.getLogger(__name__)

Runner = Callable[..., subprocess.CompletedProcess]

# Pixels this dark (0 = black, 255 = white) count as ink. Paper, show-through from the
# other side and a scanner's grey cast all sit well above it.
INK_LEVEL = 110
# The scanner's edge shadow and a page's punched holes are not content, so only the
# middle of the page is judged.
EDGE_MARGIN = 0.05

OCR_TIMEOUT_SECONDS = 15 * 60
# OCR is the one step that can saturate a NAS's CPU for minutes; leave it some headroom.
OCR_JOBS = 2


@dataclass
class BuildResult:
    kept: int
    skipped_blank: int


def ink_ratio(image: Image.Image) -> float:
    """Fraction of the page's interior that is ink-dark."""
    grey = image.convert("L")
    width, height = grey.size
    dx, dy = int(width * EDGE_MARGIN), int(height * EDGE_MARGIN)
    inner = grey.crop((dx, dy, width - dx, height - dy))
    histogram = inner.histogram()
    total = inner.size[0] * inner.size[1]
    return sum(histogram[:INK_LEVEL]) / total if total else 0.0


def is_blank(image: Image.Image, threshold: float) -> bool:
    return ink_ratio(image) < threshold


def build_pdf(pages: Sequence[Path], dest: Path, settings: Settings) -> BuildResult:
    """Write `pages` to `dest` as a PDF, dropping blank ones if configured to.

    Pages are re-encoded as JPEG once, then embedded by img2pdf as-is — no second lossy
    pass and no 25 MB-per-page raw images in the file. Each source page is deleted as
    soon as it is converted, so a long batch does not need the whole thing on disk twice.
    """
    kept: list[Path] = []
    blank: list[Path] = []
    for page in pages:
        with Image.open(page) as image:
            image.load()
            looks_blank = settings.skip_blank_pages and is_blank(
                image, settings.blank_page_threshold
            )
            jpeg = page.with_suffix(".jpg")
            image.convert("RGB").save(jpeg, "JPEG", quality=settings.jpeg_quality)
        page.unlink()
        (blank if looks_blank else kept).append(jpeg)

    if not kept:
        # Every page looked blank. That is far likelier a threshold or lighting problem
        # than an empty document, and dropping the lot would silently lose the scan.
        log.warning("All %d pages looked blank; keeping them all", len(blank))
        kept, blank = blank, []

    # A PNM carries no DPI, so without this the page would come out at img2pdf's 96 dpi
    # default: the wrong physical size, not merely a different one.
    layout = img2pdf.get_fixed_dpi_layout_fun((settings.resolution, settings.resolution))
    dest.write_bytes(img2pdf.convert([str(j) for j in kept], layout_fun=layout))
    for jpeg in kept + blank:
        jpeg.unlink()
    return BuildResult(kept=len(kept), skipped_blank=len(blank))


def ocr_pdf(source: Path, dest: Path, languages: str, runner: Runner = subprocess.run) -> bool:
    """Add a text layer. Returns False (leaving `source` untouched) if OCR fails."""
    command = [
        "ocrmypdf",
        "--skip-text",  # a page that already has text is left alone rather than aborting
        "--rotate-pages",
        "--deskew",
        "--jobs",
        str(OCR_JOBS),
        "-l",
        languages,
        os.fspath(source),
        os.fspath(dest),
    ]
    try:
        result = runner(command, capture_output=True, text=True, timeout=OCR_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        log.error(
            "OCR timed out after %s s; keeping the PDF without a text layer", OCR_TIMEOUT_SECONDS
        )
        return False
    if result.returncode != 0:
        tail = (result.stderr or "").strip().splitlines()[-3:]
        log.error("OCR failed (exit %s): %s", result.returncode, " | ".join(tail))
        return False
    return True
