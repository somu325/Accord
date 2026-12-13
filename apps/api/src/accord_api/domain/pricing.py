from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from .entitlement import is_item_included
from .models import (
    AgreementVersion,
    ChangeItem,
    ChangeSlots,
    Feasibility,
    OptionLine,
    Policy,
    RateCard,
    RateLine,
)
from .money import Money
from .quantities import Quantity, Unit


@dataclass(frozen=True)
class ScheduleSlotInput:
    slot_id: str
    starts_at: datetime
    capacity_minutes: int
    assigned_user_id: str | None


@dataclass(frozen=True)
class InventoryStockInput:
    item_id: str
    available: int
    unit: str


@dataclass(frozen=True)
class MaterialRequirement:
    sku: str
    quantity: int
    unit: str


@dataclass(frozen=True)
class PricingResult:
    lines: list[OptionLine]
    missing: list[str]
    total: Money
    labour_minutes: int
    expedite_eligible_subtotal: Money


@dataclass(frozen=True)
class ScheduleFeasibilityResult:
    feasibility: Feasibility
    earliest_date: date | None
    assumptions: list[str]
    missing: list[str]


@dataclass(frozen=True)
class InventoryFeasibilityResult:
    feasibility: Feasibility
    assumptions: list[str]
    missing: list[str]


def add_business_days(start: date, business_days: int) -> date:
    current = start
    added = 0
    while added < business_days:
        current += timedelta(days=1)
        if current.weekday() < 5:
            added += 1
    return current


def price_lines(
    items: list[ChangeItem],
    agreement_version: AgreementVersion,
    rate_card: RateCard,
) -> PricingResult:
    """Price change items strictly in integer minor units without inventing missing rates."""
    currency = rate_card.currency
    rates_by_code: dict[str, RateLine] = {line.code: line for line in rate_card.lines}

    lines: list[OptionLine] = []
    missing: list[str] = []
    total = Money.zero(currency)
    eligible_subtotal = Money.zero(currency)
    labour_minutes = 0

    for item in items:
        included, _ = is_item_included(item, agreement_version)
        if included:
            zero = Money.zero(currency)
            lines.append(
                OptionLine(
                    code=item.rate_code or "included_service",
                    description=item.description,
                    quantity=item.quantity,
                    unit_price=zero,
                    amount=zero,
                )
            )
            continue

        rate = rates_by_code.get(item.rate_code) if item.rate_code is not None else None
        if rate is None:
            label = item.rate_code or item.description
            missing.append(f"missing_rate:{label}")
            continue

        line_amount = rate.price.multiply(item.quantity.value)
        lines.append(
            OptionLine(
                code=rate.code,
                description=item.description or rate.description,
                quantity=item.quantity,
                unit_price=rate.price,
                amount=line_amount,
            )
        )
        total = total + line_amount
        labour_minutes += rate.labour_hours_per_unit * item.quantity.value
        if rate.expedite_eligible:
            eligible_subtotal = eligible_subtotal + line_amount

    return PricingResult(
        lines=lines,
        missing=missing,
        total=total,
        labour_minutes=labour_minutes,
        expedite_eligible_subtotal=eligible_subtotal,
    )


def expedite_surcharge_line(
    pricing: PricingResult,
    policy: Policy,
) -> OptionLine | None:
    """Compute expedite surcharge once on eligible subtotal using integer basis points (half-up)."""
    if pricing.expedite_eligible_subtotal.amount_minor <= 0 or policy.expedite_surcharge_bp <= 0:
        return None
    surcharge = pricing.expedite_eligible_subtotal.apply_bp(policy.expedite_surcharge_bp)
    if surcharge.amount_minor <= 0:
        return None
    pct = policy.expedite_surcharge_bp // 100
    return OptionLine(
        code="expedite_surcharge",
        description=f"Expedite surcharge ({pct}% on eligible lines)",
        quantity=Quantity(value=1, unit=Unit.VISIT),
        unit_price=surcharge,
        amount=surcharge,
    )


def required_materials_for_slots(slots: ChangeSlots) -> list[MaterialRequirement]:
    """Derive stock SKU requirements from requested items and substitutions."""
    totals: dict[tuple[str, str], int] = {}

    def add(sku: str, qty: int, unit: str) -> None:
        totals[(sku, unit)] = totals.get((sku, unit), 0) + qty

    sub = slots.substitution.value
    for item in slots.items.value or []:
        code = (item.rate_code or "").lower()
        if code == "gas_topup":
            if sub is not None and sub.to_item.upper() == "R-32":
                add("ref-r32", 1000 * item.quantity.value, "g")
            else:
                add("ref-r410a", 1000 * item.quantity.value, "g")
        elif code == "filter_clean":
            add("filter-std", item.quantity.value, "piece")
        elif code == "socket_install":
            add("socket-6a", item.quantity.value, "piece")

    if sub is not None and not any(
        (item.rate_code or "").lower() == "gas_topup" for item in (slots.items.value or [])
    ):
        target = sub.to_item.upper()
        if target == "R-32":
            add("ref-r32", 1000, "g")
        elif target == "R-410A":
            add("ref-r410a", 1000, "g")

    return [
        MaterialRequirement(sku=sku, quantity=qty, unit=unit)
        for (sku, unit), qty in sorted(totals.items())
    ]


def inventory_feasibility(
    requirements: list[MaterialRequirement],
    stock: list[InventoryStockInput] | None,
) -> InventoryFeasibilityResult:
    if not requirements:
        return InventoryFeasibilityResult(Feasibility.FEASIBLE, [], [])
    if stock is None:
        return InventoryFeasibilityResult(Feasibility.UNKNOWN, [], ["inventory_data_unavailable"])

    stock_by_id = {item.item_id: item for item in stock}
    missing: list[str] = []
    assumptions: list[str] = []
    infeasible = False

    for req in requirements:
        entry = stock_by_id.get(req.sku)
        if entry is None:
            missing.append(f"missing_inventory:{req.sku}")
            continue
        if entry.available < req.quantity:
            infeasible = True
            assumptions.append(
                f"Insufficient stock for {req.sku}: need {req.quantity} {req.unit}, "
                f"available {entry.available} {entry.unit}."
            )

    if infeasible:
        return InventoryFeasibilityResult(Feasibility.INFEASIBLE, assumptions, missing)
    if missing:
        return InventoryFeasibilityResult(Feasibility.UNKNOWN, assumptions, missing)
    return InventoryFeasibilityResult(Feasibility.FEASIBLE, assumptions, [])


def schedule_feasibility(
    target_date: date | None,
    labour_minutes: int,
    slots: list[ScheduleSlotInput] | None,
    *,
    time_zone: str,
    today: date,
    policy: Policy,
    assigned_user_id: str | None = None,
) -> ScheduleFeasibilityResult:
    if slots is None:
        return ScheduleFeasibilityResult(
            feasibility=Feasibility.UNKNOWN,
            earliest_date=None,
            assumptions=[],
            missing=["schedule_slots_unavailable"],
        )

    tz = ZoneInfo(time_zone)
    relevant = [
        slot
        for slot in slots
        if assigned_user_id is None
        or slot.assigned_user_id is None
        or slot.assigned_user_id == assigned_user_id
    ]
    by_date: dict[date, int] = {}
    for slot in relevant:
        slot_day = slot.starts_at.astimezone(tz).date()
        if slot_day > today and slot.capacity_minutes > 0:
            by_date[slot_day] = by_date.get(slot_day, 0) + slot.capacity_minutes

    ordered_dates = sorted(by_date.keys())
    total_capacity = sum(by_date.values())
    earliest = ordered_dates[0] if ordered_dates else None

    if target_date is None:
        standard_floor = add_business_days(today, policy.standard_lead_time_business_days)
        candidates = [d for d in ordered_dates if d >= standard_floor]
        chosen = candidates[0] if candidates else earliest
        if chosen is None:
            return ScheduleFeasibilityResult(
                Feasibility.INFEASIBLE, None, ["No open schedule slots available."], []
            )
        target_date = chosen

    day_capacity = by_date.get(target_date, 0)
    if day_capacity <= 0:
        return ScheduleFeasibilityResult(
            feasibility=Feasibility.INFEASIBLE,
            earliest_date=earliest,
            assumptions=[f"No open schedule slot on {target_date.isoformat()}."],
            missing=[],
        )

    if labour_minutes <= day_capacity:
        return ScheduleFeasibilityResult(Feasibility.FEASIBLE, earliest, [], [])

    if total_capacity >= labour_minutes:
        return ScheduleFeasibilityResult(
            feasibility=Feasibility.FEASIBLE,
            earliest_date=earliest,
            assumptions=[
                f"Estimated labour ({labour_minutes} min) exceeds single-slot capacity "
                f"({day_capacity} min) on {target_date.isoformat()}; "
                "requires extended/multi-slot crew allocation."
            ],
            missing=[],
        )

    return ScheduleFeasibilityResult(
        feasibility=Feasibility.INFEASIBLE,
        earliest_date=earliest,
        assumptions=[
            f"Total available capacity ({total_capacity} min) is below "
            f"required labour ({labour_minutes} min)."
        ],
        missing=[],
    )
