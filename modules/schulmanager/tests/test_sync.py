"""Sync tests on sample answers (tests/samples.py), with no network."""

import copy
from datetime import date, datetime

import pytest

from app.models import Grade, Homework, Lesson, SchoolYear, Subject, SyncState
from app.services import sync as sync_module
from app.services.schulmanager_client import SchulmanagerError
from app.services.sync import grade_points, school_year_bounds, sync_child
from tests import samples

TODAY = date(2026, 9, 11)


def naive(*args) -> datetime:
    """A lesson start/end: naive local time, like the DB column."""
    return datetime(*args)


class FakeClient:
    def __init__(self, homework=None, lessons=None, class_hours=None, grades=None, subjects=None):
        self.answers = [
            copy.deepcopy(samples.HOMEWORK) if homework is None else homework,
            copy.deepcopy(samples.LESSONS) if lessons is None else lessons,
            copy.deepcopy(samples.CLASS_HOURS) if class_hours is None else class_hours,
            copy.deepcopy(samples.GRADES) if grades is None else grades,
            copy.deepcopy(samples.SUBJECTS) if subjects is None else subjects,
        ]
        self.user = samples.LOGIN_PARENT["user"]
        self.fetched_for: list[int] = []

    def find_student(self, wanted):
        from app.services.schulmanager_client import SchulmanagerClient

        return SchulmanagerClient.find_student(self, wanted)

    def students(self):
        from app.services.schulmanager_client import SchulmanagerClient

        return SchulmanagerClient.students(self)

    def fetch(self, student, start, end, year_start, year_end):
        self.fetched_for.append(student["id"])
        return list(self.answers)


@pytest.fixture
def fake(monkeypatch):
    holder = {"client": FakeClient()}
    monkeypatch.setattr(sync_module, "get_client", lambda child, force_new=False: holder["client"])
    return holder


def run(db, child):
    return sync_child(db, child, today=TODAY)


class TestHomework:
    def test_homework_in_the_window_is_stored_as_plain_text(self, db, child, fake):
        result = run(db, child)

        assert (result.pulled, result.created) == (2, 2)
        rows = db.query(Homework).order_by(Homework.due_date).all()
        assert [r.description for r in rows] == [
            "S. 42 Nr. 3a-d",
            "Vokabeln Unit 2 lernen, Video: https://example.test/video.",
        ]
        assert rows[1].links == ["https://example.test/video"]
        assert result.school_class == "7b"

    def test_the_right_child_of_a_parent_account_is_synced(self, db, child, fake):
        child.student = "Hugo"
        run(db, child)
        assert fake["client"].fetched_for == [4712]

    def test_a_kiosk_tick_survives_the_next_pull(self, db, child, fake):
        run(db, child)
        row = db.query(Homework).filter_by(due_date=date(2026, 9, 14)).one()
        row.done = True
        db.commit()

        run(db, child)

        assert db.get(Homework, row.id).done is True

    def test_an_edited_text_updates_in_place_under_the_same_id(self, db, child, fake):
        run(db, child)
        before = {r.id for r in db.query(Homework)}
        fake["client"].answers[0][0]["homework"] = "S. 43 Nr. 1"

        result = run(db, child)

        assert result.updated == 1
        assert {r.id for r in db.query(Homework)} == before

    def test_withdrawn_homework_is_pruned(self, db, child, fake):
        run(db, child)
        fake["client"].answers[0] = fake["client"].answers[0][:1]

        result = run(db, child)

        assert result.removed == 1
        assert db.query(Homework).count() == 1

    def test_twins_in_one_class_keep_separate_rows(self, db, child, fake):
        from app.core.config import SchulmanagerChildConfig

        twin = SchulmanagerChildConfig(
            id="child2", name="Hugo", email=child.email, password=child.password, student="Hugo"
        )
        run(db, child)
        run(db, twin)
        assert db.query(Homework).count() == 4

    def test_a_homework_failure_marks_the_sync_as_failed(self, db, child, fake):
        fake["client"].answers[0] = SchulmanagerError("classbook/get-homework answered 500")

        with pytest.raises(SchulmanagerError):
            run(db, child)

        state = db.get(SyncState, child.id)
        assert state.status == "error"
        assert "get-homework" in state.detail


class TestTimetable:
    def test_lessons_get_their_times_from_the_class_hours(self, db, child, fake):
        result = run(db, child)

        assert result.lessons_synced == 4
        maths = db.query(Lesson).join(Subject).filter(Subject.name == "Mathematik").one()
        assert (maths.start, maths.end) == (
            naive(2026, 9, 14, 8, 0),
            naive(2026, 9, 14, 8, 45),
        )
        assert (maths.room, maths.teacher, maths.canceled) == ("R101", "Schmidt", False)

    def test_a_cancelled_lesson_keeps_its_original_subject_and_is_marked(self, db, child, fake):
        run(db, child)
        english = db.query(Lesson).join(Subject).filter(Subject.name == "Englisch").one()
        assert english.canceled is True

    def test_a_changed_lesson_shows_the_new_room_and_the_day_specific_time(self, db, child, fake):
        run(db, child)
        german = db.query(Lesson).join(Subject).filter(Subject.name == "Deutsch").one()
        assert german.room == "R201"
        # Tuesday's own times for class hour 2, not the default 08:50.
        assert german.start == naive(2026, 9, 15, 9, 0)

    def test_an_event_is_shown_as_its_own_entry(self, db, child, fake):
        run(db, child)
        assert db.query(Lesson).join(Subject).filter(Subject.name == "Wandertag").count() == 1

    def test_a_timetable_failure_keeps_homework_and_the_previous_window(self, db, child, fake):
        run(db, child)
        fake["client"].answers[1] = SchulmanagerError("schedules answered 500")

        result = run(db, child)

        assert result.lessons_synced == 0
        assert db.query(Lesson).count() == 4
        assert db.get(SyncState, child.id).status == "ok"


class TestGrades:
    @pytest.mark.parametrize(
        "raw, points",
        [
            ("1+", 15),
            ("1", 14),
            ("1-", 13),
            ("2+", 12),
            ("2", 11),
            ("2-", 10),
            ("3", 8),
            ("4", 5),
            ("5-", 1),
            ("6", 0),
            ("2,5", 9.5),
            ("0~3+", 9),
            ("fehlt", None),
            ("", None),
            (None, None),
            ("7", None),
        ],
    )
    def test_german_grades_become_points_where_higher_is_better(self, raw, points):
        assert grade_points(raw, "noten") == points

    def test_oberstufe_points_are_taken_as_they_are(self):
        assert grade_points("11", "punkte") == 11
        assert grade_points("16", "punkte") is None

    def test_grades_are_stored_on_the_15_point_scale_with_the_original_note(self, db, child, fake):
        result = run(db, child)

        assert result.grades_synced == 2
        rows = {g.comment: g for g in db.query(Grade)}
        assert set(rows) == {"2- · Bruchrechnung", "1 · Vokabeltest"}
        maths = rows["2- · Bruchrechnung"]
        assert (maths.grade_value, maths.out_of) == (10, 15)
        assert db.get(Subject, maths.subject_id).name == "Mathematik"

    def test_a_course_without_a_known_subject_falls_back_to_its_name(self, db, child, fake):
        fake["client"].answers[4] = SchulmanagerError("poqa answered 400")
        run(db, child)
        names = {db.get(Subject, g.subject_id).name for g in db.query(Grade)}
        assert names == {"M 7b", "E 7b"}

    def test_grades_switched_off_at_the_school_do_not_fail_the_sync(self, db, child, fake):
        fake["client"].answers[3] = SchulmanagerError("grades answered 403")

        result = run(db, child)

        assert result.grades_synced == 0
        assert db.get(SyncState, child.id).status == "ok"


def test_the_school_year_runs_from_august(db, child, fake):
    assert school_year_bounds(date(2026, 9, 11)) == (date(2026, 8, 1), date(2027, 7, 31))
    assert school_year_bounds(date(2027, 3, 1)) == (date(2026, 8, 1), date(2027, 7, 31))
    run(db, child)
    assert db.query(SchoolYear).one().label == "2026-2027"
