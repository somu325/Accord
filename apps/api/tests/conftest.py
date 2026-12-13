from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from accord_api.adapters.mockbiz_client import FakeMockbizClient
from accord_api.config import Settings
from accord_api.domain.clock import FrozenClock
from accord_api.domain.ids import SequentialIdFactory
from accord_api.main import create_app


class MutableClock:
    def __init__(self, instant: datetime = datetime(2026, 12, 7, 4, 30, tzinfo=UTC)) -> None:
        self._instant = instant

    def now(self) -> datetime:
        return self._instant.astimezone(UTC)

    def set(self, instant: datetime) -> None:
        self._instant = instant


@pytest.fixture
def frozen_clock() -> FrozenClock:
    return FrozenClock(datetime(2026, 12, 7, 4, 30, tzinfo=UTC))


@pytest.fixture
def mutable_clock() -> MutableClock:
    return MutableClock()


@pytest.fixture
def fake_mockbiz() -> FakeMockbizClient:
    return FakeMockbizClient()


@pytest.fixture
def api_app(mutable_clock: MutableClock, fake_mockbiz: FakeMockbizClient) -> FastAPI:
    return create_app(
        Settings(accord_env="test", storage_backend="memory", seed_on_startup=True),
        clock=mutable_clock,
        ids=SequentialIdFactory(),
        mockbiz=fake_mockbiz,
    )


@pytest.fixture
def api_client(api_app: FastAPI) -> Iterator[TestClient]:
    with TestClient(api_app) as client:
        yield client


def login_headers(client: TestClient, user_id: str) -> dict[str, str]:
    response = client.post("/api/v1/auth/dev-login", json={"user_id": user_id})
    assert response.status_code == 200, response.text
    token = response.json()["data"]["token"]
    return {"Authorization": f"Bearer {token}"}
