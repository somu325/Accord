from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, JsonValue

from ..auth import CurrentUser
from ..domain.models import Role
from ..errors import NotFoundError
from ..repositories.interfaces import AuditRepo, ChangeRepo, ExecutionRepo
from .job_service import JobService


class TimelineEntry(BaseModel):
    at: datetime
    kind: str
    actor: str
    summary: str
    status: str
    external_id: str | None = None
    latency_ms: int | None = None
    revision: int | None = None
    details: dict[str, JsonValue]


class TimelinePayload(BaseModel):
    change_id: str
    entries: list[TimelineEntry]


class TimelineService:
    def __init__(
        self,
        *,
        changes: ChangeRepo,
        audit_events: AuditRepo,
        execution_actions: ExecutionRepo,
        jobs: JobService,
    ) -> None:
        self._changes = changes
        self._audits = audit_events
        self._actions = execution_actions
        self._jobs = jobs

    async def get_timeline(self, user: CurrentUser, change_id: str) -> TimelinePayload:
        change = self._changes.get(user.tenant_id, change_id)
        if change is None:
            raise NotFoundError(f"Change {change_id} not found")
        if user.has_role(Role.WORKER) and not (
            user.has_role(Role.OPS) or user.has_role(Role.ADMIN)
        ):
            if change.created_by != user.user_id:
                await self._jobs.get_job(user, change.job_id)

        audits = self._audits.list(user.tenant_id, filters={"change_id": change_id})
        actions = self._actions.list(user.tenant_id, filters={"change_id": change_id})

        entries: list[TimelineEntry] = []
        last_exec_time = change.created_at
        for event in audits:
            if event.event_type in {"change.executed", "change.resumed"}:
                last_exec_time = event.at
            entries.append(
                TimelineEntry(
                    at=event.at,
                    kind="audit",
                    actor=f"{event.actor_id} ({event.actor_role.value})",
                    summary=event.event_type,
                    status=str(event.details.get("state", event.event_type)),
                    external_id=None,
                    latency_ms=event.latency_ms,
                    revision=event.revision,
                    details=dict(event.details),
                )
            )

        for action in sorted(actions, key=lambda a: a.step):
            entries.append(
                TimelineEntry(
                    at=last_exec_time,
                    kind="execution_action",
                    actor="system",
                    summary=f"{action.type.value} (step {action.step})",
                    status=action.status.value,
                    external_id=action.external_id,
                    latency_ms=action.latency_ms,
                    revision=action.revision,
                    details={
                        "action_id": action.action_id,
                        "idempotency_key": action.idempotency_key,
                        "attempts": action.attempts,
                        "error": action.error,
                    },
                )
            )

        entries.sort(key=lambda item: (item.at, 0 if item.kind == "audit" else 1))
        return TimelinePayload(change_id=change_id, entries=entries)
