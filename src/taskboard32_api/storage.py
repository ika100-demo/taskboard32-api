"""Postgres-backed task storage."""

from __future__ import annotations

import os
import threading
from datetime import UTC, date
from typing import Any
from uuid import uuid4

import psycopg
import structlog
from psycopg_pool import ConnectionPool, PoolTimeout

from .tasks import Task

log = structlog.get_logger()

_SCHEMA_LOCK_KEY = 700200201

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tasks (
    seq        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id         uuid        NOT NULL UNIQUE,
    title      text        NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
    due_date   date        NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
)
"""
_INSERT_SQL = (
    "INSERT INTO tasks (id, title, due_date) VALUES (%s, %s, %s) "
    "RETURNING id, title, due_date, created_at"
)
_LIST_SQL = "SELECT id, title, due_date, created_at FROM tasks ORDER BY created_at, seq"


class StorageUnavailable(Exception):  # noqa: N818 - name fixed by the design
    """The database cannot be reached."""


def _to_task(row: tuple[Any, ...]) -> Task:
    task_id, title, due_date, created_at = row
    return Task(
        id=str(task_id),
        title=title,
        due_date=due_date,
        created_at=created_at.astimezone(UTC),
    )


class PostgresTaskStore:
    """Tasks in one Postgres table, through a connection pool."""

    def __init__(self, database_url: str | None = None) -> None:
        self._database_url = database_url
        self._pool: ConnectionPool | None = None
        self._lock = threading.Lock()
        self._schema_done = False

    def open(self) -> None:
        """Create and open the pool (idempotent, thread-safe, never raises)."""
        with self._lock:
            if self._pool is not None:
                return
            url = self._database_url or os.environ.get("DATABASE_URL")
            if not url:
                log.error("database_url_missing")
                return
            try:
                pool = ConnectionPool(
                    url,
                    min_size=1,
                    max_size=5,
                    open=False,
                    timeout=3.0,
                    check=ConnectionPool.check_connection,
                    kwargs={"connect_timeout": 3, "options": "-c statement_timeout=4000"},
                )
                pool.open(wait=False)
            except Exception as exc:  # noqa: BLE001
                log.error("storage_open_failed", error=type(exc).__name__)
                return
            self._pool = pool

    def close(self) -> None:
        with self._lock:
            pool, self._pool = self._pool, None
        if pool is not None:
            try:
                pool.close()
            except Exception as exc:  # noqa: BLE001
                log.warning("storage_close_failed", error=type(exc).__name__)

    def _get_pool(self) -> ConnectionPool:
        self.open()
        pool = self._pool
        if pool is None:
            raise StorageUnavailable("DATABASE_URL is not set")
        return pool

    def ensure_schema(self, timeout: float | None = None) -> None:
        if self._schema_done:
            return
        pool = self._get_pool()
        try:
            with pool.connection(timeout=timeout) as conn:
                conn.execute("SELECT pg_advisory_xact_lock(%s)", (_SCHEMA_LOCK_KEY,))
                conn.execute(_SCHEMA_SQL)
        except (psycopg.OperationalError, PoolTimeout) as exc:
            raise StorageUnavailable(type(exc).__name__) from exc
        self._schema_done = True

    def add(self, title: str, due_date: date | None) -> Task:
        self.ensure_schema()
        pool = self._get_pool()
        try:
            with pool.connection() as conn:
                row = conn.execute(_INSERT_SQL, (uuid4(), title, due_date)).fetchone()
        except (psycopg.OperationalError, PoolTimeout) as exc:
            raise StorageUnavailable(type(exc).__name__) from exc
        if row is None:  # pragma: no cover - INSERT RETURNING always yields a row
            raise StorageUnavailable("no row returned")
        return _to_task(row)

    def list(self) -> list[Task]:
        self.ensure_schema()
        pool = self._get_pool()
        try:
            with pool.connection() as conn:
                rows = conn.execute(_LIST_SQL).fetchall()
        except (psycopg.OperationalError, PoolTimeout) as exc:
            raise StorageUnavailable(type(exc).__name__) from exc
        return [_to_task(row) for row in rows]

    def ready(self) -> bool:
        try:
            self.ensure_schema(timeout=0.5)
            pool = self._get_pool()
            with pool.connection(timeout=0.5) as conn:
                conn.execute("SET LOCAL statement_timeout = 500")
                conn.execute("SELECT 1")
        except (StorageUnavailable, psycopg.Error, PoolTimeout):
            return False
        return True
