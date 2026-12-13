import json
import logging
import sys
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

CORRELATION_HEADER = "X-Correlation-Id"
request_correlation_id: ContextVar[str | None] = ContextVar("request_correlation_id", default=None)
logger = logging.getLogger(__package__)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
        }
        if correlation_id := getattr(record, "correlation_id", None):
            entry["correlation_id"] = correlation_id
        if event := getattr(record, "event", None):
            entry["event"] = event
            entry["counts"] = getattr(record, "counts", {})
        if record.exc_info is not None:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry)


def configure_logging(level: str) -> None:
    logger.setLevel(level.upper())
    logger.propagate = False
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        correlation_id = request.headers.get(CORRELATION_HEADER) or uuid4().hex
        request.state.correlation_id = correlation_id
        context = request_correlation_id.set(correlation_id)
        try:
            response = await call_next(request)
        finally:
            request_correlation_id.reset(context)
        response.headers[CORRELATION_HEADER] = correlation_id
        logger.info(
            "%s %s",
            request.method,
            response.status_code,
            extra={"correlation_id": correlation_id},
        )
        return response
