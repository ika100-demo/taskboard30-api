"""HTTP endpoints for creating and listing tasks."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from .models import Task, TaskCreate
from .store import TASK_LIMIT, TaskLimitReachedError, TaskStore, get_task_store

router = APIRouter(tags=["tasks"])


@router.post("/tasks", status_code=201, response_model=Task)
def create_task(
    data: TaskCreate,
    store: TaskStore = Depends(get_task_store),  # noqa: B008
) -> Task:
    """Create a task; answers 507 when the store is full."""
    try:
        return store.add(data)
    except TaskLimitReachedError:
        raise HTTPException(status_code=507, detail=f"Task limit of {TASK_LIMIT} reached") from None


@router.get("/tasks", response_model=list[Task])
def list_tasks(
    store: TaskStore = Depends(get_task_store),  # noqa: B008
) -> list[Task]:
    """Return every stored task, oldest first."""
    return store.list()
