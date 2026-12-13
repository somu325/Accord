import google.auth.exceptions
import httpx
import pytest
from google.auth.transport.requests import Request

from accord_api.adapters.google_id_token import GoogleIdTokenAuth, IdTokenCredentials
from accord_api.adapters.mockbiz_client import MockbizClient
from accord_api.errors import UnavailableError


class FakeCredentials:
    def __init__(self) -> None:
        self.token: str | None = None
        self.expired = False
        self.refreshes = 0

    @property
    def valid(self) -> bool:
        return self.token is not None and not self.expired

    def refresh(self, request: Request) -> None:
        self.refreshes += 1
        self.token = f"token-{self.refreshes}"
        self.expired = False


class FailingCredentials(FakeCredentials):
    def refresh(self, request: Request) -> None:
        raise google.auth.exceptions.TransportError(  # type: ignore[no-untyped-call]
            "metadata server unreachable"
        )


def _recording_transport(seen: list[str | None]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers.get("Authorization"))
        return httpx.Response(200, json=[])

    return httpx.MockTransport(handler)


async def test_mockbiz_requests_carry_a_cached_id_token_for_the_service_audience() -> None:
    credentials = FakeCredentials()
    audiences: list[str] = []

    def factory(audience: str) -> IdTokenCredentials:
        audiences.append(audience)
        return credentials

    seen: list[str | None] = []
    client = MockbizClient(
        "https://accord-mockbiz.example.run.app",
        transport=_recording_transport(seen),
        auth=GoogleIdTokenAuth(
            "https://accord-mockbiz.example.run.app/", credentials_factory=factory
        ),
    )

    await client.list_work_orders("t_acme")
    await client.list_work_orders("t_acme")
    credentials.expired = True
    await client.list_work_orders("t_acme")

    assert seen == ["Bearer token-1", "Bearer token-1", "Bearer token-2"]
    assert audiences == ["https://accord-mockbiz.example.run.app"]


async def test_mockbiz_requests_without_auth_send_no_authorization_header() -> None:
    seen: list[str | None] = []
    client = MockbizClient("http://mockbiz.test", transport=_recording_transport(seen))

    await client.list_work_orders("t_acme")

    assert seen == [None]


async def test_id_token_failure_is_reported_as_mockbiz_unavailable() -> None:
    seen: list[str | None] = []
    client = MockbizClient(
        "https://accord-mockbiz.example.run.app",
        backoff_seconds=0.0,
        transport=_recording_transport(seen),
        auth=GoogleIdTokenAuth(
            "https://accord-mockbiz.example.run.app",
            credentials_factory=lambda _audience: FailingCredentials(),
        ),
    )

    with pytest.raises(UnavailableError):
        await client.list_work_orders("t_acme")
    assert seen == []


async def test_id_token_failure_marks_mutation_as_retryable_transport_error() -> None:
    client = MockbizClient(
        "https://accord-mockbiz.example.run.app",
        transport=_recording_transport([]),
        auth=GoogleIdTokenAuth(
            "https://accord-mockbiz.example.run.app",
            credentials_factory=lambda _audience: FailingCredentials(),
        ),
    )

    outcome = await client.reserve_inventory(
        "t_acme",
        sku="FILTER-STD",
        quantity=1,
        work_order_id="WO-1001",
        idempotency_key="idem-1",
    )

    assert not outcome.ok
    assert outcome.error_code == "TRANSPORT_ERROR"
    assert outcome.retryable
