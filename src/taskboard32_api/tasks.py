"""Tasks: models and router (storage lives in storage.py)."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Request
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


router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("", status_code=201)
def create_task(payload: TaskCreate, request: Request) -> Task:
    """Create a task."""
    due = date.fromisoformat(payload.due_date) if payload.due_date else None
    task: Task = request.app.state.task_store.add(payload.title, due)
    return task


@router.get("")
def list_tasks(request: Request) -> list[Task]:
    """List tasks, oldest first."""
    tasks: list[Task] = request.app.state.task_store.list()
    return tasks
