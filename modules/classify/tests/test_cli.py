import json

import pytest

from app.cli import main

from .pdfs import write_pdf

MATHS = "Contrôle de mathématiques\nNom : MARTIN Lina\nExercice 1 : résoudre les équations.\nCalculer l'aire du triangle."


@pytest.fixture
def scans(tmp_path):
    folder = tmp_path / "scans"
    folder.mkdir()
    write_pdf(folder / "maths.pdf", [MATHS])
    write_pdf(
        folder / "letter.pdf", ["Chers parents, la facture de cantine et la restauration scolaire."]
    )
    (folder / "broken.pdf").write_bytes(b"garbage")
    (folder / "notes.txt").write_text("ignored")
    return folder


def test_a_folder_is_classified_and_the_report_explains_each_file(scans, capsys):
    code = main([str(scans), "--child", "lina=Lina Martin"])

    out = capsys.readouterr().out
    assert code == 0
    assert "maths.pdf" in out and "Mathématiques" in out and "child:   lina" in out
    assert "why:" in out and "équation" in out
    assert "Administratif" in out
    assert "broken.pdf" in out and "no_text" in out
    assert "notes.txt" not in out
    assert "1 needs_child" in out and "1 no_text" in out and "1 ready" in out


def test_json_output_is_machine_readable_and_keeps_accents(scans, capsys):
    main([str(scans), "--child", "lina=Lina Martin", "--json"])

    data = json.loads(capsys.readouterr().out)
    maths = next(row for row in data if row["file"] == "maths.pdf")
    assert maths["status"] == "ready"
    assert maths["child"] == "lina" and maths["subject"] == "Mathématiques"
    assert maths["doc_type"] == "Contrôle"


def test_a_config_file_is_applied(scans, tmp_path, capsys):
    config = tmp_path / "c.toml"
    config.write_text('[[children]]\nid = "lina"\nnames = ["Lina Martin"]\n', encoding="utf-8")

    main([str(scans / "maths.pdf"), "--config", str(config), "--json"])

    assert json.loads(capsys.readouterr().out)[0]["child"] == "lina"


def test_no_children_configured_is_called_out(scans, capsys):
    main([str(scans / "maths.pdf")])

    assert "No children configured" in capsys.readouterr().err


def test_a_bad_config_reports_the_problem_and_fails(scans, tmp_path, capsys):
    config = tmp_path / "c.toml"
    config.write_text("[nonsense]\n", encoding="utf-8")

    code = main([str(scans), "--config", str(config)])

    assert code == 2 and "unknown section" in capsys.readouterr().err


def test_a_path_that_does_not_exist_is_an_error(tmp_path):
    with pytest.raises(SystemExit, match="no such file"):
        main([str(tmp_path / "nothing-here")])


def test_a_folder_with_no_pdfs_says_so(tmp_path, capsys):
    assert main([str(tmp_path)]) == 1
    assert "No PDF files found" in capsys.readouterr().err


def test_a_malformed_child_argument_is_rejected(scans):
    with pytest.raises(SystemExit):
        main([str(scans), "--child", "just-a-name"])
