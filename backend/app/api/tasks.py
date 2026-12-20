from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.schemas import CompleteTaskResponse, TasksResponse, UndoTaskResponse
from app.services.task_provider import google_connection
from app.services.tasks import (
    AlreadyCompletedError,
    TaskAlreadyUndoneError,
    TaskNotFoundError,
    TaskNotOwnedError,
    UnknownChildError,
    complete_task,
    get_todays_tasks,
    undo_task,
)

router = APIRouter(tags=["tasks"])


@router.get("/children/{child_id}/tasks", response_model=TasksResponse)
def list_tasks(child_id: str, db: Session = Depends(get_db)) -> TasksResponse:  # noqa: B008 - FastAPI DI idiom
    try:
        tasks, coins, coins_gained_today, coins_lost_today, list_issues, setup = get_todays_tasks(db, child_id)
    except UnknownChildError:
        raise HTTPException(status_code=404, detail="Unknown child")
    return TasksResponse(
        tasks=tasks, coins=coins,
        coins_gained_today=coins_gained_today, coins_lost_today=coins_lost_today,
        list_issues=list_issues, setup=setup,
        google_connection=google_connection(next(c for c in settings.children if c.id == child_id)),
    )


@router.post(
    "/children/{child_id}/tasks/{task_occurrence_id}/complete",
    response_model=CompleteTaskResponse,
)
def complete(
    child_id: str, task_occurrence_id: str, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> CompleteTaskResponse:
    try:
        coins_awarded, balance, coins_gained_today, coins_lost_today = complete_task(
            db, child_id, task_occurrence_id, settings.default_coin_value
        )
    except UnknownChildError:
        raise HTTPException(status_code=404, detail="Unknown child")
    except TaskNotFoundError:
        raise HTTPException(status_code=403, detail="Task is not assigned to this child today")
    except AlreadyCompletedError:
        raise HTTPException(status_code=409, detail="Already completed")
    return CompleteTaskResponse(
        coins_awarded=coins_awarded, balance=balance,
        coins_gained_today=coins_gained_today, coins_lost_today=coins_lost_today,
    )


@router.post(
    "/children/{child_id}/tasks/{task_occurrence_id}/uncomplete",
    response_model=UndoTaskResponse,
)
def uncomplete(
    child_id: str, task_occurrence_id: str, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> UndoTaskResponse:
    try:
        coins_removed, balance, coins_gained_today, coins_lost_today = undo_task(
            db, child_id, task_occurrence_id
        )
    except TaskNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown task occurrence")
    except TaskNotOwnedError:
        raise HTTPException(status_code=403, detail="This task is not assigned to this child")
    except TaskAlreadyUndoneError:
        raise HTTPException(status_code=409, detail="Already undone")
    return UndoTaskResponse(
        coins_removed=coins_removed, balance=balance,
        coins_gained_today=coins_gained_today, coins_lost_today=coins_lost_today,
    )
