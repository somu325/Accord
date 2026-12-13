from uuid import uuid4

import pytest

from mockbiz.config import Settings
from mockbiz.container import build_container
from mockbiz.repositories.base import RecordExistsError, StaleVersionError
from mockbiz.repositories.models import WorkOrder


@pytest.mark.parametrize(
    "backend", ["memory", pytest.param("firestore", marks=pytest.mark.firestore)]
)
def test_repository_contract(backend: str) -> None:
    settings = Settings.model_validate({"storage_backend": backend})
    if backend == "firestore":
        assert settings.firestore_emulator_host, "Firestore emulator is required for this test"
    repo = build_container(settings).work_orders
    tenant_id = f"contract_{uuid4().hex}"
    other_tenant = f"contract_{uuid4().hex}"
    record_id = "job_contract"
    entity = WorkOrder(
        job_id=record_id,
        tenant_id=tenant_id,
        agreement_id="AGR-001",
        status="open",
        asset_ids=["AC-01"],
    )

    assert repo.get(tenant_id, record_id) is None
    created = repo.put(tenant_id, entity)
    assert created.version == 1
    assert repo.get(tenant_id, record_id) == created
    assert repo.get(other_tenant, record_id) is None
    assert repo.list(other_tenant) == []
    assert repo.list(tenant_id, filters={"status": "open"}) == [created]
    assert repo.list(tenant_id, filters={"status": "completed"}) == []
    with pytest.raises(ValueError, match="tenant"):
        repo.put(other_tenant, entity)
    with pytest.raises(RecordExistsError):
        repo.put(tenant_id, entity)

    entity.asset_ids.append("external")
    created.asset_ids.append("external")
    stored = repo.get(tenant_id, record_id)
    assert stored is not None
    assert stored.asset_ids == ["AC-01"]
    stored.asset_ids.append("another")
    original = repo.get(tenant_id, record_id)
    assert original is not None
    assert original.asset_ids == ["AC-01"]

    changed = repo.update(
        tenant_id, original.model_copy(update={"status": "completed"}), expected_version=1
    )
    assert changed.version == repo.version(tenant_id, record_id) == 2
    assert repo.list(tenant_id, filters={"status": "completed"}) == [changed]
    with pytest.raises(StaleVersionError):
        repo.update(tenant_id, created, expected_version=1)
    with pytest.raises(StaleVersionError):
        repo.delete(tenant_id, record_id, expected_version=1)
    assert repo.get(tenant_id, record_id) == changed
    repo.delete(tenant_id, record_id, expected_version=2)
    assert repo.get(tenant_id, record_id) is None
