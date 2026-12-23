#!/usr/bin/env python3
"""Start the backend on :8000 with a made-up household and a fake Google, for one onboarding
scenario (ADR-0056). Used to take the screenshots in docs/how-to/assets/get-started/, and handy
to see the kiosk's first-run screens without any Google account.

    backend/.venv/Scripts/python scripts/onboarding_demo_backend.py welcome
    backend/.venv/Scripts/python scripts/onboarding_demo_backend.py demo
    backend/.venv/Scripts/python scripts/onboarding_demo_backend.py no-list
    backend/.venv/Scripts/python scripts/onboarding_demo_backend.py first-task

Never reads the household's .env, never talks to Google: everything lives in a fresh temporary
folder (settings, database, a dummy token file) that is thrown away afterwards. Then run the
kiosk as usual (`pnpm --filter screen dev`, http://localhost:12345).
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

SCENARIOS = {
    # name: (DEMO_MODE, a child configured?, Google lists {title: [task titles]})
    "welcome": (False, False, {}),
    "demo": (True, False, {}),
    "no-list": (False, True, {"Groceries": [], "LMMJVSD - Jon - Morning": ["Brush your teeth"], "Work": []}),
    "first-task": (False, True, {"LMMJVSD - John - Morning": ["Brush your teeth 🪥", "Get dressed 👕"]}),
}


class _Call:
    def __init__(self, result):
        self._result = result

    def execute(self):
        return self._result


class FakeGoogleTasks:
    """Just enough of the Tasks API client for gtasks_sync."""

    def __init__(self, lists: dict[str, list[str]]):
        self._lists = [{"id": f"list{i}", "title": title} for i, title in enumerate(lists)]
        self._tasks = {
            f"list{i}": [{"id": f"list{i}-task{j}", "title": t, "status": "needsAction"} for j, t in enumerate(tasks)]
            for i, tasks in enumerate(lists.values())
        }

    def tasklists(self):
        fake = self

        class _TaskLists:
            def list(self, **_):
                return _Call({"items": fake._lists})

        return _TaskLists()

    def tasks(self):
        fake = self

        class _Tasks:
            def list(self, tasklist, **_):
                return _Call({"items": fake._tasks.get(tasklist, [])})

            def patch(self, **_):
                return _Call({})

        return _Tasks()


def main() -> None:
    scenario = sys.argv[1] if len(sys.argv) > 1 else ""
    if scenario not in SCENARIOS:
        sys.exit(f"usage: {Path(__file__).name} {{{'|'.join(SCENARIOS)}}}")
    demo, with_child, lists = SCENARIOS[scenario]

    work = Path(tempfile.mkdtemp(prefix="kids-tada-onboarding-"))
    (work / "secrets").mkdir()
    env = [f"DEMO_MODE={'true' if demo else 'false'}", f"DATABASE_URL=sqlite:///{(work / 'demo.db').as_posix()}",
           f"SECRETS_DIR={(work / 'secrets').as_posix()}"]
    if with_child:
        (work / "secrets" / "google-api-token-account1.json").write_text("{}", encoding="utf-8")
    (work / ".env").write_text("\n".join(env) + "\n", encoding="utf-8")
    os.environ["KIDS_TADA_ENV_FILE"] = str(work / ".env")
    # Out of the repository: the checklist looks for token files in the working directory too,
    # and must not find a real one sitting at the repository root.
    os.chdir(work)

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    from app.services import gtasks_sync

    fake = FakeGoogleTasks(lists)
    gtasks_sync._build_service = lambda token_file: fake
    gtasks_sync.validate_google_tasks_access = lambda token_file: None

    import uvicorn
    from app.db.session import SessionLocal, init_db
    from app.main import app
    from app.models import HouseholdChild
    from app.services.language import update_language

    init_db()
    with SessionLocal() as db:
        update_language(db, "en")
        if with_child:
            db.add(HouseholdChild(id="child1", name="John", color="#f6bf26", position=1, task_list_prefix="John",
                                  google_file="google-api-token-account1.json"))
            db.commit()
    print(f"Scenario '{scenario}', data in {work}")
    uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
