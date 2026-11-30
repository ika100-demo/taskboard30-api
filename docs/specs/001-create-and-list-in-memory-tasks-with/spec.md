---
spec_id: 001-create-and-list-in-memory-tasks-with
title: Create and list in-memory tasks with optional due date
status: done
priority: P1
shape: service-python
---

# 001 — Create and list in-memory tasks with optional due date

## Problem

The Task API has no features yet: a client of the taskboard cannot record a task or see which tasks exist. Without a way to create and list tasks there is nothing for a board to show and no base for later task features. Tasks are kept in memory only, so the feature ships without a database and can be tried in every environment right away.

## Stories

As a taskboard user, I want to create a task with a title and, if I like, a due date, so that I can record what I have to do.

As a taskboard user, I want to list all tasks, so that I can see everything recorded so far and when each is due.

## Acceptance criteria

- **AC-001.1** Given the service is running, when a client sends `POST /tasks` with `{"title": "Buy milk", "due_date": "2026-12-24"}`, then the response is `201` with a JSON body holding a non-empty string `id`, `title` `"Buy milk"` and `due_date` `"2026-12-24"`. (smoke)
- **AC-001.2** Given the service is running, when a client sends `POST /tasks` with only `{"title": "Call Bob"}` (or with `"due_date": null`), then the response is `201` and the body's `due_date` is `null`. (smoke)
- **AC-001.3** Given tasks A, B and C were created in that order, when a client sends `GET /tasks`, then the response is `200` with a JSON array holding all three, each with `id`, `title` and `due_date` as returned on creation, in creation order (oldest first). (smoke)
- **AC-001.4** Given no task was created since the service started, when a client sends `GET /tasks`, then the response is `200` with an empty JSON array `[]`.
- **AC-001.5** Given the service is running, when a client sends `POST /tasks` with `title` missing, not a string, empty, only whitespace, or longer than 200 characters, then the response is `422` with an error that names the field `title`, and a following `GET /tasks` does not contain a new task.
- **AC-001.6** Given the service is running, when a client sends `POST /tasks` with a `due_date` that is not a calendar date in `YYYY-MM-DD` form (for example `"24.12.2026"`, `"2026-02-30"` or `"2026-12-24T10:00:00"`), then the response is `422` with an error that names the field `due_date`, and no task is created.
- ~~**AC-001.7**~~ superseded by AC-002.1 on 2026-11-30: Given tasks were created, when the service restarts, then `GET /tasks` returns `[]`.
- **AC-001.8** Given 1000 tasks exist, when a client sends another valid `POST /tasks`, then the response is `507` with an error message saying the task limit of 1000 is reached, and `GET /tasks` still returns exactly 1000 tasks.

## Non-goals

- Persisting tasks across restarts, or sharing them between several running instances.
- Reading a single task, updating, completing or deleting tasks.
- Filtering, sorting options or paging of the list.
- Users, ownership or authentication: any caller who reaches the service may create and list tasks, in every environment.
- Due times or time zones (a due date is a calendar day).

## Assumptions

- **A1** The task resource lives at `/tasks`; JSON fields are `id`, `title`, `due_date` (other option: other names; affects AC-001.1, AC-001.2, AC-001.3).
- **A2** `id` is a server-generated opaque string (a UUID), not a sequential number (other option: integer counting from 1; affects AC-001.1, AC-001.3).
- **A3** A due date is a calendar date in ISO form `YYYY-MM-DD`; dates in the past are accepted (other option: reject past dates; affects AC-001.1, AC-001.6).
- **A4** A title has 1 to 200 characters and may not be only whitespace; it is stored exactly as sent (other option: trim surrounding whitespace, or a different maximum; affects AC-001.5).
- **A5** Invalid input answers `422` with the framework's usual validation error that names the field (other option: `400`; affects AC-001.5, AC-001.6).
- **A6** The list returns all tasks in creation order, oldest first, without paging (other option: by due date; affects AC-001.3).
- **A7** At most 1000 tasks are kept, so that memory cannot grow without bound; above that, creation answers `507` (other option: no limit, or drop the oldest task; affects AC-001.8).
- **A8** Each running instance keeps its own tasks; with more than one replica a list shows only the tasks of the instance that answered, so the service is expected to run as one replica (other option: shared storage, which needs a database; affects AC-001.3, AC-001.7).
- **A9** Creating and listing tasks needs no authentication: any caller who reaches the service may do both, in every environment (affects AC-001.1, AC-001.2, AC-001.3) (decided by the user 2026-11-30).

## Open questions

- ~~May any caller who reaches the service create and list tasks without authentication, in every environment it is deployed to? (suggested: yes, no authentication for this in-memory feature; affects AC-001.1, AC-001.2, AC-001.3)~~ Answered 2026-11-30: yes, no authentication in any environment; folded into Non-goals and A9.

<!-- Priority levels (spec 196) for the product-manager's PRIORITY line: P0 an outage, data loss, a security problem, or something that blocks all other work; P1 a normal bug or feature; the fallback when nothing signals urgency; P2 cosmetic, a convenience, or something with an easy workaround. A reason is "P<n>: <phrase>", one of: P0: outage, data loss, security problem, blocks all other work; P1: normal bug or feature; P2: cosmetic, convenience, easy workaround. -->

## Changelog

- 2026-11-30 created
- 2026-11-30 priority P1 proposed: P1: normal bug or feature
- 2026-11-30 amended: open question on authentication answered (no authentication, every environment); recorded as A9 and in Non-goals
- 2026-11-30 approved
- 2026-11-30 building
- 2026-11-30 done
- 2026-11-30 AC-001.7 superseded by AC-002.1
