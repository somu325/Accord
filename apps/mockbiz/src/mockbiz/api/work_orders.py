from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue, PositiveInt

from ..repositories.base import RecordExistsError, StaleVersionError
from ..repositories.models import WorkOrder
from .deps import MockbizHttpError, require_internal_caller
from .idempotency import run_idempotent

router = APIRouter(
    prefix="/work-orders",
    tags=["work-orders"],
    dependencies=[Depends(require_internal_caller)],
)


class WorkOrderChanges(BaseModel):
    model_config = ConfigDict(extra="forbid")

    added_items: list[dict[str, JsonValue]] | None = None
    scheduled_date: date | None = None
    notes: str | None = None
    linked_change_id: str | None = None


class PatchWorkOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str
    expected_version: PositiveInt
    changes: WorkOrderChanges


class CompleteWorkOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str
    completed_items: list[dict[str, JsonValue]] = Field(default_factory=list)
    completed_at: AwareDatetime | None = None


class CreateWorkOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str = Field(min_length=1)
    job_id: str = Field(min_length=1, pattern=r"^[A-Za-z0-9_-]+$")
    agreement_id: str = Field(min_length=1)
    asset_ids: list[str] = Field(default_factory=list)
    scheduled_date: date | None = None
    assigned_user_id: str | None = None
    notes: str | None = None


@router.post(
    "",
    operation_id="create_work_order",
    response_model=WorkOrder,
    status_code=201,
    responses={409: {"description": "A work order with this id exists"}},
)
async def create_work_order(payload: CreateWorkOrderRequest, request: Request) -> WorkOrder:
    """A new job, booked by an organization's admin or supervisor."""
    order = WorkOrder(
        tenant_id=payload.tenant_id,
        job_id=payload.job_id,
        agreement_id=payload.agreement_id,
        status="scheduled" if payload.scheduled_date is not None else "pending",
        asset_ids=list(payload.asset_ids),
        scheduled_date=payload.scheduled_date,
        assigned_user_id=payload.assigned_user_id,
        notes=payload.notes,
    )
    try:
        saved: WorkOrder = request.app.state.container.work_orders.put(payload.tenant_id, order)
    except RecordExistsError as exc:
        raise MockbizHttpError(
            409, "ALREADY_EXISTS", f"Work order {payload.job_id} already exists."
        ) from exc
    return saved


@router.get("", operation_id="list_work_orders", response_model=list[WorkOrder])
async def list_work_orders(
    request: Request,
    tenant_id: Annotated[str, Query(min_length=1)],
) -> list[WorkOrder]:
    container = request.app.state.container
    items: list[WorkOrder] = container.work_orders.list(tenant_id)
    return sorted(items, key=lambda wo: wo.job_id)


@router.get("/{job_id}", operation_id="get_work_order", response_model=WorkOrder)
async def get_work_order(
    job_id: str,
    request: Request,
    tenant_id: Annotated[str, Query(min_length=1)],
) -> WorkOrder:
    container = request.app.state.container
    order: WorkOrder | None = container.work_orders.get(tenant_id, job_id)
    if order is None:
        raise MockbizHttpError(404, "NOT_FOUND", f"Work order {job_id} not found.")
    return order


@router.patch("/{job_id}", operation_id="patch_work_order", response_model=WorkOrder)
async def patch_work_order(
    job_id: str,
    payload: PatchWorkOrderRequest,
    request: Request,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    container = request.app.state.container

    def apply() -> dict[str, JsonValue]:
        order: WorkOrder | None = container.work_orders.get(payload.tenant_id, job_id)
        if order is None:
            raise MockbizHttpError(404, "NOT_FOUND", f"Work order {job_id} not found.")
        if order.version != payload.expected_version:
            raise MockbizHttpError(
                409,
                "VERSION_CONFLICT",
                f"Expected version {payload.expected_version}, found {order.version}.",
            )
        updates: dict[str, object] = {}
        if payload.changes.added_items is not None:
            updates["added_items"] = [*order.added_items, *payload.changes.added_items]
        if payload.changes.scheduled_date is not None:
            updates["scheduled_date"] = payload.changes.scheduled_date
        if payload.changes.notes is not None:
            updates["notes"] = payload.changes.notes
        if payload.changes.linked_change_id is not None:
            updates["linked_change_id"] = payload.changes.linked_change_id

        try:
            saved: WorkOrder = container.work_orders.update(
                payload.tenant_id,
                order.model_copy(update=updates),
                expected_version=payload.expected_version,
            )
        except StaleVersionError as exc:
            raise MockbizHttpError(409, "VERSION_CONFLICT", str(exc)) from exc
        return saved.model_dump(mode="json")

    return run_idempotent(
        container=container,
        faults=request.app.state.faults,
        faults_enabled=request.app.state.settings.faults_enabled,
        endpoint="PATCH /work-orders/{id}",
        tenant_id=payload.tenant_id,
        idempotency_key=idempotency_key,
        payload=payload.model_dump(mode="json"),
        execute=apply,
        created_status=200,
    )


@router.post("/{job_id}/complete", operation_id="complete_work_order", response_model=WorkOrder)
async def complete_work_order(
    job_id: str,
    payload: CompleteWorkOrderRequest,
    request: Request,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    container = request.app.state.container

    def apply() -> dict[str, JsonValue]:
        order: WorkOrder | None = container.work_orders.get(payload.tenant_id, job_id)
        if order is None:
            raise MockbizHttpError(404, "NOT_FOUND", f"Work order {job_id} not found.")
        completed_at = payload.completed_at or datetime.now(UTC)
        saved: WorkOrder = container.work_orders.update(
            payload.tenant_id,
            order.model_copy(
                update={
                    "status": "completed",
                    "completed_items": list(payload.completed_items),
                    "completed_at": completed_at,
                }
            ),
            expected_version=order.version,
        )
        return saved.model_dump(mode="json")

    return run_idempotent(
        container=container,
        faults=request.app.state.faults,
        faults_enabled=request.app.state.settings.faults_enabled,
        endpoint="POST /work-orders/{id}/complete",
        tenant_id=payload.tenant_id,
        idempotency_key=idempotency_key,
        payload=payload.model_dump(mode="json"),
        execute=apply,
        created_status=200,
    )
