from collections.abc import Mapping
from dataclasses import dataclass

from pydantic import JsonValue

from ..domain.clock import Clock
from ..domain.ids import IdFactory
from ..domain.models import AuditEvent, Role
from ..domain.redaction import redact
from ..logging import request_correlation_id
from ..repositories.interfaces import AuditRepo


@dataclass(frozen=True)
class AuditActor:
    tenant_id: str
    actor_id: str
    role: Role


class AuditService:
    def __init__(self, repository: AuditRepo, clock: Clock, ids: IdFactory) -> None:
        self._repository = repository
        self._clock = clock
        self._ids = ids

    def record(
        self,
        actor: AuditActor,
        event_type: str,
        *,
        change_id: str | None = None,
        revision: int | None = None,
        details: Mapping[str, JsonValue] | None = None,
        latency_ms: int | None = None,
    ) -> AuditEvent:
        event = AuditEvent(
            event_id=self._ids.new("aud"),
            tenant_id=actor.tenant_id,
            actor_id=actor.actor_id,
            actor_role=actor.role,
            event_type=event_type,
            change_id=change_id,
            revision=revision,
            correlation_id=request_correlation_id.get() or self._ids.new("cor"),
            at=self._clock.now(),
            details=redact(details) if details is not None else {},
            latency_ms=latency_ms,
        )
        return self._repository.put(actor.tenant_id, event)
