from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from threading import RLock

from pydantic import BaseModel

from ..auth import CurrentUser, Permission
from ..auth.permissions import has_permission
from ..config import Settings
from ..domain.clock import Clock
from ..domain.ids import IdFactory
from ..domain.models import (
    Role,
    VoiceMetric,
    VoiceSession,
    VoiceSessionMode,
    VoiceSessionStatus,
    VoiceTurn,
)
from ..errors import InvalidInputError, NotFoundError, PermissionDeniedError
from ..repositories.interfaces import UserRepo, VoiceSessionRepo
from .audit_service import AuditService
from .job_service import JobService


class VoiceTicketError(Exception):
    def __init__(self, close_code: int, reason: str) -> None:
        super().__init__(reason)
        self.close_code = close_code
        self.reason = reason


class CreateVoiceSessionPayload(BaseModel):
    session_id: str
    ticket: str
    ws_url: str
    expires_at: datetime
    mode: VoiceSessionMode


class ConversationSummary(BaseModel):
    """A voice session as the dashboard shows it; never carries the ticket hash."""

    session_id: str
    user_id: str
    user_name: str
    mode: VoiceSessionMode
    job_id: str | None
    language_pref: str
    started_at: datetime
    status: VoiceSessionStatus
    turn_count: int
    preview: str
    change_ids: list[str]


class ConversationDetail(ConversationSummary):
    turns: list[VoiceTurn]


class VoiceSessionService:
    def __init__(
        self,
        *,
        voice_sessions: VoiceSessionRepo,
        users: UserRepo,
        jobs: JobService,
        audit: AuditService,
        clock: Clock,
        ids: IdFactory,
        settings: Settings,
    ) -> None:
        self._sessions = voice_sessions
        self._users = users
        self._jobs = jobs
        self._audit = audit
        self._clock = clock
        self._ids = ids
        self._settings = settings
        self._lock = RLock()
        self._session_tenants: dict[str, str] = {}
        self._consumed_tickets: set[str] = set()

    @staticmethod
    def hash_ticket(ticket: str) -> str:
        return hashlib.sha256(ticket.encode("utf-8")).hexdigest()

    async def create_session(
        self,
        user: CurrentUser,
        *,
        job_id: str | None,
        consent: bool,
        language_pref: str,
    ) -> CreateVoiceSessionPayload:
        if not consent:
            raise InvalidInputError(
                "Explicit voice consent is required",
                code="CONSENT_REQUIRED",
                user_message="Explicit microphone consent is required to start a voice session.",
                next_action="Confirm consent before starting voice capture.",
            )

        mode = VoiceSessionMode.BRIEFING
        if job_id is not None:
            # Talking a change through on a job writes drafts, so only people who manage
            # changes get it; everyone else gets a read-only briefing.
            if not has_permission(user.user.roles, Permission.MANAGE_CHANGE):
                raise PermissionDeniedError(
                    "Job voice sessions need change management rights",
                    user_message="You can ask Accord what needs you, but not edit a job.",
                    next_action="Start a briefing without a job.",
                )
            # Verify the caller can access this job (raises 404/403 if not)
            await self._jobs.get_job(user, job_id)
            mode = VoiceSessionMode.JOB

        now = self._clock.now()
        ticket = secrets.token_urlsafe(32)
        ticket_hash = self.hash_ticket(ticket)
        expires_at = now + timedelta(seconds=self._settings.voice_ticket_ttl_seconds)
        session_id = self._ids.new("vss")

        session = VoiceSession(
            session_id=session_id,
            tenant_id=user.tenant_id,
            user_id=user.user_id,
            job_id=job_id,
            consent_at=now,
            language_pref=language_pref,
            status=VoiceSessionStatus.OPEN,
            ticket_hash=ticket_hash,
            ticket_expires_at=expires_at,
            metrics=[],
            mode=mode,
        )
        self._sessions.put(user.tenant_id, session)
        with self._lock:
            self._session_tenants[session_id] = user.tenant_id

        return CreateVoiceSessionPayload(
            session_id=session_id,
            ticket=ticket,
            ws_url=f"/api/v1/voice/sessions/{session_id}/stream?ticket={ticket}",
            expires_at=expires_at,
            mode=mode,
        )

    def consume_ticket(self, session_id: str, ticket: str) -> tuple[VoiceSession, CurrentUser]:
        if not ticket.strip():
            raise VoiceTicketError(4401, "Missing voice ticket")

        with self._lock:
            tenant_id = self._session_tenants.get(session_id)
        if tenant_id is None:
            raise VoiceTicketError(4401, "Unknown voice session")

        session = self._sessions.get(tenant_id, session_id)
        if session is None or session.status is not VoiceSessionStatus.OPEN:
            raise VoiceTicketError(4401, "Voice session not open")

        candidate_hash = self.hash_ticket(ticket.strip())
        if not hmac.compare_digest(session.ticket_hash, candidate_hash):
            raise VoiceTicketError(4401, "Invalid voice ticket")

        if self._clock.now() >= session.ticket_expires_at:
            raise VoiceTicketError(4401, "Voice ticket expired")

        with self._lock:
            if session_id in self._consumed_tickets:
                raise VoiceTicketError(4401, "Voice ticket already used")
            self._consumed_tickets.add(session_id)

        user = self._users.get(tenant_id, session.user_id)
        if user is None or not user.active:
            raise VoiceTicketError(4401, "Session user unavailable")

        current_user = CurrentUser(user=user)
        self._audit.record(
            current_user.audit_actor(),
            "voice.session_started",
            details={
                "session_id": session_id,
                "job_id": session.job_id,
                "language_pref": session.language_pref,
            },
        )
        return session, current_user

    def close_session(
        self,
        session: VoiceSession,
        user: CurrentUser,
        metrics: list[VoiceMetric],
        turns: list[VoiceTurn] | None = None,
        change_ids: list[str] | None = None,
    ) -> VoiceSession:
        ver = self._sessions.version(session.tenant_id, session.session_id) or 1
        updated = self._sessions.update(
            session.tenant_id,
            session.model_copy(
                update={
                    "status": VoiceSessionStatus.CLOSED,
                    "metrics": list(metrics),
                    "turns": list(turns or []),
                    "change_ids": list(change_ids or []),
                }
            ),
            expected_version=ver,
        )
        self._audit.record(
            user.audit_actor(),
            "voice.session_ended",
            details={
                "session_id": session.session_id,
                "job_id": session.job_id,
                "turns": len(metrics),
            },
        )
        return updated

    def _sees_everyone(self, user: CurrentUser) -> bool:
        return user.has_role(Role.OPS) or user.has_role(Role.ADMIN)

    def _summary(self, session: VoiceSession, names: dict[str, str]) -> ConversationSummary:
        first_user = next((t.text for t in session.turns if t.role == "user"), "")
        first_any = session.turns[0].text if session.turns else ""
        preview = (first_user or first_any).strip()
        return ConversationSummary(
            session_id=session.session_id,
            user_id=session.user_id,
            user_name=names.get(session.user_id, session.user_id),
            mode=session.mode,
            job_id=session.job_id,
            language_pref=session.language_pref,
            started_at=session.consent_at,
            status=session.status,
            turn_count=len(session.turns),
            preview=preview[:160],
            change_ids=list(session.change_ids),
        )

    def _names(self, tenant_id: str) -> dict[str, str]:
        return {u.user_id: u.display_name for u in self._users.list(tenant_id)}

    def list_conversations(self, user: CurrentUser) -> list[ConversationSummary]:
        """Own conversations; ops and admin see the whole tenant's."""
        sessions = self._sessions.list(user.tenant_id)
        if not self._sees_everyone(user):
            sessions = [s for s in sessions if s.user_id == user.user_id]
        sessions = [s for s in sessions if s.turns]
        names = self._names(user.tenant_id)
        ordered = sorted(sessions, key=lambda s: (s.consent_at, s.session_id), reverse=True)
        return [self._summary(s, names) for s in ordered]

    def get_conversation(self, user: CurrentUser, session_id: str) -> ConversationDetail:
        session = self._sessions.get(user.tenant_id, session_id)
        if session is None or (session.user_id != user.user_id and not self._sees_everyone(user)):
            raise NotFoundError(f"Conversation {session_id} not found")
        summary = self._summary(session, self._names(user.tenant_id))
        return ConversationDetail(**summary.model_dump(), turns=list(session.turns))
