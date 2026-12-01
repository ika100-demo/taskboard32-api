"""Shared pytest fixtures, including the Postgres seams of spec 002."""

from __future__ import annotations

import os
import socket
import time
import uuid
from collections.abc import Callable, Iterator
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import pytest
from fastapi.testclient import TestClient

from taskboard32_api.main import app

POSTGRES_IMAGE = "postgres:16-alpine"


def _plain_url(url: str) -> str:
    """Return a driver-less postgresql:// URL (testcontainers adds +psycopg2)."""
    scheme, sep, rest = url.partition("://")
    return scheme.split("+", 1)[0] + sep + rest


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _new_container() -> Any:
    try:
        from testcontainers.postgres import PostgresContainer
    except ImportError as exc:  # pragma: no cover - environment problem
        pytest.fail(
            "testcontainers[postgres] is not installed; add it to the dev dependencies "
            f"or set TEST_DATABASE_URL ({exc})"
        )
    return PostgresContainer(POSTGRES_IMAGE)


def _wait_accepting(url: str, timeout: float = 60.0) -> None:
    import psycopg

    deadline = time.monotonic() + timeout
    while True:
        try:
            with psycopg.connect(url, connect_timeout=2):
                return
        except psycopg.OperationalError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.3)


@pytest.fixture(scope="session", autouse=True)
def database_url() -> Iterator[str]:
    """One real Postgres for the session; sets DATABASE_URL."""
    external = os.environ.get("TEST_DATABASE_URL")
    container = None
    if external:
        url = _plain_url(external)
    else:
        try:
            import testcontainers.postgres  # noqa: F401
        except ImportError:
            # Dependencies not added yet (before t1): older tests must not
            # break; tests that need the database fail on their own.
            yield ""
            return
        container = _new_container()
        try:
            container.start()
        except Exception as exc:  # noqa: BLE001
            pytest.fail(
                "Cannot start a Postgres container (is Docker running?). "
                f"Set TEST_DATABASE_URL to use an existing database: {exc}"
            )
        url = _plain_url(container.get_connection_url())
    previous = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    try:
        yield url
    finally:
        if previous is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous
        if container is not None:
            container.stop()


@pytest.fixture()
def empty_database_url(database_url: str) -> str:
    """A fresh, empty database on the session server."""
    try:
        import psycopg
    except ImportError:
        # psycopg arrives with task t1. Until then hand the URL through, so the
        # test fails in its body on the missing service (create_app), not in
        # fixture setup.
        return database_url

    name = f"t_{uuid.uuid4().hex}"
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')  # noqa: S608
    parts = urlsplit(database_url)
    return urlunsplit(parts._replace(path=f"/{name}"))


@pytest.fixture()
def make_client() -> Iterator[Callable[[str], TestClient]]:
    """Factory: a started service instance (lifespan running) on a database URL."""
    from taskboard32_api.main import create_app

    clients: list[TestClient] = []

    def _make(url: str) -> TestClient:
        client = TestClient(create_app(url))
        client.__enter__()
        clients.append(client)
        return client

    yield _make
    for client in reversed(clients):
        try:
            client.__exit__(None, None, None)
        except Exception:  # noqa: BLE001, S110 - already closed by the test
            pass


@pytest.fixture()
def unreachable_database_url() -> str:
    """A URL with nothing listening behind it."""
    return f"postgresql://postgres:postgres@127.0.0.1:{_free_port()}/postgres"


class RevivablePostgres:
    """A Postgres on a fixed host port that a test can start and stop."""

    def __init__(self) -> None:
        self.port = _free_port()
        self.url = f"postgresql://test:test@127.0.0.1:{self.port}/test"
        self._container: Any = None

    def start(self) -> None:
        if self._container is None:
            container = _new_container()
            container.with_bind_ports(5432, self.port)
            container.start()
            self._container = container
        else:
            self._container.get_wrapped_container().start()
        _wait_accepting(self.url)

    def stop(self) -> None:
        if self._container is not None:
            self._container.get_wrapped_container().stop(timeout=2)

    def destroy(self) -> None:
        if self._container is not None:
            try:
                self._container.stop()
            finally:
                self._container = None


@pytest.fixture()
def revivable_postgres() -> Iterator[RevivablePostgres]:
    """Starts stopped; start() and stop() bring the database up and down."""
    db = RevivablePostgres()
    try:
        yield db
    finally:
        db.destroy()


@pytest.fixture()
def client() -> TestClient:
    """A TestClient for the FastAPI application."""
    return TestClient(app)
