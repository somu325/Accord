from datetime import UTC, datetime
from uuid import uuid4

import pytest

from accord_api.config import Settings
from accord_api.container import build_container
from accord_api.domain.models import Change, ChangeState
from accord_api.repositories.base import RecordExistsError, StaleVersionError


@pytest.mark.parametrize(
    "backend", ["memory", pytest.param("firestore", marks=pytest.mark.firestore)]
)
def test_repository_contract(backend: str) -> None:
    settings = Settings.model_validate({"storage_backend": backend})
    if backend == "firestore":
        assert settings.firestore_emulator_host, "Firestore emulator is required for this test"
    repo = build_container(settings).changes
    tenant_id = f"contract_{uuid4().hex}"
    other_tenant = f"contract_{uuid4().hex}"
    record_id = "chg_contract"
    entity = Change(
        change_id=record_id,
        tenant_id=tenant_id,
        agreement_id="AGR-001",
        agreement_version=2,
        job_id="job_contract",
        state=ChangeState.DRAFT,
        current_revision=1,
        created_by="u_worker_ravi",
        created_at=datetime(2026, 12, 7, 4, 30, tzinfo=UTC),
        version=1,
    )

    assert repo.get(tenant_id, record_id) is None
    created = repo.put(tenant_id, entity)
    assert created.version == 1
    assert repo.get(tenant_id, record_id) == created
    assert repo.get(other_tenant, record_id) is None
    assert repo.list(other_tenant) == []
    assert repo.list(tenant_id, filters={"state": "draft"}) == [created]
    assert repo.list(tenant_id, filters={"state": "evaluated"}) == []
    with pytest.raises(ValueError, match="tenant"):
        repo.put(other_tenant, entity)
    with pytest.raises(RecordExistsError):
        repo.put(tenant_id, entity)

    changed = repo.update(
        tenant_id, created.model_copy(update={"state": ChangeState.EVALUATED}), expected_version=1
    )
    assert changed.version == repo.version(tenant_id, record_id) == 2
    assert repo.list(tenant_id, filters={"state": "evaluated"}) == [changed]
    with pytest.raises(StaleVersionError):
        repo.update(tenant_id, created, expected_version=1)
    with pytest.raises(StaleVersionError):
        repo.delete(tenant_id, record_id, expected_version=1)
    assert repo.get(tenant_id, record_id) == changed
    repo.delete(tenant_id, record_id, expected_version=2)
    assert repo.get(tenant_id, record_id) is None
