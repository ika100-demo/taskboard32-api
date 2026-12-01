# Design — 001 Create and list tasks in memory

## Decisions

- Tasks live in a process-local, lock-guarded list inside a `TaskStore` object in a new `tasks.py` module, served by an `APIRouter` included in `main.py`: the spec has no database, and one module follows the existing flat package layout. Feature-local, so no ADR.
- Paths are `/tasks` without a version prefix (A1); ids are `uuid4` strings (A2).
- Validation uses pydantic with FastAPI's standard 422 body (A5); no custom exception handler. The error `loc` ends in the field name (`["body", "title"]`), which is how "naming the field" (AC-001.5, AC-001.6) is tested.
- `due_date` is validated as a strict string matching `^\d{4}-\d{2}-\d{2}$` and then `date.fromisoformat`, not as pydantic's `date`: pydantic's lax `date` would accept `"2026-12-24T00:00:00Z"` and integers, which AC-001.6 rejects.
- `title` is validated as a strict string: non-strings (numbers, null, lists) give 422 (AC-001.5). A before-validator strips whitespace, then length 1..200 is checked (AC-001.7).
- Unknown body fields are ignored (A8, pydantic default). Duplicate titles and unlimited count are allowed (A9, A10).
- The list is the insertion order of the store, which is oldest first (A6). `created_at` is `datetime.now(UTC)`, serialized as ISO 8601 with `Z` or `+00:00` offset.
- Restart empties the list because the store is created at import time (AC-001.8). Not shared between replicas (non-goal).

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard32_api/tasks.py` | `TaskCreate` and `Task` models, `TaskStore`, `router` with `POST /tasks`, `GET /tasks` | new |
| `src/taskboard32_api/main.py` | `app.include_router(tasks.router)` | changed |

## Contract

`POST /tasks`, request `application/json`: `{"title": str (1..200 chars after trim), "due_date": "YYYY-MM-DD" | null (optional)}`.

- `201` `{"id": str (uuid4), "title": str (trimmed), "due_date": "YYYY-MM-DD" | null, "created_at": str (ISO 8601 UTC)}` (AC-001.1, .2, .7).
- `422` FastAPI standard `{"detail": [{"type": str, "loc": ["body", "<field>"], "msg": str, "input": any}]}` where `<field>` is `title` (missing, not a string, empty or whitespace only, longer than 200 after trimming; AC-001.5) or `due_date` (not a real calendar date in the form `YYYY-MM-DD`, e.g. `"24.12.2026"`, `"2026-02-30"`, `"2026-12-24T10:00:00Z"`, or not a string; AC-001.6). No task is stored on 422. A body that is not valid JSON also gives 422.

`GET /tasks` → `200` JSON array of the task objects above, oldest first, `[]` when empty (AC-001.3, .4). No parameters, no pagination.

No authentication (non-goal). No other status codes are defined.

## Data

In-memory only: `TaskStore` holds `list[Task]` and a `threading.Lock`; methods `add(title, due_date) -> Task` and `list() -> list[Task]` (returns a copy). No migration, no new environment variable, no gitops change.
