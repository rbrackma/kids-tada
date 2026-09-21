"""GET/POST /children/{id}/documents — degrading behaviour and error passthrough (ADR-0032).

Mirrors the timetable's degrading policy (ADR-0026): no module configured, or one that
is unreachable, must never surface as an error to the kiosk while it is only *reading*.
"""

from datetime import datetime, timedelta, timezone

import pytest

from app.core.config import ChildConfig, settings
from app.services.documents import (
    DocumentItem,
    DocumentRefusedError,
    DocumentsView,
    FiledDocument,
    ProviderUnavailableError,
)


@pytest.fixture(autouse=True)
def child(monkeypatch):
    monkeypatch.setattr(
        settings,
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
    )


class TestListing:
    def test_no_module_configured_is_simply_disabled(self, client, monkeypatch):
        monkeypatch.setattr(settings, "documents_provider_url", "")

        body = client.get("/children/child1/documents").json()

        assert body == {"enabled": False, "available": False, "subjects": [], "items": []}

    def test_an_unknown_child_is_a_404(self, client, enabled):
        assert client.get("/children/nobody/documents").status_code == 404

    def test_the_childs_documents_are_returned(self, client, enabled, monkeypatch):
        monkeypatch.setattr(
            "app.api.documents.list_documents",
            lambda child_id: DocumentsView(
                subjects=["Mathématiques", "SVT", "Autre"], items=[item()]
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
        assert doc["scanned_at"].startswith("2026-09-20T12:09:11")

    def test_the_request_is_scoped_to_the_childs_own_id(self, client, enabled, monkeypatch):
        seen = []
        monkeypatch.setattr(
            "app.api.documents.list_documents",
            lambda child_id: seen.append(child_id) or DocumentsView(subjects=[], items=[]),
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
        assert response.json() == {"enabled": True, "available": False, "subjects": [], "items": []}


class TestFiling:
    def post(self, client, subject="Mathématiques", doc_id="abc123", child="child1"):
        return client.post(f"/children/{child}/documents/{doc_id}/file", json={"subject": subject})

    def test_accepting_files_the_document(self, client, enabled, monkeypatch):
        seen = []
        monkeypatch.setattr(
            "app.api.documents.file_document",
            lambda child_id, doc_id, subject: (
                seen.append((child_id, doc_id, subject))
                or FiledDocument(subject=subject, accepted_proposal=True)
            ),
        )

        response = self.post(client)

        assert response.status_code == 200
        assert response.json() == {"subject": "Mathématiques", "accepted_proposal": True}
        assert seen == [("child1", "abc123", "Mathématiques")]

    def test_a_correction_reports_it_was_not_the_proposal(self, client, enabled, monkeypatch):
        monkeypatch.setattr(
            "app.api.documents.file_document",
            lambda child_id, doc_id, subject: FiledDocument(
                subject=subject, accepted_proposal=False
            ),
        )

        assert self.post(client, subject="SVT").json() == {
            "subject": "SVT",
            "accepted_proposal": False,
        }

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
