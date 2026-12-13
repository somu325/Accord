from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Literal, Protocol

from pydantic import JsonValue

EventKind = Literal["audio", "transcript", "tool_call", "interrupted", "turn_complete"]


@dataclass(frozen=True)
class ProviderEvent:
    kind: EventKind
    audio_pcm24k: bytes = b""
    text: str = ""
    role: Literal["user", "assistant"] = "assistant"
    call_id: str = ""
    tool_name: str = ""
    tool_args: dict[str, JsonValue] = field(default_factory=dict)


class LiveSession(Protocol):
    async def send_audio(self, pcm16_16k: bytes) -> None: ...
    async def send_text(self, text: str) -> None: ...
    async def send_end_turn(self) -> None: ...
    async def send_tool_result(
        self, call_id: str, name: str, result: dict[str, JsonValue]
    ) -> None: ...
    async def close(self) -> None: ...
    def events(self) -> AsyncIterator[ProviderEvent]: ...


class LiveProvider(Protocol):
    async def connect(
        self,
        *,
        system_instruction: str,
        tools: list[dict[str, JsonValue]],
        language: str,
        job_id: str | None,
    ) -> LiveSession: ...
