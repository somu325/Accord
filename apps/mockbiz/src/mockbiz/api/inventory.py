from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, JsonValue, NonNegativeInt, PositiveInt

from ..repositories.base import RecordExistsError, StaleVersionError
from ..repositories.models import InventoryItem, InventoryReservation
from .deps import MockbizHttpError, require_internal_caller
from .idempotency import run_idempotent

router = APIRouter(
    prefix="/inventory",
    tags=["inventory"],
    dependencies=[Depends(require_internal_caller)],
)


class ReserveInventoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str
    sku: str
    quantity: PositiveInt
    work_order_id: str


class StockLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str = Field(min_length=1, pattern=r"^[A-Za-z0-9_-]+$")
    available: NonNegativeInt
    unit: str = Field(min_length=1)


class EnsureStockRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str = Field(min_length=1)
    items: list[StockLine] = Field(max_length=200)


class EnsureStockResponse(BaseModel):
    created: int


@router.post("/items", operation_id="ensure_inventory", response_model=EnsureStockResponse)
async def ensure_inventory(payload: EnsureStockRequest, request: Request) -> EnsureStockResponse:
    """Stock a new organization's store. Items that exist keep their counts."""
    container = request.app.state.container
    created = 0
    for line in payload.items:
        item = InventoryItem(
            tenant_id=payload.tenant_id,
            item_id=line.item_id,
            available=line.available,
            unit=line.unit,
        )
        try:
            container.inventory.put(payload.tenant_id, item)
        except RecordExistsError:
            continue
        created += 1
    return EnsureStockResponse(created=created)


@router.get("", operation_id="list_inventory", response_model=list[InventoryItem])
async def list_inventory(
    request: Request,
    tenant_id: Annotated[str, Query(min_length=1)],
) -> list[InventoryItem]:
    container = request.app.state.container
    items: list[InventoryItem] = container.inventory.list(tenant_id)
    return sorted(items, key=lambda item: item.item_id)


@router.post(
    "/reservations",
    operation_id="reserve_inventory",
    response_model=InventoryReservation,
)
async def reserve_inventory(
    payload: ReserveInventoryRequest,
    request: Request,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    container = request.app.state.container

    def apply() -> dict[str, JsonValue]:
        item: InventoryItem | None = container.inventory.get(payload.tenant_id, payload.sku)
        if item is None:
            raise MockbizHttpError(404, "NOT_FOUND", f"Inventory SKU {payload.sku} not found.")
        if item.available < payload.quantity:
            raise MockbizHttpError(
                409,
                "INSUFFICIENT_STOCK",
                f"Insufficient stock for {payload.sku}: available {item.available}.",
            )
        try:
            container.inventory.update(
                payload.tenant_id,
                item.model_copy(update={"available": item.available - payload.quantity}),
                expected_version=item.version,
            )
        except StaleVersionError as exc:
            raise MockbizHttpError(409, "VERSION_CONFLICT", str(exc)) from exc

        res = InventoryReservation(
            tenant_id=payload.tenant_id,
            reservation_id=f"invres_{uuid4().hex[:12]}",
            sku=payload.sku,
            quantity=payload.quantity,
            work_order_id=payload.work_order_id,
            version=1,
        )
        saved: InventoryReservation = container.inventory_reservations.put(payload.tenant_id, res)
        return saved.model_dump(mode="json")

    return run_idempotent(
        container=container,
        faults=request.app.state.faults,
        faults_enabled=request.app.state.settings.faults_enabled,
        endpoint="POST /inventory/reservations",
        tenant_id=payload.tenant_id,
        idempotency_key=idempotency_key,
        payload=payload.model_dump(mode="json"),
        execute=apply,
        created_status=201,
    )
