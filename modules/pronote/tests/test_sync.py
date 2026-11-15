"""Sync and conflict-policy tests, run entirely against a fake Pronote client.

The fake deliberately hands out a *different* homework id on every fetch, the
way the real Pronote does — that property is what the stable-key logic exists
for, so the tests would be worthless without it.
"""

from datetime import date, datetime, timedelta
from uuid import uuid4

import pytest

from app.models import Grade, Homework, Lesson, SchoolYear, Subject
from app.services import sync as sync_module
from app.services.sync import grade_stable_id, lesson_stable_id, stable_id, sync_child

TODAY = date(2026, 9, 11)
START_DAY = date(2026, 8, 31)


def naive(*args) -> datetime:
    """A lesson start/end, naive like Pronote's own and the DB column both are."""
    return datetime(*args)  # noqa: DTZ001 - deliberately naive, matches app.core.clock's convention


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


class FakeLesson:
    def __init__(
        self,
        start: datetime,
        end: datetime,
        subject: str,
        canceled: bool = False,
        room: str = "B12",
        teacher: str = "Mme Durand",
    ):
        self.start = start
        self.end = end
        self.subject = FakeSubject(subject)
        self.teacher_name = teacher
        self.classroom = room
        self.canceled = canceled
        self.background_color = "#654321"
        self.memo = None


class FakeGrade:
    def __init__(
        self,
        day: date,
        subject: str,
        grade: str = "15",
        out_of: str = "20",
        comment: str = "",
    ):
        self.date = day
        self.subject = FakeSubject(subject)
        self.grade = grade
        self.out_of = out_of
        self.comment = comment


class FakePeriod:
    def __init__(self, grades: list[FakeGrade]):
        self.grades = grades


class FakeClient:
    def __init__(
        self,
        items: list[FakeHomework],
        lessons: list[FakeLesson] | None = None,
        grades: list[FakeGrade] | None = None,
    ):
        self.items = items
        self._lessons = lessons or []
        self.current_period = FakePeriod(grades or [])
        self.start_day = START_DAY
        self.info = FakeInfo()

    def homework(self, start: date, end: date) -> list[FakeHomework]:
        return [h for h in self.items if start <= h.date <= end]

    def lessons(self, start: date, end: date) -> list[FakeLesson]:
        return [lesson for lesson in self._lessons if start <= lesson.start.date() <= end]


class FailingLessonsClient(FakeClient):
    """A client whose homework fetch works but whose timetable does not."""

    def lessons(self, start: date, end: date) -> list[FakeLesson]:
        raise RuntimeError("Pronote's timetable endpoint is down")


class FailingGradesClient(FakeClient):
    """A client whose homework and timetable fetch work but whose grades do not."""

    @property
    def current_period(self):
        raise RuntimeError("Pronote's grades endpoint is down")

    @current_period.setter
    def current_period(self, _value):
        pass  # FakeClient.__init__ assigns it; the property above shadows the read


@pytest.fixture
def use_client(monkeypatch):
    def _install(items, lessons=None, grades=None, client_cls=FakeClient):
        client = client_cls(items, lessons, grades)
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


# ─── Timetable (ADR-0026) ───────────────────────────────────────────────────


def test_lesson_stable_id_survives_a_re_sync():
    start = naive(2026, 9, 14, 8, 0)
    end = naive(2026, 9, 14, 9, 0)
    a = lesson_stable_id("child1", start, end, "FRANCAIS", "B12", "Mme Durand")
    b = lesson_stable_id("child1", start, end, "FRANCAIS", "B12", "Mme Durand")
    assert a == b


def test_lesson_stable_id_splits_a_same_time_group_split():
    """Real Pronote data: two groups of the same subject can start at the
    exact same time in different rooms with different teachers."""
    start = naive(2026, 9, 12, 8, 0)
    end = naive(2026, 9, 12, 9, 0)
    group_a = lesson_stable_id("child1", start, end, "ANGLAIS LV2", "A202", "Mme Durand")
    group_b = lesson_stable_id("child1", start, end, "ANGLAIS LV2", "A307", "M. Rojas")
    assert group_a != group_b


def test_a_same_time_group_split_does_not_collide_or_crash_the_sync(db, child, use_client):
    """Regression: a real class split into two groups of the same subject at
    the same start time produced a lessons.id UNIQUE collision that crashed
    the whole sync via a PendingRollbackError on the final commit — silently
    losing homework's own successful result along with it."""
    start = naive(2026, 9, 12, 8, 0)
    end = naive(2026, 9, 12, 9, 0)
    use_client(
        [FakeHomework(TODAY + timedelta(days=1), "FRANCAIS", "lire le chapitre 2")],
        lessons=[
            FakeLesson(start, end, "ANGLAIS LV2", room="A202", teacher="Mme Durand"),
            FakeLesson(start, end, "ANGLAIS LV2", room="A307", teacher="M. Rojas"),
        ],
    )

    result = sync_child(db, child, today=TODAY)

    assert result.created == 1  # homework's own success must survive
    assert result.lessons_synced == 2
    assert db.query(Lesson).count() == 2


def test_a_room_change_drops_the_superseded_canceled_slot(db, child, use_client):
    """Regression: Pronote reports a room change as two lessons at the same
    time — the old room marked canceled, the new room not — not a real
    cancellation. Left alone, both survive dedup (room differs) and the
    kiosk shows the same subject twice in one slot."""
    start = naive(2026, 9, 16, 8, 0)
    end = naive(2026, 9, 16, 9, 0)
    use_client(
        [],
        lessons=[
            FakeLesson(start, end, "FRANCAIS", canceled=True, room="A 206", teacher="Mme Durand"),
            FakeLesson(start, end, "FRANCAIS", canceled=False, room="B 318", teacher="Mme Durand"),
        ],
    )

    result = sync_child(db, child, today=TODAY)

    assert result.lessons_synced == 1
    lesson = db.query(Lesson).one()
    assert lesson.room == "B 318"
    assert lesson.canceled is False


def test_a_genuine_cancellation_with_no_replacement_is_kept(db, child, use_client):
    """A canceled lesson with nothing live at the same slot is a real
    cancellation, not a room-change artifact — it must still show up
    (struck through) so the kiosk reflects "no class today"."""
    start = naive(2026, 9, 16, 8, 0)
    end = naive(2026, 9, 16, 9, 0)
    use_client([], lessons=[FakeLesson(start, end, "FRANCAIS", canceled=True)])

    result = sync_child(db, child, today=TODAY)

    assert result.lessons_synced == 1
    assert db.query(Lesson).one().canceled is True


def test_a_lesson_sync_failure_does_not_lose_homeworks_own_success(db, child, use_client, monkeypatch):
    """Even a failure this test cannot anticipate must not take homework's
    already-flushed result down with it — the savepoint around lesson sync
    is what guarantees that, not just the specific bug it was added for."""
    use_client([FakeHomework(TODAY + timedelta(days=1), "FRANCAIS", "lire le chapitre 2")])
    client = sync_module.get_client(child)

    def boom(*_a, **_k):
        raise RuntimeError("unexpected upstream shape")

    monkeypatch.setattr(client, "lessons", boom)
    result = sync_child(db, child, today=TODAY)

    assert result.created == 1
    assert result.lessons_synced == 0
    assert db.query(Homework).count() == 1


def test_lessons_are_synced_alongside_homework(db, child, use_client):
    start = naive(2026, 9, 12, 8, 0)
    end = naive(2026, 9, 12, 9, 0)
    use_client(
        [FakeHomework(TODAY + timedelta(days=1), "FRANCAIS", "lire le chapitre 2")],
        lessons=[FakeLesson(start, end, "ANGLAIS LV2")],
    )
    result = sync_child(db, child, today=TODAY)

    assert result.lessons_synced == 1
    lesson = db.query(Lesson).one()
    assert lesson.room == "B12"
    assert lesson.teacher == "Mme Durand"
    assert lesson.canceled is False
    subject = db.get(Subject, lesson.subject_id)
    assert subject.name == "ANGLAIS LV2"
    assert subject.color == "#654321"


def test_a_lesson_shares_the_subject_row_homework_already_created(db, child, use_client):
    """One palette for both surfaces: whichever sync step meets a subject
    first assigns its colour, and the other reuses that same row."""
    due = TODAY + timedelta(days=1)
    start = naive(2026, 9, 12, 8, 0)
    end = naive(2026, 9, 12, 9, 0)
    use_client(
        [FakeHomework(due, "FRANCAIS", "lire le chapitre 2")],
        lessons=[FakeLesson(start, end, "FRANCAIS")],
    )
    sync_child(db, child, today=TODAY)

    assert db.query(Subject).filter_by(name="FRANCAIS").count() == 1
    lesson = db.query(Lesson).one()
    homework = db.query(Homework).one()
    assert lesson.subject_id == homework.subject_id


def test_a_lesson_is_replaced_wholesale_not_reconciled(db, child, use_client):
    """Unlike homework, a changed lesson has no local state to preserve —
    the whole window is simply dropped and reinserted each sync."""
    start = naive(2026, 9, 12, 8, 0)
    end = naive(2026, 9, 12, 9, 0)
    use_client([], lessons=[FakeLesson(start, end, "FRANCAIS", canceled=False)])
    sync_child(db, child, today=TODAY)
    assert db.query(Lesson).one().canceled is False

    # The same period, now reported cancelled.
    use_client([], lessons=[FakeLesson(start, end, "FRANCAIS", canceled=True)])
    sync_child(db, child, today=TODAY)

    assert db.query(Lesson).count() == 1
    assert db.query(Lesson).one().canceled is True


def test_a_lesson_withdrawn_upstream_disappears_on_the_next_sync(db, child, use_client):
    start = naive(2026, 9, 12, 8, 0)
    end = naive(2026, 9, 12, 9, 0)
    use_client([], lessons=[FakeLesson(start, end, "FRANCAIS")])
    sync_child(db, child, today=TODAY)
    assert db.query(Lesson).count() == 1

    use_client([], lessons=[])
    result = sync_child(db, child, today=TODAY)

    assert result.lessons_synced == 0
    assert db.query(Lesson).count() == 0


def test_a_failed_timetable_fetch_does_not_fail_the_homework_sync(db, child, use_client):
    use_client(
        [FakeHomework(TODAY + timedelta(days=1), "FRANCAIS", "lire le chapitre 2")],
        client_cls=FailingLessonsClient,
    )
    result = sync_child(db, child, today=TODAY)

    assert result.created == 1  # homework still synced fine
    assert result.lessons_synced == 0


def test_a_failed_timetable_fetch_keeps_the_previous_window(db, child, use_client):
    start = naive(2026, 9, 12, 8, 0)
    end = naive(2026, 9, 12, 9, 0)
    use_client([], lessons=[FakeLesson(start, end, "FRANCAIS")])
    sync_child(db, child, today=TODAY)
    assert db.query(Lesson).count() == 1

    use_client([], client_cls=FailingLessonsClient)
    sync_child(db, child, today=TODAY)

    # The failed fetch never reached the delete step, so the cached copy stays.
    assert db.query(Lesson).count() == 1


def test_grade_stable_id_survives_a_re_sync():
    day = date(2026, 9, 12)
    a = grade_stable_id("child1", "FRANCAIS", day, 18, 20, "Bon travail")
    b = grade_stable_id("child1", "FRANCAIS", day, 18, 20, "Bon travail")
    assert a == b


def test_grades_are_synced_alongside_homework(db, child, use_client):
    use_client(
        [],
        grades=[FakeGrade(date(2026, 9, 12), "FRANCAIS", grade="18", out_of="20")],
    )
    result = sync_child(db, child, today=TODAY)

    assert result.grades_synced == 1
    grade = db.query(Grade).one()
    assert grade.grade_value == 18
    assert grade.out_of == 20
    subject = db.get(Subject, grade.subject_id)
    assert subject.name == "FRANCAIS"


def test_a_comma_decimal_grade_is_parsed(db, child, use_client):
    use_client([], grades=[FakeGrade(date(2026, 9, 12), "FRANCAIS", grade="15,5", out_of="20")])
    sync_child(db, child, today=TODAY)
    assert db.query(Grade).one().grade_value == 15.5


def test_a_non_numeric_grade_is_skipped(db, child, use_client):
    """"Absent", "Dispensé", "Non noté"… none of these can ever be compared
    against the admin's threshold, so they are simply never stored."""
    use_client([], grades=[FakeGrade(date(2026, 9, 12), "FRANCAIS", grade="Absent", out_of="20")])
    result = sync_child(db, child, today=TODAY)

    assert result.grades_synced == 0
    assert db.query(Grade).count() == 0


def test_a_grade_is_replaced_wholesale_not_reconciled(db, child, use_client):
    """Unlike homework, a grade has no local state to preserve — the whole
    set is simply dropped and reinserted each sync."""
    use_client([], grades=[FakeGrade(date(2026, 9, 12), "FRANCAIS", grade="12", out_of="20")])
    sync_child(db, child, today=TODAY)
    assert db.query(Grade).one().grade_value == 12

    # A correction, or simply the next period's fetch replacing the set.
    use_client([], grades=[FakeGrade(date(2026, 9, 12), "FRANCAIS", grade="18", out_of="20")])
    sync_child(db, child, today=TODAY)

    assert db.query(Grade).count() == 1
    assert db.query(Grade).one().grade_value == 18


def test_a_failed_grades_fetch_does_not_fail_the_homework_sync(db, child, use_client):
    use_client(
        [FakeHomework(TODAY + timedelta(days=1), "FRANCAIS", "lire le chapitre 2")],
        client_cls=FailingGradesClient,
    )
    result = sync_child(db, child, today=TODAY)

    assert result.created == 1  # homework still synced fine
    assert result.grades_synced == 0


def test_a_failed_grades_fetch_keeps_the_previous_set(db, child, use_client):
    use_client([], grades=[FakeGrade(date(2026, 9, 12), "FRANCAIS", grade="18", out_of="20")])
    sync_child(db, child, today=TODAY)
    assert db.query(Grade).count() == 1

    use_client([], client_cls=FailingGradesClient)
    sync_child(db, child, today=TODAY)

    # The failed fetch never reached the delete step, so the cached copy stays.
    assert db.query(Grade).count() == 1


class FakeAttachment:
    def __init__(self, url: str, kind: int = 0):
        self.url = url
        self.name = url
        self.type = kind


def test_extract_links_takes_link_attachments_and_typed_urls_but_not_files():
    item = FakeHomework(
        TODAY,
        "SVT",
        "Regarder https://www.youtube.com/watch?v=abc. Puis lire https://fr.vikidia.org/x",
    )
    item.files = [
        FakeAttachment("https://www.facebook.com/page"),
        FakeAttachment("https://pronote.example/FichiersExternes/secret/doc.pdf", kind=1),
        FakeAttachment("https://www.youtube.com/watch?v=abc"),  # duplicate of the typed one
    ]

    assert sync_module.extract_links(item) == [
        "https://www.facebook.com/page",
        "https://www.youtube.com/watch?v=abc",
        "https://fr.vikidia.org/x",
    ]


def test_extract_links_survives_a_broken_attachment_list():
    class Broken(FakeHomework):
        @property
        def files(self):
            raise RuntimeError("cannot decrypt")

    item = Broken(TODAY, "SVT", "voir http://example.org/page")
    assert sync_module.extract_links(item) == ["http://example.org/page"]


def test_sync_stores_links_and_refreshes_them(db, child, use_client):
    item = FakeHomework(TODAY + timedelta(days=1), "SVT", "vidéo")
    item.files = [FakeAttachment("https://youtu.be/xyz")]
    client = use_client([item])

    sync_child(db, child, today=TODAY)
    db.commit()
    row = db.query(Homework).one()
    assert row.links == ["https://youtu.be/xyz"]

    client.items[0].files = []
    sync_child(db, child, today=TODAY)
    db.commit()
    db.refresh(row)
    assert row.links == []
