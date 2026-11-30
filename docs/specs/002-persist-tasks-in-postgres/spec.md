---
spec_id: 002-persist-tasks-in-postgres
title: Persist tasks in Postgres
status: done
priority: P1
shape: service-python
parent: ika100-demo/taskboard30-gitops:001-persistent-tasks-and-web-task-board
---

# 002 — Persist tasks in Postgres

## Problem

The Task API keeps tasks in memory only: every restart or redeploy loses all of them, and with more than one instance each instance shows different tasks. People also have no way to use the taskboard except by calling the API directly, because the Task board web UI has no features yet. Keeping tasks in a Postgres database and giving the web UI a board that lists and creates tasks makes the taskboard usable by people and keeps their tasks.

## System context

Slice of the system plan `001-persistent-tasks-and-web-task-board` in `ika100-demo/taskboard30-gitops` for `taskboard30-api` (service-python). The system criteria and the contract below are binding: every criterion of this spec implements one of them and names it: `(system AC-<NNN>.<n>)`.

### System criteria

- **AC-001.1** Given tasks were created through `POST /tasks`, when the Task API restarts or is redeployed (also when it runs as more than one instance), then `GET /tasks` from any instance returns every one of them with the same `id`, `title` and `due_date` as on creation, oldest first.
- **AC-001.2** Given the Task API cannot reach its database, when a client sends `POST /tasks` or `GET /tasks`, then the response is `503` with an error message saying the task storage is unavailable, and once the database is reachable again no task was half-created and all tasks created before are listed.
- **AC-001.3** Given tasks exist, when a person opens the task board (the web UI's start page), then the page shows every task with its title and its due date (or "No due date" when it has none), oldest first, the same tasks `GET /tasks` returns.
- **AC-001.5** Given the task board is open, when a person enters the title "Buy milk", picks the due date 2026-12-24 (or leaves the due date empty) and submits the form, then without leaving the page the task appears last in the list with that title and due date, the form is empty again, and `GET /tasks` returns the task too.
- **AC-001.6** Given the task board is open, when a person submits the form with an empty title, a title of only spaces or a title longer than 200 characters, then a message next to the title field says what is wrong ("Title is required" or "Title can have at most 200 characters"), the entered values stay in the form and no task is created.
- **AC-001.8** Given 1000 tasks exist, when a person submits a valid task on the board, then the page shows "The task limit of 1000 is reached." and the list still holds exactly 1000 tasks.

### Contract

Provider: `taskboard30-api`. Consumer: `taskboard30-web`, server side, at `API_URL` (`http://taskboard30-api` in the
cluster). JSON over HTTP, no authentication in any environment (spec A9). No events.

**Task** — `{"id": string (UUID, server-generated), "title": string (1 to 200 characters, stored as sent), "due_date": "YYYY-MM-DD" | null}`

**`GET /tasks`**

| Status | Body | When |
|---|---|---|
| `200` | JSON array of Task, every stored task, oldest first (creation order), no paging | storage reachable |
| `503` | `{"detail": "Task storage is unavailable"}` | the database cannot be reached or does not answer in time |

**`POST /tasks`** — body `{"title": string, "due_date": "YYYY-MM-DD" | null}`; `due_date` may be omitted (same as `null`);
past dates are accepted; unknown fields are ignored.

| Status | Body | When |
|---|---|---|
| `201` | the created Task | valid body, fewer than 1000 tasks stored |
| `422` | `{"detail": [{"loc": ["body", "<field>"], "type": "<rule id>", "msg": "<text to show>"}]}` | invalid body (see Rules) |
| `507` | `{"detail": "Task limit of 1000 reached"}` | 1000 tasks already stored; nothing is stored |
| `503` | `{"detail": "Task storage is unavailable"}` | the database cannot be reached or does not answer in time; nothing is stored |

A failed `POST` never leaves a partial task: the task is stored in one transaction or not at all.

### Rules

```yaml
rules:
  - id: title-required
    endpoint: POST /tasks
    field: title
    kind: required
    value: true
    provider: taskboard30-api
    consumers: [taskboard30-web]
  - id: title-min
    endpoint: POST /tasks
    field: title
    kind: min_length
    value: 1
    provider: taskboard30-api
    consumers: [taskboard30-web]
  - id: title-max
    endpoint: POST /tasks
    field: title
    kind: max_length
    value: 200
    provider: taskboard30-api
    consumers: [taskboard30-web]
```

Rules no tool checks:

- `title-required` and `title-min` carry the `msg` `Title is required`; a title of only whitespace (`"   "`) or `null` is
  rejected the same way, with `type` `title-required`. `title-max` carries `Title can have at most 200 characters`.
- A `title` that is not a string answers `422` with `loc` `["body", "title"]`, `type` `title-type`, `msg` `Title must be text`
  (the board always sends a string).
- A `due_date` that is not a calendar date in `YYYY-MM-DD` form answers `422` with `loc` `["body", "due_date"]`, `type`
  `due-date-format`, `msg` `Due date must be a date in the form YYYY-MM-DD` (a date field cannot produce one; should it arrive, the board shows its `msg` at the date field like every `422` item).
- The board checks `title-required`, `title-min` (after trimming, so only spaces counts as empty) and `title-max` before
  sending, with the same texts.

### Errors

```yaml
errors:
  status: 422
  body:
    list: detail
    field: loc
    rule: type
    message: msg
  unlisted:
    message: "The task could not be saved. Please try again later."
```

The `422` body keeps the Task API's FastAPI shape (spec A1): `detail` is a list, `loc` is a path whose last element is the
field name, `type` is the rule id, `msg` is the text. The board shows each item's `msg` at the field the `loc` path ends with
(a plain string `loc` names the field directly). On `POST /tasks` the board shows `The task limit of 1000 is reached.` for `507`;
`503`, any other status, a body it cannot read, no connection or a timeout are unlisted and show
`The task could not be saved. Please try again later.` with the entered values kept. On `GET /tasks` anything but `200` with
a JSON array shows `Tasks could not be loaded. Please try again later.` instead of the list.

### Timeouts

- Board to API, `GET /tasks` (on page load) and `POST /tasks` (on submit): 5 seconds each, no retry. A timeout or refused
  connection counts as the failure of AC-001.7: the page still renders, with the load message instead of the list, or the save
  message next to the form with the values kept.
- API to Postgres: connect timeout 3 seconds, statement timeout 3 seconds, so that the API answers `503` within 5 seconds and
  before the board gives up. No request waits for the database to come back; the next request tries again.
- The API starts, and `/health` and `/ready` answer `200`, while the database is down; requests to `/tasks` answer `503` until it
  is back.

### Contract rules

Copy: `contract/001-persistent-tasks-and-web-task-board.json`, from plan `001-persistent-tasks-and-web-task-board` at `ika100-demo/taskboard30-gitops@b242410`. The repo's contract check reads it.

| Rule | Endpoint | Field | Kind | Value | Status | Role |
|---|---|---|---|---|---|---|
| title-max | POST /tasks | title | max_length | 200 | 422 | provider |
| title-min | POST /tasks | title | min_length | 1 | 422 | provider |
| title-required | POST /tasks | title | required | True | 422 | provider |

Errors: status 422; body `detail[]` of objects with `loc`, `type`, `msg`; responses the contract does not list: show "The task could not be saved. Please try again later.".

### Provided by the system

The gitops part of this plan wires these for this repo; rely on them, do not ask for them again:

- resource `postgres`: env `DATABASE_URL`, `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`

### Notes for this repo

Connection settings come only from the platform's DATABASE_URL (PG* also set); no credentials in the repo.
The app starts and stays ready while the database is down (schema created idempotently on first use or at start with retry),
so that clients get the contract's 503 and not a gateway error. Creation order is a database sequence, not a timestamp.
The limit check and the insert run in one transaction under a lock shared by all instances.

## Stories

<!-- As a <persona>, I want <goal>, so that <benefit>. -->

## Acceptance criteria

- **AC-002.1** Given tasks A, B and C were created through `POST /tasks` on one app instance, when the app restarts or a second app instance connected to the same database sends `GET /tasks`, then the response is `200` with all three, each with the `id`, `title` and `due_date` returned on creation, oldest first (system AC-001.1, AC-001.3) (replaces AC-001.7)
- **AC-002.2** Given the service is running, when a client sends `POST /tasks` with `{"title": "Buy milk", "due_date": "2026-12-24"}` or only `{"title": "Buy milk"}`, then the response is `201` with the stored task (`due_date` `"2026-12-24"` or `null`) and a following `GET /tasks` from any instance lists it last (system AC-001.5)
- **AC-002.3** Given the database cannot be reached, when a client sends `POST /tasks` or `GET /tasks`, then within 5 seconds the response is `503` with `{"detail": "Task storage is unavailable"}` while `/health` and `/ready` keep answering `200`, and once the database is reachable again `GET /tasks` lists every task created before and none of the failed requests (system AC-001.2)
- **AC-002.4** Given the service is running, when a client sends `POST /tasks` with `title` missing, `null`, empty or only whitespace, then the response is `422` whose `detail` list holds an item with `loc` `["body", "title"]`, `type` `title-required` and `msg` `Title is required`, and no task is stored (system AC-001.6)
- **AC-002.5** Given the service is running, when a client sends `POST /tasks` with a `title` of 201 characters, then the response is `422` whose `detail` list holds an item with `loc` `["body", "title"]`, `type` `title-max` and `msg` `Title can have at most 200 characters`, a title of exactly 200 characters is accepted, and no task is stored for the rejected one (system AC-001.6)
- **AC-002.6** Given 999 tasks are stored, when two app instances on the same database each receive a valid `POST /tasks` at the same time, then exactly one answers `201`, the other `507` with `{"detail": "Task limit of 1000 reached"}`, and `GET /tasks` returns exactly 1000 tasks (system AC-001.8)

## Non-goals

## Assumptions

<!-- Spec 149: decisions taken by default, approved with the spec. One bullet each: - **A1** <the decision> (other option: <…>; affects AC-…). A revised one is struck through (~~…~~), never deleted. -->

## Open questions

<!-- Only what may not be decided by default (spec 149): security or access, money, destroying or migrating data, or a request too ambiguous to build. Approval is refused while any is open. Strike answered ones (~~…~~) and fold the answer into the criteria. -->

<!-- Priority levels (spec 196) for the product-manager's PRIORITY line: P0 an outage, data loss, a security problem, or something that blocks all other work; P1 a normal bug or feature; the fallback when nothing signals urgency; P2 cosmetic, a convenience, or something with an easy workaround. A reason is "P<n>: <phrase>", one of: P0: outage, data loss, security problem, blocks all other work; P1: normal bug or feature; P2: cosmetic, convenience, easy workaround. -->

## Changelog

- 2026-11-30 created from the system plan, with its criteria (spec 147)
- 2026-11-30 approved
- 2026-11-30 building
- 2026-11-30 done
