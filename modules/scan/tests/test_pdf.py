import re
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from app import pdf

WIDTH, HEIGHT = 600, 800  # at 300 dpi: 2 x 2.67 inches = 144 x 192 pt


def write_page(path: Path, *, ink: bool) -> Path:
    image = Image.new("RGB", (WIDTH, HEIGHT), (250, 250, 250))
    if ink:
        draw = ImageDraw.Draw(image)
        for row in range(10):  # ten "lines of text" well inside the margins
            y = 150 + row * 40
            draw.rectangle((100, y, 500, y + 12), fill=(20, 20, 20))
    image.save(path, "PPM")
    return path


def pdf_pages(data: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page(?!s)", data))


def test_a_page_of_text_has_ink_and_a_clean_sheet_has_none(tmp_path):
    with Image.open(write_page(tmp_path / "t.pnm", ink=True)) as text:
        assert pdf.ink_ratio(text) > 0.02
    with Image.open(write_page(tmp_path / "b.pnm", ink=False)) as blank:
        assert pdf.ink_ratio(blank) == 0
        assert pdf.is_blank(blank, 0.0005)


def test_scanner_edge_shadow_does_not_make_a_blank_back_look_like_content(tmp_path):
    image = Image.new("RGB", (WIDTH, HEIGHT), (250, 250, 250))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, WIDTH, 12), fill=(0, 0, 0))  # dark strip along the top edge
    draw.rectangle((0, 0, 10, HEIGHT), fill=(0, 0, 0))  # and the left edge
    assert pdf.is_blank(image, 0.0005)


def test_single_sided_sheets_lose_their_blank_backs(settings, tmp_path):
    pages = [
        write_page(tmp_path / "page-001.pnm", ink=True),
        write_page(tmp_path / "page-002.pnm", ink=False),
        write_page(tmp_path / "page-003.pnm", ink=True),
        write_page(tmp_path / "page-004.pnm", ink=False),
    ]
    dest = tmp_path / "out.pdf"

    result = pdf.build_pdf(pages, dest, settings)

    assert (result.kept, result.skipped_blank) == (2, 2)
    data = dest.read_bytes()
    assert data.startswith(b"%PDF") and pdf_pages(data) == 2
    assert not list(tmp_path.glob("page-*")), "source images must not be left behind"


def test_blank_skipping_can_be_switched_off(settings, tmp_path):
    settings = replace(settings, skip_blank_pages=False)
    pages = [
        write_page(tmp_path / "page-001.pnm", ink=True),
        write_page(tmp_path / "page-002.pnm", ink=False),
    ]

    result = pdf.build_pdf(pages, tmp_path / "out.pdf", settings)

    assert (result.kept, result.skipped_blank) == (2, 0)


def test_a_scan_where_everything_looks_blank_is_kept_rather_than_lost(settings, tmp_path):
    pages = [write_page(tmp_path / f"page-00{n}.pnm", ink=False) for n in (1, 2)]
    dest = tmp_path / "out.pdf"

    result = pdf.build_pdf(pages, dest, settings)

    assert (result.kept, result.skipped_blank) == (2, 0)
    assert pdf_pages(dest.read_bytes()) == 2


def test_page_size_follows_the_scan_resolution_not_the_pdf_default(settings, tmp_path):
    # Without an explicit DPI a PNM-derived JPEG would come out at 96 dpi: a 600 px page
    # would be ~450 pt wide instead of 144 pt, i.e. the wrong physical size.
    dest = tmp_path / "out.pdf"
    pdf.build_pdf([write_page(tmp_path / "page-001.pnm", ink=True)], dest, settings)

    box = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]", dest.read_bytes())
    assert box is not None
    assert float(box.group(1)) == pytest.approx(144, abs=1)
    assert float(box.group(2)) == pytest.approx(192, abs=1)


def _completed(returncode, stderr=""):
    return subprocess.CompletedProcess([], returncode, "", stderr)


def test_ocr_runs_ocrmypdf_with_the_configured_languages(tmp_path):
    seen = {}

    def run(command, **kwargs):
        seen["command"] = command
        return _completed(0)

    assert pdf.ocr_pdf(tmp_path / "in.pdf", tmp_path / "out.pdf", "fra+eng", run) is True
    command = seen["command"]
    assert command[0] == "ocrmypdf"
    assert command[command.index("-l") + 1] == "fra+eng"
    assert "--skip-text" in command


def test_ocr_failure_reports_false_so_the_caller_keeps_the_plain_pdf(tmp_path):
    assert (
        pdf.ocr_pdf(
            tmp_path / "in.pdf", tmp_path / "out.pdf", "eng", lambda *a, **k: _completed(6, "boom")
        )
        is False
    )


def test_ocr_timeout_reports_false(tmp_path):
    def hang(*a, **k):
        raise subprocess.TimeoutExpired("ocrmypdf", 1)

    assert pdf.ocr_pdf(tmp_path / "in.pdf", tmp_path / "out.pdf", "eng", hang) is False
