from datetime import UTC, date, datetime, time
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, JsonValue, PositiveInt

from ..repositories.base import RecordExistsError, StaleVersionError
from ..repositories.models import ScheduleReservation, ScheduleSlot
from .deps import MockbizHttpError, require_internal_caller
from .idempotency import run_idempotent

router = APIRouter(
    prefix="/schedule",
    tags=["schedule"],
    dependencies=[Depends(require_internal_caller)],
)


class ReserveScheduleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str
    user_id: str
    date: date
    minutes: PositiveInt
    work_order_id: str


class EnsureSlotsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str = Field(min_length=1)
    user_id: str = Field(min_length=1)
    dates: list[date] = Field(max_length=400)
    capacity_minutes: PositiveInt = 240


class EnsureSlotsResponse(BaseModel):
    created: int


# Visits start at 10:00 India time, as in the seeded calendar.
_DAY_START = time(4, 30, tzinfo=UTC)


@router.post("/slots", operation_id="ensure_schedule_slots", response_model=EnsureSlotsResponse)
async def ensure_schedule_slots(
    payload: EnsureSlotsRequest, request: Request
) -> EnsureSlotsResponse:
    """Open a technician's calendar on these days. Days already open keep their bookings."""
    container = request.app.state.container
    created = 0
    for day in sorted(set(payload.dates)):
        slot = ScheduleSlot(
            tenant_id=payload.tenant_id,
            slot_id=f"{payload.user_id}:{day.isoformat()}",
            starts_at=datetime.combine(day, _DAY_START),
            capacity_minutes=payload.capacity_minutes,
            assigned_user_id=payload.user_id,
        )
        try:
            container.schedule.put(payload.tenant_id, slot)
        except RecordExistsError:
            continue
        created += 1
    return EnsureSlotsResponse(created=created)


@router.get("/slots", operation_id="list_schedule_slots", response_model=list[ScheduleSlot])
async def list_schedule_slots(
    request: Request,
    tenant_id: Annotated[str, Query(min_length=1)],
    user_id: Annotated[str | None, Query()] = None,
) -> list[ScheduleSlot]:
    container = request.app.state.container
    filters = {"assigned_user_id": user_id} if user_id is not None else None
    slots: list[ScheduleSlot] = container.schedule.list(tenant_id, filters=filters)
    return sorted(slots, key=lambda slot: (slot.starts_at, slot.slot_id))


@router.post(
    "/reservations",
    operation_id="reserve_schedule",
    response_model=ScheduleReservation,
)
async def reserve_schedule(
    payload: ReserveScheduleRequest,
    request: Request,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    container = request.app.state.container

    def apply() -> dict[str, JsonValue]:
        slot_id = f"{payload.user_id}:{payload.date.isoformat()}"
        slot: ScheduleSlot | None = container.schedule.get(payload.tenant_id, slot_id)
        if slot is None or slot.capacity_minutes < payload.minutes:
            raise MockbizHttpError(
                409,
                "SLOT_UNAVAILABLE",
                f"No slot with {payload.minutes} min available for "
                f"{payload.user_id} on {payload.date.isoformat()}.",
            )
        try:
            container.schedule.update(
                payload.tenant_id,
                slot.model_copy(
                    update={"capacity_minutes": slot.capacity_minutes - payload.minutes}
                ),
                expected_version=slot.version,
            )
        except StaleVersionError as exc:
            raise MockbizHttpError(409, "VERSION_CONFLICT", str(exc)) from exc

        res = ScheduleReservation(
            tenant_id=payload.tenant_id,
            reservation_id=f"schres_{uuid4().hex[:12]}",
            slot_id=slot.slot_id,
            user_id=payload.user_id,
            scheduled_date=payload.date,
            minutes=payload.minutes,
            work_order_id=payload.work_order_id,
            version=1,
        )
        saved: ScheduleReservation = container.schedule_reservations.put(payload.tenant_id, res)
        return saved.model_dump(mode="json")

    return run_idempotent(
        container=container,
        faults=request.app.state.faults,
        faults_enabled=request.app.state.settings.faults_enabled,
        endpoint="POST /schedule/reservations",
        tenant_id=payload.tenant_id,
        idempotency_key=idempotency_key,
        payload=payload.model_dump(mode="json"),
        execute=apply,
        created_status=201,
    )
