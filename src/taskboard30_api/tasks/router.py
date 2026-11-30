"""HTTP endpoints for creating and listing tasks."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from .dependencies import get_task_store
from .models import Task, TaskCreate
from .store import TASK_LIMIT, StorageUnavailableError, TaskLimitReachedError, TaskStorage

router = APIRouter(tags=["tasks"])

_UNAVAILABLE = "Task storage is unavailable"


@router.post("/tasks", status_code=201, response_model=Task)
def create_task(
    data: TaskCreate,
    store: TaskStorage = Depends(get_task_store),  # noqa: B008
) -> Task:
    """Create a task; answers 507 when the store is full, 503 when it is unreachable."""
    try:
        return store.add(data)
    except TaskLimitReachedError:
        raise HTTPException(status_code=507, detail=f"Task limit of {TASK_LIMIT} reached") from None
    except StorageUnavailableError:
        raise HTTPException(status_code=503, detail=_UNAVAILABLE) from None


@router.get("/tasks", response_model=list[Task])
def list_tasks(
    store: TaskStorage = Depends(get_task_store),  # noqa: B008
) -> list[Task]:
    """Return every stored task, oldest first; 503 when storage is unreachable."""
    try:
        return store.list()
    except StorageUnavailableError:
        raise HTTPException(status_code=503, detail=_UNAVAILABLE) from None
