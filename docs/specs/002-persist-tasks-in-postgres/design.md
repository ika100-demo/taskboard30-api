# Design — 002 Persist tasks in Postgres

## Decisions

- Tasks are stored in Postgres through **psycopg 3** (`psycopg[binary]`, libpq bundled, so the slim image needs no system package). No ORM and no migration tool: one table, two statements, and the spec asks for the schema to be created idempotently by the app itself (Notes for this repo). ADR pending: the orchestrator has to run `cplat adr add task-storage-postgres --decision "Tasks are stored in Postgres via psycopg 3 with per-request connections and an app-created, idempotent schema"` (this agent had no shell to run `cplat`).
- **One connection per request, no pool.** `psycopg.connect(DATABASE_URL, connect_timeout=3, options="-c statement_timeout=3000")` for every `add`/`list`. That is exactly the spec's "no request waits for the database to come back; the next request tries again" (Timeouts): a pool keeps background reconnect loops and its own wait timeouts, which would add a second timeout to reason about. The cost (a few ms per request in the cluster) is irrelevant at 1000 tasks. A pool is a later, local optimisation behind the same class.
- **Schema on first use**, not at start: the first `add`/`list` of a store instance runs `CREATE TABLE IF NOT EXISTS` inside a transaction holding the advisory lock, then remembers success. The app never connects at import or startup, so it starts and `/health` and `/ready` answer `200` while the database is down (AC-002.3).
- **Creation order is an identity column** (`seq bigint GENERATED ALWAYS AS IDENTITY`, a database sequence), never a timestamp (Notes for this repo). Inserts are serialised by the advisory lock, so `seq` order equals commit order on every instance (AC-002.1, AC-002.2).
- **Limit check and insert in one transaction under `pg_advisory_xact_lock(TASKS_LOCK_KEY)`**, a lock shared by every instance on the database and released by commit or rollback (AC-002.6). `SELECT count(*)` then `INSERT`; at 1000 the transaction rolls back and `TaskLimitReachedError` is raised. `statement_timeout` bounds the lock wait too.
- **503 mapping:** `psycopg.OperationalError` (refused/timed-out connect, `QueryCanceled` from the statement timeout, server shutdown) and `psycopg.InterfaceError` become `StorageUnavailableError`; the router answers `503 {"detail": "Task storage is unavailable"}`. Other `psycopg.Error`s (bugs, permissions) stay `500`. An unset `DATABASE_URL` raises `StorageUnavailableError` on every call (logged once per call as `task_storage_unavailable`, reason `DATABASE_URL is not set`); the DSN is never logged.
- **The in-memory `TaskStore` stays** as the reference implementation and test double: the spec-001 acceptance tests and the contract check (`contract_send`) use it through `app.dependency_overrides[get_task_store]`, so the contract check needs no database. Production code never instantiates it.
- `get_task_store` moves to a new `tasks/dependencies.py` (it imports `PostgresTaskStore`, which imports `store.py`; keeping it in `store.py` would be an import cycle). The package still re-exports it, so `from taskboard30_api.tasks import get_task_store` keeps working and stays the override key.
- **422 bodies follow the contract's rule ids** through a `RequestValidationError` handler (`tasks/validation.py`, registered in `main.py`) that rewrites pydantic's items to `{"loc", "type", "msg"}`; `TaskCreate` stays as it is. An empty title (`""`) yields **two** items, `title-required` and `title-min`, both `Title is required`: AC-002.4 demands `title-required` for an empty title, while the contract check's `title-min` past-limit case (`""`) demands an item with `type` `title-min`; the contract only requires one matching item, so both hold. The board validates before sending, so it rarely sees this body.
- Configuration is `DATABASE_URL` only (Notes for this repo). The `PG*` variables are set by the platform but not read; libpq would use them only for parts the URL leaves out.
- Tests get a real Postgres: `TEST_DATABASE_URL` when set (self-hosted runners without Docker, a local database), otherwise a throwaway `postgres:16-alpine` container via `testcontainers[postgres]` (Docker is present on GitHub-hosted runners and on developer machines running k3d). No change to the platform-owned `ci.yml` or `devbox.json` recipes is needed.
- No gitops change: the system plan wires the `postgres` resource (`DATABASE_URL`, `PG*`) for this component. Probes stay `/health` and `/ready` on 8080. The one-replica limit of spec 001 (A8) no longer applies; scaling is the gitops repo's call.

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard30_api/tasks/postgres.py` | `PostgresTaskStore`: schema on first use, `add` (lock, count, insert), `list`, error mapping | new (t1) |
| `src/taskboard30_api/tasks/store.py` | in-memory `TaskStore`, `TASK_LIMIT`, `TaskLimitReachedError`, new `StorageUnavailableError`, new `TaskStorage` protocol; `get_task_store` removed (t3) | changed (t1, t3) |
| `src/taskboard30_api/tasks/dependencies.py` | `get_task_store()`: lazy process-wide `PostgresTaskStore(os.environ.get("DATABASE_URL", ""))` | new (t3) |
| `src/taskboard30_api/tasks/router.py` | maps `StorageUnavailableError` to `503` on both endpoints; depends on `TaskStorage` | changed (t3) |
| `src/taskboard30_api/tasks/__init__.py` | re-exports the names below | changed (t3) |
| `src/taskboard30_api/tasks/validation.py` | `task_error_items()`, `validation_error_handler()` | new (t2) |
| `src/taskboard30_api/main.py` | `app.add_exception_handler(RequestValidationError, validation_error_handler)` | changed (t2) |
| `tests/conftest.py` | `postgres_url`, `clean_database`, `contract_send` fixtures | changed (t1, t3) |

Signatures:

```python
# store.py
TASK_LIMIT: Final = 1000
class TaskLimitReachedError(Exception): ...
class StorageUnavailableError(Exception): ...          # database unreachable or too slow

class TaskStorage(Protocol):
    def add(self, data: TaskCreate) -> Task: ...       # raises TaskLimitReachedError, StorageUnavailableError
    def list(self) -> list[Task]: ...                  # creation order; raises StorageUnavailableError

class TaskStore: ...                                   # unchanged in-memory implementation (satisfies TaskStorage)

# postgres.py
CONNECT_TIMEOUT_S: Final = 3
STATEMENT_TIMEOUT_MS: Final = 3000
TASKS_LOCK_KEY: Final = 2_002_001                      # pg_advisory_xact_lock key, shared by all instances

class PostgresTaskStore:                               # satisfies TaskStorage
    def __init__(self, dsn: str, limit: int = TASK_LIMIT) -> None: ...   # never connects
    def add(self, data: TaskCreate) -> Task: ...
    def list(self) -> list[Task]: ...

# dependencies.py
def get_task_store() -> TaskStorage: ...               # same object on every call; reads DATABASE_URL on first call

# validation.py
def task_error_items(errors: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]: ...
async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse: ...  # 422
```

Pseudocode of `PostgresTaskStore.add`:

```text
with connect() as conn:                     # OperationalError/InterfaceError -> StorageUnavailableError
    ensure_schema(conn)                     # once per instance
    with conn.transaction():
        SELECT pg_advisory_xact_lock(TASKS_LOCK_KEY)
        if SELECT count(*) FROM tasks >= limit: raise TaskLimitReachedError   # rollback
        INSERT INTO tasks (id, title, due_date) VALUES (uuid4, title, due_date)
return Task(...)
```

Package exports (`taskboard30_api.tasks`): `TASK_LIMIT`, `Task`, `TaskCreate`, `TaskLimitReachedError`, `StorageUnavailableError`, `TaskStorage`, `TaskStore`, `PostgresTaskStore`, `get_task_store`.

## Contract

Binding as in the spec's System context; repeated here with what the tests can rely on. No authentication; `application/json`.

### `POST /tasks`

Body `{"title": string, "due_date": "YYYY-MM-DD" | null}`; `due_date` may be omitted; unknown fields ignored; title stored as sent (not trimmed).

| Status | Body | When |
|---|---|---|
| `201` | `{"id": "<uuid>", "title": "<as sent>", "due_date": "YYYY-MM-DD" \| null}` | valid, fewer than 1000 stored (AC-002.2, AC-002.5 at 200 chars) |
| `422` | `{"detail": [{"loc": [...], "type": "<rule id>", "msg": "<text>"}, ...]}` (items have exactly these three keys) | invalid body (table below); nothing stored (AC-002.4, AC-002.5) |
| `507` | `{"detail": "Task limit of 1000 reached"}` | 1000 stored; nothing stored (AC-002.6) |
| `503` | `{"detail": "Task storage is unavailable"}` | database unreachable or a statement exceeds 3 s; nothing stored; answered within 5 s (AC-002.3) |

Validation runs before storage: an invalid body answers `422` even when the database is down or full.

`422` items:

| Input | `loc` | `type` | `msg` |
|---|---|---|---|
| `title` missing, `null`, only whitespace | `["body", "title"]` | `title-required` | `Title is required` |
| `title` `""` | `["body", "title"]` | `title-required` **and** a second item `title-min` | `Title is required` (both) |
| `title` longer than 200 characters | `["body", "title"]` | `title-max` | `Title can have at most 200 characters` |
| `title` not a string (number, bool, array, object) | `["body", "title"]` | `title-type` | `Title must be text` |
| `due_date` not `null` and not a real `YYYY-MM-DD` date | `["body", "due_date"]` | `due-date-format` | `Due date must be a date in the form YYYY-MM-DD` |
| anything else (body not an object, invalid JSON) | pydantic's `loc` | pydantic's `type` | pydantic's `msg` |

Mapping from pydantic error types on `("body","title")`: `missing` and `string_type` with input `None` and `value_error` (whitespace validator) → `title-required`; `string_too_short` → `title-required` + `title-min`; `string_too_long` → `title-max`; other `string_type` → `title-type`. Any error on `("body","due_date")` → `due-date-format`.

### `GET /tasks`

| Status | Body | When |
|---|---|---|
| `200` | array of Task, every stored task, ordered by `seq` (oldest first), no paging; `[]` when none | database reachable (AC-002.1, AC-002.2) |
| `503` | `{"detail": "Task storage is unavailable"}` | database unreachable or slow, within 5 s (AC-002.3) |

### `/health`, `/ready`

Unchanged: `200` always, no database access (AC-002.3).

## Data

Table `tasks`, created by the app on first use, inside a transaction holding `pg_advisory_xact_lock(2002001)`:

```sql
CREATE TABLE IF NOT EXISTS tasks (
    seq      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id       uuid   NOT NULL UNIQUE,
    title    text   NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
    due_date date
);
```

Env: `DATABASE_URL` (libpq URI, e.g. `postgresql://user:pass@host:5432/db`), required in deployed environments; unset means every `/tasks` request answers `503`. Documented in `docs/env-vars.md` (t3). Timeouts are fixed by the spec, not configurable.

## Testing hooks

- `tests/conftest.py` (t1): `postgres_url` (session): `TEST_DATABASE_URL` or a `testcontainers` `PostgresContainer("postgres:16-alpine", driver=None)` URL. `clean_database` (function, uses `postgres_url`): `DROP TABLE IF EXISTS tasks` before the test, so each test starts empty and exercises schema creation. Acceptance tests use these two fixtures and do not edit `conftest.py`.
- Two instances (AC-002.1, AC-002.2, AC-002.6): two `PostgresTaskStore(postgres_url)` objects; switch `app.dependency_overrides[get_task_store]` between them, or call `add` from two threads. A restart is a new `PostgresTaskStore` on the same URL.
- 999 tasks (AC-002.6): seed with SQL after one store call created the schema, e.g. `INSERT INTO tasks (id, title) SELECT gen_random_uuid(), 't' || n FROM generate_series(1, 999) n`.
- Unreachable database (AC-002.3): `PostgresTaskStore("postgresql://127.0.0.1:1/none")` (refused at once) or a non-routable host such as `postgresql://10.255.255.1/none` (hits the 3 s connect timeout); then switch back to the real store and check the earlier tasks are listed and the failed ones are not. Use URLs without passwords so `detect-secrets` stays quiet.
- `contract_send` (t3) overrides `get_task_store` with a fresh in-memory `TaskStore()`, so the contract check runs without a database.
- `test_restart_clears_tasks` (AC-001.7) in `tests/test_tasks_acceptance.py` asserts the replaced criterion; it keeps passing on the in-memory store but should be retired by the testers together with AC-002.1.
