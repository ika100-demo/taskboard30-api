# Verification — 002 Persist tasks in Postgres

**Result:** pass
**Commit:** ccaa2f2 · **Base:** 6012661 · **Trace:** 6/6 criteria named by tests

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-002.1 | met | `tests/test_postgres_acceptance.py::test_tasks_survive_restart_and_second_instance` | `src/taskboard30_api/tasks/postgres.py:84-87` (`ORDER BY seq`), `:19-26` (identity `seq`), `:71-82` | A, B, C are created through one store; two new `PostgresTaskStore` instances on the same DB (restart / second instance) each answer `200` with a list equal to the creation responses (`id`, `title`, `due_date`, order). |
| AC-002.2 | met | `tests/test_postgres_acceptance.py::test_post_stores_task_listed_last_by_any_instance` | `src/taskboard30_api/tasks/router.py:16-27`, `postgres.py:71-82` | Asserts `201`, `due_date` `"2026-12-24"` and `null`, and that the other instance lists the new task last (`listed == [with_date, without_date]`). |
| AC-002.3 | met | `tests/test_postgres_acceptance.py::test_unreachable_database_answers_503_and_recovers`, `::test_unreachable_database_answers_within_five_seconds`, `::test_non_answering_database_answers_503_within_five_seconds` | `postgres.py:15-16,40-58` (3 s connect and statement timeouts, `OperationalError`/`InterfaceError` become `StorageUnavailableError`), `router.py:26-27,37-38` (`503`, `"Task storage is unavailable"`), `dependencies.py:13-20` (no connection at startup) | Exact `503` body on POST and GET, each under 5 s (refused and black-holed host), `/health` and `/ready` answer `200`, and after recovery the list equals exactly the tasks created before, so the failed POST was not stored. |
| AC-002.4 | met | `tests/test_validation_acceptance.py::test_title_required_rule_id[missing,null,empty,whitespace]` | `src/taskboard30_api/tasks/validation.py:23-33,36-57`, `main.py` (`add_exception_handler`), `models.py:15-23` | Asserts `422`, an item with `loc` `["body","title"]`, `type` `title-required`, `msg` `Title is required`, and an empty list afterwards. |
| AC-002.5 | met | `tests/test_validation_acceptance.py::test_title_too_long_rule_id`, `::test_title_of_200_characters_stored_in_postgres` | `validation.py:27-28`, `models.py:15`, `postgres.py:23` (CHECK 1..200) | 201 characters gives `422` `title-max` with the exact `msg` and stores nothing; 200 characters gives `201` and is listed from Postgres. |
| AC-002.6 | met | `tests/test_postgres_acceptance.py::test_limit_with_two_instances_racing_for_last_slot` | `postgres.py:71-81` (`pg_advisory_xact_lock`, then count and insert in one transaction), `router.py:24-25` (`507`) | Seeds 999 rows; two store instances race behind a barrier; asserts statuses `[201, 507]`, the exact `507` body and exactly 1000 listed. |

## Non-goals

The spec lists no non-goals. No out-of-scope code was found: no web UI, no paging, no auth, and the `PG*` variables are not read (`dependencies.py:19` reads only `DATABASE_URL`). No template-owned layout changed.

## Deviations from the plan

- `tests/test_postgres_acceptance.py` and `tests/test_validation_acceptance.py` are in no task's `files`. Acceptable: these are the acceptance tests written from the criteria before the tasks, and `cplat spec test-diff` reports no change to them.
- `contract/001-persistent-tasks-and-web-task-board.json`, `docs/adr/001-task-storage-postgres.md`, `docs/adr/README.md`, `docs/backlog.md`, the spec/plan/design files and `docs/specs/001-.../spec.md` are in no task's `files`. Acceptable: they are the contract copy written by `/component:spec --from-plan`, the storage ADR, the generated index, and the AC-001.7 supersession that AC-002.1 declares ("replaces AC-001.7").
- `tests/test_tasks_acceptance.py::test_restart_clears_tasks` still names the superseded AC-001.7 and asserts `[]` after a "restart" against a swapped in-memory `TaskStore`. It contradicts AC-002.1 in spirit, but it does not exercise the production store, so it does not hide a defect. Acceptable for this build. Follow-up: retire it or re-label it, so that no test names a superseded criterion.
- All tasks t1-t3 have `done: true`. There is no `ux.md` (service shape).

## Contract

The build matches the spec's contract and `design.md`: the `422` items carry `loc`/`type`/`msg` with the rule ids `title-required`, `title-min`, `title-max`, `title-type` and `due-date-format` (`validation.py:13-20`); the `503` and `507` bodies match exactly; DB timeouts are 3 s. `tests/test_contract.py` runs against an in-memory store via the `contract_send` override (`tests/conftest.py:22-45`), and the phase 3 run reports it green.

## Mutation check (report only)

15 of 20 mutants tested in 89 s (time budget of 90 s, `--budget`); the score covers the tested ones.

11 of 15 mutants of the changed code were caught by the acceptance tests (73 %; spec 152, report only).

Survived (a test that names the criterion would fail if it checked this):
- `src/taskboard30_api/tasks/dependencies.py:20 return value → None`
- `src/taskboard30_api/tasks/dependencies.py:16 Is → IsNot`
- `src/taskboard30_api/tasks/postgres.py:15 3 → 4`
- `src/taskboard30_api/tasks/postgres.py:17 2002001 → 2002002`
