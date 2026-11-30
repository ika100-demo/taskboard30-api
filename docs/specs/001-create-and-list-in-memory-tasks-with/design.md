# Design — 001 Create and list in-memory tasks with optional due date

## Decisions

- Tasks live in a process-local `TaskStore` (an insertion-ordered list guarded by a `threading.Lock`), not a database: the spec rules out persistence (Non-goals, AC-001.7). The lock makes the limit check and the append one atomic step, because FastAPI runs sync endpoints in a thread pool (AC-001.8).
- The store is reached through a FastAPI dependency `get_task_store()` that returns a module-level singleton. Tests replace it with `app.dependency_overrides[get_task_store] = lambda: store` (a fresh `TaskStore()` held by the fixture) to get an empty store per test and to simulate a restart (AC-001.4, AC-001.7), without refactoring `main.py` into an app factory.
- `due_date` is validated by an explicit `mode="before"` validator (string matching `^\d{4}-\d{2}-\d{2}$`, then `datetime.date.fromisoformat`), not pydantic's lax `date` type: lax `date` also accepts Unix timestamps and `"2026-12-24T00:00:00"`, which AC-001.6 rejects. It is stored as `datetime.date` and serialised back as `YYYY-MM-DD`.
- `title` is a `StrictStr` with `min_length=1`, `max_length=200` and a validator rejecting whitespace-only values; it is stored unchanged, not trimmed (A4, AC-001.5).
- Error bodies use FastAPI's defaults (A5): 422 is the standard validation error, 507 is an `HTTPException` with a string `detail`. No problem+json, because no other endpoint uses it.
- The task endpoints live in a new `tasks` package with an `APIRouter`, included in `main.py`, so later task features extend the package instead of `main.py`.
- No ADR: in-memory storage is local to this feature and the spec expects it to be replaced; the router/dependency pattern is FastAPI's standard.
- One replica (A8): no code change; recorded as a human step in plan.md, since the replica count belongs to the gitops repo.

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard30_api/tasks/__init__.py` | re-exports `Task`, `TaskCreate`, `TaskStore`, `TaskLimitReachedError`, `TASK_LIMIT`, `get_task_store` | new |
| `src/taskboard30_api/tasks/models.py` | `TaskCreate` (request, validation), `Task` (response) | new |
| `src/taskboard30_api/tasks/store.py` | `TaskStore`, `TaskLimitReachedError`, `TASK_LIMIT`, `get_task_store` | new |
| `src/taskboard30_api/tasks/router.py` | `router = APIRouter()` with `POST /tasks`, `GET /tasks` | new |
| `src/taskboard30_api/main.py` | `app.include_router(router)` from `.tasks.router` | changed |

Signatures:

```python
TASK_LIMIT: Final = 1000

class TaskCreate(BaseModel):          # extra fields are ignored
    title: StrictStr                  # 1..200 chars, not whitespace-only
    due_date: date | None = None      # before-validator: None or "YYYY-MM-DD" string, real calendar date

class Task(BaseModel):
    id: str                           # str(uuid.uuid4())
    title: str
    due_date: date | None             # serialised "YYYY-MM-DD" or null

class TaskLimitReachedError(Exception): ...

class TaskStore:
    def __init__(self, limit: int = TASK_LIMIT) -> None: ...
    def add(self, data: TaskCreate) -> Task: ...      # raises TaskLimitReachedError when len == limit
    def list(self) -> list[Task]: ...                 # copy, creation order

def get_task_store() -> TaskStore: ...                # module-level singleton
```

Test hook: `from taskboard30_api.tasks import TaskStore, get_task_store`; override `app.dependency_overrides[get_task_store]` with a fresh store per test (and `TaskStore(limit=...)` is allowed in unit tests, but acceptance tests for AC-001.8 use the real limit of 1000).

## Contract

No authentication on either endpoint (A9). Requests and responses are `application/json`.

### `POST /tasks`

Request body:

| Field | Type | Rule |
|---|---|---|
| `title` | string | required; 1 to 200 characters; not only whitespace; stored exactly as sent |
| `due_date` | string or null | optional, default `null`; exactly `YYYY-MM-DD` and a real calendar date; past dates allowed |

Unknown fields are ignored.

Responses:

- `201` (AC-001.1, AC-001.2): `{"id": "<uuid4 string>", "title": "<as sent>", "due_date": "YYYY-MM-DD" | null}`.
- `422` (AC-001.5, AC-001.6): FastAPI validation error. `detail` is an array; at least one entry has `loc` ending in the offending field (`["body", "title"]` or `["body", "due_date"]`):
  ```json
  {"detail": [{"type": "...", "loc": ["body", "title"], "msg": "...", "input": "..."}]}
  ```
  Cases that answer 422 for `title`: missing, `null`, not a string (number, bool, array, object), `""`, whitespace only (e.g. `"   "`), more than 200 characters (exactly 200 is accepted). A body that is not a JSON object also answers 422 (with `loc` `["body"]`). Cases for `due_date`: not a string and not null (e.g. `20261224`), not matching `YYYY-MM-DD` (e.g. `"24.12.2026"`, `"2026-12-24T10:00:00"`, `"2026-12-24T00:00:00"`, `"2026-1-5"`), or an impossible date (e.g. `"2026-02-30"`). No task is stored on a 422.
- `507` (AC-001.8): when 1000 tasks are stored. Body `{"detail": "Task limit of 1000 reached"}`. No task is stored. Validation runs first, so an invalid body at the limit still answers 422.

### `GET /tasks`

- `200` (AC-001.3, AC-001.4): JSON array of every stored task, each `{"id", "title", "due_date"}` exactly as returned on creation, oldest first. `[]` when none exist. No query parameters, no paging.

### Restart (AC-001.7)

Tasks exist only in the process memory; a new process starts with `[]`. In-process tests simulate a restart by overriding `get_task_store` with a fresh `TaskStore()`.

## Data

In memory only: `TaskStore._tasks: list[Task]` (creation order), max 1000 entries, guarded by `TaskStore._lock: threading.Lock`. No env vars, no migrations.
