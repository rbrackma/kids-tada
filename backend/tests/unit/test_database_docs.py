"""The database page can't fall behind the database (ADR-0073)."""
import importlib.util
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("database_docs", ROOT / "scripts" / "database_docs.py")
database_docs = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = database_docs  # dataclasses look their module up
spec.loader.exec_module(database_docs)


def _text() -> dict:
    return tomllib.loads((database_docs.PAGE / "descriptions.toml").read_text(encoding="utf-8"))


def test_the_page_matches_the_code(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["database_docs.py", "--check"])
    assert database_docs.main() == 0, capsys.readouterr().out


def test_every_table_of_the_running_backend_is_read():
    """The script reads the models as text: compare it with what SQLAlchemy really creates."""
    from app.models import Base

    tables = database_docs.read_tables()
    read = {name: {c.name for c in t.columns} for (app, name), t in tables.items() if app == "backend"}
    assert read == {t.name: {c.name for c in t.columns} for t in Base.metadata.sorted_tables}


def test_an_unexplained_or_unencrypted_column_is_reported():
    tables = database_docs.read_tables()
    tables["backend", "rewards"].columns.append(database_docs.Column("shop_password", "String"))
    found = "\n".join(database_docs.problems(tables, _text()))
    assert "rewards.shop_password has no description" in found
    assert "rewards.shop_password sounds like a secret" in found
