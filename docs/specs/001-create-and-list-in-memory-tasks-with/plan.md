---
spec_id: 001-create-and-list-in-memory-tasks-with
shape: service-python
spec_hash: 37c632083d9d
summary: In-memory task store with POST /tasks and GET /tasks (title, optional due date, 1000-task limit)
tasks:
  - id: t1
    title: Add task models and in-memory TaskStore
    files: [src/taskboard30_api/tasks/__init__.py, src/taskboard30_api/tasks/models.py, src/taskboard30_api/tasks/store.py, tests/test_task_store.py]
    covers: [AC-001.5, AC-001.6, AC-001.7, AC-001.8]
    parallel_safe: true
    depends_on: []
    done: true
  - id: t2
    title: Expose POST /tasks and GET /tasks
    files: [src/taskboard30_api/tasks/router.py, src/taskboard30_api/main.py]
    covers: [AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6, AC-001.7, AC-001.8]
    parallel_safe: true
    depends_on: [t1]
    done: true
human_steps:
  - "Keep the taskboard30-api component at one replica in ika100-demo/taskboard30-gitops system.yaml (spec A8: tasks are per instance)"
---

# Plan — 001 Create and list in-memory tasks with optional due date

Contract and signatures: [design.md](design.md).

## t1 — Add task models and in-memory TaskStore

**Files:** src/taskboard30_api/tasks/__init__.py, src/taskboard30_api/tasks/models.py, src/taskboard30_api/tasks/store.py, tests/test_task_store.py
**Covers:** AC-001.5, AC-001.6, AC-001.7, AC-001.8
**Goal:** the domain layer: request/response models with the validation rules of the contract, and a thread-safe, insertion-ordered store capped at 1000 tasks, reachable through the `get_task_store` dependency.

**Implementation notes:**
- `models.py`: `TaskCreate` with `title: StrictStr` (`min_length=1`, `max_length=200`, validator rejecting `title.strip() == ""`, value kept unchanged) and `due_date: date | None = None` with a `mode="before"` validator: `None` passes; otherwise must be a `str` matching `^\d{4}-\d{2}-\d{2}$` and parse with `date.fromisoformat`, else `ValueError` (so the 422 `loc` is `["body", "due_date"]`). Extra fields ignored.
- `Task` response model: `id: str`, `title: str`, `due_date: date | None` (serialises to `YYYY-MM-DD` / `null`).
- `store.py`: `TASK_LIMIT: Final = 1000`; `TaskLimitReachedError`; `TaskStore(limit=TASK_LIMIT)` with `_tasks: list[Task]` and `_lock: threading.Lock`; `add()` checks the limit and appends inside the lock, id `str(uuid.uuid4())`; `list()` returns a copy.
- `get_task_store()` returns a module-level singleton `TaskStore()`.
- `__init__.py` re-exports the names listed in design.md (not the router, which t2 adds in its own module).
- Unit tests in `tests/test_task_store.py`: order, copy semantics, limit (with a small `limit`), validator edge cases (200 vs 201 chars, whitespace-only, `"2026-02-30"`, datetime strings, integers).
- Log nothing per task; no env vars.

**Done when:** `tests/test_task_store.py` passes and `devbox run quality` is clean. The HTTP acceptance tests pass only after t2.

## t2 — Expose POST /tasks and GET /tasks

**Files:** src/taskboard30_api/tasks/router.py, src/taskboard30_api/main.py
**Covers:** AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6, AC-001.7, AC-001.8
**Goal:** wire the store into the HTTP API exactly as the contract in design.md says.

**Implementation notes:**
- `router.py`: `router = APIRouter(tags=["tasks"])`; `POST /tasks` (`status_code=201`, `response_model=Task`, body `TaskCreate`, `store: TaskStore = Depends(get_task_store)`) maps `TaskLimitReachedError` to `HTTPException(507, detail="Task limit of 1000 reached")` (message built from `TASK_LIMIT`).
- `GET /tasks` (`response_model=list[Task]`) returns `store.list()`.
- Sync endpoints (the store's lock covers thread-pool concurrency).
- `main.py`: `from .tasks.router import router as tasks_router`; `app.include_router(tasks_router)`. Leave health, ready, ping and metrics untouched.

**Done when:** the acceptance tests for AC-001.1 to AC-001.8 pass (in-process, using the `get_task_store` override for a fresh store per test and for the restart in AC-001.7), the smoke tests for AC-001.1 to AC-001.3 pass against a running instance, and `devbox run ci` is green.
