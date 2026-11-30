---
spec_id: 002-persist-tasks-in-postgres
shape: service-python
spec_hash: 95df6739da4b
summary: Store tasks in Postgres (identity order, advisory-locked 1000 limit, 503 when unreachable) and answer 422 with the contract's rule ids
tasks:
  - id: t1
    title: Add PostgresTaskStore with schema on first use and locked limit
    files: [pyproject.toml, uv.lock, src/taskboard30_api/tasks/postgres.py, src/taskboard30_api/tasks/store.py, tests/conftest.py, tests/test_postgres_store.py]
    covers: [AC-002.1, AC-002.2, AC-002.3, AC-002.6]
    parallel_safe: true
    depends_on: []
    done: true
  - id: t2
    title: Answer 422 with the contract's rule ids and messages
    files: [src/taskboard30_api/tasks/validation.py, src/taskboard30_api/main.py, tests/test_validation_errors.py]
    covers: [AC-002.4, AC-002.5]
    parallel_safe: true
    depends_on: []
    done: true
  - id: t3
    title: Serve /tasks from Postgres and answer 503 when storage is unavailable
    files: [src/taskboard30_api/tasks/dependencies.py, src/taskboard30_api/tasks/store.py, src/taskboard30_api/tasks/router.py, src/taskboard30_api/tasks/__init__.py, tests/conftest.py, docs/env-vars.md]
    covers: [AC-002.1, AC-002.2, AC-002.3, AC-002.6]
    parallel_safe: true
    depends_on: [t1]
    done: true
---

# Plan — 002 Persist tasks in Postgres

Contract, signatures, schema and test hooks: [design.md](design.md).

## t1 — Add PostgresTaskStore with schema on first use and locked limit

**Files:** pyproject.toml, uv.lock, src/taskboard30_api/tasks/postgres.py, src/taskboard30_api/tasks/store.py, tests/conftest.py, tests/test_postgres_store.py
**Covers:** AC-002.1, AC-002.2, AC-002.3, AC-002.6
**Goal:** the storage layer: a `PostgresTaskStore` with the same `add`/`list` interface as the in-memory `TaskStore`, persistent, ordered by a sequence, limit-safe across instances, and raising `StorageUnavailableError` instead of hanging when the database is gone. Not yet wired into the app.

**Implementation notes:**
- `pyproject.toml`: add `psycopg[binary]>=3.2` to `dependencies` and `testcontainers[postgres]>=4.8` to the `dev` extra; refresh `uv.lock` (`uv lock`, never `uv add` or `pip`).
- `store.py`: add `StorageUnavailableError` and the `TaskStorage` `Protocol` (`add`, `list`); leave `TaskStore` and `get_task_store` as they are (t3 moves `get_task_store`).
- `postgres.py`: constants `CONNECT_TIMEOUT_S = 3`, `STATEMENT_TIMEOUT_MS = 3000`, `TASKS_LOCK_KEY = 2_002_001`; `PostgresTaskStore(dsn, limit=TASK_LIMIT)` never connects in `__init__`.
- `_connect()`: empty `dsn` raises `StorageUnavailableError("DATABASE_URL is not set")`; otherwise `psycopg.connect(dsn, connect_timeout=3, options="-c statement_timeout=3000")`. Wrap every DB call so `psycopg.OperationalError` and `psycopg.InterfaceError` become `StorageUnavailableError` (chained), logged via structlog as `task_storage_unavailable` with the exception class name only, never the DSN.
- `_ensure_schema(conn)`: once per instance (flag guarded by a `threading.Lock`), in a transaction: `pg_advisory_xact_lock(TASKS_LOCK_KEY)`, then the `CREATE TABLE IF NOT EXISTS tasks` of design.md; set the flag only after commit.
- `add()`: one transaction: advisory lock, `SELECT count(*)`, at `>= limit` raise `TaskLimitReachedError` (rollback), else `INSERT (id, title, due_date)` with `uuid.uuid4()`; return `Task(id=str(id), ...)`. Commit before returning.
- `list()`: `SELECT id, title, due_date FROM tasks ORDER BY seq`, mapped to `Task` (`id` as `str`).
- `tests/conftest.py`: add `postgres_url` (session; `TEST_DATABASE_URL` or `PostgresContainer("postgres:16-alpine", driver=None)`) and `clean_database` (function; `DROP TABLE IF EXISTS tasks`), exactly as design.md "Testing hooks" names them; keep the `client` fixture.
- `tests/test_postgres_store.py` (unit, uses `clean_database`): order across two store instances, `due_date` round trip and `None`, limit with a small `limit` and two threads racing at `limit - 1`, unset DSN and refused DSN (`postgresql://127.0.0.1:1/none`) raise `StorageUnavailableError` quickly, schema creation is idempotent across instances.

**Done when:** `tests/test_postgres_store.py` passes against the container (or `TEST_DATABASE_URL`) and `devbox run quality` is clean. The HTTP acceptance tests for AC-002.1/2/3/6 pass only after t3; the contract check passes once t2 is in.

## t2 — Answer 422 with the contract's rule ids and messages

**Files:** src/taskboard30_api/tasks/validation.py, src/taskboard30_api/main.py, tests/test_validation_errors.py
**Covers:** AC-002.4, AC-002.5
**Goal:** every `422` of `POST /tasks` carries the items of the design's 422 table (`loc`, `type` = rule id, `msg` = text to show), so the contract check and the board read them.

**Implementation notes:**
- `validation.py`: `task_error_items(errors)` maps pydantic items as in design.md "Mapping from pydantic error types": title `missing`, `string_type` with input `None`, `value_error` → `title-required`; `string_too_short` → `title-required` then `title-min` (two items); `string_too_long` → `title-max`; other `string_type` → `title-type`; any `due_date` error → `due-date-format`; anything else passes through with its own `loc`/`type`/`msg`.
- Each output item has exactly `loc` (list), `type`, `msg`; collapse duplicates of the same `(loc, type)`.
- `validation_error_handler(request, exc)` returns `JSONResponse(status_code=422, content={"detail": task_error_items(exc.errors())})`.
- `main.py`: `app.add_exception_handler(RequestValidationError, validation_error_handler)`; leave health, ready, ping, metrics and router wiring untouched.
- Leave `TaskCreate` in `models.py` unchanged (it already rejects every listed case).
- `tests/test_validation_errors.py`: unit tests of `task_error_items` for every row of the table, including 200 vs 201 characters and the `""` double item.

**Done when:** the acceptance tests for AC-002.4 and AC-002.5, `tests/test_contract.py` (all three rules) and the spec-001 acceptance tests pass (they run on the in-memory store), and `devbox run quality` is clean.

## t3 — Serve /tasks from Postgres and answer 503 when storage is unavailable

**Files:** src/taskboard30_api/tasks/dependencies.py, src/taskboard30_api/tasks/store.py, src/taskboard30_api/tasks/router.py, src/taskboard30_api/tasks/__init__.py, tests/conftest.py, docs/env-vars.md
**Covers:** AC-002.1, AC-002.2, AC-002.3, AC-002.6
**Goal:** the running app stores tasks in the database named by `DATABASE_URL`, and both endpoints answer the contract's `503` instead of an error or a hang when it is unreachable, while `/health` and `/ready` stay `200`.

**Implementation notes:**
- `dependencies.py`: `get_task_store() -> TaskStorage` returns one lazily created `PostgresTaskStore(os.environ.get("DATABASE_URL", ""))` per process (thread-safe creation, no connection at import or startup).
- `store.py`: remove `get_task_store` (now in `dependencies.py`, avoiding the `postgres.py` ↔ `store.py` import cycle).
- `router.py`: depend on `TaskStorage` via `Depends(get_task_store)` from `.dependencies`; on both endpoints map `StorageUnavailableError` to `HTTPException(503, detail="Task storage is unavailable")`; keep the `507` mapping; keep sync endpoints.
- `__init__.py`: re-export the names listed in design.md "Package exports"; `get_task_store` must be the same function object the router depends on (it is the override key of every test).
- `tests/conftest.py`: override `contract_send` so it sets `app.dependency_overrides[get_task_store]` to a fresh in-memory `TaskStore()` for the fixture's lifetime and removes it afterwards (the contract check then needs no database).
- `docs/env-vars.md`: add a "Storage" section: `DATABASE_URL` (no default; unset → `/tasks` answers `503`), and that the platform's `PG*` variables are not read.

**Done when:** the acceptance tests for AC-002.1, AC-002.2, AC-002.3 and AC-002.6 pass against the test database, the spec-001 acceptance tests, `tests/test_task_store.py` and `tests/test_contract.py` still pass, the existing smoke tests pass against a deployed dev instance with Postgres, and `devbox run ci` is green.
