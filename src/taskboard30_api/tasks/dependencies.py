"""FastAPI dependency providing the process-wide task store."""

import os
import threading

from .postgres import PostgresTaskStore
from .store import TaskStorage

_store: PostgresTaskStore | None = None
_lock = threading.Lock()


def get_task_store() -> TaskStorage:
    """Return the one PostgresTaskStore of this process, created on first use."""
    global _store  # noqa: PLW0603
    if _store is None:
        with _lock:
            if _store is None:
                _store = PostgresTaskStore(os.environ.get("DATABASE_URL", ""))
    return _store
