from dataclasses import dataclass

from .config import Settings
from .repositories.base import AppendRepository, Collection, MutableCollection, Storage
from .repositories.firestore.client import firestore_client
from .repositories.firestore.storage import FirestoreStorage
from .repositories.interfaces import (
    BillingRepo,
    IdempotencyRepo,
    InventoryRepo,
    InventoryReservationRepo,
    InvoiceRepo,
    PaymentRepo,
    ScheduleRepo,
    ScheduleReservationRepo,
    WorkOrderRepo,
)
from .repositories.memory import MemoryStorage
from .repositories.models import (
    BillingItem,
    IdempotencyRecord,
    InventoryItem,
    InventoryReservation,
    InvoiceRecord,
    PaymentRecord,
    ScheduleReservation,
    ScheduleSlot,
    SeededTenant,
    WorkOrder,
)


@dataclass(frozen=True)
class Container:
    storage: Storage
    tenant_profiles: AppendRepository[SeededTenant]
    work_orders: WorkOrderRepo
    inventory: InventoryRepo
    inventory_reservations: InventoryReservationRepo
    schedule: ScheduleRepo
    schedule_reservations: ScheduleReservationRepo
    billing: BillingRepo
    invoices: InvoiceRepo
    payments: PaymentRepo
    idempotency: IdempotencyRepo


def build_container(settings: Settings) -> Container:
    storage: Storage
    if settings.storage_backend == "firestore":
        storage = FirestoreStorage(firestore_client(settings))
    else:
        storage = MemoryStorage()
    return Container(
        storage=storage,
        tenant_profiles=Collection(
            storage, "tenant_profiles", SeededTenant, lambda item: item.tenant_id
        ),
        work_orders=MutableCollection(storage, "work_orders", WorkOrder, lambda item: item.job_id),
        inventory=MutableCollection(storage, "inventory", InventoryItem, lambda item: item.item_id),
        inventory_reservations=MutableCollection(
            storage,
            "inventory_reservations",
            InventoryReservation,
            lambda item: item.reservation_id,
        ),
        schedule=MutableCollection(storage, "schedule", ScheduleSlot, lambda item: item.slot_id),
        schedule_reservations=MutableCollection(
            storage,
            "schedule_reservations",
            ScheduleReservation,
            lambda item: item.reservation_id,
        ),
        billing=MutableCollection(storage, "billing", BillingItem, lambda item: item.billing_id),
        invoices=MutableCollection(
            storage, "invoices", InvoiceRecord, lambda item: item.invoice_id
        ),
        payments=MutableCollection(
            storage, "payments", PaymentRecord, lambda item: item.payment_id
        ),
        idempotency=Collection(storage, "idempotency", IdempotencyRecord, lambda item: item.key),
    )
