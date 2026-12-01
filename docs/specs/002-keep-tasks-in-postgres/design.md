# Design — 002 Keep tasks in Postgres

## Decisions

- **Driver: psycopg 3 (`psycopg[binary]`) with `psycopg_pool.ConnectionPool`, sync.** The existing handlers are sync (FastAPI runs them in its threadpool), the binary wheel bundles libpq for the `python:3.12-slim` image on amd64 and arm64, and the pool reconnects by itself when the database comes back (system "Timeouts"). No ORM and no migration tool: one table, created idempotently at startup (spec note). Outlives this feature, so it needs an ADR (see "ADR" below).
- **Storage lives in a new module `storage.py`** (`PostgresTaskStore`, `StorageUnavailable`). `tasks.py` keeps the models and the router and gets the store from `request.app.state.task_store`. The in-memory `TaskStore` is removed.
- **App factory.** `main.py` gets `create_app(database_url: str | None = None) -> FastAPI` and keeps `app = create_app()` for uvicorn and the contract check. Each app owns one store (one pool), so a test can run a second instance on the same database (AC-002.3) or restart one (AC-002.1).
- **Config is read late.** The store reads `DATABASE_URL` when it first opens its pool (app startup or the first request), not at import. That lets tests import `main.app` and set the variable in a session fixture. It also covers `TestClient(app)` used without `with`, which never runs the lifespan (the default `contract_send` and the `client` fixture do this).
- **A start without a database never crashes** (AC-002.5, spec note). `pool.open(wait=False)` never raises. A schema attempt at startup that fails is logged as a warning. The schema is then created on the first successful connection. A missing `DATABASE_URL` is logged as an error and treated as "storage unavailable" (503), not as a crash.
- **Ordering:** `ORDER BY created_at, seq`. `created_at` comes from the database (`clock_timestamp()`), so instances with skewed clocks agree, and `seq` is an identity column that breaks ties (spec note, AC-002.1). Every Task returned (201 and lists) is built from the stored row (`RETURNING`), so values are byte-identical later. `created_at` is converted to UTC in Python before it is serialized.
- **Unavailable → 503:** `psycopg.OperationalError` (connection refused or broken, `QueryCanceled` on statement timeout), `psycopg_pool.PoolTimeout` and a missing `DATABASE_URL` are raised as `StorageUnavailable`. One app exception handler turns that into `503 {"detail": "Task storage is unavailable"}` and logs `task_storage_unavailable` (method, path, error class; never the body) (AC-002.4). The INSERT runs in one transaction, so a failure before commit stores nothing.
- **Validation runs before storage.** A 422 never touches the database, even when it is down. `TaskCreate` stays as it is, so the 422 body keeps `missing` / `string_too_short` / `string_too_long` at `["body", "title"]` (AC-002.6, contract rules).
- **Concurrent schema creation:** `CREATE TABLE IF NOT EXISTS` runs inside a transaction that first takes `pg_advisory_xact_lock(<constant>)`, because two replicas starting at once can otherwise collide on `pg_type`.
- **Tests run against a real Postgres via `testcontainers[postgres]`** (spec note), or against the URL in `TEST_DATABASE_URL` when it is set (for runners without Docker). GitHub-hosted runners and local Docker cover CI and dev without changing the platform-owned `devbox.json` packages or `ci.yml`. A test run without Docker and without `TEST_DATABASE_URL` fails loudly and is never skipped.
- **Superseded tests.** AC-002.1 replaces AC-001.8 and AC-002.2 replaces AC-001.4. `test_list_empty_after_start` and `test_restart_empties_store` in `tests/test_tasks.py` now contradict the spec, and the testers replace them. The other 001 tests stay valid and run against the session database.
- No note of the spec is departed from.

### ADR

Needed: "Tasks are stored in Postgres through psycopg 3 and psycopg_pool, with the schema created idempotently at startup and no ORM or migration tool; tests use testcontainers". It must be created with `cplat adr add postgres-task-storage --decision "<that line>"`. This architect run had no shell, so the ADR is still pending (see the report).

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard32_api/storage.py` | `PostgresTaskStore` (pool, schema, `add`, `list`, `ready`), `StorageUnavailable` | new |
| `src/taskboard32_api/tasks.py` | `TaskCreate`, `Task`, router using the app's store; in-memory store removed | changed |
| `src/taskboard32_api/main.py` | `create_app`, lifespan (open/close store), `/ready` checks the database, 503 handler | changed |
| `tests/conftest.py` | Postgres fixtures (below) | changed |
| `pyproject.toml`, `uv.lock` | `psycopg[binary]>=3.2`, `psycopg-pool>=3.2`; dev: `testcontainers[postgres]>=4.8` | changed |
| `docs/env-vars.md` | `DATABASE_URL` | changed |

### Interfaces

```python
# storage.py
class StorageUnavailable(Exception): ...

class PostgresTaskStore:
    def __init__(self, database_url: str | None = None) -> None: ...  # None: read DATABASE_URL on open
    def open(self) -> None: ...            # idempotent, thread-safe, never raises; pool.open(wait=False)
    def close(self) -> None: ...
    def ensure_schema(self) -> None: ...   # raises StorageUnavailable; no-op once done
    def add(self, title: str, due_date: date | None) -> Task: ...   # raises StorageUnavailable
    def list(self) -> list[Task]: ...                               # raises StorageUnavailable
    def ready(self) -> bool: ...           # True iff connection + SELECT 1 (+ schema) within 500 ms

# main.py
def create_app(database_url: str | None = None) -> FastAPI: ...
app = create_app()
```

Pool settings: `min_size=1`, `max_size=5`, `open=False`, `timeout=3.0` (wait for a connection), `check=ConnectionPool.check_connection` (a connection that broke while the database was down is dropped and not handed out), and `kwargs={"connect_timeout": 3, "options": "-c statement_timeout=4000"}`. `ready()` uses `pool.connection(timeout=0.5)` and `SET LOCAL statement_timeout = 500` before `SELECT 1`. Each method opens the store lazily, and `add`, `list` and `ready` call `ensure_schema` until it has succeeded once.

## Contract

Unchanged from the spec's system contract, which is binding. This is the part a caller sees:

- `POST /tasks` with `{"title": str, "due_date": "YYYY-MM-DD" | null (optional)}`. Unknown fields are ignored.
  - `201` returns a Task: `{"id": str (uuid4), "title": str (trimmed, 1..200), "due_date": "YYYY-MM-DD" | null, "created_at": str (ISO 8601, UTC)}`.
  - `422` returns FastAPI's standard `{"detail": [{"type", "loc": ["body", "<field>"], "msg", "input", ...}]}`. For `title`, `type` is `missing`, `string_too_short` (empty or whitespace-only after trim) or `string_too_long` (over 200 after trim). A non-string title also gives 422 at `title`. For `due_date`, a value that is not a real `YYYY-MM-DD` date gives `value_error`. Nothing is stored (AC-002.6).
  - `503` returns `{"detail": "Task storage is unavailable"}` within 5 s when the database cannot be reached. Nothing is stored (AC-002.4).
- `GET /tasks`:
  - `200` returns a JSON array of every Task, ordered `created_at, seq` ascending, or `[]` (AC-002.1, AC-002.2, AC-002.3).
  - `503` returns `{"detail": "Task storage is unavailable"}` within 5 s (AC-002.4).
- `GET /health`: always `200 {"status": "ok"}`, and it never touches the database (AC-002.5).
- `GET /ready`: `200 {"status": "ready"}` when the database answers within 500 ms and the table exists, else `503 {"status": "unavailable"}`. It always answers within 1 s, and turns back to `200` without a restart once the database is reachable (AC-002.5).

### Test seams (fixtures in `tests/conftest.py`, written in t1)

The acceptance tests use these and do not edit `conftest.py`:

- `database_url` (session, autouse): starts one `PostgresContainer("postgres:16-alpine")`, or uses `TEST_DATABASE_URL`. It sets `os.environ["DATABASE_URL"]` (driver-less `postgresql://` form) and yields the URL. `main.app` and the existing `client` fixture use it.
- `empty_database_url`: a fresh, empty database (`CREATE DATABASE t_<uuid hex>`) on the same server, so tests that need no tasks (AC-002.2) do not depend on other tests' data.
- `make_client`: a factory `(database_url: str) -> TestClient` that enters `TestClient(create_app(url))` as a context manager (lifespan runs) and closes it at teardown. Calling it twice with one URL gives two instances (AC-002.3). Closing one and calling it again is a restart (AC-002.1).
- `unreachable_database_url`: `postgresql://postgres:postgres@127.0.0.1:<free port>/postgres` with nothing listening (AC-002.4, AC-002.5).
- `revivable_postgres`: an object with `url` (fixed free host port), `start()` (runs a Postgres container bound to that port and waits until it accepts connections) and `stop()`. It begins stopped, so a test can start the service before the database exists and then bring the database up (AC-002.5), or stop it mid-test.

## Data

Table `tasks`, created at startup by `ensure_schema` (no migration files):

```sql
CREATE TABLE IF NOT EXISTS tasks (
    seq        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id         uuid        NOT NULL UNIQUE,
    title      text        NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
    due_date   date        NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
-- add:  INSERT INTO tasks (id, title, due_date) VALUES (%s, %s, %s) RETURNING id, title, due_date, created_at
-- list: SELECT id, title, due_date, created_at FROM tasks ORDER BY created_at, seq
```

All SQL uses constant strings with bound parameters (bandit). The env var `DATABASE_URL` is provided by the gitops entry from Secret `taskboard32-postgres-app` (spec "Provided by the system"). There is no gitops change.
