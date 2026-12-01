---
spec_id: 002-keep-tasks-in-postgres
shape: service-python
spec_hash: 7719f9d414b8
summary: Store tasks in Postgres via psycopg pool; 503 and /ready when the database is unreachable
tasks:
  - id: t1
    title: Postgres task store, app factory with DB-aware /ready and 503 handling, test fixtures
    files: [pyproject.toml, uv.lock, src/taskboard32_api/storage.py, src/taskboard32_api/tasks.py, src/taskboard32_api/main.py, tests/conftest.py, docs/env-vars.md]
    covers: [AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.6]
    parallel_safe: false
    depends_on: []
    done: true
---

## t1 — Postgres task store, app factory with DB-aware /ready and 503 handling, test fixtures

**Files:** pyproject.toml, uv.lock, src/taskboard32_api/storage.py, src/taskboard32_api/tasks.py, src/taskboard32_api/main.py, tests/conftest.py, docs/env-vars.md
**Covers:** AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.6
**Goal:** Replace the in-memory store with the Postgres store in design.md: tasks survive restarts and are shared across instances, and an unreachable database gives 503 on `/tasks` and `/ready` without crashing the process. This is one task because none of the criteria can be checked over HTTP until the store, the router change, the app wiring and the Postgres test fixtures all exist together.

**Implementation notes:**
- Dependencies in `pyproject.toml`: `psycopg[binary]>=3.2` and `psycopg-pool>=3.2`, plus `testcontainers[postgres]>=4.8` in the `dev` extras. Refresh `uv.lock` through devbox (`devbox shell` init hook / `devbox run` recipes), never with `uv add` or `pip`.
- `storage.py`: `StorageUnavailable` and `PostgresTaskStore` with exactly the interface, pool settings, schema (advisory-locked `CREATE TABLE IF NOT EXISTS`) and SQL in design.md. Read `DATABASE_URL` lazily on `open()`. Make `open()` thread-safe and idempotent, and never let it raise. Wrap `psycopg.OperationalError` and `PoolTimeout` as `StorageUnavailable`.
- Rows map to `Task`: `id` as `str(uuid)`, `created_at.astimezone(UTC)`, `due_date` as `date | None`. The 201 body comes from `INSERT ... RETURNING`.
- `tasks.py`: keep `TaskCreate` and `Task` unchanged (the 422 behaviour of AC-002.6 must stay byte-identical). Delete `TaskStore` and the module-level `store`. Handlers get the store via `request.app.state.task_store`.
- `main.py`: add `create_app(database_url=None)`, which builds the app, middleware, tracing, router and `/health`, `/ready`, `/ping`, `/metrics`, and sets `app.state.task_store`. The lifespan calls `open()`, then tries `ensure_schema()` and logs a warning on failure, and calls `close()` on shutdown. Keep `app = create_app()` module-level. Keep `configure_logging` and `configure_tracing` once per process (module level), not per app.
- `/ready`: `200 {"status": "ready"}` if `store.ready()`, else `JSONResponse(503, {"status": "unavailable"})`. `/health` stays untouched and never touches the store.
- Exception handler for `StorageUnavailable`: `503 {"detail": "Task storage is unavailable"}`, plus a structlog warning `task_storage_unavailable` with method, path and error class, and no body.
- `tests/conftest.py`: keep `client`. Add `database_url` (session, autouse; testcontainers `postgres:16-alpine` or `TEST_DATABASE_URL`; sets `DATABASE_URL`), `empty_database_url`, `make_client`, `unreachable_database_url` and `revivable_postgres`, with the names and behaviour given in design.md "Test seams". With neither Docker nor `TEST_DATABASE_URL`, fail with a clear message instead of skipping.
- `docs/env-vars.md`: a new "Storage" section with `DATABASE_URL` (no default; `postgresql://user:pass@host:port/db`; provided by the gitops entry from Secret `taskboard32-postgres-app`; when it is unset the API answers 503 and `/ready` 503), and `TEST_DATABASE_URL` (tests only).
- Keep mypy strict-clean and bandit-clean (constant SQL with bound parameters only). Change neither the Dockerfile nor `devbox.json` (platform-owned).

**Done when:** the acceptance tests for AC-002.1 to AC-002.6 pass against a real Postgres, the contract check `tests/test_contract.py` passes, the still-valid 001 tests pass (the testers replace the AC-001.4 and AC-001.8 tests that AC-002.2 and AC-002.1 supersede), and `devbox run quality`, `devbox run test` and `devbox run security` are green.
