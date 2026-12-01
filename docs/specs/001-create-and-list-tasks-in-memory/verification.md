# Verification — 001 Create and list tasks in memory

**Result:** pass
**Commit:** 5d5d03f · **Base:** c10cea4 · **Trace:** 8/8 criteria named by tests (missing: none)

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-001.1 | met | `tests/test_tasks.py::test_create_task_with_due_date`, `::test_smoke_create_task` | `src/taskboard32_api/tasks.py:73-77`, `:53-62` | asserts 201, non-empty string `id`, `title` "Write report", `due_date` "2026-12-24", `created_at` parsed as ISO 8601 with zero UTC offset (a naive timestamp would fail `utcoffset() == timedelta(0)`) |
| AC-001.2 | met | `tests/test_tasks.py::test_create_task_without_due_date` (both: absent and `null`) | `src/taskboard32_api/tasks.py:19`, `:31-32`, `:76` | asserts 201 and `due_date is None` |
| AC-001.3 | met | `tests/test_tasks.py::test_list_tasks_oldest_first`, `::test_smoke_list_tasks`, `::test_smoke_list_tasks_readonly` | `src/taskboard32_api/tasks.py:64-66`, `:80-83` | asserts 200, a JSON array, created tasks in creation order and equal field-for-field to the creation responses; filters to its own tasks because the `client` fixture shares the module-level store with other tests |
| AC-001.4 | met | `tests/test_tasks.py::test_list_empty_after_start` | `src/taskboard32_api/tasks.py:69`, `:80-83` | fresh process; asserts exactly `{"status": 200, "body": []}` |
| AC-001.5 | met | `tests/test_tasks.py::test_invalid_title_rejected` (missing, 123, null, "", whitespace, 201 chars, 201 chars after trim), `::test_title_of_200_chars_accepted` | `src/taskboard32_api/tasks.py:18`, `:21-26` | asserts 422, a `detail` item whose `loc` ends in `title`, and an unchanged `GET /tasks` id list; boundary 200 accepted |
| AC-001.6 | met | `tests/test_tasks.py::test_invalid_due_date_rejected` ("24.12.2026", "2026-02-30", "2026-12-24T10:00:00Z") | `src/taskboard32_api/tasks.py:14`, `:28-36` | asserts 422, `loc` ending in `due_date`, no new task; covers all three spec examples (format, impossible date, datetime) |
| AC-001.7 | met | `tests/test_tasks.py::test_title_is_trimmed` | `src/taskboard32_api/tasks.py:26` | asserts returned and listed (stored) title "Buy milk" |
| AC-001.8 | met | `tests/test_tasks.py::test_restart_empties_store` | `src/taskboard32_api/tasks.py:69` | two successive fresh processes each start with `[]` after the previous one created a task |

## Non-goals

No persistence, no single-task read/update/delete routes, no filtering/sorting/pagination parameters, no auth, no due times. `main.py` only imports `tasks` and adds `app.include_router(tasks.router)` (`src/taskboard32_api/main.py:13`, `:26`); health, ready, ping and metrics endpoints unchanged. ✔

## Deviations from the plan

- `tests/test_tasks.py` is in no task's `files`: the acceptance tests written red-first from the spec; acceptable.
- `docs/specs/001-.../{spec,design,plan}.md` changed: status `building`, design and plan written by the spec workflow; acceptable.
- Task t1 is `done: true`. No `ux.md` (API only).

## Contract

Matches `design.md`: `POST /tasks` 201 with `id` (uuid4), trimmed `title`, `due_date` `YYYY-MM-DD` or null, `created_at` UTC; 422 in FastAPI's standard body with `loc` `["body", "<field>"]`; `GET /tasks` 200 array in insertion order; title validated as a string by a before-validator, `due_date` by regex plus `date.fromisoformat` rather than lax pydantic `date`. ✔

## Notes (not blocking)

- `_DATE_RE` uses `\d` and `$`, which also match non-ASCII digits and a trailing newline; `date.fromisoformat` rejects those inputs afterwards, so behaviour stays within AC-001.6. Using `[0-9]` and `\Z` would be a sturdier choice.
- Reviewer departure: Bash was denied in this session, so the review used the files at HEAD and `git diff --stat` instead of the full per-file diffs.

## Mutation check (report only)

11 of 12 mutants of the changed code were caught by the acceptance tests (92 %; spec 152, report only).

Survived (a test that names the criterion would fail if it checked this):
- `src/taskboard32_api/tasks.py:18 1 → 2`
