"""Time played per game and day (ADR-0088), from the totals Steam gives per game: the same
differences as services/baselines.py, one line per game.
"""

from __future__ import annotations

import json
import logging
import urllib.request
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.models import GameBaseline, GameName
from app.services.pause import pause

logger = logging.getLogger("uvicorn.error")

KEEP_DAYS = 14
NAMES_AT_ONCE = 5  # a new family: the rest follows at the next reading
SHOP = "https://store.steampowered.com/api/appdetails?filters=basic&appids="


def ensure_game_baselines(db: Session, child_id: str, day: date, games: dict[int, int]) -> None:
    """Every game's total, saved the first time the day is seen; and what is too old, removed."""
    if db.query(GameBaseline).filter_by(child_id=child_id, day=day.isoformat()).first() is not None:
        return
    db.add_all(GameBaseline(child_id=child_id, day=day.isoformat(), appid=appid, total_seconds=seconds)
               for appid, seconds in games.items())
    db.query(GameBaseline).filter(GameBaseline.day < (day - timedelta(days=KEEP_DAYS)).isoformat()).delete()
    db.commit()


def played_games(db: Session, child_id: str, since: date, today: date, now: dict[int, int]) -> dict[str, dict[int, int]]:
    """{day: {game: seconds}}: finished days that have their own totals and the next day's, and today
    up to `now`. Any other day is left out rather than guessed."""
    totals: dict[str, dict[int, int]] = {}
    for row in db.query(GameBaseline).filter(GameBaseline.child_id == child_id, GameBaseline.day >= since.isoformat()):
        totals.setdefault(row.day, {})[row.appid] = row.total_seconds
    out = {}
    for day, start in sorted(totals.items()):
        end = now if day == today.isoformat() else totals.get((date.fromisoformat(day) + timedelta(days=1)).isoformat())
        if end is not None:
            played = {appid: total - start.get(appid, 0) for appid, total in end.items()}
            # More than a day in one day: a game Steam only now tells about, with all its past.
            out[day] = {appid: s for appid, s in played.items() if 0 < s <= 86_400}
    return out


def _ask_the_shop(appid: int) -> str | None:
    """No sign-in and nobody's id: only the game's number."""
    with urllib.request.urlopen(f"{SHOP}{appid}", timeout=10) as answer:
        entry = json.load(answer).get(str(appid)) or {}
    name = (entry.get("data") or {}).get("name") if entry.get("success") else None
    return name if isinstance(name, str) and name else None


def names(db: Session, appids: set[int]) -> dict[int, str]:
    """The names known, after asking for a few that aren't. A game taken off the shop has none."""
    known = {row.appid: row.name for row in db.query(GameName).filter(GameName.appid.in_(appids))}
    for appid in sorted(appids - known.keys())[:NAMES_AT_ONCE]:
        try:
            name = pause.once(("game-name", appid), lambda appid=appid: _ask_the_shop(appid))
        except (OSError, ValueError, AttributeError):
            logger.info("Steam's shop didn't give a game's name; trying again later")
            break
        if name:
            db.merge(GameName(appid=appid, name=name))
            known[appid] = name
    db.commit()
    return known
