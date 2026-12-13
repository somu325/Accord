from __future__ import annotations

from datetime import date
from zoneinfo import ZoneInfo

from pydantic import BaseModel, JsonValue

from .models import Change, ChangeRevision, ExecutionType, Option, OptionKind
from .pricing import ScheduleSlotInput, required_materials_for_slots


class PlannedAction(BaseModel):
    step: int
    type: ExecutionType
    idempotency_key: str
    request: dict[str, JsonValue]


def deterministic_idempotency_key(
    *,
    change_id: str,
    revision: int,
    option_id: str,
    action_type: ExecutionType,
    step: int,
) -> str:
    return f"{change_id}:{revision}:{option_id}:{action_type.value}:{step}"


def build_plan(
    *,
    change: Change,
    revision: ChangeRevision,
    option: Option,
    work_order_version: int,
    assigned_user_id: str | None,
    schedule_slots: list[ScheduleSlotInput],
    time_zone: str,
) -> list[PlannedAction]:
    """Build deterministic ordered execution actions per DOMAIN.md §2 and Phase 5 spec."""
    if option.kind is OptionKind.STATUS_QUO:
        return []

    actions: list[PlannedAction] = []
    step = 1

    def add(action_type: ExecutionType, request: dict[str, JsonValue]) -> None:
        nonlocal step
        key = deterministic_idempotency_key(
            change_id=change.change_id,
            revision=revision.revision,
            option_id=option.option_id,
            action_type=action_type,
            step=step,
        )
        actions.append(
            PlannedAction(step=step, type=action_type, idempotency_key=key, request=request)
        )
        step += 1

    # 1. Inventory reservations
    for req in required_materials_for_slots(revision.slots):
        add(
            ExecutionType.RESERVE_INVENTORY,
            {
                "sku": req.sku,
                "quantity": req.quantity,
                "work_order_id": change.job_id,
            },
        )

    # 2. Schedule reservation
    if option.scheduled_date is not None and option.labour_minutes > 0 and assigned_user_id:
        tz = ZoneInfo(time_zone)
        slot_cap = 0
        for slot in schedule_slots:
            if (
                slot.assigned_user_id == assigned_user_id
                and slot.starts_at.astimezone(tz).date() == option.scheduled_date
            ):
                slot_cap += slot.capacity_minutes
        reserve_minutes = (
            min(option.labour_minutes, slot_cap) if slot_cap > 0 else option.labour_minutes
        )
        if reserve_minutes > 0:
            add(
                ExecutionType.RESERVE_SCHEDULE,
                {
                    "user_id": assigned_user_id,
                    "date": option.scheduled_date.isoformat(),
                    "minutes": reserve_minutes,
                    "work_order_id": change.job_id,
                },
            )

    # 3. Work order PATCH (versioned)
    added_items: list[JsonValue] = [line.model_dump(mode="json") for line in option.lines]
    wo_changes: dict[str, JsonValue] = {
        "added_items": added_items,
        "linked_change_id": change.change_id,
    }
    if option.scheduled_date is not None:
        wo_changes["scheduled_date"] = option.scheduled_date.isoformat()
    if revision.slots.notes.value is not None:
        wo_changes["notes"] = revision.slots.notes.value

    add(
        ExecutionType.UPDATE_WORK_ORDER,
        {
            "job_id": change.job_id,
            "expected_version": work_order_version,
            "changes": wo_changes,
        },
    )

    # 4. Billing draft item (ONLY when total > 0; included work has no billing action)
    if option.total.amount_minor > 0:
        add(
            ExecutionType.CREATE_BILLING_ITEM,
            {
                "work_order_id": change.job_id,
                "lines": added_items,
                "total": option.total.model_dump(mode="json"),
                "change_id": change.change_id,
            },
        )

    return actions


def slot_date_in_tz(starts_at_iso: date) -> date:
    return starts_at_iso
