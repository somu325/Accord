from dataclasses import dataclass

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import JsonValue, ValidationError
from starlette.exceptions import HTTPException

from .api.v1.responses import ApiError, ApiResponse, ApiStatus, correlation_id, render
from .domain.errors import IllegalTransitionError
from .logging import logger
from .repositories.base import StaleVersionError


class AppError(Exception):
    """Base API error supporting explicit safe user-facing code, message, and next_action."""

    def __init__(
        self,
        *args: object,
        code: str | None = None,
        user_message: str | None = None,
        next_action: str | None = None,
        data: dict[str, JsonValue] | None = None,
    ) -> None:
        super().__init__(*args)
        self.code = code
        self.user_message = user_message
        self.next_action = next_action
        self.data = data


class NotFoundError(AppError):
    """The resource is missing or outside the caller's scope."""


class PermissionDeniedError(AppError):
    """The caller cannot perform this action."""


class ConflictError(AppError):
    """The operation conflicts with the current record version or state."""


class InvalidInputError(AppError):
    """The request payload or domain precondition is invalid."""


class UnavailableError(AppError):
    """A required dependency is temporarily unavailable."""


class PartialFailureError(AppError):
    """Only part of an operation completed."""

    def __init__(
        self,
        data: dict[str, JsonValue] | None = None,
        *,
        code: str | None = None,
        user_message: str | None = None,
        next_action: str | None = None,
    ) -> None:
        super().__init__(
            "Operation partially completed",
            code=code,
            user_message=user_message,
            next_action=next_action,
            data=data,
        )


@dataclass(frozen=True)
class ErrorSpec:
    status: ApiStatus
    http: int
    code: str
    message: str
    next_action: str


_NOT_FOUND = ErrorSpec(
    ApiStatus.NOT_FOUND, 404, "NOT_FOUND", "Resource not found.", "Check the ID."
)
_DENIED = ErrorSpec(
    ApiStatus.DENIED, 403, "PERMISSION_DENIED", "Permission denied.", "Check your permissions."
)
_INVALID = ErrorSpec(
    ApiStatus.INVALID_INPUT, 422, "INVALID_INPUT", "Invalid input.", "Correct the indicated fields."
)
_UNAVAILABLE = ErrorSpec(
    ApiStatus.UNAVAILABLE, 503, "UNAVAILABLE", "Service unavailable.", "Retry later."
)
_STALE = ErrorSpec(
    ApiStatus.STALE_VERSION,
    409,
    "STALE_VERSION",
    "The record has changed.",
    "Reload the record and retry.",
)
_PARTIAL = ErrorSpec(
    ApiStatus.PARTIAL_FAILURE,
    207,
    "PARTIAL_FAILURE",
    "The operation partially completed.",
    "Resume the operation.",
)
_INTERNAL = ErrorSpec(
    ApiStatus.UNAVAILABLE, 500, "INTERNAL_ERROR", "An unexpected error occurred.", "Retry later."
)
_UNAUTHENTICATED = ErrorSpec(
    ApiStatus.DENIED, 401, "UNAUTHENTICATED", "Authentication required.", "Sign in and retry."
)

_KNOWN: dict[type[Exception], ErrorSpec] = {
    NotFoundError: _NOT_FOUND,
    PermissionDeniedError: _DENIED,
    StaleVersionError: _STALE,
    ConflictError: _STALE,
    InvalidInputError: _INVALID,
    UnavailableError: _UNAVAILABLE,
    PartialFailureError: _PARTIAL,
    IllegalTransitionError: _INVALID,
}
_HTTP = {
    401: _UNAUTHENTICATED,
    403: _DENIED,
    404: _NOT_FOUND,
    409: _STALE,
    422: _INVALID,
    503: _UNAVAILABLE,
}


def _error(
    request: Request,
    spec: ErrorSpec,
    *,
    data: dict[str, JsonValue] | None = None,
    http_error: HTTPException | None = None,
) -> JSONResponse:
    body = ApiResponse[dict[str, JsonValue]](
        status=spec.status,
        data={} if data is None else data,
        error=ApiError(code=spec.code, message=spec.message, next_action=spec.next_action),
        correlation_id=correlation_id(request),
    )
    if http_error is not None:
        return render(body, http_error.status_code, http_error.headers)
    return render(body, spec.http)


async def _known_error(request: Request, exc: Exception) -> JSONResponse:
    base = next(_KNOWN[kind] for kind in type(exc).__mro__ if kind in _KNOWN)
    if isinstance(exc, AppError):
        spec = ErrorSpec(
            status=base.status,
            http=base.http,
            code=exc.code or base.code,
            message=exc.user_message or base.message,
            next_action=exc.next_action or base.next_action,
        )
        return _error(request, spec, data=exc.data)
    return _error(request, base)


async def _validation_error(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, (RequestValidationError, ValidationError)):
        raise exc
    fields: list[JsonValue] = []
    for error in exc.errors():
        fields.append({"field": ".".join(map(str, error["loc"])), "code": error["type"]})
    return _error(request, _INVALID, data={"fields": fields})


async def _http_error(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, HTTPException):
        raise exc
    fallback = _UNAVAILABLE if exc.status_code >= 500 else _INVALID
    return _error(request, _HTTP.get(exc.status_code, fallback), http_error=exc)


async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
    response = _error(request, _INTERNAL)
    logger.error(
        "Unhandled API error",
        exc_info=exc,
        extra={"correlation_id": response.headers["X-Correlation-Id"]},
    )
    return response


def register_error_handlers(app: FastAPI) -> None:
    for kind in _KNOWN:
        app.add_exception_handler(kind, _known_error)
    app.add_exception_handler(ValidationError, _validation_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(Exception, _unexpected)
