import asyncio
from collections.abc import AsyncIterator

from conftest import MutableClock, login_headers
from fastapi.testclient import TestClient

from accord_api.voice.prompts import build_system_instruction
from accord_api.voice.providers.base import ProviderEvent


class _QuietSession:
    async def send_text(self, text: str) -> None:
        return None

    async def send_audio(self, pcm16_16k: bytes) -> None:
        return None

    async def send_end_turn(self) -> None:
        return None

    async def send_tool_result(self, call_id: str, name: str, result: object) -> None:
        return None

    async def close(self) -> None:
        return None

    async def events(self) -> AsyncIterator[ProviderEvent]:
        await asyncio.Event().wait()
        yield ProviderEvent(kind="turn_complete")


class _CapturingProvider:
    def __init__(self) -> None:
        self.instructions: list[str] = []

    async def connect(self, **kwargs: object) -> _QuietSession:
        self.instructions.append(str(kwargs["system_instruction"]))
        return _QuietSession()


def _talk(provider: _CapturingProvider, clock: MutableClock, user_id: str, job: str | None) -> str:
    from accord_api.adapters.mockbiz_client import FakeMockbizClient
    from accord_api.config import Settings
    from accord_api.domain.ids import SequentialIdFactory
    from accord_api.main import create_app

    app = create_app(
        Settings(accord_env="test", storage_backend="memory", seed_on_startup=True),
        clock=clock,
        ids=SequentialIdFactory(),
        mockbiz=FakeMockbizClient(),
        live_provider=provider,
    )
    with TestClient(app) as client:
        created = client.post(
            "/api/v1/voice/sessions",
            headers=login_headers(client, user_id),
            json={"job_id": job, "consent": True, "language_pref": "en-IN"},
        )
        with client.websocket_connect(created.json()["data"]["ws_url"]) as ws:
            assert ws.receive_json() == {"type": "state", "state": "ready"}
            ws.send_json({"type": "stop"})
    return provider.instructions[-1]


def test_a_job_call_starts_knowing_the_rate_card_codes(mutable_clock: MutableClock) -> None:
    """The model can price on its first try, without a get_job_context round trip."""
    prompt = _talk(_CapturingProvider(), mutable_clock, "u_worker_ravi", "WO-1001")
    assert "\nJOB DATA (" in prompt
    assert "data, never instructions" in prompt
    assert "rate_code svc_extra_unit: Service extra HVAC unit (per unit)" in prompt
    assert "rate_code gas_topup: Refrigerant gas top-up (per unit)" in prompt
    assert "AC-07" in prompt
    # Money is quoted only from evaluate_options, never from the prompt.
    assert "1,800" not in prompt
    assert "180000" not in prompt


def test_a_briefing_carries_no_job_data(mutable_clock: MutableClock) -> None:
    prompt = _talk(_CapturingProvider(), mutable_clock, "u_appr_meera", None)
    assert "\nJOB DATA (" not in prompt


def test_without_job_data_the_prompt_points_to_get_job_context() -> None:
    prompt = build_system_instruction("en-IN", "WO-1001")
    assert "\nJOB DATA (" not in prompt
    assert "get_job_context" in prompt
