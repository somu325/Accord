from collections.abc import Iterator
from datetime import date
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from mockbiz.config import Settings
from mockbiz.container import Container, build_container
from mockbiz.main import create_app
from mockbiz.repositories.models import BillingItem, InventoryItem
from mockbiz.seed import seed, seed_on_startup
from mockbiz.seed.data import ACME, GLOBEX


@pytest.fixture(params=["memory", pytest.param("firestore", marks=pytest.mark.firestore)])
def store(request: pytest.FixtureRequest) -> Iterator[tuple[Container, Settings]]:
    settings = Settings(accord_env="test", storage_backend="memory")
    if request.param == "firestore":
        settings = Settings(
            accord_env="test",
            storage_backend="firestore",
            google_cloud_project=f"mock-seed-{uuid4().hex[:12]}",
        )
        assert settings.firestore_emulator_host, "Firestore emulator is required for this test"
    container = build_container(settings)
    yield container, settings
    if settings.storage_backend == "firestore":
        for tenant_id in (ACME, GLOBEX, "t_isolated"):
            container.storage.delete_tenant(tenant_id)


def test_seed_references_and_stock(store: tuple[Container, Settings]) -> None:
    container, settings = store
    assert seed(container, settings) == {"work_orders": 3, "inventory": 4, "schedule": 8}
    acme_jobs = container.work_orders.list(ACME)
    assert {
        job.job_id: (job.agreement_id, job.scheduled_date, job.assigned_user_id)
        for job in acme_jobs
    } == {
        "WO-1001": ("AGR-001", date(2026, 12, 15), "u_worker_ravi"),
        "WO-2001": ("AGR-002", date(2026, 12, 12), "u_worker_lakshmi"),
    }
    hvac = container.work_orders.get(ACME, "WO-1001")
    assert hvac is not None
    assert hvac.asset_ids == [f"AC-{number:02}" for number in range(1, 11)]
    assert hvac.version == 1
    globex = container.work_orders.get(GLOBEX, "WO-GLX-1")
    assert globex is not None and globex.agreement_id == "AGR-GLX-001"
    assert container.work_orders.get(ACME, "WO-GLX-1") is None
    assert container.work_orders.get(GLOBEX, "WO-1001") is None
    assert {
        item.item_id: (item.available, item.unit) for item in container.inventory.list(ACME)
    } == {
        "filter-std": (40, "piece"),
        "ref-r410a": (12_000, "g"),
        "ref-r32": (0, "g"),
        "socket-6a": (25, "piece"),
    }
    slots = container.schedule.list(ACME)
    assert {(slot.assigned_user_id, slot.starts_at.day) for slot in slots} == {
        ("u_worker_ravi", 9),
        ("u_worker_ravi", 10),
        ("u_worker_ravi", 15),
        ("u_worker_ravi", 16),
        ("u_worker_lakshmi", 12),
        ("u_worker_lakshmi", 13),
        ("u_worker_lakshmi", 14),
        ("u_worker_lakshmi", 15),
    }
    assert all(
        slot.capacity_minutes == 240 for slot in slots if slot.assigned_user_id == "u_worker_ravi"
    )


def test_seed_is_idempotent_and_reset_is_tenant_scoped(store: tuple[Container, Settings]) -> None:
    container, settings = store
    seed(container, settings)
    jobs = container.work_orders.list(ACME)
    assert not any(seed(container, settings).values())
    assert container.work_orders.list(ACME) == jobs
    item = container.inventory.get(ACME, "filter-std")
    assert item is not None
    revised_item = container.inventory.update(
        ACME,
        item.model_copy(update={"available": 39}),
        expected_version=1,
    )
    seed_on_startup(container, settings)
    assert container.inventory.get(ACME, item.item_id) == revised_item

    billing = BillingItem(
        tenant_id=ACME,
        billing_id="billing-test",
        job_id="WO-1001",
        amount_minor=9000,
        currency="INR",
    )
    container.billing.put(ACME, billing)
    other = InventoryItem(tenant_id="t_isolated", item_id=item.item_id, available=5, unit="piece")
    container.inventory.put(other.tenant_id, other)
    with pytest.raises(ValueError, match="ACCORD_ENV"):
        seed(container, Settings(accord_env="prod"), reset=True)
    assert container.inventory.get(ACME, item.item_id) == revised_item

    seed(container, settings, reset=True)
    assert container.billing.get(ACME, billing.billing_id) is None
    assert container.inventory.get(ACME, item.item_id) == item
    assert container.inventory.get(other.tenant_id, other.item_id) == other


@pytest.mark.parametrize("enabled", [True, False])
def test_startup_seeding_respects_settings(enabled: bool) -> None:
    app = create_app(Settings(accord_env="test", storage_backend="memory", seed_on_startup=enabled))
    with TestClient(app):
        container: Container = app.state.container
        assert (container.work_orders.get(ACME, "WO-1001") is not None) is enabled
