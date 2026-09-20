"""Read the OCR text layer the scan module puts in every PDF."""

import logging
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PyPdfError

log = logging.getLogger(__name__)

# The start of a document says what it is; page 20 of a scanned folder adds noise.
MAX_PAGES = 3
MAX_CHARS = 20_000


def extract_text(path: Path, max_pages: int = MAX_PAGES) -> str:
    """Text of the first pages, or "" if the file cannot be read or has no text layer.

    Never raises for a bad file: a batch over a whole folder must survive one corrupt
    PDF, and "no text" is already a state the classifier reports.
    """
    try:
        reader = PdfReader(path)
        pages = reader.pages[:max_pages]
    except (PyPdfError, OSError, ValueError) as exc:
        log.warning("Cannot open %s: %s", path.name, exc)
        return ""

    chunks: list[str] = []
    for number, page in enumerate(pages, start=1):
        try:
            chunks.append(page.extract_text() or "")
        except Exception as exc:  # noqa: BLE001 - pypdf raises assorted errors on odd streams
            log.warning("%s page %d: text extraction failed: %s", path.name, number, exc)
    return "\n".join(chunks)[:MAX_CHARS]
