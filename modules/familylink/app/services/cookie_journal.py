"""A journal of each Google session the module holds (ADR-0052, "How long a session lives").

The cookie kept dying after a while and nobody could say after how long, or why. This
writes down, per pasted session: when it started, which cookies it had (names only),
every validity check and every refresh with Google's answer, and when and how it ended.
Admin shows it (GET /admin/sessions), so the next fix is chosen from facts:

- refreshes "refused" from the first one → the session is bound to the PC it came from
  (Chrome/Edge "device-bound" sessions): export from Firefox instead;
- refreshes fine, then a check fails → something else ended it (the same Google account
  signing out on the PC, a password change, Google's own limit);
- no ``__Secure-1PSIDTS`` in the names → that export can't be refreshed at all;
- refreshes that renew only ``SIDCC`` cookies, never ``__Secure-1PSIDTS`` → Google won't
  extend this copy (a session tied to the PC's browser): it dies when its PSIDTS runs out,
  about 2 h after the paste on the NAS (December 2026). Google even keeps answering the
  refresh after the session is dead, so "rotated" alone proves nothing.

Writes never raise: a journal problem must not stop a grant or a check.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session

from app.models import CookieEvent, CookieSession
from app.services.familylink_client import FamilyLinkAuthError, load_cookies

logger = logging.getLogger("uvicorn.error")

KEEP_DAYS = 90
# The cookies Google's refresh renews; without them a session can't be kept alive.
REFRESHABLE = ("__Secure-1PSIDTS", "__Secure-3PSIDTS")


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def cookie_names(cookie_file: Path) -> str:
    try:
        return ",".join(sorted(load_cookies(cookie_file)))
    except (OSError, FamilyLinkAuthError):
        return ""


def current(db: Session) -> CookieSession | None:
    return (
        db.query(CookieSession).filter(CookieSession.ended_at.is_(None))
        .order_by(CookieSession.id.desc()).first()
    )


def _event(db: Session, session: CookieSession, kind: str, detail: str = "", now: datetime | None = None) -> None:
    db.add(CookieEvent(session_id=session.id, at=now or _now(), kind=kind, detail=detail))


def _end(db: Session, session: CookieSession, reason: str, now: datetime) -> None:
    session.ended_at = now
    session.end_reason = reason


def start(db: Session, cookie_file: Path, source: str, now: datetime | None = None,
          started_at: datetime | None = None) -> CookieSession:
    """A new session: a paste (the open one, if any, ends as "replaced")."""
    now = now or _now()
    open_session = current(db)
    if open_session is not None:
        _end(db, open_session, "replaced", now)
    names = cookie_names(cookie_file)
    session = CookieSession(started_at=started_at or now, source=source, cookie_names=names)
    db.add(session)
    db.flush()
    missing = [n for n in REFRESHABLE if n not in names.split(",")]
    _event(db, session, "pasted", f"missing {', '.join(missing)}" if missing else "", now)
    db.query(CookieEvent).filter(CookieEvent.at < now - timedelta(days=KEEP_DAYS)).delete()
    db.commit()
    return session


def ensure_started(db: Session, cookie_file: Path, pasted_at: datetime | None) -> None:
    """At startup: a cookie file with no open session (older module, or a restart after the
    session ended and nobody pasted) gets one, so its life is followed from now on."""
    if not cookie_file.exists() or current(db) is not None:
        return
    start(db, cookie_file, "found", started_at=pasted_at)


def checked(db: Session, valid: bool | None, detail: str = "", now: datetime | None = None) -> None:
    """A validity check: True accepted, False refused by Google (the session is over),
    None a failure that says nothing about the cookie (network...)."""
    try:
        now = now or _now()
        session = current(db)
        if session is None:
            return
        if valid is True:
            # One "still alive" note an hour is enough; last_ok_at keeps the exact last one.
            session.last_ok_at = now
            last_note = (
                db.query(CookieEvent.at)
                .filter(CookieEvent.session_id == session.id, CookieEvent.kind == "check-ok")
                .order_by(CookieEvent.at.desc()).first()
            )
            if last_note is None or now - last_note[0] >= timedelta(hours=1):
                _event(db, session, "check-ok", "", now)
        elif valid is False:
            _event(db, session, "check-failed", detail[:200], now)
            _end(db, session, "check-failed", now)
        else:
            _event(db, session, "check-error", detail[:200], now)
        db.commit()
    except Exception:
        logger.exception("Cookie journal: could not record a check")
        db.rollback()


def rotation(db: Session, outcome: str, renewed: list[str], now: datetime | None = None) -> None:
    """A refresh attempt and Google's answer."""
    try:
        now = now or _now()
        session = current(db)
        if session is None or outcome == "no-cookie":
            return
        if outcome == "rotated":
            session.rotated += 1
            if any(name.endswith("PSIDTS") for name in renewed):
                session.psidts_renewed += 1
            _event(db, session, "rotated", ",".join(renewed), now)
        elif outcome == "unchanged":
            session.unchanged += 1
            # Routine and frequent: only every 10th is written.
            if session.unchanged % 10 == 1:
                _event(db, session, "unchanged", "", now)
        elif outcome == "refused":
            session.refused += 1
            _event(db, session, "refused", "", now)
            _end(db, session, "rotation-refused", now)
        else:
            session.failed += 1
            _event(db, session, "rotate-failed", "", now)
        db.commit()
    except Exception:
        logger.exception("Cookie journal: could not record a refresh")
        db.rollback()


def report(db: Session, limit: int = 20, events_per_session: int = 12, now: datetime | None = None) -> list[dict]:
    """The latest sessions, newest first, each with how long it lasted and its last events."""
    now = now or _now()
    sessions = db.query(CookieSession).order_by(CookieSession.id.desc()).limit(limit).all()
    out = []
    for s in sessions:
        events = (
            db.query(CookieEvent).filter(CookieEvent.session_id == s.id)
            .order_by(CookieEvent.at.desc(), CookieEvent.id.desc()).limit(events_per_session).all()
        )
        end = s.ended_at or now
        names = [n for n in s.cookie_names.split(",") if n]
        out.append({
            "id": s.id,
            "started_at": s.started_at.isoformat() + "Z",
            "source": s.source,
            "ended_at": s.ended_at.isoformat() + "Z" if s.ended_at else None,
            "end_reason": s.end_reason,
            "lasted_minutes": int((end - s.started_at).total_seconds() // 60),
            "last_ok_at": s.last_ok_at.isoformat() + "Z" if s.last_ok_at else None,
            "refreshable": all(n in names for n in REFRESHABLE),
            "cookie_count": len(names),
            "rotated": s.rotated, "psidts_renewed": s.psidts_renewed, "unchanged": s.unchanged, "refused": s.refused, "failed": s.failed,
            "events": [{"at": e.at.isoformat() + "Z", "kind": e.kind, "detail": e.detail} for e in reversed(events)],
        })
    return out


def delete_ended(db: Session, session_id: int | None = None) -> int:
    """A parent empties the journal in Admin (ADR-0067): one ended session, or all of them.
    The open one stays, since its life is still being followed."""
    query = db.query(CookieSession.id).filter(CookieSession.ended_at.is_not(None))
    if session_id is not None:
        query = query.filter(CookieSession.id == session_id)
    ids = [row.id for row in query]
    db.query(CookieEvent).filter(CookieEvent.session_id.in_(ids)).delete()
    db.query(CookieSession).filter(CookieSession.id.in_(ids)).delete()
    db.commit()
    return len(ids)
