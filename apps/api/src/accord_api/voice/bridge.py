from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import BaseModel, JsonValue, ValidationError

from ..auth import CurrentUser
from ..domain.clock import Clock, SystemClock
from ..domain.models import VoiceMetric, VoiceSessionMode, VoiceTurn
from ..logging import request_correlation_id
from ..off_loop import off_loop
from ..services.audit_service import AuditService
from .prompts import build_briefing_instruction, build_system_instruction
from .protocol import (
    ClientEndTurnMessage,
    ClientStopMessage,
    ClientTextMessage,
    ServerChangeUpdatedEvent,
    ServerErrorEvent,
    ServerInterruptedEvent,
    ServerLatencyEvent,
    ServerStateEvent,
    ServerToolCallEvent,
    ServerToolResultEvent,
    ServerTranscriptEvent,
)
from .providers.base import LiveProvider
from .tools import VoiceBridgeState, VoiceToolRegistry, tool_declarations

_AFFIRMATIVE_TOKENS = ("yes", "haan", "avunu", "open it", "sure", "ok", "go ahead")
# What the worker hears when Accord asks before creating anything (F03).
_PROPOSAL_QUESTION = "open a change record"
# What a cut-off reply's late tool call gets back instead of running: nothing is written.
_SUPERSEDED_RESULT: dict[str, JsonValue] = {
    "status": "cancelled",
    "data": {},
    "error": {
        "code": "SUPERSEDED_BY_USER",
        "message": "The person spoke over you. Nothing was done. Answer their newest words.",
    },
}

logger = logging.getLogger(__name__)


@dataclass
class VoiceRunResult:
    metrics: list[VoiceMetric] = field(default_factory=list)
    turns: list[VoiceTurn] = field(default_factory=list)
    change_ids: list[str] = field(default_factory=list)


class _TranscriptLog:
    """Joins streamed caption chunks into one stored turn per speaker."""

    def __init__(self) -> None:
        self._turns: list[VoiceTurn] = []

    def add(self, role: str, text: str, at: object) -> None:
        clean = text.replace("**", "").replace("`", "")
        if not clean.strip() or role not in ("user", "assistant"):
            return
        last = self._turns[-1] if self._turns else None
        if last is not None and last.role == role:
            joiner = "" if clean[:1].isspace() or last.text[-1:].isspace() else " "
            self._turns[-1] = last.model_copy(update={"text": f"{last.text}{joiner}{clean}"})
            return
        self._turns.append(VoiceTurn.model_validate({"role": role, "text": clean, "at": at}))

    def turns(self) -> list[VoiceTurn]:
        return [t.model_copy(update={"text": " ".join(t.text.split())}) for t in self._turns]


class VoiceBridge:
    def __init__(
        self,
        *,
        provider: LiveProvider,
        registry: VoiceToolRegistry,
        audit: AuditService,
        clock: Clock | None = None,
    ) -> None:
        self._provider = provider
        self._registry = registry
        self._audit = audit
        self._clock: Clock = clock if clock is not None else SystemClock()

    async def _run_tool(
        self,
        *,
        user: CurrentUser,
        state: VoiceBridgeState,
        session_id: str,
        name: str,
        raw_args: dict[str, JsonValue],
        correlation_id: str,
    ) -> tuple[dict[str, JsonValue], bool]:
        t0 = time.monotonic()
        result, mutated = await self._registry.dispatch(
            user=user,
            state=state,
            name=name,
            raw_args=raw_args,
            correlation_id=correlation_id,
        )
        self._audit.record(
            user.audit_actor(),
            "voice.tool_call",
            change_id=state.active_change_id,
            revision=state.active_revision,
            details={
                "session_id": session_id,
                "tool": name,
                "status": str(result.get("status", "")),
            },
            latency_ms=max(0, int((time.monotonic() - t0) * 1000)),
        )
        return result, mutated

    async def run(
        self,
        *,
        websocket: WebSocket,
        user: CurrentUser,
        session_id: str,
        job_id: str | None,
        language_pref: str,
        mode: VoiceSessionMode = VoiceSessionMode.JOB,
    ) -> VoiceRunResult:
        state = VoiceBridgeState(job_id=job_id, mode=mode)
        result_out = VoiceRunResult()
        metrics = result_out.metrics
        log = _TranscriptLog()
        # Typed lines are logged when sent; some providers echo them back as user captions.
        typed_echoes: list[str] = []
        turn_counter = 0
        turn_started_at: float | None = None
        first_audio_recorded = False
        turn_tool_ms = 0
        # Barge-in: a reply is "owed" from the person's line until the model's turn ends.
        # A new line while one is owed cuts that reply off: its remaining audio, captions
        # and tool calls are dropped until the model closes it, so Accord answers the
        # newest words instead of finishing the old answer first.
        reply_owed = False
        superseded = False
        # The model confirmed the cut (interrupted); its closing turn_complete is not the end
        # of the new reply, so it must not reset the reply bookkeeping.
        closing_cut_turn = False

        today = self._clock.now().date()
        if mode is VoiceSessionMode.JOB and job_id is not None:
            system_instruction = build_system_instruction(
                language_pref,
                job_id,
                today=today,
                job_brief=await off_loop(self._registry.job_brief(user, job_id)),
            )
        else:
            system_instruction = build_briefing_instruction(
                language_pref,
                name=user.user.display_name,
                roles=[r.value for r in user.user.roles],
                today=today,
            )
        live = await self._provider.connect(
            system_instruction=system_instruction,
            tools=tool_declarations(mode),
            language=language_pref,
            job_id=job_id,
        )

        async def send_json(model: BaseModel) -> None:
            await websocket.send_json(model.model_dump(mode="json"))

        await send_json(ServerStateEvent(state="ready"))

        async def pump_provider() -> None:
            try:
                await pump_events()
            except Exception:
                # A dropped model connection must not leave the user talking to silence.
                logger.exception("Voice provider stream failed", extra={"session": session_id})
                try:
                    await send_json(
                        ServerErrorEvent(
                            code="VOICE_STREAM_ENDED",
                            message="Accord stopped listening. Tap the mic to start again.",
                        )
                    )
                except Exception:
                    logger.debug("Client already gone", exc_info=True)

        async def pump_events() -> None:
            nonlocal turn_counter, turn_started_at, first_audio_recorded, turn_tool_ms
            nonlocal reply_owed, superseded, closing_cut_turn
            assistant_said = ""
            async for event in live.events():
                if event.kind == "interrupted" and superseded:
                    superseded = False
                    closing_cut_turn = True
                    continue
                if event.kind == "turn_complete" and closing_cut_turn:
                    closing_cut_turn = False
                    continue
                closing_cut_turn = False
                if event.kind in ("turn_complete", "interrupted"):
                    if superseded:
                        # The cut-off reply is closed; what follows answers the new line.
                        superseded = False
                        continue
                    reply_owed = False
                elif superseded:
                    if event.kind == "tool_call":
                        await live.send_tool_result(
                            event.call_id, event.tool_name, _SUPERSEDED_RESULT
                        )
                    continue
                elif event.kind != "transcript" or event.role == "assistant":
                    reply_owed = True
                if event.kind == "audio":
                    if turn_started_at is not None and not first_audio_recorded:
                        first_audio_ms = max(0, int((time.monotonic() - turn_started_at) * 1000))
                        first_audio_recorded = True
                        turn_counter += 1
                        metric = VoiceMetric(
                            turn=turn_counter,
                            first_audio_ms=first_audio_ms,
                            tool_ms=turn_tool_ms if turn_tool_ms > 0 else None,
                        )
                        metrics.append(metric)
                        await send_json(
                            ServerLatencyEvent(
                                turn=turn_counter,
                                first_audio_ms=first_audio_ms,
                                tool_ms=metric.tool_ms,
                            )
                        )
                    await websocket.send_bytes(event.audio_pcm24k)
                elif event.kind == "transcript":
                    if event.role == "assistant" and not state.proposal_confirmed:
                        # Live models sometimes ask out loud without calling
                        # propose_change_record. The worker still heard the question, so
                        # their next yes is an informed confirmation.
                        assistant_said = " ".join(f"{assistant_said} {event.text}".split())
                        if _PROPOSAL_QUESTION in assistant_said.lower():
                            state.proposal_pending = True
                    if event.role == "user" and state.proposal_pending:
                        lower = event.text.strip().lower()
                        if any(tok in lower for tok in _AFFIRMATIVE_TOKENS):
                            state.proposal_confirmed = True
                            state.proposal_pending = False
                    if event.role == "user" and event.text.strip() in typed_echoes:
                        # Already shown and logged when it was typed.
                        typed_echoes.remove(event.text.strip())
                        continue
                    log.add(event.role, event.text, self._clock.now())
                    await send_json(
                        ServerTranscriptEvent(role=event.role, text=event.text, final=True)
                    )
                elif event.kind == "interrupted":
                    await send_json(ServerInterruptedEvent())
                elif event.kind == "tool_call":
                    await send_json(
                        ServerToolCallEvent(
                            call_id=event.call_id,
                            name=event.tool_name,
                            args=event.tool_args,
                        )
                    )
                    t0 = time.monotonic()
                    cid = request_correlation_id.get() or f"vcs_{session_id}"
                    # Tools read and write storage, which blocks; off the loop, the person's
                    # words keep reaching the model while a tool runs.
                    result, mutated = await off_loop(
                        self._run_tool(
                            user=user,
                            state=state,
                            session_id=session_id,
                            name=event.tool_name,
                            raw_args=event.tool_args,
                            correlation_id=cid,
                        )
                    )
                    elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))
                    turn_tool_ms += elapsed_ms
                    if state.active_change_id and (
                        state.active_change_id not in result_out.change_ids
                    ):
                        result_out.change_ids.append(state.active_change_id)
                    await send_json(
                        ServerToolResultEvent(
                            call_id=event.call_id,
                            name=event.tool_name,
                            result=result,
                        )
                    )
                    if mutated and state.active_change_id and state.active_revision:
                        await send_json(
                            ServerChangeUpdatedEvent(
                                change_id=state.active_change_id,
                                state=state.active_state or "draft",
                                revision=state.active_revision,
                                selected_option_id=state.selected_option_id,
                            )
                        )
                    await live.send_tool_result(event.call_id, event.tool_name, result)
                elif event.kind == "turn_complete":
                    assistant_said = ""
                    turn_started_at = None
                    first_audio_recorded = False
                    turn_tool_ms = 0

        provider_task = asyncio.create_task(pump_provider())
        try:
            while True:
                msg = await websocket.receive()
                if msg.get("type") == "websocket.disconnect":
                    break
                if "bytes" in msg and msg["bytes"] is not None:
                    await live.send_audio(msg["bytes"])
                    continue
                raw_text = msg.get("text")
                if not isinstance(raw_text, str):
                    continue
                try:
                    decoded = json.loads(raw_text)
                except json.JSONDecodeError:
                    await send_json(
                        ServerErrorEvent(code="INVALID_JSON", message="Malformed JSON message.")
                    )
                    continue
                msg_type = decoded.get("type") if isinstance(decoded, dict) else None
                try:
                    if msg_type == "text":
                        parsed_text = ClientTextMessage.model_validate(decoded)
                        if reply_owed:
                            superseded = True
                            await send_json(ServerInterruptedEvent(reason="user_text"))
                        reply_owed = True
                        log.add("user", parsed_text.text, self._clock.now())
                        typed_echoes.append(parsed_text.text.strip())
                        await send_json(
                            ServerTranscriptEvent(role="user", text=parsed_text.text, final=True)
                        )
                        if state.proposal_pending:
                            lower = parsed_text.text.strip().lower()
                            if any(tok in lower for tok in _AFFIRMATIVE_TOKENS):
                                state.proposal_confirmed = True
                                state.proposal_pending = False
                        turn_started_at = time.monotonic()
                        first_audio_recorded = False
                        turn_tool_ms = 0
                        await live.send_text(parsed_text.text)
                    elif msg_type == "end_turn":
                        ClientEndTurnMessage.model_validate(decoded)
                        turn_started_at = time.monotonic()
                        first_audio_recorded = False
                        turn_tool_ms = 0
                        await live.send_end_turn()
                    elif msg_type == "stop":
                        ClientStopMessage.model_validate(decoded)
                        break
                    else:
                        await send_json(
                            ServerErrorEvent(
                                code="UNKNOWN_MESSAGE_TYPE",
                                message=f"Unsupported message type: {msg_type}",
                            )
                        )
                except ValidationError:
                    await send_json(
                        ServerErrorEvent(
                            code="INVALID_MESSAGE",
                            message="Message failed schema validation.",
                        )
                    )
        except WebSocketDisconnect:
            pass
        finally:
            try:
                await live.close()
            except Exception:
                logger.warning("Closing the voice provider failed", exc_info=True)
            try:
                await asyncio.wait_for(provider_task, timeout=1.0)
            except (TimeoutError, asyncio.CancelledError):
                provider_task.cancel()
        result_out.turns = log.turns()
        return result_out
