import pytest
from fastapi.testclient import TestClient

from mockbiz.config import Settings
from mockbiz.main import create_app


@pytest.mark.parametrize("route", ["/health"])
def test_health(route: str) -> None:
    with TestClient(create_app(Settings(accord_env="test"))) as client:
        response = client.get(route, headers={"X-Correlation-Id": "provided-id"})

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "mockbiz", "env": "test"}
    assert response.headers["X-Correlation-Id"] == "provided-id"


def test_readiness_generates_correlation_id() -> None:
    with TestClient(create_app(Settings(accord_env="test"))) as client:
        first = client.get("/health/ready")
        second = client.get("/health/ready")

    assert first.status_code == 200
    assert first.json() == {"status": "ok", "checks": {"firestore": "skipped"}}
    assert first.headers["X-Correlation-Id"]
    assert first.headers["X-Correlation-Id"] != second.headers["X-Correlation-Id"]
