"""Postgres-backed task store: one connection per request, advisory-locked limit."""

import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Final

import psycopg
import structlog

from .models import Task, TaskCreate
from .store import TASK_LIMIT, StorageUnavailableError, TaskLimitReachedError

CONNECT_TIMEOUT_S: Final = 3
STATEMENT_TIMEOUT_MS: Final = 3000
TASKS_LOCK_KEY: Final = 2_002_001

_CREATE_TABLE: Final = """
CREATE TABLE IF NOT EXISTS tasks (
    seq      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id       uuid   NOT NULL UNIQUE,
    title    text   NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
    due_date date
)
"""

_log = structlog.get_logger(__name__)


class PostgresTaskStore:
    """Tasks in Postgres, ordered by an identity column; never connects in ``__init__``."""

    def __init__(self, dsn: str, limit: int = TASK_LIMIT) -> None:
        self._dsn = dsn
        self._limit = limit
        self._schema_ready = False
        self._schema_lock = threading.Lock()

    @contextmanager
    def _connect(self) -> Iterator[psycopg.Connection]:
        """Open a connection; map connection and timeout failures to StorageUnavailableError."""
        try:
            if not self._dsn:
                raise StorageUnavailableError("DATABASE_URL is not set")
            with psycopg.connect(
                self._dsn,
                connect_timeout=CONNECT_TIMEOUT_S,
                options=f"-c statement_timeout={STATEMENT_TIMEOUT_MS}",
            ) as conn:
                self._ensure_schema(conn)
                yield conn
        except StorageUnavailableError as exc:
            _log.warning("task_storage_unavailable", reason=str(exc))
            raise
        except (psycopg.OperationalError, psycopg.InterfaceError) as exc:
            _log.warning("task_storage_unavailable", error=type(exc).__name__)
            raise StorageUnavailableError("Task storage is unavailable") from exc

    def _ensure_schema(self, conn: psycopg.Connection) -> None:
        if self._schema_ready:
            return
        with self._schema_lock:
            if self._schema_ready:
                return
            with conn.transaction():
                conn.execute("SELECT pg_advisory_xact_lock(%s)", (TASKS_LOCK_KEY,))
                conn.execute(_CREATE_TABLE)
            self._schema_ready = True

    def add(self, data: TaskCreate) -> Task:
        task_id = uuid.uuid4()
        with self._connect() as conn, conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (TASKS_LOCK_KEY,))
            row = conn.execute("SELECT count(*) FROM tasks").fetchone()
            if row is not None and row[0] >= self._limit:
                raise TaskLimitReachedError(f"Task limit of {self._limit} reached")
            conn.execute(
                "INSERT INTO tasks (id, title, due_date) VALUES (%s, %s, %s)",
                (task_id, data.title, data.due_date),
            )
        return Task(id=str(task_id), title=data.title, due_date=data.due_date)

    def list(self) -> list[Task]:
        with self._connect() as conn:
            rows = conn.execute("SELECT id, title, due_date FROM tasks ORDER BY seq").fetchall()
        return [Task(id=str(r[0]), title=r[1], due_date=r[2]) for r in rows]
