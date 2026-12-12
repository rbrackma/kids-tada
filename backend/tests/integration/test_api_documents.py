"""GET/POST /children/{id}/documents — degrading behaviour and error passthrough (ADR-0032).

Mirrors the timetable's degrading policy (ADR-0026): no module configured, or one that
is unreachable, must never surface as an error to the kiosk while it is only *reading*.
Filing a document into a school course pays a coin (ADR-0041) — see TestFilingCoins.
"""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401 — register models on Base before create_all
from app.core.config import ChildConfig, settings
from app.db.session import Base, get_db
from app.main import app
from app.models import CoinTransaction, DocumentFilingAward
from app.services.documents import (
    DocumentItem,
    DocumentRefusedError,
    DocumentsView,
    FiledDocument,
    FolderInfo,
    ProviderUnavailableError,
)


@pytest.fixture(autouse=True)
def ledger():
    """A private in-memory database, so filing (which can pay a coin) never touches a real one."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine)

    def override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    yield session_factory
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture(autouse=True)
def child(monkeypatch):
    monkeypatch.setitem(
        settings.__pydantic_private__,
        "_children",
        [
            ChildConfig(
                id="child1",
                name="Lina",
                task_list_prefix="Lina - ",
                color="#f6bf26",
                credentials_file="c.json",
                token_file="t.json",
            )
        ],
    )


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setattr(settings, "documents_provider_url", "http://classify:8002")


def item(id_="abc123", subject="Mathématiques"):
    return DocumentItem(
        id=id_,
        scanned_at=datetime(2026, 9, 20, 12, 9, 11, tzinfo=timezone(timedelta(hours=2))),
        proposal_subject=subject,
        confidence=0.75,
        alternatives=["Physique-Chimie"],
        doc_type="Contrôle",
        hints=["équation", "triangle"],
    )


class TestListing:
    def test_no_module_configured_is_simply_disabled(self, client, monkeypatch):
        monkeypatch.setattr(settings, "documents_provider_url", "")

        body = client.get("/children/child1/documents").json()

        assert body == {
            "enabled": False, "available": False, "subjects": [], "folders": [], "items": [],
        }

    def test_an_unknown_child_is_a_404(self, client, enabled):
        assert client.get("/children/nobody/documents").status_code == 404

    def test_the_childs_documents_are_returned(self, client, enabled, monkeypatch):
        monkeypatch.setattr(
            "app.api.documents.list_documents",
            lambda child_id: DocumentsView(
                subjects=["Mathématiques", "SVT", "Autre"],
                folders=[
                    FolderInfo("Mathématiques", "Mathématiques"),
                    FolderInfo("SVT", "SVT"),
                    FolderInfo("Autre", None),
                ],
                items=[item()],
            ),
        )

        body = client.get("/children/child1/documents").json()

        assert body["enabled"] is True and body["available"] is True
        assert body["subjects"] == ["Mathématiques", "SVT", "Autre"]
        (doc,) = body["items"]
        assert doc["id"] == "abc123"
        assert doc["proposal_subject"] == "Mathématiques"
        assert doc["alternatives"] == ["Physique-Chimie"]
        assert doc["doc_type"] == "Contrôle"
        assert doc["hints"] == ["équation", "triangle"]
        assert doc["scanned_at"].startswith("2026-09-20T12:09:11")
        assert body["folders"] == [
            {"name": "Mathématiques", "subject": "Mathématiques"},
            {"name": "SVT", "subject": "SVT"},
            {"name": "Autre", "subject": None},
        ]

    def test_the_request_is_scoped_to_the_childs_own_id(self, client, enabled, monkeypatch):
        seen = []
        monkeypatch.setattr(
            "app.api.documents.list_documents",
            lambda child_id: seen.append(child_id) or DocumentsView(subjects=[], folders=[], items=[]),
        )

        client.get("/children/child1/documents")

        assert seen == ["child1"]

    def test_an_unreachable_module_is_available_false_not_an_error(
        self, client, enabled, monkeypatch
    ):
        def down(child_id):
            raise ProviderUnavailableError("refused")

        monkeypatch.setattr("app.api.documents.list_documents", down)

        response = client.get("/children/child1/documents")

        assert response.status_code == 200
        assert response.json() == {
            "enabled": True, "available": False, "subjects": [], "folders": [], "items": [],
        }


class TestFiling:
    def post(self, client, subject="Mathématiques", doc_id="abc123", child="child1"):
        return client.post(f"/children/{child}/documents/{doc_id}/file", json={"subject": subject})

    def test_accepting_files_the_document(self, client, enabled, monkeypatch):
        seen = []
        monkeypatch.setattr(
            "app.api.documents.file_document",
            lambda child_id, doc_id, subject: (
                seen.append((child_id, doc_id, subject))
                or FiledDocument(subject=subject, accepted_proposal=True, course=False)
            ),
        )

        response = self.post(client)

        assert response.status_code == 200
        body = response.json()
        assert (body["subject"], body["accepted_proposal"]) == ("Mathématiques", True)
        assert seen == [("child1", "abc123", "Mathématiques")]

    def test_a_correction_reports_it_was_not_the_proposal(self, client, enabled, monkeypatch):
        monkeypatch.setattr(
            "app.api.documents.file_document",
            lambda child_id, doc_id, subject: FiledDocument(
                subject=subject, accepted_proposal=False, course=False
            ),
        )

        body = self.post(client, subject="SVT").json()

        assert (body["subject"], body["accepted_proposal"]) == ("SVT", False)

    def test_an_unknown_child_is_a_404_and_the_module_is_never_called(
        self, client, enabled, monkeypatch
    ):
        monkeypatch.setattr(
            "app.api.documents.file_document",
            lambda *a: pytest.fail("must not reach the module for an unknown child"),
        )

        assert self.post(client, child="nobody").status_code == 404

    def test_disabled_documents_cannot_be_filed(self, client, monkeypatch):
        monkeypatch.setattr(settings, "documents_provider_url", "")

        assert self.post(client).status_code == 404

    @pytest.mark.parametrize(
        "status,detail",
        [
            (403, "This document belongs to someone else"),
            (404, "No such document"),
            (409, "Already filed"),
            (410, "The file is no longer in the folder"),
            (422, "Not a subject a document can be filed under"),
        ],
    )
    def test_the_modules_refusals_reach_the_kiosk_with_their_own_status(
        self, client, enabled, monkeypatch, status, detail
    ):
        def refuse(*args):
            raise DocumentRefusedError(status, detail)

        monkeypatch.setattr("app.api.documents.file_document", refuse)

        response = self.post(client)

        assert response.status_code == status
        assert response.json()["detail"] == detail

    def test_an_unreachable_module_is_a_503_so_the_kiosk_can_keep_the_document(
        self, client, enabled, monkeypatch
    ):
        def down(*args):
            raise ProviderUnavailableError("refused")

        monkeypatch.setattr("app.api.documents.file_document", down)

        assert self.post(client).status_code == 503

    def test_a_request_without_a_subject_is_rejected(self, client, enabled):
        assert client.post("/children/child1/documents/abc123/file", json={}).status_code == 422


class TestTrashing:
    def post(self, client, doc_id="abc123", child="child1"):
        return client.post(f"/children/{child}/documents/{doc_id}/trash")

    def test_a_childs_delete_is_passed_to_the_module_with_their_own_id(
        self, client, enabled, monkeypatch
    ):
        seen = []
        monkeypatch.setattr(
            "app.api.documents.trash_document",
            lambda child_id, doc_id: seen.append((child_id, doc_id)),
        )

        response = self.post(client)

        assert response.status_code == 200
        assert response.json() == {"id": "abc123"}
        assert seen == [("child1", "abc123")]

    def test_an_unknown_child_is_a_404_and_the_module_is_never_called(
        self, client, enabled, monkeypatch
    ):
        monkeypatch.setattr(
            "app.api.documents.trash_document",
            lambda *args: pytest.fail("the module must not be called for an unknown child"),
        )

        assert self.post(client, child="nobody").status_code == 404

    def test_disabled_documents_cannot_be_deleted(self, client, monkeypatch):
        monkeypatch.setattr(settings, "documents_provider_url", "")

        assert self.post(client).status_code == 404

    @pytest.mark.parametrize(
        "status,detail",
        [
            (403, "This document belongs to someone else"),
            (404, "No such document"),
            (409, "Already filed or deleted"),
            (410, "The file is no longer in the folder"),
        ],
    )
    def test_the_modules_refusals_reach_the_kiosk_with_their_own_status(
        self, client, enabled, monkeypatch, status, detail
    ):
        def refuse(*args):
            raise DocumentRefusedError(status, detail)

        monkeypatch.setattr("app.api.documents.trash_document", refuse)

        response = self.post(client)

        assert response.status_code == status
        assert response.json()["detail"] == detail

    def test_an_unreachable_module_is_a_503_so_the_kiosk_keeps_the_document(
        self, client, enabled, monkeypatch
    ):
        def down(*args):
            raise ProviderUnavailableError("refused")

        monkeypatch.setattr("app.api.documents.trash_document", down)

        assert self.post(client).status_code == 503


class TestFilingCoins:
    """A child is paid for filing a scan under a school course, and for nothing else (ADR-0041)."""

    def file(self, client, monkeypatch, *, course, doc_id="abc123", child="child1", subject="maths"):
        monkeypatch.setattr(
            "app.api.documents.file_document",
            lambda child_id, doc, folder: FiledDocument(
                subject=folder, accepted_proposal=True, course=course
            ),
        )
        return client.post(f"/children/{child}/documents/{doc_id}/file", json={"subject": subject})

    def ledger_rows(self, ledger):
        with ledger() as db:
            return [(r.child_id, r.amount, r.reason) for r in db.query(CoinTransaction).all()]

    def test_a_course_folder_pays_one_coin(self, client, enabled, monkeypatch, ledger):
        response = self.file(client, monkeypatch, course=True)

        assert response.status_code == 200
        assert response.json() == {
            "subject": "maths", "accepted_proposal": True,
            "coins_awarded": 1, "balance": 1, "coins_gained_today": 1, "coins_lost_today": 0,
        }
        assert self.ledger_rows(ledger) == [("child1", 1, "document_filing")]

    def test_a_folder_that_is_not_a_course_pays_nothing(self, client, enabled, monkeypatch, ledger):
        response = self.file(client, monkeypatch, course=False, subject="Autre")

        assert response.status_code == 200
        assert response.json()["coins_awarded"] == 0
        assert response.json()["balance"] == 0
        assert self.ledger_rows(ledger) == []

    def test_the_same_document_never_pays_twice(self, client, enabled, monkeypatch, ledger):
        first = self.file(client, monkeypatch, course=True)
        again = self.file(client, monkeypatch, course=True)  # e.g. put back in the folder, same name

        assert first.json()["coins_awarded"] == 1
        assert again.json()["coins_awarded"] == 0
        assert again.json()["balance"] == 1
        assert self.ledger_rows(ledger) == [("child1", 1, "document_filing")]

    def test_two_different_documents_pay_one_coin_each(self, client, enabled, monkeypatch, ledger):
        self.file(client, monkeypatch, course=True, doc_id="one")
        second = self.file(client, monkeypatch, course=True, doc_id="two")

        assert second.json()["balance"] == 2
        assert len(self.ledger_rows(ledger)) == 2

    def test_the_amount_is_configurable_and_zero_turns_it_off(
        self, client, enabled, monkeypatch, ledger
    ):
        monkeypatch.setattr(settings, "document_filing_coins", 3)
        assert self.file(client, monkeypatch, course=True, doc_id="one").json()["coins_awarded"] == 3

        monkeypatch.setattr(settings, "document_filing_coins", 0)
        off = self.file(client, monkeypatch, course=True, doc_id="two")

        assert off.status_code == 200
        assert off.json()["coins_awarded"] == 0
        assert self.ledger_rows(ledger) == [("child1", 3, "document_filing")]

    def test_a_module_that_does_not_say_whether_it_is_a_course_pays_nothing(
        self, client, enabled, monkeypatch, ledger
    ):
        """An older classify container answers without `course`: unknown must never mean paid."""
        monkeypatch.setattr(
            "app.services.documents._post",
            lambda path, payload: {
                "id": "abc123", "state": "filed", "filed_subject": "maths",
                "filed_path": "x/maths/a.pdf", "accepted_proposal": True,
            },
        )

        response = client.post("/children/child1/documents/abc123/file", json={"subject": "maths"})

        assert response.status_code == 200
        assert response.json()["coins_awarded"] == 0
        assert self.ledger_rows(ledger) == []

    def test_a_refused_filing_pays_nothing(self, client, enabled, monkeypatch, ledger):
        def refuse(*args):
            raise DocumentRefusedError(409, "Already filed")

        monkeypatch.setattr("app.api.documents.file_document", refuse)

        response = client.post("/children/child1/documents/abc123/file", json={"subject": "maths"})

        assert response.status_code == 409
        assert self.ledger_rows(ledger) == []

    def test_a_ledger_failure_costs_the_coin_not_the_filing(
        self, client, enabled, monkeypatch, ledger
    ):
        """The document has already moved: the child must not be shown an error for it."""
        from sqlalchemy.exc import OperationalError
        from sqlalchemy.orm import Session

        def fail(self):
            raise OperationalError("commit", {}, Exception("database is locked"))

        monkeypatch.setattr(Session, "commit", fail)

        response = self.file(client, monkeypatch, course=True)

        assert response.status_code == 200
        assert response.json()["coins_awarded"] == 0

    def test_one_childs_coin_is_only_theirs(self, client, enabled, monkeypatch, ledger):
        self.file(client, monkeypatch, course=True)

        with ledger() as db:
            assert [r.child_id for r in db.query(DocumentFilingAward).all()] == ["child1"]

    def test_deleting_a_scan_pays_nothing_and_leaves_no_trace_in_the_ledger(
        self, client, enabled, monkeypatch, ledger
    ):
        monkeypatch.setattr("app.api.documents.trash_document", lambda child_id, doc_id: None)

        response = client.post("/children/child1/documents/abc123/trash")

        assert response.status_code == 200
        assert response.json() == {"id": "abc123"}  # not even a balance field to suggest one
        assert self.ledger_rows(ledger) == []
        with ledger() as db:
            assert db.query(DocumentFilingAward).count() == 0

    def test_a_document_deleted_then_restored_can_still_be_filed_for_its_coin_once(
        self, client, enabled, monkeypatch, ledger
    ):
        monkeypatch.setattr("app.api.documents.trash_document", lambda child_id, doc_id: None)
        client.post("/children/child1/documents/abc123/trash")

        assert self.file(client, monkeypatch, course=True).json()["coins_awarded"] == 1

    def test_the_backend_has_no_way_for_admin_to_file_a_document(self):
        """Admin talks to the module directly; nothing here can pay for a filing done there.

        The only backend route that files is the kiosk's per-child one, and the only code that
        awards for it is `award_filing_coin`, which is called from that route alone.
        """
        routes = {
            (method.upper(), path)
            for path, operations in app.openapi()["paths"].items()
            if "document" in path
            for method in operations
        }

        assert routes == {
            ("GET", "/children/{child_id}/documents"),
            ("POST", "/children/{child_id}/documents/{doc_id}/file"),
            ("POST", "/children/{child_id}/documents/{doc_id}/trash"),
        }
