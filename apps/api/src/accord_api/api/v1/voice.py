import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, WebSocket
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from ...auth import CurrentUser, Permission, require
from ...off_loop import off_loop
from ...services.voice_session_service import (
    ConversationDetail,
    ConversationSummary,
    CreateVoiceSessionPayload,
    VoiceSessionService,
    VoiceTicketError,
)
from ...voice.bridge import VoiceBridge
from .responses import ApiResponse, ok

router = APIRouter(prefix="/api/v1/voice", tags=["voice"])


class CreateVoiceSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # With a job: talk a change through (workers). Without: a read-only briefing.
    job_id: str | None = None
    consent: bool
    language_pref: str = "en-IN"


class ConversationListPayload(BaseModel):
    conversations: list[ConversationSummary]


@router.post(
    "/sessions",
    operation_id="create_voice_session",
    response_model=ApiResponse[CreateVoiceSessionPayload],
)
async def create_voice_session(
    payload: CreateVoiceSessionRequest,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.VOICE_SESSION))],
) -> JSONResponse:
    service: VoiceSessionService = request.app.state.voice_session_service
    created = await off_loop(
        service.create_session(
            current_user,
            job_id=payload.job_id,
            consent=payload.consent,
            language_pref=payload.language_pref,
        )
    )
    return ok(created, status=201)


@router.websocket("/sessions/{session_id}/stream")
async def voice_stream(
    websocket: WebSocket,
    session_id: str,
    ticket: Annotated[str, Query()] = "",
) -> None:
    session_service: VoiceSessionService = websocket.app.state.voice_session_service
    bridge: VoiceBridge = websocket.app.state.voice_bridge

    try:
        session, current_user = session_service.consume_ticket(session_id, ticket)
    except VoiceTicketError as exc:
        await websocket.close(code=exc.close_code, reason=exc.reason)
        return

    await websocket.accept()
    result = await bridge.run(
        websocket=websocket,
        user=current_user,
        session_id=session.session_id,
        job_id=session.job_id,
        mode=session.mode,
        language_pref=session.language_pref,
    )
    await asyncio.to_thread(
        session_service.close_session,
        session,
        current_user,
        result.metrics,
        turns=result.turns,
        change_ids=result.change_ids,
    )


@router.get(
    "/conversations",
    operation_id="list_conversations",
    response_model=ApiResponse[ConversationListPayload],
)
def list_conversations(
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.VOICE_SESSION))],
) -> JSONResponse:
    service: VoiceSessionService = request.app.state.voice_session_service
    return ok(ConversationListPayload(conversations=service.list_conversations(current_user)))


@router.get(
    "/conversations/{session_id}",
    operation_id="get_conversation",
    response_model=ApiResponse[ConversationDetail],
)
def get_conversation(
    session_id: str,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require(Permission.VOICE_SESSION))],
) -> JSONResponse:
    service: VoiceSessionService = request.app.state.voice_session_service
    return ok(service.get_conversation(current_user, session_id))
