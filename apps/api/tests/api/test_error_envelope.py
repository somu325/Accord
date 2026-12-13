import pytest
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from pydantic import BaseModel

from accord_api.api.v1.responses import ok
from accord_api.config import Settings
from accord_api.domain.errors import IllegalTransitionError
from accord_api.domain.models import ChangeState
from accord_api.errors import (
    NotFoundError,
    PartialFailureError,
    PermissionDeniedError,
    UnavailableError,
)
from accord_api.main import create_app
from accord_api.repositories.base import StaleVersionError


def make_app() -> FastAPI:
    return create_app(Settings(accord_env="test", seed_on_startup=False))


@pytest.mark.parametrize(
    ("exc", "http", "status", "code", "data"),
    [
        (NotFoundError("private"), 404, "not_found", "NOT_FOUND", {}),
        (PermissionDeniedError("private"), 403, "denied", "PERMISSION_DENIED", {}),
        (StaleVersionError("private"), 409, "stale_version", "STALE_VERSION", {}),
        (
            IllegalTransitionError(ChangeState.POSTED, ChangeState.DRAFT, "private"),
            422,
            "invalid_input",
            "INVALID_INPUT",
            {},
        ),
        (UnavailableError("private"), 503, "unavailable", "UNAVAILABLE", {}),
        (
            PartialFailureError({"completed": 1}),
            207,
            "partial_failure",
            "PARTIAL_FAILURE",
            {"completed": 1},
        ),
        (RuntimeError("private"), 500, "unavailable", "INTERNAL_ERROR", {}),
    ],
)
def test_exception_mapping(
    exc: Exception, http: int, status: str, code: str, data: dict[str, int]
) -> None:
    app = make_app()

    @app.get("/api/v1/test")
    async def fail() -> None:
        raise exc

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/v1/test", headers={"X-Correlation-Id": "error-test"})

    assert response.status_code == http
    assert response.headers["X-Correlation-Id"] == "error-test"
    body = response.json()
    assert body["correlation_id"] == "error-test"
    assert body["status"] == status
    assert body["error"]["code"] == code
    assert body["error"]["message"]
    assert body["error"]["next_action"]
    assert body["data"] == data
    assert "private" not in response.text
    assert "Traceback" not in response.text


class Payload(BaseModel):
    count: int


def test_validation_lists_safe_fields_for_request_and_model_errors() -> None:
    app = make_app()

    @app.post("/api/v1/request")
    async def request_input(payload: Payload) -> JSONResponse:
        return ok(payload)

    @app.get("/api/v1/model")
    async def model_input() -> JSONResponse:
        return ok(Payload.model_validate({"count": "private"}))

    with TestClient(app) as client:
        request_error = client.post("/api/v1/request", json={"count": "private"})
        model_error = client.get("/api/v1/model")
    for response, field in [(request_error, "body.count"), (model_error, "count")]:
        assert response.status_code == 422
        body = response.json()
        assert body["status"] == "invalid_input"
        assert body["data"]["fields"] == [{"field": field, "code": "int_parsing"}]
        assert body["correlation_id"] == response.headers["X-Correlation-Id"]
        assert "private" not in response.text


def test_http_errors_preserve_auth_challenge_and_standardize_404() -> None:
    app = make_app()

    @app.get("/api/v1/protected")
    async def protected() -> None:
        raise HTTPException(401, "private auth detail", {"WWW-Authenticate": "Bearer"})

    with TestClient(app) as client:
        unauthorized = client.get("/api/v1/protected")
        missing = client.get("/api/v1/missing")
    assert unauthorized.status_code == 401
    assert unauthorized.json()["status"] == "denied"
    assert unauthorized.headers["WWW-Authenticate"] == "Bearer"
    assert "private auth detail" not in unauthorized.text
    assert missing.status_code == 404
    assert missing.json()["status"] == "not_found"


@pytest.mark.parametrize(("http", "status"), [(200, "success"), (201, "success"), (202, "pending")])
def test_ok_envelope(http: int, status: str) -> None:
    app = make_app()

    @app.get("/api/v1/example")
    async def example() -> JSONResponse:
        return ok(Payload(count=2), status=http)

    with TestClient(app) as client:
        response = client.get("/api/v1/example")
    assert response.status_code == http
    assert response.json() == {
        "status": status,
        "data": {"count": 2},
        "error": None,
        "correlation_id": response.headers["X-Correlation-Id"],
    }
