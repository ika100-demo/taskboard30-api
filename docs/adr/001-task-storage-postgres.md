# ADR-001: Task storage postgres

**Status:** Proposed (2026-11-30)

## Context

Spec 002 replaces the in-memory task store with durable storage shared by every instance. The system plan provides a Postgres resource (`DATABASE_URL`, `PG*`). The service needs one table, a 1000-task limit that holds across instances, and a start that does not depend on the database being up.

## Decision

Tasks are stored in Postgres via psycopg 3 with per-request connections and an app-created, idempotent schema

- psycopg 3 (`psycopg[binary]`), no ORM and no migration tool: one table, two statements.
- One connection per request, no pool, with 3 s connect and statement timeouts, so a failing database never holds a request and the next request simply tries again.
- The schema is created on first use (`CREATE TABLE IF NOT EXISTS` under an advisory lock), never at start, so `/health` and `/ready` answer while the database is down.
- Creation order is an identity column; the limit check and insert run in one transaction under `pg_advisory_xact_lock`, which holds across instances.

## Consequences

- Easier: no migration tooling, no background reconnect logic, the limit is exact across instances.
- Harder: every request pays a connection setup (a few ms); a pool is a later optimisation behind the same class.
- Tests need a real Postgres (`TEST_DATABASE_URL` or a testcontainers container), so runners need Docker or a database URL.
- A later schema change needs a real migration tool; this ADR then needs superseding.
