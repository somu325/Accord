from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, JsonValue


class ClientTextMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["text"]
    text: str


class ClientEndTurnMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["end_turn"]


class ClientStopMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["stop"]


class ServerStateEvent(BaseModel):
    type: Literal["state"] = "state"
    state: str


class ServerTranscriptEvent(BaseModel):
    type: Literal["transcript"] = "transcript"
    role: Literal["user", "assistant"]
    text: str
    final: bool = True


class ServerToolCallEvent(BaseModel):
    type: Literal["tool_call"] = "tool_call"
    call_id: str
    name: str
    args: dict[str, JsonValue]


class ServerToolResultEvent(BaseModel):
    type: Literal["tool_result"] = "tool_result"
    call_id: str
    name: str
    result: dict[str, JsonValue]


class ServerChangeUpdatedEvent(BaseModel):
    type: Literal["change_updated"] = "change_updated"
    change_id: str
    state: str
    revision: int
    selected_option_id: str | None = None


class ServerInterruptedEvent(BaseModel):
    type: Literal["interrupted"] = "interrupted"
    reason: str = "user_barge_in"


class ServerLatencyEvent(BaseModel):
    type: Literal["latency"] = "latency"
    turn: int
    first_audio_ms: int | None = None
    tool_ms: int | None = None


class ServerErrorEvent(BaseModel):
    type: Literal["error"] = "error"
    code: str
    message: str
