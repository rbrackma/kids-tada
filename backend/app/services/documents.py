"""Scanned documents on the kiosk: a child accepts or corrects a proposed subject (ADR-0032).

The backend talks to the classify container over HTTP and never reads the scans folder
itself. Like the timetable this holds no local state — what was proposed and what was
filed live in the classify container — and unlike homework it awards no coins: accepting
would otherwise be a way to farm them by blind-tapping, with nothing able to check the
filing was right.
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import quote

import httpx

from app.core.config import settings

logger = logging.getLogger("uvicorn.error")

# The kiosk is a touchscreen a child is standing in front of — better a fast
# "not available" than a spinner.
_TIMEOUT_SECONDS = 8.0


class ProviderUnavailableError(Exception):
    """The classify module could not be reached, or answered badly."""


class DocumentRefusedError(Exception):
    """The module understood the request and said no (not yours, already filed, ...).

    Carries the module's own status so the kiosk can tell "someone else already filed it"
    apart from "this subject is not allowed" — they need different words on screen.
    """

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


@dataclass
class DocumentItem:
    id: str
    scanned_at: datetime
    proposal_subject: str | None
    confidence: float
    # Runners-up, best first.
    alternatives: list[str]
    doc_type: str | None


@dataclass
class DocumentsView:
    # Every subject a document may be filed under: the fixed list the module allows.
    subjects: list[str]
    items: list[DocumentItem]


@dataclass
class FiledDocument:
    subject: str
    accepted_proposal: bool


def provider_enabled() -> bool:
    return bool(settings.documents_provider_url)


def _url(path: str) -> str:
    return f"{settings.documents_provider_url.rstrip('/')}{path}"


def _get(path: str, params: dict | None = None):
    try:
        response = httpx.get(_url(path), params=params or {}, timeout=_TIMEOUT_SECONDS)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ProviderUnavailableError(str(exc)) from exc


def _post(path: str, payload: dict):
    try:
        response = httpx.post(_url(path), json=payload, timeout=_TIMEOUT_SECONDS)
    except httpx.HTTPError as exc:
        raise ProviderUnavailableError(str(exc)) from exc

    if 400 <= response.status_code < 500:
        # The module's own refusal, passed on as such. Anything else (5xx, or a body that
        # is not what we expect) means the module is unwell, not that the child erred.
        try:
            detail = response.json().get("detail", "")
        except (ValueError, AttributeError):
            detail = ""
        raise DocumentRefusedError(response.status_code, str(detail))
    try:
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ProviderUnavailableError(str(exc)) from exc


def _to_item(raw: dict) -> DocumentItem:
    proposal = raw["proposal"]
    return DocumentItem(
        id=raw["id"],
        scanned_at=datetime.fromisoformat(raw["scanned_at"]),
        proposal_subject=proposal["subject"],
        confidence=proposal["confidence"],
        alternatives=list(proposal["alternatives"]),
        doc_type=raw.get("doc_type"),
    )


def list_documents(child_id: str) -> DocumentsView:
    """The child's own pending documents, newest first, and the subjects they may choose from."""
    try:
        raws = _get("/documents", {"child_id": child_id})
        subjects = _get("/subjects", {"child_id": child_id})["subjects"]
        return DocumentsView(subjects=list(subjects), items=[_to_item(r) for r in raws])
    except (KeyError, TypeError, ValueError) as exc:
        # A module that answers, but not in the shape agreed, is unavailable to us.
        raise ProviderUnavailableError(f"unexpected answer: {exc}") from exc


def trash_document(child_id: str, doc_id: str) -> None:
    """Delete one of the child's own waiting documents: the module moves it to its trash.

    Quoted like filing, for the same reason. The module refuses a document that is not this
    child's or is no longer waiting, and those refusals are passed on (ADR-0040).
    """
    _post(f"/documents/{quote(doc_id, safe='')}/trash", {"child_id": child_id})


def file_document(child_id: str, doc_id: str, subject: str) -> FiledDocument:
    """File one of the child's documents under `subject`.

    The document id comes from the kiosk's URL, so it is quoted before it goes into the
    module's: an id like `../subjects` must stay one path segment, not become another
    endpoint.
    """
    try:
        data = _post(
            f"/documents/{quote(doc_id, safe='')}/file",
            {"child_id": child_id, "subject": subject},
        )
        return FiledDocument(
            subject=data["filed_subject"], accepted_proposal=bool(data["accepted_proposal"])
        )
    except (KeyError, TypeError) as exc:
        raise ProviderUnavailableError(f"unexpected answer: {exc}") from exc
