"""Acceptance tests for spec 001: create and list tasks in memory."""

from __future__ import annotations

import json
import subprocess
import sys
import textwrap
import uuid
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient


def _ids(client: TestClient) -> list[str]:
    response = client.get("/tasks")
    assert response.status_code == 200
    return [task["id"] for task in response.json()]


def _run_fresh_process(code: str) -> object:
    """Run code in a new Python process (a fresh app, so an empty store); return its JSON."""
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-c", textwrap.dedent(code)],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_create_task_with_due_date(client: TestClient) -> None:  # AC-001.1
    response = client.post("/tasks", json={"title": "Write report", "due_date": "2026-12-24"})
    assert response.status_code == 201
    body = response.json()
    assert isinstance(body["id"], str)
    assert body["id"]
    assert body["title"] == "Write report"
    assert body["due_date"] == "2026-12-24"
    created = datetime.fromisoformat(body["created_at"].replace("Z", "+00:00"))
    assert created.utcoffset() == timedelta(0)


@pytest.mark.parametrize(
    "payload", [{"title": "Call Alice"}, {"title": "Call Alice", "due_date": None}]
)
def test_create_task_without_due_date(client: TestClient, payload: dict) -> None:  # AC-001.2
    response = client.post("/tasks", json=payload)
    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Call Alice"
    assert body["due_date"] is None


def test_list_tasks_oldest_first(client: TestClient) -> None:  # AC-001.3
    created = []
    for i, due in enumerate(["2026-12-24", None, "2027-01-01"]):
        payload = {"title": f"order-{uuid.uuid4()}-{i}", "due_date": due}
        response = client.post("/tasks", json=payload)
        assert response.status_code == 201
        created.append(response.json())
    response = client.get("/tasks")
    assert response.status_code == 200
    listed = response.json()
    assert isinstance(listed, list)
    ids = [task["id"] for task in listed]
    mine = [task for task in listed if task["id"] in {c["id"] for c in created}]
    assert [t["id"] for t in mine] == [c["id"] for c in created]
    assert mine == created
    assert len(ids) == len(set(ids))


def test_list_empty_after_start() -> None:  # AC-001.4
    code = """
        from fastapi.testclient import TestClient
        from taskboard32_api.main import app
        import json
        r = TestClient(app).get("/tasks")
        print(json.dumps({"status": r.status_code, "body": r.json()}))
    """
    assert _run_fresh_process(code) == {"status": 200, "body": []}


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"due_date": "2026-12-24"},
        {"title": 123},
        {"title": None},
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 201},
        {"title": "  " + "x" * 201 + "  "},
    ],
)
def test_invalid_title_rejected(client: TestClient, payload: dict) -> None:  # AC-001.5
    before = _ids(client)
    response = client.post("/tasks", json=payload)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert any(item["loc"][-1] == "title" for item in detail)
    assert _ids(client) == before


def test_title_of_200_chars_accepted(client: TestClient) -> None:  # AC-001.5
    response = client.post("/tasks", json={"title": "x" * 200})
    assert response.status_code == 201


@pytest.mark.parametrize("due", ["24.12.2026", "2026-02-30", "2026-12-24T10:00:00Z"])
def test_invalid_due_date_rejected(client: TestClient, due: str) -> None:  # AC-001.6
    before = _ids(client)
    response = client.post("/tasks", json={"title": "Bad date", "due_date": due})
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert any(item["loc"][-1] == "due_date" for item in detail)
    assert _ids(client) == before


def test_title_is_trimmed(client: TestClient) -> None:  # AC-001.7
    response = client.post("/tasks", json={"title": "  Buy milk  "})
    assert response.status_code == 201
    assert response.json()["title"] == "Buy milk"
    listed = {t["id"]: t for t in client.get("/tasks").json()}
    assert listed[response.json()["id"]]["title"] == "Buy milk"


def test_restart_empties_store() -> None:  # AC-001.8
    code = """
        from fastapi.testclient import TestClient
        from taskboard32_api.main import app
        import json
        c = TestClient(app)
        before = c.get("/tasks")
        post = c.post("/tasks", json={"title": "gone after restart"})
        after = c.get("/tasks")
        print(json.dumps([before.status_code, before.json(), post.status_code, len(after.json())]))
    """
    # each new process starts empty, creates one task and sees exactly that one
    assert _run_fresh_process(code) == [200, [], 201, 1]
    assert _run_fresh_process(code) == [200, [], 201, 1]


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_create_task(smoke_base_url: str) -> None:  # AC-001.1
    import httpx

    title = f"smoke-{uuid.uuid4()}"
    response = httpx.post(
        smoke_base_url + "/tasks", json={"title": title, "due_date": "2026-12-24"}, timeout=10
    )
    assert response.status_code == 201
    body = response.json()
    assert body["id"]
    assert body["title"] == title
    assert body["due_date"] == "2026-12-24"
    created = datetime.fromisoformat(body["created_at"].replace("Z", "+00:00"))
    assert created.utcoffset() == timedelta(0)


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_list_tasks(smoke_base_url: str) -> None:  # AC-001.3
    import httpx

    title = f"smoke-{uuid.uuid4()}"
    created = httpx.post(smoke_base_url + "/tasks", json={"title": title}, timeout=10)
    assert created.status_code == 201
    listed = httpx.get(smoke_base_url + "/tasks", timeout=10)
    assert listed.status_code == 200
    assert created.json() in listed.json()


@pytest.mark.smoke
def test_smoke_list_tasks_readonly(smoke_base_url: str) -> None:  # AC-001.3
    import httpx

    response = httpx.get(smoke_base_url + "/tasks", timeout=10)
    assert response.status_code == 200
    assert isinstance(response.json(), list)
