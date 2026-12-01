---
spec_id: 001-create-and-list-tasks-in-memory
shape: service-python
spec_hash: 633eeb23ad9d
summary: In-memory POST /tasks and GET /tasks with validation
tasks:
  - id: t1
    title: Add tasks module (models, in-memory store, router) and wire it into the app
    files: [src/taskboard32_api/tasks.py, src/taskboard32_api/main.py]
    covers: [AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6, AC-001.7, AC-001.8]
    parallel_safe: false
    depends_on: []
    done: true
---

## t1 — Add tasks module (models, in-memory store, router) and wire it into the app

**Files:** src/taskboard32_api/tasks.py, src/taskboard32_api/main.py
**Covers:** AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6, AC-001.7, AC-001.8
**Goal:** Implement the contract in design.md: create and list tasks held in process memory, with title and due date validation, and include the router in the app. One task because the router is unreachable until `main.py` includes it, so no check could pass on the module alone.

**Implementation notes:**
- `TaskCreate`: `title: str` with a before-validator that rejects non-strings and strips whitespace, then enforces 1..200 chars; `due_date: str | None = None` checked against `^\d{4}-\d{2}-\d{2}$` and `date.fromisoformat`, raising `ValueError` on failure so the 422 `loc` is `["body", "due_date"]`.
- `Task` response model: `id: str`, `title: str`, `due_date: date | None`, `created_at: datetime` (UTC, timezone-aware); `due_date` serializes as `YYYY-MM-DD`.
- `TaskStore` with a lock, `add` (uuid4 id, `datetime.now(UTC)`) and `list` (copy, insertion order); one module-level instance.
- `router = APIRouter(prefix="/tasks", tags=["tasks"])`: `POST ""` with `status_code=201`, `GET ""` returning `list[Task]`. Sync handlers, like the existing endpoints.
- `main.py`: `app.include_router(tasks.router)`; no other change. Keep mypy strict-clean and structlog logging as is.

**Done when:** the acceptance tests for AC-001.1 to AC-001.8 pass, including the smoke tests for AC-001.1 and AC-001.3, and `devbox run quality` and `devbox run test` are green.
