# Verification — 002 Keep tasks in Postgres

**Result:** pass
**Commit:** ec13794 · **Base:** 11346fc · **Trace:** 6/6 criteria named by tests

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-002.1 | met | `tests/test_keep_tasks_in_postgres.py::test_tasks_survive_restart` | `src/taskboard32_api/storage.py:30-34`, `:113-133`; `src/taskboard32_api/main.py:33-50` | Three tasks (with and without `due_date`), first instance closed, a new instance on the same URL lists exactly the 201 bodies in creation order (`== created`). Order comes from `ORDER BY created_at, seq`. The 201 body is built from `INSERT ... RETURNING`, so the values match byte for byte. |
| AC-002.2 | met | `tests/test_keep_tasks_in_postgres.py::test_empty_database_lists_nothing` | `src/taskboard32_api/storage.py:125-133`; `src/taskboard32_api/tasks.py:55-59` | Fresh database, asserts 200 and `[]`. |
| AC-002.3 | met | `tests/test_keep_tasks_in_postgres.py::test_created_task_visible_from_another_instance` | `src/taskboard32_api/storage.py:113-123`; `src/taskboard32_api/tasks.py:47-52` | Asserts 201 with the stated title and due date, and both the creating instance and a second instance list `[task]` with identical fields. |
| AC-002.4 | met | `tests/test_keep_tasks_in_postgres.py::test_unreachable_database_answers_503`, `::test_failed_post_stores_nothing` | `src/taskboard32_api/storage.py:77`, `:94-133`; `src/taskboard32_api/main.py:56-64` | POST and GET each assert 503, the exact body and a time under 5 s, both with nothing listening and with a database stopped mid-run. After the database comes back, the lost title is absent. `OperationalError`/`PoolTimeout` map to `StorageUnavailable`, and the handler returns 503. The connect timeout is 3 s and the statement timeout 4 s. |
| AC-002.5 | met | `tests/test_keep_tasks_in_postgres.py::test_unreachable_database_ready_503_health_200`, `::test_ready_recovers_without_restart` | `src/taskboard32_api/main.py:37-47`, `:66-76`; `src/taskboard32_api/storage.py:60-83`, `:135-144` | Startup without a database does not crash (`open(wait=False)` never raises, and a schema failure is only logged). `/ready` returns 503 `{"status":"unavailable"}` and `/health` returns 200. On the same instance, `/ready` turns to 200 once the database starts. |
| AC-002.6 | met | `tests/test_keep_tasks_in_postgres.py::test_invalid_title_422_and_nothing_stored` (6 cases) | `src/taskboard32_api/tasks.py:15-24` | Covers missing, empty, whitespace-only, 201 characters, and 201 characters plus padding. Asserts 422, exactly one item at `["body","title"]` with the stated `type`, a non-empty `msg`, and that the database list stays `[]`. `TaskCreate` is unchanged from 001. |

## Non-goals

The spec lists no non-goals. Nothing outside the criteria was added: the Dockerfile, `devbox.json` and `ci.yml` are untouched, there is no ORM or migration tool, and no template-owned layout changed. ✔

## Deviations from the plan

All are acceptable:

- `tests/test_keep_tasks_in_postgres.py` and `tests/test_tasks.py` are in no task's `files`. These are the acceptance tests and the removal of the superseded AC-001.4 and AC-001.8 tests, as design.md "Superseded tests" and the plan's `done` call for. The 001 spec marks both criteria as superseded.
- `docs/specs/001-.../spec.md`, `docs/backlog.md`, `docs/adr/001-postgres-task-storage.md`, `docs/adr/README.md`, `contract/001-persistent-tasks-and-web-task-board.json`, `.secrets.baseline.json` and the 002 spec, plan and design docs are in no task's `files`. They are spec and process bookkeeping (supersede marks, index, the ADR design.md requires, the contract copy from `--from-plan`, baseline line refresh). No product code is among them.
- Task t1 is `done: true`.
- `ux.md` does not exist (service shape).

## Contract

The build matches `design.md` and the system contract: the 503 body `{"detail": "Task storage is unavailable"}`, the 422 shape with `missing`/`string_too_short`/`string_too_long` at `["body","title"]`, `/health` without a database call, and `/ready` returning 200 `{"status":"ready"}` or 503 `{"status":"unavailable"}`. The contract check (`tests/test_contract.py`) passes per the Phase 3 summary.

Observations (no verdict impact):

- `ready()` can make two 0.5 s pool waits back to back (`ensure_schema(timeout=0.5)` and then `connection(timeout=0.5)`, `storage.py:137-139`). Worst case is therefore about 1 s, at the edge of the contract's "answers within 1 s". The test allows 1.5 s. No criterion of this spec states the 1 s bound.
- A 5 s timing assertion failed once under full-suite load and passed on rerun. The margin is small: pool wait 3 s plus a reconnect attempt.

## Mutation check (report only)

3 of 20 mutants tested in 90 s (time budget of 90 s, `--budget`); the score covers the tested ones.

3 of 3 mutants of the changed code were caught by the acceptance tests (100 %; spec 152, report only).
