# Verification — 001 Create and list in-memory tasks with optional due date

**Result:** pass
**Commit:** 2c025b5 · **Base:** f3ed0f9 · **Trace:** 8/8 criteria named by tests

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-001.1 | met | `tests/test_tasks_acceptance.py::test_create_task_with_due_date`; smoke `tests/test_smoke_tasks.py::test_smoke_create_task_with_due_date` | `src/taskboard30_api/tasks/router.py:13`, `src/taskboard30_api/tasks/store.py:28` | asserts 201, non-empty string `id`, `title` "Buy milk", `due_date` "2026-12-24" |
| AC-001.2 | met | `tests/test_tasks_acceptance.py::test_create_task_without_due_date`, `::test_create_task_with_null_due_date`; smoke `tests/test_smoke_tasks.py::test_smoke_create_task_without_due_date` | `src/taskboard30_api/tasks/models.py:16`, `:29` | both the omitted and the explicit `null` case assert 201 and `due_date is None` |
| AC-001.3 | met | `tests/test_tasks_acceptance.py::test_list_returns_tasks_in_creation_order`; smoke `tests/test_smoke_tasks.py::test_smoke_list_keeps_creation_order` | `src/taskboard30_api/tasks/router.py:25`, `src/taskboard30_api/tasks/store.py:33` | asserts 200 and list equals the three creation responses in order A, B, C |
| AC-001.4 | met | `tests/test_tasks_acceptance.py::test_list_is_empty_without_tasks` | `src/taskboard30_api/tasks/store.py:21`, `src/taskboard30_api/tasks/router.py:25` | asserts 200 and `[]` |
| AC-001.5 | met | `tests/test_tasks_acceptance.py::test_invalid_title_is_rejected` (missing, null, 42, true, array, "", whitespace, 201 chars), `::test_title_of_200_chars_is_accepted` | `src/taskboard30_api/tasks/models.py:15`, `:18-23` | asserts 422, `title` in error `loc`, and following `GET /tasks` is `[]` |
| AC-001.6 | met | `tests/test_tasks_acceptance.py::test_invalid_due_date_is_rejected` ("24.12.2026", "2026-02-30", "2026-12-24T10:00:00", "2026-12-24T00:00:00", "2026-1-5", 20261224) | `src/taskboard30_api/tasks/models.py:25-36` | asserts 422, `due_date` in error `loc`, no task stored |
| AC-001.7 | met | `tests/test_tasks_acceptance.py::test_restart_clears_tasks` | `src/taskboard30_api/tasks/store.py:20-22`, `:38-41` | restart simulated by a fresh `TaskStore` via dependency override, as the design's contract states; store is process memory only |
| AC-001.8 | met | `tests/test_tasks_acceptance.py::test_task_limit_answers_507` | `src/taskboard30_api/tasks/store.py:9`, `:26-27`; `src/taskboard30_api/tasks/router.py:19-22` | real limit 1000; asserts 507, detail "Task limit of 1000 reached", list still exactly 1000 without the rejected task |

## Non-goals

- No persistence or shared storage: store is a module-level in-memory list (`store.py:38`). ✔
- No read-single, update, complete or delete endpoints: router has only `POST /tasks` and `GET /tasks`. ✔
- No filtering, sorting options or paging: `GET /tasks` takes no query parameters. ✔
- No authentication added. ✔
- No due times or time zones: datetime strings are rejected (`models.py:31`). ✔
- No template-owned changes: `main.py` only adds the router import and `include_router`; health, ready, ping and metrics untouched. ✔

## Deviations from the plan

- `tests/test_tasks_acceptance.py` and `tests/test_smoke_tasks.py` are in no task's `files`; acceptable: they are the acceptance and smoke tests written from the criteria before the build, and t2's `done` names them.
- `docs/specs/001-.../{design,plan,spec}.md` changed; acceptable: spec documents (spec diff is only `status: building` and the changelog line).
- All tasks (t1, t2) have `done: true`. No `ux.md` (service shape).

## Contract

Matches `design.md`: 201 body `{id, title, due_date}`, 422 FastAPI validation error with `loc` naming the field, 507 `{"detail": "Task limit of 1000 reached"}`, extra fields ignored (`tests/test_task_store.py::test_extra_fields_ignored`), validation before the limit check (body parsed before `store.add`). ✔

## Notes

- `tests/test_smoke_tasks.py::test_smoke_list_tasks_read_only` names AC-001.3 but checks only status, list type and field set; it is the read-only smoke check for staging/prod, the full criterion is proved by the acceptance and writing smoke tests above. It cannot pass without the feature (no `/tasks` route answers 404).
- Human step from the plan (keep one replica in the gitops repo, A8) is outside this repo and not verifiable here.

## Mutation check (report only)

17 of 18 mutants of the changed code were caught by the acceptance tests (94 %; spec 152, report only).

Survived (a test that names the criterion would fail if it checked this):
- `src/taskboard30_api/tasks/store.py:41 return value → None`
