from __future__ import annotations

from datetime import date

from .escalation import ReviewRequirement
from .hashing import sha256_hex
from .models import (
    AgreementVersion,
    ChangeSlots,
    ChangeType,
    Feasibility,
    Option,
    OptionKind,
    OptionLine,
    Policy,
    RateCard,
)
from .money import Money
from .pricing import (
    InventoryStockInput,
    ScheduleSlotInput,
    add_business_days,
    expedite_surcharge_line,
    inventory_feasibility,
    price_lines,
    required_materials_for_slots,
    schedule_feasibility,
)


def compute_option_hash(
    *,
    change_id: str,
    revision: int,
    kind: OptionKind,
    lines: list[OptionLine],
    total: Money,
    scheduled_date: date | None,
) -> str:
    payload = {
        "change_id": change_id,
        "revision": revision,
        "kind": kind.value,
        "lines": [line.model_dump(mode="json") for line in lines],
        "total": total.model_dump(mode="json"),
        "scheduled_date": scheduled_date.isoformat() if scheduled_date is not None else None,
    }
    return sha256_hex(payload)


def _combine_feasibility(*values: Feasibility) -> Feasibility:
    if Feasibility.INFEASIBLE in values:
        return Feasibility.INFEASIBLE
    if Feasibility.UNKNOWN in values:
        return Feasibility.UNKNOWN
    return Feasibility.FEASIBLE


def _make_option(
    *,
    change_id: str,
    revision: int,
    kind: OptionKind,
    lines: list[OptionLine],
    total: Money,
    labour_minutes: int,
    scheduled_date: date | None,
    feasibility: Feasibility,
    assumptions: list[str],
    missing: list[str],
    requires_specialist: bool,
) -> Option:
    option_hash = compute_option_hash(
        change_id=change_id,
        revision=revision,
        kind=kind,
        lines=lines,
        total=total,
        scheduled_date=scheduled_date,
    )
    option_id = f"opt_{change_id}_r{revision}_{kind.value}"
    return Option(
        option_id=option_id,
        change_id=change_id,
        revision=revision,
        kind=kind,
        lines=lines,
        total=total,
        labour_minutes=labour_minutes,
        scheduled_date=scheduled_date,
        feasibility=feasibility,
        assumptions=assumptions,
        missing=missing,
        requires_specialist=requires_specialist,
        option_hash=option_hash,
    )


def generate_options(
    *,
    change_id: str,
    revision: int,
    slots: ChangeSlots,
    agreement_version: AgreementVersion,
    rate_card: RateCard,
    policy: Policy,
    review_req: ReviewRequirement,
    stock: list[InventoryStockInput] | None,
    schedule_slots: list[ScheduleSlotInput] | None,
    today: date,
    current_scheduled_date: date | None,
    assigned_user_id: str | None = None,
) -> list[Option]:
    """Generate deterministic grounded options including status_quo, standard, and expedited."""
    currency = rate_card.currency
    zero = Money.zero(currency)
    options: list[Option] = []

    # 1. Status quo option — always present first
    options.append(
        _make_option(
            change_id=change_id,
            revision=revision,
            kind=OptionKind.STATUS_QUO,
            lines=[],
            total=zero,
            labour_minutes=0,
            scheduled_date=current_scheduled_date,
            feasibility=Feasibility.FEASIBLE,
            assumptions=["Proceed with the existing work order commitment without changes."],
            missing=[],
            requires_specialist=False,
        )
    )

    items = slots.items.value or []
    pricing = price_lines(items, agreement_version, rate_card)
    material_reqs = required_materials_for_slots(slots)
    inv_result = inventory_feasibility(material_reqs, stock)

    standard_floor = add_business_days(today, policy.standard_lead_time_business_days)
    requested_date = slots.requested_date.value

    if current_scheduled_date is not None and current_scheduled_date >= standard_floor:
        standard_date: date | None = current_scheduled_date
    elif requested_date is not None and requested_date >= standard_floor:
        standard_date = requested_date
    else:
        standard_date = standard_floor

    std_sched = schedule_feasibility(
        standard_date,
        pricing.labour_minutes,
        schedule_slots,
        time_zone=agreement_version.time_zone,
        today=today,
        policy=policy,
        assigned_user_id=assigned_user_id,
    )
    if std_sched.feasibility is Feasibility.INFEASIBLE and std_sched.earliest_date is not None:
        if std_sched.earliest_date >= standard_floor:
            standard_date = std_sched.earliest_date
            std_sched = schedule_feasibility(
                standard_date,
                pricing.labour_minutes,
                schedule_slots,
                time_zone=agreement_version.time_zone,
                today=today,
                policy=policy,
                assigned_user_id=assigned_user_id,
            )

    base_missing = [*pricing.missing, *inv_result.missing, *std_sched.missing]
    pricing_feas = Feasibility.UNKNOWN if pricing.missing else Feasibility.FEASIBLE
    prohibited_feas = Feasibility.INFEASIBLE if review_req.prohibited else Feasibility.FEASIBLE

    std_feas = _combine_feasibility(
        pricing_feas, inv_result.feasibility, std_sched.feasibility, prohibited_feas
    )
    std_assumptions = [
        *inv_result.assumptions,
        *std_sched.assumptions,
        *review_req.prohibited_reasons,
    ]

    # 2. Substitution-only or Standard option
    primary_kind = (
        OptionKind.SUBSTITUTION
        if slots.change_type.value is ChangeType.SUBSTITUTION
        else OptionKind.STANDARD
    )
    options.append(
        _make_option(
            change_id=change_id,
            revision=revision,
            kind=primary_kind,
            lines=pricing.lines,
            total=pricing.total,
            labour_minutes=pricing.labour_minutes,
            scheduled_date=standard_date,
            feasibility=std_feas,
            assumptions=std_assumptions,
            missing=base_missing,
            requires_specialist=review_req.required and not review_req.prohibited,
        )
    )

    # 3. Expedited option when requested date is earlier than standard lead time
    if requested_date is not None and requested_date < standard_floor:
        exp_sched = schedule_feasibility(
            requested_date,
            pricing.labour_minutes,
            schedule_slots,
            time_zone=agreement_version.time_zone,
            today=today,
            policy=policy,
            assigned_user_id=assigned_user_id,
        )
        surcharge_line = expedite_surcharge_line(pricing, policy)
        exp_lines = list(pricing.lines)
        exp_total = pricing.total
        if surcharge_line is not None:
            exp_lines.append(surcharge_line)
            exp_total = exp_total + surcharge_line.amount

        exp_missing = [*pricing.missing, *inv_result.missing, *exp_sched.missing]
        exp_feas = _combine_feasibility(
            pricing_feas, inv_result.feasibility, exp_sched.feasibility, prohibited_feas
        )
        exp_assumptions = [
            *inv_result.assumptions,
            *exp_sched.assumptions,
            *review_req.prohibited_reasons,
        ]
        options.append(
            _make_option(
                change_id=change_id,
                revision=revision,
                kind=OptionKind.EXPEDITED,
                lines=exp_lines,
                total=exp_total,
                labour_minutes=pricing.labour_minutes,
                scheduled_date=requested_date,
                feasibility=exp_feas,
                assumptions=exp_assumptions,
                missing=exp_missing,
                requires_specialist=review_req.required and not review_req.prohibited,
            )
        )

    return options
