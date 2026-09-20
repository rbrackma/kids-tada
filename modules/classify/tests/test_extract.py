from app.extract import extract_text

from .pdfs import make_pdf, write_pdf


def test_text_and_accents_come_back_from_a_real_pdf(tmp_path):
    path = write_pdf(tmp_path / "a.pdf", ["Contrôle de mathématiques\nÉquation (1) et \\ fraction"])

    text = extract_text(path)

    assert "Contrôle de mathématiques" in text
    assert "Équation (1) et \\ fraction" in text


def test_only_the_first_pages_are_read(tmp_path):
    path = write_pdf(tmp_path / "a.pdf", [f"page number {n}" for n in range(1, 7)])

    text = extract_text(path, max_pages=2)

    assert "page number 1" in text and "page number 2" in text
    assert "page number 3" not in text


def test_a_corrupt_file_is_no_text_not_a_crash(tmp_path):
    path = tmp_path / "bad.pdf"
    path.write_bytes(b"this is not a pdf at all")

    assert extract_text(path) == ""


def test_a_missing_file_is_no_text_not_a_crash(tmp_path):
    assert extract_text(tmp_path / "gone.pdf") == ""


def test_a_pdf_with_no_text_layer_gives_no_text(tmp_path):
    # An image-only scan (OCR off or failed) has pages but nothing to read.
    path = tmp_path / "blank.pdf"
    path.write_bytes(make_pdf([""]))

    assert extract_text(path).strip() == ""
