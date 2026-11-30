# Architecture decision records

| ADR | Decision |
|---|---|
| [001](001-task-storage-postgres.md) | Tasks are stored in Postgres via psycopg 3 with per-request connections and an app-created, idempotent schema |
