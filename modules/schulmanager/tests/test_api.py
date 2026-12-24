"""Contract tests: the same shapes the kiosk reads from the Pronote module."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.db.session import get_db
from app.models import Homework, SchoolYear, Subject

DUE = date(2026, 9, 14)


@pytest.fixture
def client(db):
    from app import main

    main.app.dependency_overrides[get_db] = lambda: db
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()


@pytest.fixture
def seeded(db):
    db.add(SchoolYear(id=1, label="2026-2027", starts_on=DUE, ends_on=DUE, is_active=True))
    db.add(
        Subject(id=1, school_year_id=1, name="Mathematik", display_name="Mathe", color="#4285f4")
    )
    db.add(
        Homework(
            id="hw-1",
            child_id="child1",
            school_year_id=1,
            subject_id=1,
            description="S. 42 Nr. 3",
            due_date=DUE,
            done=False,
        )
    )
    db.commit()


def test_the_provider_describes_itself(client):
    body = client.get("/provider").json()
    assert body["provider"] == "schulmanager"
    assert {"read_homework", "write_completion", "read_timetable", "read_grades"} <= set(
        body["capabilities"]
    )


def test_homework_has_the_contract_shape(client, seeded):
    [item] = client.get("/homework", params={"child_id": "child1"}).json()
    assert item == {
        "id": "hw-1",
        "child_id": "child1",
        "subject": "Mathe",
        "color": "#4285f4",
        "description": "S. 42 Nr. 3",
        "links": [],
        "due_date": "2026-09-14",
        "done": False,
        "pending_sync": False,
        "school_year": "2026-2027",
    }


def test_a_completion_is_kept_locally_and_never_left_pending(client, seeded, db):
    body = client.post("/homework/hw-1/completion", json={"done": True}).json()

    assert body["pushed_upstream"] is True
    assert body["homework"]["done"] is True
    assert body["homework"]["pending_sync"] is False
    assert db.get(Homework, "hw-1").completed_at is not None

    body = client.post("/homework/hw-1/completion", json={"done": False}).json()
    assert body["homework"]["done"] is False


def test_an_unknown_homework_is_a_404(client, seeded):
    assert client.post("/homework/nope/completion", json={"done": True}).status_code == 404


def test_admin_status_reports_nothing_pending(client, seeded, monkeypatch, child):
    from app.services import logins

    monkeypatch.setattr(logins, "children", lambda _db: [child])
    [status] = client.get("/admin/status").json()
    assert status["child_id"] == "child1"
    assert status["pending_sync"] == 0
    assert status["homework_total"] == 1


def test_health_names_the_provider(client):
    assert client.get("/health").json()["provider"] == "schulmanager"


def test_disk_names_each_database_file(client):
    body = client.get("/disk").json()  # what the backend writes down a few times a day (ADR-0086)
    assert set(body) == {"databases", "files_bytes", "program_bytes"}
