from typing import Annotated

from fastapi import Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel

INTERNAL_CALLER_HEADER = "X-Internal-Caller"
EXPECTED_INTERNAL_CALLER = "accord-api"


class MockbizErrorBody(BaseModel):
    code: str
    message: str


class MockbizErrorResponse(BaseModel):
    error: MockbizErrorBody


class MockbizHttpError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message

    def to_response(self) -> JSONResponse:
        return JSONResponse(
            status_code=self.status_code,
            content={"error": {"code": self.code, "message": self.message}},
        )


def require_internal_caller(
    x_internal_caller: Annotated[str | None, Header(alias=INTERNAL_CALLER_HEADER)] = None,
) -> str:
    if x_internal_caller != EXPECTED_INTERNAL_CALLER:
        raise MockbizHttpError(
            403,
            "UNAUTHORIZED_CALLER",
            "Missing or invalid X-Internal-Caller header.",
        )
    return x_internal_caller
