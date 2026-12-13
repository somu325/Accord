from datetime import UTC, date, datetime

from ..repositories.models import InventoryItem, ScheduleSlot, WorkOrder

ACME = "t_acme"
GLOBEX = "t_globex"


def work_orders() -> tuple[WorkOrder, ...]:
    return (
        WorkOrder(
            tenant_id=ACME,
            job_id="WO-1001",
            agreement_id="AGR-001",
            status="scheduled",
            asset_ids=[f"AC-{number:02}" for number in range(1, 11)],
            scheduled_date=date(2026, 12, 15),
            assigned_user_id="u_worker_ravi",
        ),
        WorkOrder(
            tenant_id=ACME,
            job_id="WO-2001",
            agreement_id="AGR-002",
            status="scheduled",
            asset_ids=[],
            scheduled_date=date(2026, 12, 12),
            assigned_user_id="u_worker_lakshmi",
        ),
        WorkOrder(
            tenant_id=GLOBEX,
            job_id="WO-GLX-1",
            agreement_id="AGR-GLX-001",
            status="pending",
            asset_ids=[],
        ),
    )


def inventory() -> tuple[InventoryItem, ...]:
    return (
        InventoryItem(tenant_id=ACME, item_id="filter-std", available=40, unit="piece"),
        InventoryItem(tenant_id=ACME, item_id="ref-r410a", available=12_000, unit="g"),
        InventoryItem(tenant_id=ACME, item_id="ref-r32", available=0, unit="g"),
        InventoryItem(tenant_id=ACME, item_id="socket-6a", available=25, unit="piece"),
    )


def schedule() -> tuple[ScheduleSlot, ...]:
    return tuple(
        ScheduleSlot(
            tenant_id=ACME,
            slot_id=f"{user_id}:2026-12-{day:02}",
            assigned_user_id=user_id,
            starts_at=datetime(2026, 12, day, 4, 30, tzinfo=UTC),
            capacity_minutes=240,
        )
        for user_id, days in (
            ("u_worker_ravi", (9, 10, 15, 16)),
            ("u_worker_lakshmi", (12, 13, 14, 15)),
        )
        for day in days
    )
