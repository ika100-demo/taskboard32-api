---
spec_id: 002-keep-tasks-in-postgres
title: Keep tasks in Postgres
status: done
priority: P1
shape: service-python
parent: ika100-demo/taskboard32-gitops:001-persistent-tasks-and-web-task-board
---

# 002 — Keep tasks in Postgres

## Problem

The Task API keeps tasks only in its memory: every restart or redeploy of the API loses all tasks, so nobody can rely on it to record work. People also have no way to use the system except by calling the API directly; the Task board web UI still shows only its starter page. This spec makes tasks survive restarts by keeping them in a Postgres database, a new resource of the system, and lets people see and create tasks in the web UI.

## System context

Slice of the system plan `001-persistent-tasks-and-web-task-board` in `ika100-demo/taskboard32-gitops` for `taskboard32-api` (service-python). The system criteria and the contract below are binding: every criterion of this spec implements one of them and names it: `(system AC-<NNN>.<n>)`.

### System criteria

- **AC-001.1** Given a task was created with `POST /tasks` on the Task API, when the API is restarted or redeployed, then `GET /tasks` still returns that task with the same `id`, `title`, `due_date` and `created_at`, ordered oldest first among all tasks.
- **AC-001.2** Given the database cannot be reached, when a client sends `POST /tasks` or `GET /tasks`, then the response is `503` with a JSON error body, no task is created, and the API's readiness check `/ready` answers `503` until the database is reachable again.
- **AC-001.4** Given no task exists, when a person opens the task board, then the page shows the text "No tasks yet" and the form to create a task.
- **AC-001.5** Given the task board is open, when a person enters the title "Write report" and the due date 2026-12-24 in the form and submits it, then the task appears in the list with that title and due date without the person reloading the page, the form is cleared, and `GET /tasks` on the API returns the task.
- **AC-001.6** Given the task board is open, when a person submits the form with an empty or whitespace-only title, or a title longer than 200 characters, then the page shows a message at the title field, keeps the entered values, and no task is created.

### Contract

Provider: `taskboard32-api`. Consumer: `taskboard32-web`, from its server, at the base URL `TASK_API_URL` (dev: `http://taskboard32-api`). No authentication. JSON in and out (`Content-Type: application/json`).

**Task** object: `id` string (UUID), `title` string (trimmed, 1 to 200 characters), `due_date` string `YYYY-MM-DD` or `null`, `created_at` string, ISO 8601 UTC timestamp. Values are identical on creation, in every later list and after any restart.

| Call | Request | Responses |
|---|---|---|
| `GET /tasks` | none | `200` JSON array of every Task, oldest first (by creation), no pagination; `[]` when none exists. `503` `{"detail": "Task storage is unavailable"}` when the database cannot be reached. |
| `POST /tasks` | `{"title": string, "due_date": "YYYY-MM-DD" or null}`; `due_date` may be omitted (= `null`); unknown fields are ignored; past dates are accepted (A5) | `201` the created Task. `422` validation error (see Errors). `503` `{"detail": "Task storage is unavailable"}` when the database cannot be reached; no task is created. |
| `GET /health` | none | `200` `{"status": "ok"}` whenever the process runs, database or not. |
| `GET /ready` | none | `200` when the database answers a check within 500 ms, else `503`; answers within 1 s (the Kubernetes probe timeout). |

The web UI's own probes `/api/health` and `/api/ready` never call the Task API. No events.

### Rules

```yaml
rules:
  - id: missing
    endpoint: POST /tasks
    field: title
    kind: required
    value: true
    provider: taskboard32-api
    consumers: [taskboard32-web]
  - id: string_too_short
    endpoint: POST /tasks
    field: title
    kind: min_length
    value: 1
    provider: taskboard32-api
    consumers: [taskboard32-web]
  - id: string_too_long
    endpoint: POST /tasks
    field: title
    kind: max_length
    value: 200
    provider: taskboard32-api
    consumers: [taskboard32-web]
```

The rule ids are the `type` values FastAPI/pydantic already put into each 422 item, so the API's error body stays exactly as today: a missing `title` answers `type: missing`, an empty one `string_too_short`, one over 200 characters `string_too_long`. Lengths count after trimming leading and trailing whitespace on both sides, so a whitespace-only title is `string_too_short`. A `title` that is not a string also answers 422 at `title`. `due_date` must be a real calendar date `YYYY-MM-DD` or `null` (else 422 at `due_date`, `type: value_error`); no rule kind expresses that format, the web UI's date input only produces valid dates.

### Errors

```yaml
errors:
  status: 422
  body:
    list: detail
    field: loc
    rule: type
    message: msg
  unlisted:
    message: "The task could not be saved. Please try again."
```

A 422 body is `{"detail": [{"loc": ["body", "title"], "msg": "String should have at least 1 character", "type": "string_too_short", ...}]}`. The field is the last element of `loc` (the web UI also accepts `loc` given as the plain field name, as its contract test sends it), and the board shows each item's `msg` at that field. The 503 body is `{"detail": "Task storage is unavailable"}`.

Any other response of `POST /tasks` (503, 5xx, any status other than 201 and 422, a body that is not JSON, a connection error or a timeout) shows the form message "The task could not be saved. Please try again." and keeps the entered values (AC-001.8). Any response of `GET /tasks` other than 200 with a JSON array, a connection error or a timeout shows "Tasks could not be loaded. Please try again later." instead of the list (AC-001.7). The web UI logs status and path of such a response, never the request body.

### Timeouts

- Web server to `GET /tasks`: 5 s total; no retry; on timeout, connection error or unlisted answer the page renders the load error text and still answers the page request with 200.
- Web server to `POST /tasks`: 5 s total; never retried (a retry could create the task twice); on timeout the save error text is shown, values kept.
- API to Postgres: connect timeout 3 s, statement timeout 4 s, so `POST /tasks` and `GET /tasks` answer 503 within 5 s when the database is down or slow; the connection pool reconnects by itself when the database is back, without a restart.
- API `/ready` database check: 500 ms; `/health` never touches the database.

### Contract rules

Copy: `contract/001-persistent-tasks-and-web-task-board.json`, from plan `001-persistent-tasks-and-web-task-board` at `ika100-demo/taskboard32-gitops@4e19663`. The repo's contract check reads it.

| Rule | Endpoint | Field | Kind | Value | Status | Role |
|---|---|---|---|---|---|---|
| missing | POST /tasks | title | required | True | 422 | provider |
| string_too_long | POST /tasks | title | max_length | 200 | 422 | provider |
| string_too_short | POST /tasks | title | min_length | 1 | 422 | provider |

Errors: status 422; body `detail[]` of objects with `loc`, `type`, `msg`; responses the contract does not list: show "The task could not be saved. Please try again.".

### Provided by the system

The gitops part of this plan wires these for this repo; rely on them, do not ask for them again:

- resource `postgres`: env `DATABASE_URL`, `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`

### Notes for this repo

Connection comes from DATABASE_URL (the gitops entry provides it and PG* from the Secret taskboard32-postgres-app).
Create the table idempotently at startup; a startup without a reachable database must not crash the process.
Order by a server-side insertion sequence (created_at, then a serial) so "oldest first" is stable across restarts.
Tests run against a real Postgres (testcontainers or a devbox service), not a mock.

## Stories

<!-- As a <persona>, I want <goal>, so that <benefit>. -->

## Acceptance criteria

- **AC-002.1** Given tasks were created with POST /tasks, when the service is restarted against the same database (same DATABASE_URL), then GET /tasks answers 200 with every one of them, each with the same id, title, due_date and created_at as returned on creation, ordered oldest first (system AC-001.1) (replaces AC-001.8)
- **AC-002.2** Given the database holds no task, when a client sends GET /tasks, then the response is 200 with the empty JSON array [] (system AC-001.4) (replaces AC-001.4)
- **AC-002.3** Given the database is reachable, when a client sends POST /tasks with {"title": "Write report", "due_date": "2026-12-24"}, then the response is 201 with the created task and the next GET /tasks, also from another instance of the service on the same database, contains it with the same fields (system AC-001.5)
- **AC-002.4** Given the database cannot be reached, when a client sends POST /tasks with a valid body or GET /tasks, then the response is 503 with the JSON body {"detail": "Task storage is unavailable"} within 5 seconds, and once the database is reachable again GET /tasks contains no task from that POST (system AC-001.2)
- **AC-002.5** Given the database cannot be reached, also when the service starts, when /ready and /health are called, then /ready answers 503 and /health answers 200, the process keeps running, and /ready answers 200 again without a restart as soon as the database is reachable (system AC-001.2)
- **AC-002.6** Given a POST /tasks whose title is missing, empty, only whitespace or longer than 200 characters after trimming, when it is sent, then the response is 422 with a detail item whose loc is ["body", "title"], whose type is missing, string_too_short or string_too_long as the contract rules name, and whose msg is a non-empty text, and no task is stored in the database (system AC-001.6)

## Non-goals

## Assumptions

<!-- Spec 149: decisions taken by default, approved with the spec. One bullet each: - **A1** <the decision> (other option: <…>; affects AC-…). A revised one is struck through (~~…~~), never deleted. -->

## Open questions

<!-- Only what may not be decided by default (spec 149): security or access, money, destroying or migrating data, or a request too ambiguous to build. Approval is refused while any is open. Strike answered ones (~~…~~) and fold the answer into the criteria. -->

<!-- Priority levels (spec 196) for the product-manager's PRIORITY line: P0 an outage, data loss, a security problem, or something that blocks all other work; P1 a normal bug or feature; the fallback when nothing signals urgency; P2 cosmetic, a convenience, or something with an easy workaround. A reason is "P<n>: <phrase>", one of: P0: outage, data loss, security problem, blocks all other work; P1: normal bug or feature; P2: cosmetic, convenience, easy workaround. -->

## Changelog

- 2026-12-01 created from the system plan, with its criteria (spec 147)
- 2026-12-01 approved
- 2026-12-01 building
- 2026-12-01 done
