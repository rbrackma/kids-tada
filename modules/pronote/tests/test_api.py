"""Contract tests for the endpoints the kiosk calls.

These pin the *shapes*, not the Pronote-specific behaviour — a module for
another country is expected to satisfy exactly this.
"""

from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from app.db.session import get_db
from app.models import Grade, Homework, Lesson, SchoolYear, Subject
from app.services import sync as sync_module

DUE = date(2026, 9, 14)


def naive(*args) -> datetime:
    """A lesson start/end, naive like Pronote's own and the DB column both are."""
    return datetime(*args)


@pytest.fixture
def client(db, monkeypatch):
    from app import main

    # No upstream in these tests: a push is reported as queued, not landed.
    monkeypatch.setattr(sync_module, "push_completion", lambda _db, _row: False)
    monkeypatch.setattr("app.api.homework.push_completion", lambda _db, _row: False)

    main.app.dependency_overrides[get_db] = lambda: db
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()


@pytest.fixture
def seeded(db):
    db.add(SchoolYear(id=1, label="2026-2027", starts_on=DUE, ends_on=DUE, is_active=True))
    db.add(Subject(id=1, school_year_id=1, name="FRANCAIS", display_name="", color="#4EC2EE"))
    db.add(
        Subject(id=2, school_year_id=1, name="MATHEMATIQUES", display_name="Maths", color="#11B1D2")
    )
    db.add(
        Homework(
            id="hw-french",
            child_id="child1",
            school_year_id=1,
            subject_id=1,
            description="lire le chapitre 2",
            due_date=DUE,
            done=False,
        )
    )
    db.add(
        Homework(
            id="hw-maths",
            child_id="child1",
            school_year_id=1,
            subject_id=2,
            description="exercice 4",
            due_date=DUE,
            done=True,
        )
    )
    db.commit()


def test_provider_advertises_its_capabilities(client):
    body = client.get("/provider").json()
    assert body["provider"] == "pronote"
    assert set(body["capabilities"]) == {
        "read_homework", "write_completion", "read_timetable", "read_grades",
    }


def test_health_is_serviceable(client):
    assert client.get("/health").json()["status"] == "ok"


def test_homework_carries_the_colour_the_kiosk_renders(client, seeded):
    items = client.get("/homework", params={"child_id": "child1"}).json()
    by_id = {i["id"]: i for i in items}
    assert by_id["hw-french"]["color"] == "#4EC2EE"
    assert by_id["hw-french"]["subject"] == "FRANCAIS"
    # A parent's display_name override is what the kiosk should show.
    assert by_id["hw-maths"]["subject"] == "Maths"


def test_homework_can_be_filtered_to_outstanding_work(client, seeded):
    items = client.get("/homework", params={"include_done": False}).json()
    assert [i["id"] for i in items] == ["hw-french"]


def test_homework_can_be_filtered_by_due_date(client, seeded):
    assert client.get("/homework", params={"due_from": "2026-09-15"}).json() == []
    assert len(client.get("/homework", params={"due_to": "2026-09-14"}).json()) == 2


def test_ticking_reports_queued_when_upstream_is_unreachable(client, seeded, db):
    body = client.post("/homework/hw-french/completion", json={"done": True}).json()

    assert body["homework"]["done"] is True
    # The tick counts locally even though it has not landed upstream yet.
    assert body["pushed_upstream"] is False
    assert body["homework"]["pending_sync"] is True
    assert db.get(Homework, "hw-french").push_pending is True


def test_ticking_an_unknown_item_is_a_404(client, seeded):
    assert client.post("/homework/nope/completion", json={"done": True}).status_code == 404


def test_admin_can_recolour_a_subject(client, seeded):
    body = client.patch("/admin/subjects/1", json={"color": "#ABCDEF"}).json()
    assert body["color"] == "#ABCDEF"
    assert client.get("/homework").json()[0]["color"] == "#ABCDEF"


def test_admin_rejects_a_colour_that_is_not_a_hex_code(client, seeded):
    assert client.patch("/admin/subjects/1", json={"color": "blue"}).status_code == 422


def test_activating_a_school_year_retires_the_others(client, seeded, db):
    db.add(SchoolYear(id=2, label="2027-2028", starts_on=DUE, ends_on=DUE, is_active=False))
    db.commit()

    client.patch("/admin/school-years/2", json={"is_active": True})

    assert db.get(SchoolYear, 1).is_active is False
    assert db.get(SchoolYear, 2).is_active is True


def test_timetable_carries_the_same_subject_colour_as_homework(client, seeded, db):
    db.add(
        Lesson(
            id="lesson-french",
            child_id="child1",
            subject_id=1,
            day=DUE,
            start=naive(2026, 9, 14, 8, 0),
            end=naive(2026, 9, 14, 9, 0),
            room="B12",
            teacher="Mme Durand",
            canceled=False,
        )
    )
    db.commit()

    items = client.get("/timetable", params={"child_id": "child1"}).json()
    assert len(items) == 1
    assert items[0]["subject"] == "FRANCAIS"
    assert items[0]["color"] == "#4EC2EE"  # same palette as GET /homework
    assert items[0]["room"] == "B12"
    assert items[0]["canceled"] is False


def test_timetable_has_no_completion_field(client, seeded, db):
    db.add(
        Lesson(
            id="lesson-french",
            child_id="child1",
            subject_id=1,
            day=DUE,
            start=naive(2026, 9, 14, 8, 0),
            end=naive(2026, 9, 14, 9, 0),
        )
    )
    db.commit()

    item = client.get("/timetable").json()[0]
    assert "done" not in item
    assert "pending_sync" not in item


def test_timetable_can_be_filtered_by_date(client, seeded, db):
    db.add(
        Lesson(
            id="lesson-out-of-range",
            child_id="child1",
            subject_id=1,
            day=date(2026, 9, 20),
            start=naive(2026, 9, 20, 8, 0),
            end=naive(2026, 9, 20, 9, 0),
        )
    )
    db.commit()

    assert client.get("/timetable", params={"date_to": "2026-09-14"}).json() == []
    assert len(client.get("/timetable", params={"date_from": "2026-09-20"}).json()) == 1


def test_grades_carry_the_same_subject_colour_as_homework(client, seeded, db):
    db.add(
        Grade(
            id="grade-french",
            child_id="child1",
            subject_id=1,
            grade_value=18,
            out_of=20,
            date=DUE,
            comment="Bon travail",
        )
    )
    db.commit()

    items = client.get("/grades", params={"child_id": "child1"}).json()
    assert len(items) == 1
    assert items[0]["subject"] == "FRANCAIS"
    assert items[0]["color"] == "#4EC2EE"  # same palette as GET /homework
    assert items[0]["grade_value"] == 18
    assert items[0]["out_of"] == 20
    assert items[0]["comment"] == "Bon travail"


def test_grades_have_no_completion_field(client, seeded, db):
    db.add(
        Grade(id="grade-french", child_id="child1", subject_id=1, grade_value=18, out_of=20, date=DUE)
    )
    db.commit()

    item = client.get("/grades").json()[0]
    assert "done" not in item
    assert "pending_sync" not in item


def test_grades_can_be_filtered_by_child(client, seeded, db):
    db.add(
        Grade(id="grade-french", child_id="child1", subject_id=1, grade_value=18, out_of=20, date=DUE)
    )
    db.add(
        Grade(id="grade-other-child", child_id="child2", subject_id=1, grade_value=12, out_of=20, date=DUE)
    )
    db.commit()

    assert len(client.get("/grades", params={"child_id": "child1"}).json()) == 1
    assert len(client.get("/grades").json()) == 2


def test_homework_exposes_links_defaulting_to_empty(client, seeded, db):
    db.get(Homework, "hw-french").links = ["https://www.youtube.com/watch?v=abc"]
    db.commit()
    body = {h["id"]: h for h in client.get("/homework", params={"include_done": True}).json()}
    assert body["hw-french"]["links"] == ["https://www.youtube.com/watch?v=abc"]
    assert body["hw-maths"]["links"] == []


def test_memory_is_cheap_and_reports_its_own_figure(client):
    # An int in the container (Linux /proc), None elsewhere — ADR-0054.
    body = client.get("/memory").json()
    assert set(body) == {"memory_mib"}
    assert body["memory_mib"] is None or body["memory_mib"] > 0


def test_disk_names_each_database_file(client):
    body = client.get("/disk").json()  # what the backend writes down a few times a day (ADR-0086)
    assert set(body) == {"databases", "files_bytes", "program_bytes"}
