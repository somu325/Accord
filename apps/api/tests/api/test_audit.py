import pytest
from fastapi.testclient import TestClient

from accord_api.config import Settings
from accord_api.container import build_container
from accord_api.domain.clock import FrozenClock
from accord_api.domain.ids import SequentialIdFactory
from accord_api.domain.models import AuditEvent, Role
from accord_api.logging import request_correlation_id
from accord_api.main import create_app
from accord_api.repositories.base import RecordExistsError
from accord_api.services.audit_service import AuditActor, AuditService

ACTOR = AuditActor(tenant_id="t_acme", actor_id="u_worker_ravi", role=Role.WORKER)


def test_audit_is_append_only_and_tenant_scoped() -> None:
    repo = build_container(Settings()).audit_events
    clock = FrozenClock()
    service = AuditService(repo, clock, SequentialIdFactory())
    event = service.record(
        ACTOR,
        "change.created",
        change_id="chg_test",
        revision=1,
        details={"token": "test-token"},
        latency_ms=7,
    )

    assert event.event_id == "aud_0001"
    assert event.correlation_id == "cor_0002"
    assert event.at == clock.now()
    assert event.actor_role is Role.WORKER
    assert event.revision == 1
    assert event.latency_ms == 7
    assert event.details == {"token": "[REDACTED]"}
    assert repo.get(ACTOR.tenant_id, event.event_id) == event
    assert repo.get("t_globex", event.event_id) is None
    assert not hasattr(repo, "update")
    assert not hasattr(repo, "delete")
    with pytest.raises(RecordExistsError):
        repo.put(ACTOR.tenant_id, event.model_copy(update={"event_type": "changed"}))
    assert repo.get(ACTOR.tenant_id, event.event_id) == event


def test_audit_uses_request_correlation_id() -> None:
    settings = Settings()
    repo = build_container(settings).audit_events
    service = AuditService(repo, FrozenClock(), SequentialIdFactory())
    app = create_app(settings)

    @app.get("/audit-test")
    def record() -> AuditEvent:
        return service.record(ACTOR, "test.request")

    with TestClient(app) as client:
        explicit = client.get("/audit-test", headers={"X-Correlation-Id": "audit-request"})
        generated = client.get("/audit-test")

    assert explicit.status_code == generated.status_code == 200
    assert explicit.json()["correlation_id"] == "audit-request"
    assert generated.json()["correlation_id"] == generated.headers["X-Correlation-Id"]
    assert generated.json()["correlation_id"] != "audit-request"
    assert request_correlation_id.get() is None
