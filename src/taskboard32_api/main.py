"""FastAPI entry point for taskboard32-api."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel

from . import __version__, tasks
from .logging_config import configure_logging
from .metrics import MetricsMiddleware
from .storage import PostgresTaskStore, StorageUnavailable
from .tracing import configure_tracing, tracing_enabled

configure_logging(level=os.environ.get("LOG_LEVEL", "INFO"))
if tracing_enabled():
    configure_tracing()

log = structlog.get_logger()


class HealthResponse(BaseModel):
    status: str


def create_app(database_url: str | None = None) -> FastAPI:
    """Build an app that owns one task store (one connection pool)."""
    store = PostgresTaskStore(database_url)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        store.open()
        try:
            store.ensure_schema()
        except StorageUnavailable as exc:
            log.warning("storage_schema_deferred", error=type(exc).__name__)
        try:
            yield
        finally:
            store.close()

    application = FastAPI(title="taskboard32-api", version=__version__, lifespan=lifespan)
    application.state.task_store = store
    application.add_middleware(MetricsMiddleware)
    if tracing_enabled():
        FastAPIInstrumentor.instrument_app(application)
    application.include_router(tasks.router)

    @application.exception_handler(StorageUnavailable)
    async def _storage_unavailable(request: Request, exc: StorageUnavailable) -> JSONResponse:
        log.warning(
            "task_storage_unavailable",
            method=request.method,
            path=request.url.path,
            error=type(exc).__name__,
        )
        return JSONResponse(status_code=503, content={"detail": "Task storage is unavailable"})

    @application.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        """Liveness probe — returns 200 as long as the process is responding."""
        return HealthResponse(status="ok")

    @application.get("/ready", response_model=HealthResponse)
    def ready() -> HealthResponse | JSONResponse:
        """Readiness probe — 200 when the database answers, else 503."""
        if store.ready():
            return HealthResponse(status="ready")
        return JSONResponse(status_code=503, content={"status": "unavailable"})

    @application.get("/ping")
    def ping() -> dict[str, str]:
        """Simple ping endpoint."""
        return {"pong": "taskboard32-api"}

    @application.get("/metrics")
    def metrics() -> Response:
        """Prometheus scrape endpoint."""
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return application


app = create_app()
