from datetime import date
from typing import Annotated

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    NonNegativeInt,
    PositiveInt,
)


class Record(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    tenant_id: str


class WorkOrder(Record):
    job_id: str
    agreement_id: str
    status: str
    asset_ids: list[str]
    scheduled_date: date | None = None
    assigned_user_id: str | None = None
    linked_change_id: str | None = None
    added_items: list[dict[str, JsonValue]] = Field(default_factory=list)
    notes: str | None = None
    completed_items: list[dict[str, JsonValue]] = Field(default_factory=list)
    completed_at: AwareDatetime | None = None
    version: PositiveInt = 1


class InventoryItem(Record):
    item_id: str
    available: NonNegativeInt
    unit: str
    version: PositiveInt = 1


class InventoryReservation(Record):
    reservation_id: str
    sku: str
    quantity: PositiveInt
    work_order_id: str
    version: PositiveInt = 1


class ScheduleSlot(Record):
    slot_id: str
    starts_at: AwareDatetime
    capacity_minutes: NonNegativeInt
    assigned_user_id: str | None = None
    version: PositiveInt = 1


class ScheduleReservation(Record):
    reservation_id: str
    slot_id: str
    user_id: str
    scheduled_date: date
    minutes: PositiveInt
    work_order_id: str
    version: PositiveInt = 1


class BillingItem(Record):
    billing_id: str
    job_id: str
    amount_minor: int
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
    status: str = "draft"
    change_id: str | None = None
    lines: list[dict[str, JsonValue]] = Field(default_factory=list)
    version: PositiveInt = 1


class InvoiceRecord(Record):
    invoice_id: str
    work_order_id: str
    billing_item_ids: list[str]
    amount_minor: int
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
    version: PositiveInt = 1


class PaymentRecord(Record):
    payment_id: str
    invoice_id: str
    amount_minor: int
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
    version: PositiveInt = 1


class IdempotencyRecord(Record):
    key: str
    request_hash: str
    response: dict[str, JsonValue]


class SeededTenant(Record):
    """Marker written once the tenant seed is complete."""
