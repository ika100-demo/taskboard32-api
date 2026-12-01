"""Acceptance tests for spec 002: keep tasks in Postgres."""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

RevivablePostgres = Any
MakeClient = Callable[[str], TestClient]
UNAVAILABLE = {"detail": "Task storage is unavailable"}


def _wait_for(check: Callable[[], bool], seconds: float = 40.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            if check():
                return True
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.5)
    return False


def test_tasks_survive_restart(  # AC-002.1
    empty_database_url: str, make_client: MakeClient
) -> None:
    first = make_client(empty_database_url)
    created = []
    for i, due in enumerate(["2026-12-24", None, "2027-01-01"]):
        response = first.post("/tasks", json={"title": f"keep-{i}", "due_date": due})
        assert response.status_code == 201
        created.append(response.json())
    first.__exit__(None, None, None)

    second = make_client(empty_database_url)
    response = second.get("/tasks")
    assert response.status_code == 200
    assert response.json() == created


def test_empty_database_lists_nothing(  # AC-002.2
    empty_database_url: str, make_client: MakeClient
) -> None:
    response = make_client(empty_database_url).get("/tasks")
    assert response.status_code == 200
    assert response.json() == []


def test_created_task_visible_from_another_instance(  # AC-002.3
    empty_database_url: str, make_client: MakeClient
) -> None:
    one = make_client(empty_database_url)
    other = make_client(empty_database_url)
    response = one.post("/tasks", json={"title": "Write report", "due_date": "2026-12-24"})
    assert response.status_code == 201
    task = response.json()
    assert task["title"] == "Write report"
    assert task["due_date"] == "2026-12-24"
    assert one.get("/tasks").json() == [task]
    assert other.get("/tasks").json() == [task]


def test_unreachable_database_answers_503(  # AC-002.4
    unreachable_database_url: str, make_client: MakeClient
) -> None:
    client = make_client(unreachable_database_url)
    for send in (
        lambda: client.post("/tasks", json={"title": "Write report", "due_date": "2026-12-24"}),
        lambda: client.get("/tasks"),
    ):
        started = time.monotonic()
        response = send()
        assert time.monotonic() - started < 5
        assert response.status_code == 503
        assert response.json() == UNAVAILABLE


def test_failed_post_stores_nothing(  # AC-002.4
    revivable_postgres: RevivablePostgres, make_client: MakeClient
) -> None:
    revivable_postgres.start()
    client = make_client(revivable_postgres.url)
    assert client.get("/tasks").status_code == 200
    revivable_postgres.stop()

    title = f"lost-{uuid.uuid4()}"
    started = time.monotonic()
    response = client.post("/tasks", json={"title": title})
    assert time.monotonic() - started < 5
    assert response.status_code == 503
    assert response.json() == UNAVAILABLE
    started = time.monotonic()
    assert client.get("/tasks").status_code == 503
    assert time.monotonic() - started < 5

    revivable_postgres.start()
    assert _wait_for(lambda: client.get("/tasks").status_code == 200)
    assert title not in [task["title"] for task in client.get("/tasks").json()]


def test_unreachable_database_ready_503_health_200(  # AC-002.5
    unreachable_database_url: str, make_client: MakeClient
) -> None:
    client = make_client(unreachable_database_url)  # the start must not crash
    started = time.monotonic()
    ready = client.get("/ready")
    assert time.monotonic() - started < 1.5
    assert ready.status_code == 503
    assert ready.json() == {"status": "unavailable"}
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}


def test_ready_recovers_without_restart(  # AC-002.5
    revivable_postgres: RevivablePostgres, make_client: MakeClient
) -> None:
    client = make_client(revivable_postgres.url)  # started before the database exists
    assert client.get("/ready").status_code == 503
    assert client.get("/health").status_code == 200

    revivable_postgres.start()
    assert _wait_for(lambda: client.get("/ready").status_code == 200)
    assert client.get("/ready").json() == {"status": "ready"}
    assert client.get("/health").status_code == 200


@pytest.mark.parametrize(
    ("payload", "rule"),
    [
        ({}, "missing"),
        ({"due_date": "2026-12-24"}, "missing"),
        ({"title": ""}, "string_too_short"),
        ({"title": "   "}, "string_too_short"),
        ({"title": "x" * 201}, "string_too_long"),
        ({"title": "  " + "x" * 201 + "  "}, "string_too_long"),
    ],
)
def test_invalid_title_422_and_nothing_stored(  # AC-002.6
    empty_database_url: str, make_client: MakeClient, payload: dict, rule: str
) -> None:
    client = make_client(empty_database_url)
    response = client.post("/tasks", json=payload)
    assert response.status_code == 422
    items = [i for i in response.json()["detail"] if i["loc"] == ["body", "title"]]
    assert len(items) == 1
    assert items[0]["type"] == rule
    assert items[0]["msg"]
    listed = client.get("/tasks")
    assert listed.status_code == 200
    assert listed.json() == []
