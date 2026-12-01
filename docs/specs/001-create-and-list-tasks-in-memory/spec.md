---
spec_id: 001-create-and-list-tasks-in-memory
title: Create and list tasks in memory
status: done
priority: P1
shape: service-python
---

# 001 — Create and list tasks in memory

## Problem

The Task API has no tasks yet: it answers health checks and nothing else, so no client can record work or see what is planned. Users want to note a task with a title and, if they want, a due date, and see all their tasks in one list. This first feature keeps tasks only in the running service's memory, because there is no database yet. It gives clients a working API to build against now.

## Stories

As an API client, I want to create a task with a title and an optional due date, so that I can record a piece of work.

As an API client, I want to list all tasks created so far, so that I can see what work is planned and when it is due.

## Acceptance criteria

- **AC-001.1** Given a running service, when a client sends `POST /tasks` with the JSON body `{"title": "Write report", "due_date": "2026-12-24"}`, then the response is `201` with a JSON object holding `id` (a non-empty string), `title` `"Write report"`, `due_date` `"2026-12-24"` and `created_at` (an ISO 8601 UTC timestamp). (smoke)
- **AC-001.2** Given a running service, when a client sends `POST /tasks` with the body `{"title": "Call Alice"}` (no `due_date`) or with `"due_date": null`, then the response is `201` and the task's `due_date` is `null`.
- **AC-001.3** Given tasks were created, when a client sends `GET /tasks`, then the response is `200` with a JSON array of every created task, each with the same `id`, `title`, `due_date` and `created_at` as returned on creation, ordered oldest first. (smoke)
- ~~**AC-001.4**~~ superseded by AC-002.2 on 2026-12-01: Given no task was created since the service started, when a client sends `GET /tasks`, then the response is `200` with an empty JSON array `[]`.
- **AC-001.5** Given a `POST /tasks` whose `title` is missing, not a string, empty, only whitespace, or longer than 200 characters after trimming, when it is sent, then the response is `422` with an error naming the field `title`, and `GET /tasks` does not contain a new task.
- **AC-001.6** Given a `POST /tasks` whose `due_date` is not a calendar date in the form `YYYY-MM-DD` (for example `"24.12.2026"`, `"2026-02-30"` or `"2026-12-24T10:00:00Z"`), when it is sent, then the response is `422` with an error naming the field `due_date`, and no task is created.
- **AC-001.7** Given a title with leading or trailing whitespace such as `"  Buy milk  "`, when the task is created, then the stored and returned `title` is `"Buy milk"`.
- ~~**AC-001.8**~~ superseded by AC-002.1 on 2026-12-01: Given tasks were created, when the service restarts, then `GET /tasks` returns `[]`, because tasks are kept in memory only.

## Non-goals

- Persistent storage (a database); tasks are lost on restart and are not shared between replicas.
- Reading, updating, completing or deleting a single task.
- Filtering, sorting options, search and pagination of the list.
- Users, ownership and authentication of task data: any caller who can reach the service may create and list all tasks; authentication follows in a later spec.
- Due times and time zones; a due date is a calendar date only.

## Assumptions

- **A1** The endpoints are `POST /tasks` and `GET /tasks` (other option: a versioned prefix such as `/api/v1/tasks`; affects AC-001.1 to AC-001.6).
- **A2** A task `id` is a server-generated UUID string (other option: a sequential integer; affects AC-001.1, AC-001.3).
- **A3** `due_date` is an ISO 8601 calendar date `YYYY-MM-DD`; dates in the past are accepted (other option: reject past dates; affects AC-001.1, AC-001.6).
- **A4** A title is trimmed and must hold 1 to 200 characters after trimming (other option: no trimming, or another limit; affects AC-001.5, AC-001.7).
- **A5** Validation errors answer `422` in the framework's standard error format naming the field (other option: `400` with a custom error body; affects AC-001.5, AC-001.6).
- **A6** The list is ordered by creation, oldest first, and returns all tasks without pagination (other option: newest first, or paged; affects AC-001.3).
- **A7** Each task carries a server-set `created_at` UTC timestamp so the order is visible (other option: no timestamp; affects AC-001.1, AC-001.3).
- **A8** Unknown fields in the request body are ignored (other option: reject with `422`; affects AC-001.1).
- **A9** There is no cap on the number of tasks kept in memory (other option: a cap such as 10,000 tasks answering `409` when reached; affects new criterion).
- **A10** Duplicate titles are allowed; each `POST` creates a new task (other option: reject duplicates with `409`; affects AC-001.1).

## Open questions

- ~~May any caller who reaches the service create and list all tasks without authentication? (suggested: yes for this in-memory feature, authentication follows in a later spec; affects AC-001.1, AC-001.3)~~ Answered 2026-12-01: yes, no authentication; folded into Non-goals.

<!-- Priority levels (spec 196) for the product-manager's PRIORITY line: P0 an outage, data loss, a security problem, or something that blocks all other work; P1 a normal bug or feature; the fallback when nothing signals urgency; P2 cosmetic, a convenience, or something with an easy workaround. A reason is "P<n>: <phrase>", one of: P0: outage, data loss, security problem, blocks all other work; P1: normal bug or feature; P2: cosmetic, convenience, easy workaround. -->

## Changelog

- 2026-12-01 created
- 2026-12-01 priority P1 proposed: P1: normal bug or feature
- 2026-12-01 amended: access question answered (no authentication, any caller may create and list tasks), folded into Non-goals
- 2026-12-01 approved
- 2026-12-01 building
- 2026-12-01 done
- 2026-12-01 AC-001.8 superseded by AC-002.1
- 2026-12-01 AC-001.4 superseded by AC-002.2
