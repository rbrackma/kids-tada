"""First-run onboarding (ADR-0056): demo mode, the secrets folder, and why a column is empty."""
from datetime import date

import pytest

from app.core.config import ChildConfig, Settings, settings
from app.services import task_provider
from app.services.gtasks_sync import diagnose_child_setup, diagnose_lists

MONDAY = date(2026, 12, 14)
JOHN = ChildConfig("child1", "John", "John", "#fff", "missing-token.json")


def _lists(*titles: str) -> list[dict]:
    return [{"id": f"id{i}", "title": t} for i, t in enumerate(titles)]


class TestDiagnoseLists:
    def test_no_list_names_the_closest_one(self):
        result = diagnose_lists(JOHN, _lists("Groceries", "LMMJVSD - Jon - Matin", "Work"), MONDAY)
        assert result["state"] == "no_matching_list"
        assert result["match_rule"] == "John"
        assert result["lists_seen"] == ["Groceries", "LMMJVSD - Jon - Matin", "Work"]
        assert result["closest"] == "LMMJVSD - Jon - Matin"

    def test_nothing_close_names_none(self):
        assert diagnose_lists(JOHN, _lists("Groceries", "Work"), MONDAY)["closest"] is None

    def test_a_list_for_other_days_only(self):
        result = diagnose_lists(JOHN, _lists("-----S- - John - Samedi"), MONDAY)
        assert result["state"] == "no_list_today"
        assert result["matched_lists"] == ["-----S- - John - Samedi"]

    def test_a_list_for_today_is_ok(self):
        assert diagnose_lists(JOHN, _lists("L------ - John - Matin"), MONDAY)["state"] == "ok"

    def test_the_old_prefix_rule_still_counts(self):
        assert diagnose_lists(JOHN, _lists("John - Chores"), MONDAY)["state"] == "ok"


def test_a_missing_token_file_is_named_as_such():
    assert diagnose_child_setup(JOHN, MONDAY)["state"] == "token_missing"


def test_a_bare_file_name_is_found_in_the_secrets_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "secrets_dir", "secrets")
    from app.core.config import resolve_secret_file

    (tmp_path / "secrets").mkdir()
    (tmp_path / "secrets" / "google-api-token-account1.json").write_text("{}", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert resolve_secret_file("google-api-token-account1.json") is not None
    assert resolve_secret_file("google-api-token-account2.json") is None


class TestDemoMode:
    def _settings(self, tmp_path, body: str) -> Settings:
        env = tmp_path / ".env"
        env.write_text(body, encoding="utf-8")
        return Settings(_env_file=env)

    def test_adds_john_when_no_child_is_configured(self, tmp_path, monkeypatch):
        monkeypatch.delenv("DEMO_MODE")
        s = self._settings(tmp_path, "")
        assert [(c.id, c.name, c.is_demo) for c in s.children] == [("demo", "John", True)]
        assert s.demo_active

    def test_steps_aside_for_a_real_child(self, tmp_path):
        s = self._settings(tmp_path, (
            "DEMO_MODE=true\nCHILD_1_ID=child1\nCHILD_1_NAME=Ann\n"
            "CHILD_1_CREDENTIALS_FILE=c.json\nCHILD_1_TOKEN_FILE=t.json\n"
        ))
        assert [c.id for c in s.children] == ["child1"]
        assert not s.demo_active

    def test_can_be_switched_off(self, tmp_path):
        assert self._settings(tmp_path, "DEMO_MODE=false\n").children == []

    def test_demo_tasks_keep_their_ids(self):
        tasks = task_provider.DemoTaskProvider().list_tasks(JOHN, MONDAY)
        assert [t.id for t in tasks] == ["demo-teeth", "demo-dress", "demo-bag"]


class TestEmptyColumn:
    @pytest.fixture
    def john(self, monkeypatch):
        monkeypatch.setitem(settings.__pydantic_private__, "_children", [JOHN])

    def test_a_setup_error_gives_an_empty_column_that_explains_itself(self, db, john, monkeypatch):
        from app.services.tasks import get_todays_tasks

        class Broken:
            def list_tasks(self, child, today):
                raise task_provider.ProviderSetupError({"state": "token_missing"})

        monkeypatch.setattr(task_provider, "_provider", Broken())
        tasks, *_, issues, setup = get_todays_tasks(db, "child1")
        assert tasks == [] and issues == []
        assert setup == {"state": "token_missing"}

    def test_no_setup_when_there_are_tasks(self, db, john, monkeypatch):
        from app.services.tasks import get_todays_tasks

        monkeypatch.setattr(task_provider, "_provider", task_provider.DemoTaskProvider())
        tasks, *_, setup = get_todays_tasks(db, "child1")
        assert len(tasks) == 3
        assert setup is None


def test_setup_status_with_no_child(client, monkeypatch, tmp_path):
    from app.api import setup

    monkeypatch.setattr(settings, "secrets_dir", str(tmp_path / "nothing-here"))
    monkeypatch.chdir(tmp_path)
    setup.clear_cache()
    body = client.get("/setup/status").json()
    setup.clear_cache()
    assert body["children"] == 0
    # A fresh install starts on Kids-TaDa lists (ADR-0063): Google is optional, not "to do".
    assert body["task_source"] == "builtin"
    assert body["google"] == "skipped"
    assert body["demo"] is False
    assert body["first_task_ticked"] is False


class TestTheChecklistWithKidsTadaLists:
    """ADR-0063: Google is optional; step 4 is about the built-in lists."""

    @pytest.fixture
    def status(self, client, monkeypatch, tmp_path, _own_task_lists_database):
        from app.api import setup
        from app.db.session import get_db
        from app.main import app
        from app.services import task_lists

        lina = ChildConfig("child1", "Lina", "", "#fff", "", "")
        monkeypatch.setitem(settings.__pydantic_private__, "_children", [lina])
        monkeypatch.setattr(settings, "secrets_dir", str(tmp_path / "nothing-here"))
        monkeypatch.chdir(tmp_path)

        def same_db():
            session = task_lists.open_session()
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_db] = same_db

        def read():
            setup.clear_cache()
            return client.get("/setup/status").json()

        yield read
        setup.clear_cache()
        app.dependency_overrides.clear()

    def test_google_is_skipped_and_a_child_without_a_list_is_named(self, status):
        body = status()
        assert (body["task_source"], body["google"]) == ("builtin", "skipped")
        assert body["per_child"][0]["state"] == "no_builtin_list"

    def test_a_list_for_every_day_makes_step_4_ok(self, status):
        from app.services import task_lists

        with task_lists.open_session() as db:
            task_lists.create_list(db, "child1", "Matin")
        assert status()["per_child"][0]["state"] == "ok"

    def test_a_token_put_in_place_anyway_is_still_checked(self, status, tmp_path):
        (tmp_path / "google-api-token-account1.json").write_text("{}", encoding="utf-8")
        assert status()["google"] != "skipped"
