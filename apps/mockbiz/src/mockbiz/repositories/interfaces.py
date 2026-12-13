from typing import Protocol

from .base import AppendRepository, Repository
from .models import (
    BillingItem,
    IdempotencyRecord,
    InventoryItem,
    InventoryReservation,
    InvoiceRecord,
    PaymentRecord,
    ScheduleReservation,
    ScheduleSlot,
    WorkOrder,
)


class WorkOrderRepo(Repository[WorkOrder], Protocol):
    pass


class InventoryRepo(Repository[InventoryItem], Protocol):
    pass


class InventoryReservationRepo(Repository[InventoryReservation], Protocol):
    pass


class ScheduleRepo(Repository[ScheduleSlot], Protocol):
    pass


class ScheduleReservationRepo(Repository[ScheduleReservation], Protocol):
    pass


class BillingRepo(Repository[BillingItem], Protocol):
    pass


class InvoiceRepo(Repository[InvoiceRecord], Protocol):
    pass


class PaymentRepo(Repository[PaymentRecord], Protocol):
    pass


class IdempotencyRepo(AppendRepository[IdempotencyRecord], Protocol):
    pass
