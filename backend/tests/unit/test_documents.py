"""Documents on the kiosk: talking to the classify module (ADR-0032).

Only the HTTP boundary is faked; the mapping, the refusal passthrough and the URL
quoting are the real code.
"""

from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.core.config import settings
from app.services import documents as documents_service
from app.services.documents import (
    DocumentRefusedError,
    ProviderUnavailableError,
    file_document,
    list_documents,
    provider_enabled,
    trash_document,
)

PARIS = timezone(timedelta(hours=2))


@pytest.fixture(autouse=True)
def config(monkeypatch):
    monkeypatch.setattr(settings, "documents_provider_url", "http://classify:8002")


def raw_document(id_="abc123", subject="Mathématiques", alternatives=None, doc_type="Contrôle"):
    return {
        "id": id_,
        "filename": "2026-09-20_12-09-11.pdf",
        "scanned_at": "2026-09-20T12:09:11+02:00",
        "child_id": "child1",
        "status": "ready",
        "proposal": {
            "subject": subject,
            "confidence": 0.75,
            "alternatives": alternatives if alternatives is not None else ["Physique-Chimie"],
        },
        "doc_type": doc_type,
        "reasons": None,
    }


def response(status: int, body, method: str = "GET") -> httpx.Response:
    return httpx.Response(status, json=body, request=httpx.Request(method, "http://classify:8002"))


class Module:
    """A stand-in classify module: records what was asked, answers what it is told to."""

    def __init__(self, monkeypatch):
        self.calls = []
        self.documents = []
        self.subjects = ["Mathématiques", "SVT", "Autre"]
        self.post_response = response(
            200, {"filed_subject": "Mathématiques", "accepted_proposal": True}, "POST"
        )
        monkeypatch.setattr(httpx, "get", self._get)
        monkeypatch.setattr(httpx, "post", self._post)

    def _get(self, url, params=None, timeout=None):
        self.calls.append(("GET", url, params))
        if url.endswith("/subjects"):
            return response(200, {"subjects": self.subjects})
        return response(200, self.documents)

    def _post(self, url, json=None, timeout=None):
        self.calls.append(("POST", url, json))
        return self.post_response


@pytest.fixture
def module(monkeypatch):
    return Module(monkeypatch)


def test_disabled_without_a_url(monkeypatch):
    monkeypatch.setattr(settings, "documents_provider_url", "")
    assert provider_enabled() is False


class TestListing:
    def test_a_childs_documents_and_the_subjects_they_may_choose_from(self, module):
        module.documents = [raw_document()]

        view = list_documents("child1")

        assert view.subjects == ["Mathématiques", "SVT", "Autre"]
        (item,) = view.items
        assert item.id == "abc123"
        assert item.proposal_subject == "Mathématiques"
        assert item.alternatives == ["Physique-Chimie"]
        assert item.doc_type == "Contrôle"
        assert item.scanned_at == datetime(2026, 9, 20, 12, 9, 11, tzinfo=PARIS)

    def test_only_this_childs_documents_are_requested(self, module):
        list_documents("child1")

        assert ("GET", "http://classify:8002/documents", {"child_id": "child1"}) in module.calls

    def test_the_subjects_asked_for_are_this_childs_own(self, module):
        # With course folders on, the module answers per child: their folders, not one list.
        list_documents("child1")

        assert ("GET", "http://classify:8002/subjects", {"child_id": "child1"}) in module.calls

    def test_a_document_with_no_proposal_is_still_listed_so_the_child_can_choose(self, module):
        module.documents = [raw_document(subject=None, alternatives=[], doc_type=None)]

        (item,) = list_documents("child1").items

        assert item.proposal_subject is None and item.alternatives == []

    def test_an_unreachable_module_is_unavailable(self, monkeypatch):
        def down(*args, **kwargs):
            raise httpx.ConnectError("refused")

        monkeypatch.setattr(httpx, "get", down)

        with pytest.raises(ProviderUnavailableError):
            list_documents("child1")

    def test_a_module_answering_with_a_server_error_is_unavailable(self, monkeypatch):
        monkeypatch.setattr(httpx, "get", lambda *a, **k: response(500, {"detail": "boom"}))

        with pytest.raises(ProviderUnavailableError):
            list_documents("child1")

    def test_an_answer_in_the_wrong_shape_is_unavailable_not_a_crash(self, module):
        module.documents = [{"id": "x"}]  # no proposal, no date

        with pytest.raises(ProviderUnavailableError):
            list_documents("child1")


class TestFiling:
    def test_the_childs_choice_is_sent_and_the_outcome_returned(self, module):
        module.post_response = response(
            200, {"filed_subject": "SVT", "accepted_proposal": False}, "POST"
        )

        filed = file_document("child1", "abc123", "SVT")

        assert (filed.subject, filed.accepted_proposal) == ("SVT", False)
        assert (
            "POST",
            "http://classify:8002/documents/abc123/file",
            {
                "child_id": "child1",
                "subject": "SVT",
            },
        ) in module.calls

    def test_the_document_id_cannot_climb_out_of_its_path_segment(self, module):
        file_document("child1", "../subjects", "SVT")

        ((_, url, _),) = [c for c in module.calls if c[0] == "POST"]
        assert url == "http://classify:8002/documents/..%2Fsubjects/file"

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
    def test_the_modules_refusals_are_passed_on_with_their_own_status(self, module, status, detail):
        module.post_response = response(status, {"detail": detail}, "POST")

        with pytest.raises(DocumentRefusedError) as raised:
            file_document("child1", "abc123", "SVT")

        assert raised.value.status_code == status and raised.value.detail == detail

    def test_a_server_error_is_unavailable_not_a_refusal(self, module):
        module.post_response = response(500, {"detail": "boom"}, "POST")

        with pytest.raises(ProviderUnavailableError):
            file_document("child1", "abc123", "SVT")

    def test_an_unreachable_module_is_unavailable(self, monkeypatch):
        def down(*args, **kwargs):
            raise httpx.ConnectError("refused")

        monkeypatch.setattr(httpx, "post", down)

        with pytest.raises(ProviderUnavailableError):
            file_document("child1", "abc123", "SVT")

    def test_a_success_in_the_wrong_shape_is_unavailable(self, module):
        module.post_response = response(200, {"unexpected": True}, "POST")

        with pytest.raises(ProviderUnavailableError):
            file_document("child1", "abc123", "SVT")


def test_the_module_url_may_have_a_trailing_slash(monkeypatch):
    monkeypatch.setattr(settings, "documents_provider_url", "http://classify:8002/")

    assert documents_service._url("/subjects") == "http://classify:8002/subjects"


class TestTrashing:
    def test_the_childs_id_is_sent_to_the_modules_trash_endpoint(self, module):
        module.post_response = response(200, {"id": "abc123", "state": "trashed"}, "POST")

        trash_document("child1", "abc123")

        assert (
            "POST",
            "http://classify:8002/documents/abc123/trash",
            {"child_id": "child1"},
        ) in module.calls

    def test_the_document_id_cannot_climb_out_of_its_path_segment(self, module):
        trash_document("child1", "../subjects")

        ((_, url, _),) = [c for c in module.calls if c[0] == "POST"]
        assert url == "http://classify:8002/documents/..%2Fsubjects/trash"

    @pytest.mark.parametrize(
        "status,detail",
        [
            (403, "This document belongs to someone else"),
            (404, "No such document"),
            (409, "Already filed or deleted"),
            (410, "The file is no longer in the folder"),
        ],
    )
    def test_the_modules_refusals_are_passed_on_with_their_own_status(self, module, status, detail):
        module.post_response = response(status, {"detail": detail}, "POST")

        with pytest.raises(DocumentRefusedError) as raised:
            trash_document("child1", "abc123")

        assert raised.value.status_code == status and raised.value.detail == detail

    def test_a_server_error_is_unavailable_not_a_refusal(self, module):
        module.post_response = response(500, {"detail": "boom"}, "POST")

        with pytest.raises(ProviderUnavailableError):
            trash_document("child1", "abc123")

    def test_an_unreachable_module_is_unavailable(self, monkeypatch):
        def down(*args, **kwargs):
            raise httpx.ConnectError("refused")

        monkeypatch.setattr(httpx, "post", down)

        with pytest.raises(ProviderUnavailableError):
            trash_document("child1", "abc123")
