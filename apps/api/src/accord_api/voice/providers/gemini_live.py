from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import AbstractAsyncContextManager
from typing import Any, Protocol

from google import genai
from google.genai import types
from pydantic import JsonValue

from .base import LiveSession, ProviderEvent


class _SdkLiveSessionProtocol(Protocol):
    async def send_realtime_input(self, **kwargs: object) -> None: ...
    async def send_client_content(self, **kwargs: object) -> None: ...
    async def send_tool_response(self, **kwargs: object) -> None: ...
    def receive(self) -> AsyncIterator[object]: ...


# A pause this long ends the person's turn. Shorter answers faster, but a thinking pause
# mid-sentence would be taken as the end; a third of a second keeps normal speech whole.
SILENCE_MS = 300

_SCHEMA_TYPES = {
    "object": types.Type.OBJECT,
    "array": types.Type.ARRAY,
    "string": types.Type.STRING,
    "integer": types.Type.INTEGER,
    "number": types.Type.NUMBER,
    "boolean": types.Type.BOOLEAN,
}


def gemini_schema(json_schema: Mapping[str, Any]) -> types.Schema | None:
    """Convert a Pydantic JSON schema into the OpenAPI subset the Live API reads.

    The native-audio Live models ignore ``parameters_json_schema``, so the model would guess
    argument names. ``$ref``s are inlined, optional fields become ``nullable`` and keys the
    API rejects (title, default, additionalProperties, format) are dropped.
    Returns None for a tool without arguments.
    """
    defs: Mapping[str, Any] = json_schema.get("$defs", {})

    def resolve(node: Mapping[str, Any]) -> Mapping[str, Any]:
        while "$ref" in node:
            node = defs[str(node["$ref"]).rsplit("/", 1)[-1]]
        return node

    def convert(raw: Mapping[str, Any]) -> types.Schema:
        node = resolve(raw)
        nullable = False
        if "anyOf" in node:
            options = [resolve(o) for o in node["anyOf"] if o.get("type") != "null"]
            if len(options) != 1:
                raise ValueError("Only Optional[X] unions are supported in voice tool schemas")
            nullable = len(options) < len(node["anyOf"])
            node = options[0]
        schema_type = _SCHEMA_TYPES[str(node["type"])]
        description = raw.get("description") or node.get("description")
        if node.get("format") == "date":
            description = f"{description} " if description else ""
            description += "Date as YYYY-MM-DD."
        result = types.Schema(
            type=schema_type,
            description=description,
            nullable=nullable or None,
            enum=[str(v) for v in node["enum"]] if "enum" in node else None,
        )
        if schema_type == types.Type.ARRAY:
            result.items = convert(node["items"])
        if schema_type == types.Type.OBJECT:
            result.properties = {k: convert(v) for k, v in node.get("properties", {}).items()}
            result.required = list(node.get("required", [])) or None
        return result

    if not json_schema.get("properties"):
        return None
    return convert(json_schema)


def build_live_config(
    *,
    system_instruction: str,
    tools: list[dict[str, JsonValue]],
) -> types.LiveConnectConfig:
    declarations: list[types.FunctionDeclaration] = []
    for item in tools:
        params = item["parameters"]
        if not isinstance(params, dict):
            raise ValueError(f"Tool {item['name']} parameters must be a JSON object")
        declarations.append(
            types.FunctionDeclaration(
                name=str(item["name"]),
                description=str(item["description"]),
                parameters=gemini_schema(params),
            )
        )
    return types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        system_instruction=types.Content(parts=[types.Part.from_text(text=system_instruction)]),
        tools=[types.Tool(function_declarations=declarations)],
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        # Thinking before each reply added about a second to every turn. The prompt already
        # spells out each step, so the tool flow works the same without it.
        thinking_config=types.ThinkingConfig(thinking_budget=0),
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(
                # Hear the person start, and finish, sooner: talking over Accord cuts it off
                # quickly, and a reply starts once they have been quiet for SILENCE_MS.
                start_of_speech_sensitivity=types.StartSensitivity.START_SENSITIVITY_HIGH,
                end_of_speech_sensitivity=types.EndSensitivity.END_SENSITIVITY_HIGH,
                prefix_padding_ms=100,
                silence_duration_ms=SILENCE_MS,
            )
        ),
    )


def map_sdk_message(message: object) -> list[ProviderEvent]:
    """Map an incoming google-genai LiveServerMessage into normalized ProviderEvents."""
    events: list[ProviderEvent] = []

    server_content = getattr(message, "server_content", None)
    if server_content is not None:
        if getattr(server_content, "interrupted", False):
            events.append(ProviderEvent(kind="interrupted"))

        in_tx = getattr(server_content, "input_transcription", None)
        if in_tx is not None and getattr(in_tx, "text", None):
            events.append(ProviderEvent(kind="transcript", role="user", text=str(in_tx.text)))

        out_tx = getattr(server_content, "output_transcription", None)
        if out_tx is not None and getattr(out_tx, "text", None):
            events.append(ProviderEvent(kind="transcript", role="assistant", text=str(out_tx.text)))

        model_turn = getattr(server_content, "model_turn", None)
        if model_turn is not None:
            for part in getattr(model_turn, "parts", None) or []:
                inline = getattr(part, "inline_data", None)
                if inline is not None and isinstance(getattr(inline, "data", None), bytes):
                    events.append(ProviderEvent(kind="audio", audio_pcm24k=inline.data))
                # Thinking models stream their reasoning as text parts; it is not speech.
                if getattr(part, "thought", None):
                    continue
                text = getattr(part, "text", None)
                if isinstance(text, str) and text.strip():
                    events.append(ProviderEvent(kind="transcript", role="assistant", text=text))

        if getattr(server_content, "turn_complete", False):
            events.append(ProviderEvent(kind="turn_complete"))

    tool_call = getattr(message, "tool_call", None)
    if tool_call is not None:
        for fn_call in getattr(tool_call, "function_calls", None) or []:
            call_id = str(getattr(fn_call, "id", "") or "")
            name = str(getattr(fn_call, "name", "") or "")
            raw_args = getattr(fn_call, "args", None)
            args_dict: dict[str, JsonValue] = dict(raw_args) if isinstance(raw_args, dict) else {}
            events.append(
                ProviderEvent(
                    kind="tool_call",
                    call_id=call_id,
                    tool_name=name,
                    tool_args=args_dict,
                )
            )

    return events


class GeminiLiveSession:
    def __init__(
        self,
        cm: AbstractAsyncContextManager[_SdkLiveSessionProtocol],
        sdk_session: _SdkLiveSessionProtocol,
    ) -> None:
        self._cm = cm
        self._sdk_session = sdk_session
        self._closed = False

    async def send_audio(self, pcm16_16k: bytes) -> None:
        if self._closed:
            return
        await self._sdk_session.send_realtime_input(
            audio=types.Blob(data=pcm16_16k, mime_type="audio/pcm;rate=16000")
        )

    async def send_text(self, text: str) -> None:
        if self._closed:
            return
        # Typed lines go on the realtime stream like speech, so they interrupt a reply in
        # progress. As client content the model finishes the whole old answer first (and paces
        # the next turn behind its audio), which is the "can't cut in" bug.
        await self._sdk_session.send_realtime_input(text=text)

    async def send_end_turn(self) -> None:
        if self._closed:
            return
        await self._sdk_session.send_realtime_input(audio_stream_end=True)

    async def send_tool_result(self, call_id: str, name: str, result: dict[str, JsonValue]) -> None:
        if self._closed:
            return
        await self._sdk_session.send_tool_response(
            function_responses=[types.FunctionResponse(id=call_id, name=name, response=result)]
        )

    async def close(self) -> None:
        if not self._closed:
            self._closed = True
            await self._cm.__aexit__(None, None, None)

    async def events(self) -> AsyncIterator[ProviderEvent]:
        # google-genai's receive() stops after each turn_complete, so keep asking for the
        # next turn until the session closes or the socket has nothing more to give.
        try:
            while not self._closed:
                received = False
                async for message in self._sdk_session.receive():
                    received = True
                    if self._closed:
                        break
                    for event in map_sdk_message(message):
                        yield event
                if not received:
                    break
        except asyncio.CancelledError:
            raise


type SessionOpener = Callable[
    [str, types.LiveConnectConfig], AbstractAsyncContextManager[_SdkLiveSessionProtocol]
]
type ClientFactory = Callable[[], genai.Client]


def api_key_client(api_key: str) -> genai.Client:
    # The Live (bidiGenerateContent) socket is served on v1beta; the SDK default version 404s.
    return genai.Client(api_key=api_key, http_options=types.HttpOptions(api_version="v1beta"))


def vertex_client(project: str, location: str) -> genai.Client:
    # Authenticates as the runtime service account (ADC) and bills to the GCP project.
    return genai.Client(vertexai=True, project=project, location=location)


class GeminiLiveProvider:
    def __init__(
        self,
        *,
        model: str,
        client_factory: ClientFactory | None = None,
        session_opener: SessionOpener | None = None,
    ) -> None:
        if not model.strip():
            raise ValueError("GeminiLiveProvider requires a model")
        if client_factory is None and session_opener is None:
            raise ValueError("GeminiLiveProvider requires a client_factory or session_opener")
        self._model = model
        self._client_factory = client_factory
        self._session_opener = session_opener

    async def connect(
        self,
        *,
        system_instruction: str,
        tools: list[dict[str, JsonValue]],
        language: str,
        job_id: str | None,
    ) -> LiveSession:
        _ = (language, job_id)
        config = build_live_config(system_instruction=system_instruction, tools=tools)
        if self._session_opener is not None:
            cm = self._session_opener(self._model, config)
        else:
            assert self._client_factory is not None  # noqa: S101 - guaranteed by __init__
            client = self._client_factory()
            cm = client.aio.live.connect(model=self._model, config=config)  # type: ignore[assignment]
        sdk_session = await cm.__aenter__()
        return GeminiLiveSession(cm, sdk_session)
