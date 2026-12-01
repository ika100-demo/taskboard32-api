# ADR-001: Postgres task storage

**Status:** Proposed (2026-12-01)

## Context

Spec 002 keeps tasks across restarts and shares them between replicas, so the in-memory store goes. The service has one table, sync handlers, and must start without a database (it then answers 503). See `docs/specs/002-keep-tasks-in-postgres/design.md`.

## Decision

Tasks are stored in Postgres through psycopg 3 and psycopg_pool, with the schema created idempotently at startup and no ORM or migration tool; tests use testcontainers

## Consequences

- Easier: no ORM or migration tooling to maintain; the pool reconnects by itself after an outage.
- Harder: a schema change needs a hand-written, idempotent step (or a migration tool, by a new ADR).
- Tests need Docker (testcontainers) or `TEST_DATABASE_URL`; a run with neither fails and is never skipped.
- A later change must keep ordering by `created_at, seq` and the 503 on unavailable storage.
