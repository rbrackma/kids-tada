"""Sync and conflict-policy tests, run entirely against a fake Pronote client.

The fake deliberately hands out a *different* homework id on every fetch, the
way the real Pronote does — that property is what the stable-key logic exists
for, so the tests would be worthless without it.
"""

from datetime import date, timedelta
from uuid import uuid4

import pytest

from app.models import Homework, SchoolYear, Subject
from app.services import sync as sync_module
from app.services.sync import stable_id, sync_child

TODAY = date(2026, 9, 11)
START_DAY = date(2026, 8, 31)


class FakeSubject:
    def __init__(self, name: str):
        self.name = name


class FakeHomework:
    def __init__(self, due: date, subject: str, description: str, done: bool = False):
        # Regenerated per instance on purpose: Pronote's id is session-scoped.
        self.id = f"147#{uuid4().hex}"
        self.date = due
        self.subject = FakeSubject(subject)
        self.description = description
        self.done = done
        self.background_color = "#123456"
        self.set_done_calls: list[bool] = []

    def set_done(self, status: bool) -> None:
        self.done = status
        self.set_done_calls.append(status)


class FakeInfo:
    class_name = "4EME 2"


class FakeClient:
    def __init__(self, items: list[FakeHomework]):
        self.items = items
        self.start_day = START_DAY
        self.info = FakeInfo()

    def homework(self, start: date, end: date) -> list[FakeHomework]:
        return [h for h in self.items if start <= h.date <= end]


@pytest.fixture
def use_client(monkeypatch):
    def _install(items):
        client = FakeClient(items)
        monkeypatch.setattr(sync_module, "get_client", lambda child, force_new=False: client)
        return client

    return _install


def test_stable_id_survives_a_new_session_but_splits_on_description():
    due = TODAY + timedelta(days=3)
    a = stable_id("child1", due, "FRANCAIS", "lire le chapitre 2")
    b = stable_id("child1", due, "FRANCAIS", "lire le chapitre 2")
    c = stable_id("child1", due, "FRANCAIS", "lire le chapitre 3")
    assert a == b
    assert a != c


def test_two_items_same_subject_and_day_stay_distinct(db, child, use_client):
    due = TODAY + timedelta(days=3)
    use_client(
        [
            FakeHomework(due, "LLC1 ALL9", "cahier de grammaire"),
            FakeHomework(due, "LLC1 ALL9", "exercices de grammaire"),
        ]
    )
    result = sync_child(db, child, today=TODAY)
    assert result.created == 2
    assert db.query(Homework).count() == 2


def test_sync_is_idempotent_despite_rotating_upstream_ids(db, child, use_client):
    due = TODAY + timedelta(days=2)
    items = [FakeHomework(due, "FRANCAIS", "lire le chapitre 2")]
    use_client(items)

    first = sync_child(db, child, today=TODAY)
    assert first.created == 1

    # A second login hands back the same homework under a brand-new id.
    use_client([FakeHomework(due, "FRANCAIS", "lire le chapitre 2")])
    second = sync_child(db, child, today=TODAY)

    assert second.created == 0
    assert second.removed == 0
    assert db.query(Homework).count() == 1


def test_sync_records_subject_colour_and_school_year(db, child, use_client):
    use_client([FakeHomework(TODAY + timedelta(days=1), "MATHEMATIQUES", "exercice 4")])
    sync_child(db, child, today=TODAY)

    subject = db.query(Subject).one()
    assert subject.name == "MATHEMATIQUES"
    assert subject.color == "#123456"  # taken from Pronote's own colour

    year = db.query(SchoolYear).one()
    assert year.label == "2026-2027"
    assert year.is_active is True


def test_remote_completion_is_adopted_when_nothing_is_pending(db, child, use_client):
    due = TODAY + timedelta(days=2)
    use_client([FakeHomework(due, "FRANCAIS", "lire le chapitre 2")])
    sync_child(db, child, today=TODAY)

    # Ticked on the Pronote website rather than the kiosk.
    use_client([FakeHomework(due, "FRANCAIS", "lire le chapitre 2", done=True)])
    result = sync_child(db, child, today=TODAY)

    assert result.updated == 1
    assert db.query(Homework).one().done is True


def test_kiosk_wins_an_unpushed_conflict_and_is_pushed_upstream(db, child, use_client):
    due = TODAY + timedelta(days=2)
    use_client([FakeHomework(due, "FRANCAIS", "lire le chapitre 2")])
    sync_child(db, child, today=TODAY)

    # Kiosk tick that never reached Pronote (offline, say).
    row = db.query(Homework).one()
    row.done = True
    row.push_pending = True
    db.commit()

    remote = FakeHomework(due, "FRANCAIS", "lire le chapitre 2", done=False)
    use_client([remote])
    result = sync_child(db, child, today=TODAY)

    assert result.pushed == 1
    assert remote.set_done_calls == [True]  # local state was written upstream
    row = db.query(Homework).one()
    assert row.done is True
    assert row.push_pending is False
    assert row.remote_done is True


def test_withdrawn_homework_is_pruned(db, child, use_client):
    due = TODAY + timedelta(days=2)
    use_client(
        [
            FakeHomework(due, "FRANCAIS", "lire le chapitre 2"),
            FakeHomework(due, "ANGLAIS LV2", "vocabulary list"),
        ]
    )
    sync_child(db, child, today=TODAY)
    assert db.query(Homework).count() == 2

    # The teacher withdraws the English one.
    use_client([FakeHomework(due, "FRANCAIS", "lire le chapitre 2")])
    result = sync_child(db, child, today=TODAY)

    assert result.removed == 1
    assert [h.id for h in db.query(Homework).all()] == [
        stable_id(child.id, due, "FRANCAIS", "lire le chapitre 2")
    ]


def test_prune_never_drops_an_unpushed_completion(db, child, use_client):
    due = TODAY + timedelta(days=2)
    use_client([FakeHomework(due, "ARTS PLASTIQUES", "apporter un crayon")])
    sync_child(db, child, today=TODAY)

    row = db.query(Homework).one()
    row.done = True
    row.push_pending = True
    db.commit()

    # Vanishes upstream while the local tick is still queued.
    use_client([])
    result = sync_child(db, child, today=TODAY)

    assert result.removed == 0
    assert db.query(Homework).count() == 1


def test_homework_outside_the_window_is_left_alone(db, child, use_client):
    old_due = TODAY - timedelta(days=90)
    db.add(
        Homework(
            id=stable_id(child.id, old_due, "FRANCAIS", "vieux devoir"),
            child_id=child.id,
            school_year_id=1,
            subject_id=1,
            description="vieux devoir",
            due_date=old_due,
            done=True,
        )
    )
    db.add(SchoolYear(id=1, label="2025-2026", starts_on=old_due, ends_on=old_due, is_active=False))
    db.add(Subject(id=1, school_year_id=1, name="FRANCAIS", display_name="", color="#000000"))
    db.commit()

    use_client([FakeHomework(TODAY + timedelta(days=1), "FRANCAIS", "nouveau devoir")])
    result = sync_child(db, child, today=TODAY)

    assert result.removed == 0
    assert db.query(Homework).count() == 2
