"""Tasks: models, in-memory store and router."""

from __future__ import annotations

import re
import threading
import uuid
from datetime import UTC, date, datetime
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field, field_validator

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    due_date: str | None = None

    @field_validator("title", mode="before")
    @classmethod
    def _strip_title(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("title must be a string")
        return value.strip()

    @field_validator("due_date")
    @classmethod
    def _check_due_date(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not _DATE_RE.match(value):
            raise ValueError("due_date must be a date in YYYY-MM-DD format")
        date.fromisoformat(value)  # raises ValueError for impossible dates
        return value


class Task(BaseModel):
    id: str
    title: str
    due_date: date | None
    created_at: datetime


class TaskStore:
    """Thread-safe in-memory task store; contents are lost on restart."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tasks: list[Task] = []

    def add(self, title: str, due_date: date | None) -> Task:
        task = Task(
            id=str(uuid.uuid4()),
            title=title,
            due_date=due_date,
            created_at=datetime.now(UTC),
        )
        with self._lock:
            self._tasks.append(task)
        return task

    def list(self) -> list[Task]:
        with self._lock:
            return list(self._tasks)


store = TaskStore()
router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("", status_code=201)
def create_task(payload: TaskCreate) -> Task:
    """Create a task."""
    due = date.fromisoformat(payload.due_date) if payload.due_date else None
    return store.add(payload.title, due)


@router.get("")
def list_tasks() -> list[Task]:
    """List tasks, oldest first."""
    return store.list()
