from datetime import UTC
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import Countdown, SuperStopOption
from app.schemas import (
    CountdownActionResponse,
    CountdownOut,
    CreateCountdownRequest,
    ExtraTaskOut,
    ListenTaskOut,
    SuperHeroEnabledIn,
    SuperHeroImageIn,
    SuperStopOptionIn,
    SuperStopOptionOut,
    UpdateCountdownRequest,
)
from app.services.coins import get_balance, get_todays_earned
from app.services.countdowns import (
    CountdownAlreadyPenalizedError,
    CountdownAlreadyResolvedError,
    CountdownNotFoundError,
    CountdownNotOwnedError,
    CountdownStillRunningError,
    CountdownTasksIncompleteError,
    CountdownWrongModeError,
    NoPooledChildrenError,
    SuperHeroDisabledError,
    SuperStopOptionNotFoundError,
    UnknownSuperHeroImageError,
    acknowledge_countdown,
    admit_not_stopped,
    cancel_countdown,
    count_countdown_history,
    create_super_stop_option,
    delete_countdown_from_history,
    delete_countdown_history,
    delete_super_stop_option,
    enforce_penalty,
    extra_tasks_of,
    get_active_countdown_for_child,
    grace_seconds_for,
    list_active_countdowns_for_child,
    list_countdowns,
    list_super_stop_options,
    listen_task_status,
    penalized_child_id,
    set_super_hero_enabled,
    set_super_hero_image,
    start_countdown,
    tick_extra_task,
    update_countdown,
)
from app.services.history import TOTAL_HEADER
from app.services.screens import Seen, seen
from app.services.tasks import UnknownChildError

router = APIRouter(tags=["countdowns"])

EVERYBODY = Seen()


def _to_out(db: Session, c: Countdown, here: Seen = EVERYBODY) -> CountdownOut:
    tasks = listen_task_status(db, c)
    theirs = [t for t in tasks if t["child_id"] not in here]
    return CountdownOut(
        id=c.id, child_id=c.child_id, pool=c.pool, label=c.label,
        duration_seconds=c.duration_seconds, grace_seconds=grace_seconds_for(c), penalty_coins=c.penalty_coins,
        started_at=c.started_at.replace(tzinfo=UTC).isoformat(),
        acknowledged=c.acknowledged_at is not None,
        penalty_applied=c.penalty_applied_at is not None,
        penalty_source=c.penalty_source,
        cancelled=c.cancelled_at is not None,
        superseded=c.superseded_at is not None,
        mode=c.mode, source=c.source,
        listen_tasks=[ListenTaskOut(**t) for t in tasks if t["child_id"] in here],
        tasks_elsewhere=sum(not t["done"] for t in theirs),
        extra_tasks=[ExtraTaskOut(**t) for t in extra_tasks_of(c)],
        applied_penalty_coins=c.applied_penalty_coins,
    )


def _action_response(db: Session, countdown: Countdown, here: Seen = EVERYBODY) -> CountdownActionResponse:
    child_id = penalized_child_id(countdown)
    coins_gained_today, coins_lost_today = get_todays_earned(db, child_id)
    return CountdownActionResponse(
        countdown=_to_out(db, countdown, here), balance=get_balance(db, child_id),
        coins_gained_today=coins_gained_today, coins_lost_today=coins_lost_today,
    )


def _child_action_errors(exc: Exception) -> HTTPException:
    if isinstance(exc, CountdownNotFoundError):
        return HTTPException(status_code=404, detail="Unknown countdown")
    if isinstance(exc, CountdownNotOwnedError):
        return HTTPException(status_code=403, detail="This countdown does not target this child")
    if isinstance(exc, CountdownStillRunningError):
        return HTTPException(status_code=409, detail="The countdown is still running")
    if isinstance(exc, CountdownTasksIncompleteError):
        return HTTPException(status_code=409, detail="Not every task is ticked yet")
    if isinstance(exc, CountdownWrongModeError):
        return HTTPException(status_code=409, detail="Not available for this kind of countdown")
    if isinstance(exc, CountdownAlreadyResolvedError):
        return HTTPException(status_code=409, detail="Already resolved")
    raise exc


_CHILD_ACTION_ERRORS = (
    CountdownNotFoundError, CountdownNotOwnedError, CountdownStillRunningError,
    CountdownTasksIncompleteError, CountdownWrongModeError, CountdownAlreadyResolvedError,
)


@router.post("/countdowns", response_model=CountdownOut)
def admin_start_countdown(
    body: CreateCountdownRequest, db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
    here: Seen = Depends(seen),  # noqa: B008
) -> CountdownOut:
    """Start a countdown — from the admin page, or from the kiosk's
    "Appeler un super-héros" button (`source="kiosk"`). A screen starts none for a child who isn't on it, and
    a child's own screen none for the whole pot: that one is the others' too (ADR-0079)."""
    named = {t.child_id for t in body.listen_tasks} | ({body.child_id} if body.child_id else set())
    if (body.pool and here.own) or any(child_id not in here for child_id in named):
        raise HTTPException(status_code=403, detail="Not on this screen.")
    try:
        countdown = start_countdown(
            db, child_id=body.child_id, pool=body.pool, label=body.label,
            duration_seconds=body.duration_seconds, penalty_coins=body.penalty_coins,
            mode=body.mode, source=body.source,
            listen_tasks=[t.model_dump() for t in body.listen_tasks], extra_tasks=body.extra_tasks,
        )
    except UnknownChildError:
        raise HTTPException(status_code=404, detail="Unknown child")
    except NoPooledChildrenError:
        raise HTTPException(status_code=400, detail="No child is configured with a shared coin pool")
    except SuperHeroDisabledError:
        raise HTTPException(status_code=403, detail="Superheroes are turned off for this child on the kiosk")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _to_out(db, countdown, here)


@router.get("/countdowns", response_model=list[CountdownOut])
def admin_list_countdowns(
    response: Response,
    scope: Literal["current", "history"] | None = None,
    limit: int | None = Query(default=None, ge=1, le=500),
    before_id: int | None = None,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> list[CountdownOut]:
    """Admin's list (ADR-0053): `scope=current` is what's running or from today,
    `scope=history` the rest, paged with `limit` / `before_id`. No parameters: everything,
    as before."""
    if scope == "history":
        response.headers[TOTAL_HEADER] = str(count_countdown_history(db))
    return [_to_out(db, c) for c in list_countdowns(db, scope, limit, before_id)]


@router.delete("/countdowns/history")
def admin_delete_countdown_history(db: Session = Depends(get_db)) -> dict[str, int]:  # noqa: B008 - FastAPI DI idiom
    """Empties Admin's history: everything the folded list shows (ADR-0067)."""
    return {"deleted": delete_countdown_history(db)}


@router.delete("/countdowns/{entry_id}", status_code=204)
def admin_delete_countdown(entry_id: int, db: Session = Depends(get_db)) -> None:  # noqa: B008 - FastAPI DI idiom
    """One entry off Admin's lists; one still running is called off, without penalty (ADR-0067)."""
    try:
        delete_countdown_from_history(db, entry_id)
    except CountdownNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown entry")


@router.patch("/countdowns/{countdown_id}", response_model=CountdownOut)
def admin_update_countdown(
    countdown_id: int, body: UpdateCountdownRequest, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> CountdownOut:
    try:
        countdown = update_countdown(
            db, countdown_id, label=body.label,
            duration_seconds=body.duration_seconds, penalty_coins=body.penalty_coins,
        )
    except CountdownNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown countdown")
    except CountdownAlreadyResolvedError:
        raise HTTPException(status_code=409, detail="Already resolved")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _to_out(db, countdown)


@router.post("/countdowns/{countdown_id}/cancel", response_model=CountdownOut)
def admin_cancel_countdown(countdown_id: int, db: Session = Depends(get_db)) -> CountdownOut:  # noqa: B008 - FastAPI DI idiom
    try:
        countdown = cancel_countdown(db, countdown_id)
    except CountdownNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown countdown")
    except CountdownAlreadyResolvedError:
        raise HTTPException(status_code=409, detail="Already resolved")
    return _to_out(db, countdown)


@router.post("/countdowns/{countdown_id}/enforce", response_model=CountdownActionResponse)
def admin_enforce_countdown(
    countdown_id: int, cheat: bool = False, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> CountdownActionResponse:
    """Apply the coin penalty right now regardless of acknowledgement — the
    parent's override for a tap made in bad faith. `?cheat=true` doubles it
    (the child was caught lying — see services/countdowns.py)."""
    try:
        countdown = enforce_penalty(db, countdown_id, cheat=cheat)
    except CountdownNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown countdown")
    except CountdownAlreadyPenalizedError:
        raise HTTPException(status_code=409, detail="Penalty already applied")
    except CountdownAlreadyResolvedError:
        raise HTTPException(status_code=409, detail="Cancelled or superseded — nothing left to enforce")
    return _action_response(db, countdown)


@router.get("/children/{child_id}/countdown", response_model=CountdownOut | None)
def get_child_countdown(child_id: str, db: Session = Depends(get_db), here: Seen = Depends(seen)) -> CountdownOut | None:  # noqa: B008 - FastAPI DI idiom
    """The single most recent countdown — kept for kiosks not yet reloaded."""
    try:
        countdown = get_active_countdown_for_child(db, child_id)
    except UnknownChildError:
        raise HTTPException(status_code=404, detail="Unknown child")
    return _to_out(db, countdown, here) if countdown is not None else None


@router.get("/children/{child_id}/countdowns", response_model=list[CountdownOut])
def get_child_countdowns(child_id: str, db: Session = Depends(get_db), here: Seen = Depends(seen)) -> list[CountdownOut]:  # noqa: B008 - FastAPI DI idiom
    """Every countdown currently showing for this child — several can run at once."""
    try:
        countdowns = list_active_countdowns_for_child(db, child_id)
    except UnknownChildError:
        raise HTTPException(status_code=404, detail="Unknown child")
    return [_to_out(db, c, here) for c in countdowns]


@router.post("/children/{child_id}/countdowns/{countdown_id}/acknowledge", response_model=CountdownActionResponse)
def acknowledge(
    child_id: str, countdown_id: int, db: Session = Depends(get_db), here: Seen = Depends(seen)  # noqa: B008 - FastAPI DI idiom
) -> CountdownActionResponse:
    try:
        countdown = acknowledge_countdown(db, child_id, countdown_id)
    except _CHILD_ACTION_ERRORS as exc:
        raise _child_action_errors(exc)
    return _action_response(db, countdown, here)


@router.post("/children/{child_id}/countdowns/{countdown_id}/admit", response_model=CountdownActionResponse)
def admit(
    child_id: str, countdown_id: int, db: Session = Depends(get_db), here: Seen = Depends(seen)  # noqa: B008 - FastAPI DI idiom
) -> CountdownActionResponse:
    """Super stop: the child honestly answers "no, I didn't stop" — normal penalty."""
    try:
        countdown = admit_not_stopped(db, child_id, countdown_id)
    except _CHILD_ACTION_ERRORS as exc:
        raise _child_action_errors(exc)
    return _action_response(db, countdown, here)


@router.post(
    "/children/{child_id}/countdowns/{countdown_id}/extra-tasks/{index}/tick",
    response_model=CountdownActionResponse,
)
def tick_extra(
    child_id: str, countdown_id: int, index: int, db: Session = Depends(get_db), here: Seen = Depends(seen)  # noqa: B008 - FastAPI DI idiom
) -> CountdownActionResponse:
    try:
        countdown = tick_extra_task(db, child_id, countdown_id, index)
    except _CHILD_ACTION_ERRORS as exc:
        raise _child_action_errors(exc)
    return _action_response(db, countdown, here)


# ─── Super stop options ──────────────────────────────────────────────────────


def _option_out(o: SuperStopOption) -> SuperStopOptionOut:
    return SuperStopOptionOut(id=o.id, child_id=o.child_id, label=o.label)


@router.get("/super-stop-options", response_model=list[SuperStopOptionOut])
def get_super_stop_options(
    child_id: str | None = None, db: Session = Depends(get_db), here: Seen = Depends(seen)  # noqa: B008 - FastAPI DI idiom
) -> list[SuperStopOptionOut]:
    return [_option_out(o) for o in list_super_stop_options(db, child_id) if o.child_id in here]


@router.post("/super-stop-options", response_model=SuperStopOptionOut)
def add_super_stop_option(
    body: SuperStopOptionIn, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> SuperStopOptionOut:
    try:
        return _option_out(create_super_stop_option(db, body.child_id, body.label))
    except UnknownChildError:
        raise HTTPException(status_code=404, detail="Unknown child")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/super-stop-options/{option_id}", status_code=204)
def remove_super_stop_option(option_id: int, db: Session = Depends(get_db)) -> None:  # noqa: B008 - FastAPI DI idiom
    try:
        delete_super_stop_option(db, option_id)
    except SuperStopOptionNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown option")


@router.put("/children/{child_id}/super-hero")
def put_super_hero_enabled(
    child_id: str, body: SuperHeroEnabledIn, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> dict:
    """Admin: offer or hide a child on the kiosk's « Appeler un super-héros » picker."""
    try:
        return {"child_id": child_id, "enabled": set_super_hero_enabled(db, child_id, body.enabled)}
    except UnknownChildError:
        raise HTTPException(status_code=404, detail="Unknown child")


@router.put("/children/{child_id}/super-hero-image")
def put_super_hero_image(
    child_id: str, body: SuperHeroImageIn, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> dict:
    """Admin: which picture this child's Super stop / Super j'écoute shows ("none" = text only)."""
    try:
        image = set_super_hero_image(db, child_id, body.mode, body.image)
    except UnknownChildError:
        raise HTTPException(status_code=404, detail="Unknown child")
    except UnknownSuperHeroImageError:
        raise HTTPException(status_code=400, detail="Unknown image for this mode")
    return {"child_id": child_id, "mode": body.mode, "image": image}
