"""Scanned documents on the kiosk: a child accepts or corrects a proposed subject (ADR-0032).

The backend talks to the classify container over HTTP and never reads the scans folder
itself. What was proposed and what was filed live in the classify container; the one thing
kept here is the record that a document's coin was paid.

A child is paid a coin for filing a document under a school course (ADR-0041, which reverses
ADR-0033's "no coins"). The classify container only says what a folder *is*; whether that is
worth a coin is decided here, so removing or replacing that module never leaves a coin rule
behind in it. Nothing is paid for a delete, for a folder that is not a course, or for
anything a parent does in Admin — that path goes to the module directly and never touches this.
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import quote

import httpx
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import CoinTransaction, DocumentFilingAward
from app.services.coins import get_balance, get_todays_earned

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
    # A few words of the subject's own vocabulary found in the text, to tell the child what
    # the sheet is about. Empty for paperwork and for scans that predate the feature.
    hints: list[str]


@dataclass
class FolderInfo:
    name: str
    # The built-in subject the folder holds ("Allemand" for `deutsch-plank`), or None. Neutral
    # on purpose: it names a subject, not a colour and not a coin.
    subject: str | None


@dataclass
class DocumentsView:
    # Every subject a document may be filed under: the fixed list the module allows.
    subjects: list[str]
    # The same names with what each one holds; empty from a module that does not say.
    folders: list[FolderInfo]
    items: list[DocumentItem]


@dataclass
class FiledDocument:
    subject: str
    accepted_proposal: bool
    # Whether the folder it went into is a school course. Missing means "no": a module that
    # does not say never earns anyone a coin.
    course: bool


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
        hints=[str(word) for word in raw.get("hints", [])],
    )


def _to_folder(raw: dict) -> FolderInfo:
    return FolderInfo(name=raw["name"], subject=raw.get("subject"))


def list_documents(child_id: str) -> DocumentsView:
    """The child's own pending documents, newest first, and the subjects they may choose from."""
    try:
        raws = _get("/documents", {"child_id": child_id})
        answer = _get("/subjects", {"child_id": child_id})
        return DocumentsView(
            subjects=list(answer["subjects"]),
            folders=[_to_folder(f) for f in answer.get("folders", [])],
            items=[_to_item(r) for r in raws],
        )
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
            subject=data["filed_subject"],
            accepted_proposal=bool(data["accepted_proposal"]),
            course=data.get("course") is True,
        )
    except (KeyError, TypeError) as exc:
        raise ProviderUnavailableError(f"unexpected answer: {exc}") from exc


def award_filing_coin(
    db: Session, child_id: str, doc_id: str, filed: FiledDocument
) -> tuple[int, int, int, int]:
    """Pay the coin for a document that has just been filed, if it earns one.

    Returns (coins_awarded, balance, coins_gained_today, coins_lost_today) — the balance
    always, so the kiosk can show the true total whether or not a coin was paid.

    The coin is paid once per document: the award row's primary key is the document id, and
    the row and the ledger entry are committed together. A failure here is logged and costs
    the child the coin rather than the filing — the document has already moved, and a
    kiosk error would show a child a document that is no longer there.
    """
    coins = settings.document_filing_coins
    paid = 0
    if filed.course and coins > 0:
        db.add(DocumentFilingAward(
            id=doc_id, child_id=child_id, folder=filed.subject, coins_awarded=coins,
        ))
        db.add(CoinTransaction(
            child_id=child_id, task_occurrence_id=None, amount=coins, reason="document_filing",
        ))
        try:
            db.commit()
            paid = coins
        except IntegrityError:
            db.rollback()  # already paid for this document
        except SQLAlchemyError:
            db.rollback()
            logger.exception("Could not record the coin for filed document %s", doc_id)
    return paid, get_balance(db, child_id), *get_todays_earned(db, child_id)
