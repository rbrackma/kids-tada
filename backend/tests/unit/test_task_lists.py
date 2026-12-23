"""Built-in lists, the local copy of Google, and switching between them (ADR-0063)."""
import json
from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch

import pytest
from google.auth.exceptions import RefreshError

from app.core.config import ChildConfig, settings
from app.models import ScreenTimeRule, TaskItem, TaskList, TaskOccurrence, TaskSourceSettings
from app.services import task_lists, task_provider

MONDAY = date(2026, 9, 7)
WEDNESDAY = date(2026, 9, 9)
LINA = ChildConfig("child1", "Lina", "Lina", "#f6bf26", "token.json")
HUGO = ChildConfig("child2", "Hugo", "Hugo", "#4285f4", "token.json")


@pytest.fixture
def children(monkeypatch):
    monkeypatch.setitem(settings.__pydantic_private__, "_children", [LINA, HUGO])
    return [LINA, HUGO]


@pytest.fixture
def db(children):
    session = task_lists.open_session()
    yield session
    session.close()


@pytest.fixture
def builtin(db):
    db.add(TaskSourceSettings(id="global", source="builtin"))
    db.commit()
    return db


def _google_task(task_id, title, list_id, list_title, position="0"):
    label = list_title.split(" - ")[-1]
    return {"id": task_id, "title": title, "position": position,
            "_list_id": list_id, "_list_label": label, "_list_title": list_title}


class TestTheSource:
    """Each child has their own. NOAH has no Google connection."""

    @pytest.fixture(autouse=True)
    def noah(self, children, monkeypatch):
        noah = ChildConfig("child3", "Noah", "", "#f6bf26", "", "")
        monkeypatch.setitem(settings.__pydantic_private__, "_children", [*children, noah])
        return noah

    def test_google_for_a_child_with_a_connection_and_kids_tada_for_one_without(self, db):
        assert [task_lists.get_source(db, c) for c in ("child1", "child2", "child3")] == ["google", "google", "builtin"]

    def test_the_old_household_choice_of_google_does_not_bind_a_child_without_it(self, db):
        db.add(TaskSourceSettings(id="global", source="google"))
        db.commit()
        assert [task_lists.get_source(db, c) for c in ("child1", "child3")] == ["google", "builtin"]

    def test_the_old_household_choice_of_kids_tada_still_counts_for_everybody(self, builtin):
        assert task_lists.get_source(builtin, "child1") == "builtin"

    def test_one_child_switches_and_the_others_stay(self, db):
        task_lists.mirror_all(db, "child2", [{"id": "g2", "title": "LMMJVSD - Hugo - Soir", "tasks": []}])
        task_lists.switch_to_builtin(db, "child1")
        assert [task_lists.get_source(db, c) for c in ("child1", "child2")] == ["builtin", "google"]
        task_lists.create_list(db, "child1", "Matin")
        with pytest.raises(task_lists.ReadOnlyError):
            task_lists.create_list(db, "child2", "Matin")

        task_lists.switch_to_google(db, "child1", "keep_aside", lambda *_: pytest.fail("nothing to create"))
        assert [lst.id for lst in task_lists.lists_for_child(db, "child2")] == ["g2"]  # not set aside

    def test_a_connection_added_later_does_not_replace_lists_made_here(self, db, noah, monkeypatch):
        task_lists.create_list(db, "child3", "Matin")
        with_google = ChildConfig("child3", "Noah", "Noah", "#f6bf26", "token.json")
        monkeypatch.setitem(settings.__pydantic_private__, "_children", [with_google])
        assert task_lists.get_source(db, "child3") == "builtin"

    def test_a_connection_taken_away_leaves_the_copy_to_edit(self, db, monkeypatch):
        task_lists.switch_to_builtin(db, "child1")
        task_lists.create_list(db, "child1", "Matin")
        task_lists.switch_to_google(db, "child1", "keep_aside", lambda *_: pytest.fail("nothing to create"))
        task_lists.mirror_all(db, "child1", GOOGLE)
        monkeypatch.setitem(settings.__pydantic_private__, "_children", [ChildConfig("child1", "Lina", "", "#f6bf26", "", "")])
        assert task_lists.get_source(db, "child1") == "builtin"
        assert {lst.label for lst in task_lists.lists_for_child(db, "child1")} == {"Soir", "Matin"}

    def test_a_list_given_to_a_sibling_stays_theirs_when_the_first_child_goes_back_to_google(self, db):
        task_lists.mirror_all(db, "child1", GOOGLE)
        task_lists.switch_to_builtin(db, "child1")
        with pytest.raises(task_lists.ReadOnlyError):  # Hugo's lists are Google's
            task_lists.update_list(db, "g", child_id="child2")
        task_lists.update_list(db, "g", child_id="child3")
        task_lists.switch_to_google(db, "child1", "keep_aside", lambda *_: pytest.fail("nothing to create"))
        task_lists.mirror_all(db, "child1", GOOGLE)
        for child in ("child1", "child3"):
            assert [item.title for _, item in task_lists.tasks_on(db, child, 0)] == ["Lire"]


class TestTheLocalCopyOfGoogle:
    def test_each_poll_copies_todays_lists_with_googles_ids_days_and_order(self, db):
        task_lists.mirror_today(db, "child1", [
            _google_task("t2", "S'habiller", "g-list", "LM-JV-- - Lina - Matin", position="00002"),
            _google_task("t1", "Se brosser les dents à 7h", "g-list", "LM-JV-- - Lina - Matin", position="00001"),
        ])

        lst = db.get(TaskList, "g-list")
        assert (lst.child_id, lst.label, lst.days, lst.origin) == ("child1", "Matin", "1101100", "google")
        assert lst.google_title == "LM-JV-- - Lina - Matin"
        items = db.query(TaskItem).order_by(TaskItem.position).all()
        assert [(i.id, i.title, i.position) for i in items] == [
            ("t1", "Se brosser les dents à 7h", 0), ("t2", "S'habiller", 1)]

    def test_a_task_gone_from_google_is_marked_deleted_not_removed(self, db):
        task_lists.mirror_today(db, "child1", [_google_task("t1", "A", "g", "LMMJVSD - Lina - Soir"),
                                               _google_task("t2", "B", "g", "LMMJVSD - Lina - Soir")])
        task_lists.mirror_today(db, "child1", [_google_task("t1", "A", "g", "LMMJVSD - Lina - Soir")])

        assert db.get(TaskItem, "t2").deleted_at is not None
        assert db.get(TaskItem, "t1").deleted_at is None

    def test_the_full_pass_copies_lists_not_active_today_and_marks_vanished_ones(self, db):
        task_lists.mirror_all(db, "child1", [
            {"id": "wed", "title": "--M---- - Lina - Piscine", "tasks": [{"id": "w1", "title": "Sac"}]},
            {"id": "old", "title": "LMMJVSD - Lina - Ancienne", "tasks": []},
        ])
        task_lists.mirror_all(db, "child1", [
            {"id": "wed", "title": "--M---- - Lina - Piscine", "tasks": [{"id": "w1", "title": "Sac"}]},
        ])

        assert db.get(TaskList, "wed").days == "0010000"
        assert db.get(TaskList, "old").deleted_at is not None

    def test_a_list_without_the_day_code_is_copied_as_every_day(self, db):
        task_lists.mirror_all(db, "child1", [{"id": "legacy", "title": "Lina - Chores", "tasks": []}])

        assert (db.get(TaskList, "legacy").label, db.get(TaskList, "legacy").days) == ("Lina - Chores", "1111111")


class TestGoogleProviderKeepsTheCopy:
    def test_a_successful_poll_fills_the_copy(self, db):
        google = [_google_task("t1", "Lire", "g", "LMMJVSD - Lina - Soir")]
        with patch.object(task_provider, "fetch_tasks_for_token", return_value={"child1": google}), \
             patch.object(task_provider, "fetch_child_lists_with_tasks",
                          return_value=[{"id": "g", "title": "LMMJVSD - Lina - Soir",
                                         "tasks": [{"id": "t1", "title": "Lire"}]}]):
            tasks = task_provider.GoogleTasksProvider().list_tasks(LINA, MONDAY)

        assert [t.id for t in tasks] == ["t1"]
        db.expire_all()
        assert db.get(TaskItem, "t1").title == "Lire"
        assert task_provider.copied_at("child1") is not None
        assert task_provider._connections.status(LINA.token_file) == ("ok", None)

    def test_a_rejected_token_falls_back_to_the_copy_and_alerts_at_once(self, db):
        task_lists.mirror_all(db, "child1", [{"id": "g", "title": "LMMJVSD - Lina - Soir",
                                              "tasks": [{"id": "t1", "title": "Lire"}]}])
        with patch.object(task_provider, "fetch_tasks_for_token", side_effect=RefreshError("revoked")), \
             patch.object(task_provider, "diagnose_child_setup", return_value={"state": "token_invalid"}):
            tasks = task_provider.GoogleTasksProvider().list_tasks(LINA, MONDAY)

        assert [(t.id, t.section_id) for t in tasks] == [("t1", "g")]
        connection = task_provider.google_connection(LINA)
        assert connection["state"] == "token_invalid" and connection["alert"] is True

    def test_an_outage_alerts_only_after_ten_minutes(self, db):
        task_lists.mirror_all(db, "child1", [{"id": "g", "title": "LMMJVSD - Lina - Soir",
                                              "tasks": [{"id": "t1", "title": "Lire"}]}])
        with patch.object(task_provider, "fetch_tasks_for_token", side_effect=OSError("down")):
            task_provider.GoogleTasksProvider().list_tasks(LINA, MONDAY)

        assert task_provider.google_connection(LINA)["alert"] is False
        state, since = task_provider._connections.status(LINA.token_file)
        task_provider._connections._state[LINA.token_file] = (state, since - timedelta(minutes=11))
        assert task_provider.google_connection(LINA)["alert"] is True

    def test_a_child_without_any_token_file_reads_as_token_missing(self, db):
        no_token = ChildConfig("child1", "Lina", "Lina", "#f6bf26", "", "")
        task_lists.mirror_all(db, "child1", [{"id": "g", "title": "LMMJVSD - Lina - Soir",
                                              "tasks": [{"id": "t1", "title": "Lire"}]}])

        tasks = task_provider.GoogleTasksProvider().list_tasks(no_token, MONDAY)

        assert [t.id for t in tasks] == ["t1"]
        assert task_provider._connections.status("")[0] == "token_missing"

    def test_with_no_copy_a_failure_still_raises_as_before(self):
        with patch.object(task_provider, "fetch_tasks_for_token", side_effect=OSError("down")), \
             pytest.raises(OSError):
            task_provider.GoogleTasksProvider().list_tasks(LINA, MONDAY)

    def test_a_working_poll_clears_the_failure(self, db):
        task_provider._connections.failed(LINA.token_file, "unreachable")
        with patch.object(task_provider, "fetch_tasks_for_token", return_value={}), \
             patch.object(task_provider, "fetch_child_lists_with_tasks", return_value=[]):
            task_provider.GoogleTasksProvider().list_tasks(LINA, MONDAY)

        assert task_provider.google_connection(LINA) is None


class TestBuiltInLists:
    def test_editing_is_refused_while_google_is_the_source(self, db):
        with pytest.raises(task_lists.ReadOnlyError):
            task_lists.create_list(db, "child1", "Matin")

    def test_a_list_shows_on_its_days_with_its_tasks_in_order_and_time(self, builtin):
        lst = task_lists.create_list(builtin, "child1", "Matin", "1100000")
        task_lists.create_item(builtin, lst.id, "Dents", "7:15")
        second = task_lists.create_item(builtin, lst.id, "Habits")
        first = builtin.query(TaskItem).filter(TaskItem.title == "Dents").one()
        task_lists.reorder_items(builtin, lst.id, [second.id, first.id])

        provider = task_provider.BuiltInTaskProvider()
        monday = provider.list_tasks(LINA, MONDAY)
        assert [(t.title, t.time, t.order, t.section_label) for t in monday] == [
            ("Habits", None, 0, "Matin"), ("Dents", "07:15", 1, "Matin")]
        assert provider.list_tasks(LINA, WEDNESDAY) == []
        assert provider.setup_status(LINA, WEDNESDAY)["state"] == "no_list_today"
        assert provider.setup_status(HUGO, MONDAY)["state"] == "no_builtin_list"

    def test_lists_reorder_rename_move_and_delete(self, builtin):
        a = task_lists.create_list(builtin, "child1", "A")
        b = task_lists.create_list(builtin, "child1", "B")
        task_lists.reorder_lists(builtin, "child1", [b.id, a.id])
        assert [lst.label for lst in task_lists.lists_for_child(builtin, "child1")] == ["B", "A"]

        task_lists.update_list(builtin, a.id, label="A2", days="0000011", child_id="child2")
        assert [(lst.label, lst.days) for lst in task_lists.lists_for_child(builtin, "child2")] == [("A2", "0000011")]

        task_lists.delete_list(builtin, b.id)
        assert task_lists.lists_for_child(builtin, "child1") == []

    @pytest.mark.parametrize(("call", "code"), [
        (lambda db: task_lists.create_list(db, "child1", "  "), "invalid_label"),
        (lambda db: task_lists.create_list(db, "child1", "X", "11"), "invalid_days"),
        (lambda db: task_lists.create_list(db, "nobody", "X"), "unknown_child"),
        (lambda db: task_lists.update_item(db, "missing", title="X"), "not_found"),
    ])
    def test_bad_input_is_refused_with_a_code(self, builtin, call, code):
        with pytest.raises(task_lists.TaskListError) as caught:
            call(builtin)
        assert caught.value.code == code

    def test_a_bad_time_is_refused_and_an_empty_one_clears_it(self, builtin):
        lst = task_lists.create_list(builtin, "child1", "Soir")
        item = task_lists.create_item(builtin, lst.id, "Lire", "20:30")
        with pytest.raises(task_lists.TaskListError):
            task_lists.update_item(builtin, item.id, time="25:00")
        assert task_lists.update_item(builtin, item.id, time="").time is None


class TestSwitching:
    def test_google_to_built_in_keeps_ids_so_todays_ticks_carry_over(self, db):
        task_lists.mirror_all(db, "child1", [{"id": "g", "title": "LMMJVSD - Lina - Soir",
                                              "tasks": [{"id": "t1", "title": "Lire"}]}])
        db.add(TaskOccurrence(id=f"t1_{MONDAY.isoformat()}", child_id="child1", google_task_id="t1",
                              occurrence_date=MONDAY, title="Lire", completed_at=datetime.now(UTC)))
        db.commit()

        task_lists.switch_to_builtin(db, "child1")

        tasks = task_provider.BuiltInTaskProvider().list_tasks(LINA, MONDAY)
        assert [(t.id, t.section_id) for t in tasks] == [("t1", "g")]
        assert db.get(TaskOccurrence, f"t1_{MONDAY.isoformat()}") is not None  # same occurrence id
        assert task_lists.get_source(db, "child1") == "builtin"

    def test_built_in_to_google_creates_the_lists_and_moves_their_rules(self, builtin):
        lst = task_lists.create_list(builtin, "child1", "Matin", "1101100")
        task_lists.create_item(builtin, lst.id, "Dents", "07:30")
        task_lists.create_item(builtin, lst.id, "Habits")
        builtin.add(ScreenTimeRule(child_id="child1", task_list_id=lst.id, device="Tablet", minutes=30,
                                   extra_task_lists=json.dumps([{"id": lst.id, "label": "Matin"}])))
        builtin.commit()
        created = []

        def create(child, title, task_titles):
            created.append((child.id, title, task_titles))
            return "new-google-id"

        result = task_lists.switch_to_google(builtin, "child1", "create_in_google", create)

        assert result == {"source": "google", "created": 1, "set_aside": 0}
        assert created == [("child1", "LM-JV-- - Lina - Matin", ["Dents à 7h30", "Habits"])]
        rule = builtin.query(ScreenTimeRule).one()
        assert rule.task_list_id == "new-google-id"
        assert json.loads(rule.extra_task_lists)[0]["id"] == "new-google-id"
        assert builtin.get(TaskList, lst.id).deleted_at is not None

    def test_lists_kept_aside_come_back_with_built_in(self, builtin):
        lst = task_lists.create_list(builtin, "child1", "Matin")

        task_lists.switch_to_google(builtin, "child1", "keep_aside", lambda *_: pytest.fail("nothing to create"))
        assert builtin.get(TaskList, lst.id).set_aside is True
        assert task_lists.lists_for_child(builtin, "child1") == []

        assert task_lists.switch_to_builtin(builtin, "child1")["restored"] == 1
        assert [x.id for x in task_lists.lists_for_child(builtin, "child1")] == [lst.id]

    def test_copied_lists_become_googles_again_and_local_edits_are_overwritten(self, db):
        task_lists.mirror_all(db, "child1", [{"id": "g", "title": "LMMJVSD - Lina - Soir",
                                              "tasks": [{"id": "t1", "title": "Lire"}]}])
        task_lists.switch_to_builtin(db, "child1")
        task_lists.update_list(db, "g", label="Renamed in Kids-TaDa")
        task_lists.switch_to_google(db, "child1", "create_in_google", lambda *_: pytest.fail("not a built-in list"))

        task_lists.mirror_all(db, "child1", [{"id": "g", "title": "LMMJVSD - Lina - Soir",
                                              "tasks": [{"id": "t1", "title": "Lire"}]}])
        assert db.get(TaskList, "g").label == "Soir"


GOOGLE = [{"id": "g", "title": "LMMJVSD - Lina - Soir", "tasks": [{"id": "t1", "title": "Lire"}]}]


class TestThereAndBack:
    """What a parent finds after trying Kids-TaDa's lists and going back, both ways."""

    def shown(self, db):
        lists = [lst for lst in task_lists.admin_view(db) if not lst["set_aside"]]
        return {lst["label"]: [i["title"] for i in lst["items"]] for lst in lists}

    @pytest.fixture
    def edited(self, db):
        """Copied from Google, switched to Kids-TaDa, then changed there."""
        task_lists.mirror_all(db, "child1", GOOGLE)
        task_lists.switch_to_builtin(db, "child1")
        task_lists.update_item(db, "t1", title="Lire vingt minutes")
        task_lists.create_item(db, "g", "Ranger")
        own = task_lists.create_list(db, "child1", "Piscine")
        task_lists.create_item(db, own.id, "Maillot")
        return db

    def back_to_google(self, db, still_there):
        task_lists.switch_to_google(db, "child1", "keep_aside", lambda *_: pytest.fail("nothing to create"))
        task_lists.mirror_all(db, "child1", still_there)

    def test_google_shows_its_own_version_and_what_it_lacks_waits_aside(self, edited):
        assert self.shown(edited) == {"Soir": ["Lire vingt minutes", "Ranger"], "Piscine": ["Maillot"]}
        self.back_to_google(edited, GOOGLE)
        assert self.shown(edited) == {"Soir": ["Lire"]}
        assert [t.title for t in task_provider._from_copy(LINA, MONDAY)] == ["Lire"]

        task_lists.mirror_all(edited, "child1", GOOGLE)  # later passes don't lose them either
        task_lists.switch_to_builtin(edited, "child1")
        # The added task and list are back. The changed title is Google's: the one thing not kept.
        assert self.shown(edited) == {"Soir": ["Lire", "Ranger"], "Piscine": ["Maillot"]}

    def test_an_empty_google_loses_nothing(self, edited):
        self.back_to_google(edited, [])
        task_lists.mirror_all(edited, "child1", [])
        assert self.shown(edited) == {}
        task_lists.switch_to_builtin(edited, "child1")
        assert self.shown(edited) == {"Soir": ["Lire vingt minutes", "Ranger"], "Piscine": ["Maillot"]}

    def test_a_list_deleted_in_google_later_on_does_not_come_back(self, edited):
        self.back_to_google(edited, GOOGLE)
        task_lists.mirror_all(edited, "child1", [])
        task_lists.switch_to_builtin(edited, "child1")
        assert self.shown(edited) == {"Piscine": ["Maillot"]}

    def test_a_list_put_back_in_google_is_shown_again(self, edited):
        self.back_to_google(edited, [])
        task_lists.mirror_all(edited, "child1", GOOGLE)
        assert self.shown(edited) == {"Soir": ["Lire"]}
