from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient

from accord_api.config import Settings
from accord_api.main import create_app


@pytest.mark.parametrize("route", ["/health", "/api/v1/health"])
def test_health(route: str) -> None:
    with TestClient(create_app(Settings(accord_env="test"))) as client:
        response = client.get(route, headers={"X-Correlation-Id": "provided-id"})

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "api", "env": "test"}
    assert response.headers["X-Correlation-Id"] == "provided-id"


def test_readiness_generates_correlation_id(monkeypatch: pytest.MonkeyPatch) -> None:
    response = httpx.Response(200, request=httpx.Request("GET", "http://mockbiz:8100/health"))
    monkeypatch.setattr(httpx.AsyncClient, "get", AsyncMock(return_value=response))
    with TestClient(create_app(Settings(accord_env="test"))) as client:
        first = client.get("/health/ready")
        second = client.get("/health/ready")

    assert first.status_code == 200
    assert first.json() == {"status": "ok", "checks": {"firestore": "skipped", "mockbiz": "ok"}}
    assert first.headers["X-Correlation-Id"]
    assert first.headers["X-Correlation-Id"] != second.headers["X-Correlation-Id"]


def test_readiness_reports_unreachable_mockbiz(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        httpx.AsyncClient, "get", AsyncMock(side_effect=httpx.ConnectError("offline"))
    )
    with TestClient(create_app(Settings(accord_env="test"))) as client:
        response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "unavailable",
        "checks": {"firestore": "skipped", "mockbiz": "failed"},
    }
