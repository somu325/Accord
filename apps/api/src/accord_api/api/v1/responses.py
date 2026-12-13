from collections.abc import Mapping
from enum import StrEnum
from uuid import uuid4

from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ...logging import CORRELATION_HEADER, request_correlation_id


class ApiStatus(StrEnum):
    SUCCESS = "success"
    PENDING = "pending"
    DENIED = "denied"
    STALE_VERSION = "stale_version"
    INVALID_INPUT = "invalid_input"
    NOT_FOUND = "not_found"
    UNAVAILABLE = "unavailable"
    PARTIAL_FAILURE = "partial_failure"


class ApiError(BaseModel):
    code: str
    message: str
    next_action: str


class ApiResponse[T](BaseModel):
    status: ApiStatus
    data: T | None
    error: ApiError | None
    correlation_id: str


def correlation_id(request: Request | None = None) -> str:
    active = request_correlation_id.get()
    if active is not None:
        return active
    if request is not None:
        state_id = getattr(request.state, "correlation_id", None)
        if isinstance(state_id, str):
            return state_id
    return uuid4().hex


def render[T](
    body: ApiResponse[T], status_code: int, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    response = JSONResponse(
        content=jsonable_encoder(body), status_code=status_code, headers=headers
    )
    response.headers[CORRELATION_HEADER] = body.correlation_id
    return response


def ok[T](data: T, status: int = 200) -> JSONResponse:
    body: ApiResponse[T] = ApiResponse(
        status=ApiStatus.PENDING if status == 202 else ApiStatus.SUCCESS,
        data=data,
        error=None,
        correlation_id=correlation_id(),
    )
    return render(body, status)
