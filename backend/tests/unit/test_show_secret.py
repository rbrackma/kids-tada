"""A secret can be read back on the NAS, and only there (ADR-0080). Made-up values only."""
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import show_secret
from app.core.config import settings
from app.db.secret_store import KEY_FILE
from app.db.session import Base
from app.models import GiphyConnection

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def kept(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "secrets_dir", str(tmp_path))
    engine = create_engine(f"sqlite:///{(tmp_path / 'data.db').as_posix()}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)
    monkeypatch.setattr(show_secret, "SessionLocal", session)
    with session() as db:
        db.add(GiphyConnection(id="global", api_key="made-up-key"))
        db.commit()
    return tmp_path


def test_the_list_shows_no_value_and_the_name_does(kept, capsys):
    assert show_secret.main([]) == 0
    listed = capsys.readouterr().out
    assert "kept, and can be opened" in listed and "made-up-key" not in listed
    assert show_secret.main(["giphy"]) == 0
    assert "made-up-key" in capsys.readouterr().out


def test_a_lost_key_and_an_unknown_name_are_said(kept, capsys):
    (kept / KEY_FILE).unlink()
    show_secret.main(["giphy"])
    assert "can't be opened" in capsys.readouterr().out
    assert show_secret.main(["nothing"]) == 2


def test_no_part_that_answers_admin_uses_it():
    """The rule that must never change: Admin can't get a secret back."""
    for app in [ROOT / "backend" / "app", *ROOT.glob("modules/*/app")]:
        for file in app.rglob("*.py"):
            if file.name != "show_secret.py":
                assert "show_secret" not in file.read_text(encoding="utf-8"), file
