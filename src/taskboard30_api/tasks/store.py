"""Process-local in-memory task store."""

import threading
import uuid
from typing import Final, Protocol

from .models import Task, TaskCreate

TASK_LIMIT: Final = 1000


class TaskLimitReachedError(Exception):
    """Raised when the store already holds the maximum number of tasks."""


class StorageUnavailableError(Exception):
    """Raised when the database is unreachable or too slow."""


class TaskStorage(Protocol):
    """What the router needs from a task store."""

    def add(self, data: TaskCreate) -> Task: ...

    def list(self) -> list[Task]: ...


class TaskStore:
    """Insertion-ordered tasks; limit check and append are atomic."""

    def __init__(self, limit: int = TASK_LIMIT) -> None:
        self._limit = limit
        self._tasks: list[Task] = []
        self._lock = threading.Lock()

    def add(self, data: TaskCreate) -> Task:
        with self._lock:
            if len(self._tasks) >= self._limit:
                raise TaskLimitReachedError(f"Task limit of {self._limit} reached")
            task = Task(id=str(uuid.uuid4()), title=data.title, due_date=data.due_date)
            self._tasks.append(task)
            return task

    def list(self) -> list[Task]:
        with self._lock:
            return list(self._tasks)


_store = TaskStore()


def get_task_store() -> TaskStore:
    return _store
