# Architecture decision records

| ADR | Decision |
|---|---|
| [001](001-postgres-task-storage.md) | Tasks are stored in Postgres through psycopg 3 and psycopg_pool, with the schema created idempotently at startup and no ORM or migration tool; tests use testcontainers |
