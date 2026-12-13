from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial
from types import SimpleNamespace

import pytest
from google.genai import types
from pydantic import SecretStr

from accord_api.config import Settings
from accord_api.main import gemini_client_factory
from accord_api.voice.prompts import build_system_instruction
from accord_api.voice.providers.gemini_live import (
    SILENCE_MS,
    GeminiLiveProvider,
    api_key_client,
    build_live_config,
    gemini_schema,
    map_sdk_message,
    vertex_client,
)
from accord_api.voice.tools import ALLOWED_VOICE_TOOLS, tool_declarations


class _MockSdkSession:
    def __init__(self, incoming: list[object]) -> None:
        self._incoming = incoming
        self.sent_audio: list[object] = []
        self.sent_text: list[object] = []
        self.sent_tool_responses: list[object] = []

    async def send_realtime_input(self, **kwargs: object) -> None:
        (self.sent_text if "text" in kwargs else self.sent_audio).append(kwargs)

    async def send_client_content(self, **kwargs: object) -> None:
        self.sent_text.append(kwargs)

    async def send_tool_response(self, **kwargs: object) -> None:
        self.sent_tool_responses.append(kwargs)

    async def receive(self) -> AsyncIterator[object]:
        # Like google-genai: one call yields messages up to and including turn_complete.
        while self._incoming:
            msg = self._incoming.pop(0)
            yield msg
            content = getattr(msg, "server_content", None)
            if content is not None and getattr(content, "turn_complete", False):
                return


def test_live_config_answers_without_thinking_and_hears_turns_end_quickly() -> None:
    cfg = build_live_config(system_instruction="x", tools=tool_declarations())
    assert cfg.thinking_config is not None
    assert cfg.thinking_config.thinking_budget == 0
    assert cfg.realtime_input_config is not None
    vad = cfg.realtime_input_config.automatic_activity_detection
    assert vad is not None
    assert vad.start_of_speech_sensitivity == types.StartSensitivity.START_SENSITIVITY_HIGH
    assert vad.end_of_speech_sensitivity == types.EndSensitivity.END_SENSITIVITY_HIGH
    assert vad.silence_duration_ms == SILENCE_MS
    assert 200 <= SILENCE_MS <= 500


def test_live_config_declares_exact_allowlist_and_fails_fast_without_credentials() -> None:
    cfg = build_live_config(
        system_instruction=build_system_instruction("hi-IN", "WO-1001"),
        tools=tool_declarations(),
    )
    assert cfg.tools is not None
    first_tool = cfg.tools[0]
    assert isinstance(first_tool, types.Tool)
    decls = first_tool.function_declarations
    assert decls is not None
    names = tuple(d.name for d in decls)
    assert names == ALLOWED_VOICE_TOOLS
    assert "decide_review" not in names
    assert "decide_approval" not in names

    with pytest.raises(ValueError, match="client_factory"):
        GeminiLiveProvider(model="gemini-2.5-flash-native-audio-preview-12-2025")
    with pytest.raises(ValueError, match="model"):
        GeminiLiveProvider(model=" ", client_factory=lambda: api_key_client("k"))


def test_api_key_client_targets_the_v1beta_live_endpoint() -> None:
    client = api_key_client("test-key")

    assert client._api_client._http_options.api_version == "v1beta"
    assert not client.vertexai


def test_client_factory_follows_the_configured_backend() -> None:
    vertex = gemini_client_factory(
        Settings(
            gemini_mode="live",
            gemini_backend="vertex",
            gemini_live_model="gemini-live-2.5-flash-native-audio",
            google_cloud_project="accord-prod",
            gemini_vertex_location="us-central1",
        )
    )
    keyed = gemini_client_factory(
        Settings(
            gemini_mode="live",
            gemini_api_key=SecretStr("k"),
            gemini_live_model="gemini-2.5-flash-native-audio-preview-12-2025",
        )
    )

    assert isinstance(vertex, partial) and vertex.func is vertex_client
    assert vertex.args == ("accord-prod", "us-central1")
    assert isinstance(keyed, partial) and keyed.func is api_key_client
    assert keyed.args == ("k",)


@pytest.mark.asyncio
async def test_gemini_live_provider_maps_audio_transcript_tool_call_and_interruption() -> None:
    fake_messages: list[object] = [
        SimpleNamespace(
            server_content=SimpleNamespace(
                interrupted=False,
                input_transcription=SimpleNamespace(text="add 4 units"),
                output_transcription=SimpleNamespace(text="Shall I open a change?"),
                model_turn=SimpleNamespace(
                    parts=[
                        SimpleNamespace(inline_data=SimpleNamespace(data=b"\x01\x02"), text=None)
                    ]
                ),
                turn_complete=False,
            ),
            tool_call=SimpleNamespace(
                function_calls=[
                    SimpleNamespace(
                        id="fc_1",
                        name="propose_change_record",
                        args={"summary": "add 4 units"},
                    )
                ]
            ),
        ),
        SimpleNamespace(
            server_content=SimpleNamespace(
                interrupted=True,
                input_transcription=None,
                output_transcription=None,
                model_turn=None,
                turn_complete=True,
            ),
            tool_call=None,
        ),
    ]
    sdk_session = _MockSdkSession(list(fake_messages))

    @asynccontextmanager
    async def opener(_model: str, _config: object) -> AsyncIterator[_MockSdkSession]:
        yield sdk_session

    provider = GeminiLiveProvider(
        model="gemini-2.5-flash-native-audio-preview-12-2025",
        session_opener=opener,
    )
    session = await provider.connect(
        system_instruction="test",
        tools=tool_declarations(),
        language="en-IN",
        job_id="WO-1001",
    )

    await session.send_audio(b"\x00\x00" * 160)
    await session.send_text("hello")
    await session.send_tool_result("fc_1", "propose_change_record", {"status": "pending"})

    events = [ev async for ev in session.events()]
    await session.close()

    kinds = [ev.kind for ev in events]
    assert "transcript" in kinds
    assert "audio" in kinds
    assert "tool_call" in kinds
    assert "interrupted" in kinds
    assert "turn_complete" in kinds
    assert len(sdk_session.sent_audio) == 1
    # Typed text rides the realtime stream so it can interrupt a reply in progress.
    assert sdk_session.sent_text == [{"text": "hello"}]
    assert len(sdk_session.sent_tool_responses) == 1

    # Direct mapper check
    mapped = map_sdk_message(fake_messages[0])
    assert any(e.kind == "tool_call" and e.tool_name == "propose_change_record" for e in mapped)


def test_mapper_drops_model_thoughts_but_keeps_spoken_text() -> None:
    message = SimpleNamespace(
        tool_call=None,
        server_content=SimpleNamespace(
            input_transcription=None,
            output_transcription=SimpleNamespace(text="Shall I open a change record?"),
            model_turn=SimpleNamespace(
                parts=[
                    SimpleNamespace(
                        inline_data=None, thought=True, text="**Evaluating safety rules**"
                    ),
                ]
            ),
            interrupted=False,
            turn_complete=False,
        ),
    )
    texts = [e.text for e in map_sdk_message(message) if e.kind == "transcript"]
    assert texts == ["Shall I open a change record?"]


def _spoken_turn(text: str) -> object:
    return SimpleNamespace(
        tool_call=None,
        server_content=SimpleNamespace(
            input_transcription=None,
            output_transcription=SimpleNamespace(text=text),
            model_turn=None,
            interrupted=False,
            turn_complete=True,
        ),
    )


@pytest.mark.asyncio
async def test_events_keep_flowing_after_the_first_turn() -> None:
    sdk_session = _MockSdkSession([_spoken_turn("first"), _spoken_turn("second")])

    @asynccontextmanager
    async def opener(model: str, config: types.LiveConnectConfig) -> AsyncIterator[_MockSdkSession]:
        yield sdk_session

    provider = GeminiLiveProvider(model="m", session_opener=opener)
    session = await provider.connect(
        system_instruction="x", tools=tool_declarations(), language="en-IN", job_id="WO-1001"
    )
    texts = [ev.text async for ev in session.events() if ev.kind == "transcript"]
    await session.close()
    assert texts == ["first", "second"]


def test_system_instruction_states_today_so_upcoming_dates_are_not_past() -> None:
    from datetime import date

    text = build_system_instruction("en-IN", "WO-1001", today=date(2026, 12, 4))
    assert "Today's date is 2026-12-04" in text
    assert "Today's date" not in build_system_instruction("en-IN", "WO-1001")


def test_tool_schemas_reach_gemini_as_openapi_with_refs_inlined() -> None:
    by_name = {d["name"]: d for d in tool_declarations()}
    create = by_name["create_or_revise_change"]["parameters"]
    assert isinstance(create, dict)
    schema = gemini_schema(create)
    assert schema is not None and schema.properties is not None
    change_type = schema.properties["change_type"]
    assert change_type.type == types.Type.STRING
    assert change_type.enum is not None and "addition" in change_type.enum
    item = schema.properties["items"].items
    assert item is not None and item.properties is not None
    assert item.required == ["description", "quantity"]
    assert schema.properties["change_id"].nullable is True
    assert "job_id" not in schema.properties

    no_args = by_name["get_job_context"]["parameters"]
    assert isinstance(no_args, dict)
    assert gemini_schema(no_args) is None

    cfg = build_live_config(system_instruction="x", tools=tool_declarations())
    assert cfg.tools is not None
    first = cfg.tools[0]
    assert isinstance(first, types.Tool) and first.function_declarations is not None
    assert all(d.parameters_json_schema is None for d in first.function_declarations)
