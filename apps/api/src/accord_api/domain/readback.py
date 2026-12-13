from __future__ import annotations

from pydantic import BaseModel

from .escalation import ReviewRequirement
from .models import ApprovalRole, Option, OptionKind
from .money import Money


def format_money_plain(money: Money) -> str:
    sign = "-" if money.amount_minor < 0 else ""
    minor = abs(money.amount_minor)
    major = minor // 100
    cents = minor % 100
    symbol = "₹" if money.currency == "INR" else f"{money.currency} "
    if cents == 0:
        return f"{sign}{symbol}{major:,}"
    return f"{sign}{symbol}{major:,}.{cents:02d}"


class ReadbackFacts(BaseModel):
    change_id: str
    revision: int
    option_id: str
    option_kind: OptionKind
    scheduled_date: str | None
    total: Money
    items: list[str]
    approvals_needed: list[ApprovalRole]
    review_required: bool
    review_topic: str | None
    specialist_conditions: list[str]


class Readback(BaseModel):
    text: str
    facts: ReadbackFacts


def build_next_steps(
    *,
    option: Option,
    review_req: ReviewRequirement,
    review_accepted: bool,
    approvals_needed: list[ApprovalRole],
) -> list[str]:
    steps: list[str] = []
    if option.requires_specialist and review_req.required and not review_accepted:
        topic = review_req.topic or "general"
        steps.append(f"specialist_review:{topic}")
    for role in approvals_needed:
        if role is ApprovalRole.CUSTOMER:
            steps.append("customer_approval")
        elif role is ApprovalRole.APPROVER:
            steps.append("business_approval")
    if not steps:
        steps.append("execute")
    return steps


def build_readback(
    *,
    change_id: str,
    revision: int,
    option: Option,
    review_req: ReviewRequirement,
    review_accepted: bool,
    approvals_needed: list[ApprovalRole],
    specialist_conditions: list[str] | None = None,
) -> Readback:
    conditions = list(specialist_conditions or [])
    item_summaries = [
        f"{line.quantity.value} {line.quantity.unit.value} {line.description} "
        f"({format_money_plain(line.amount)})"
        for line in option.lines
    ]
    date_str = option.scheduled_date.isoformat() if option.scheduled_date else "unscheduled"
    total_str = format_money_plain(option.total)

    parts: list[str] = [
        f"Change {change_id} revision {revision}, "
        f"option '{option.kind.value}' ({option.option_id})."
    ]
    if item_summaries:
        parts.append("Items: " + "; ".join(item_summaries) + ".")
    else:
        parts.append("No scope changes (status quo).")
    parts.append(f"Scheduled date: {date_str}. Total: {total_str}.")

    if option.requires_specialist and review_req.required and not review_accepted:
        parts.append(f"Specialist review required ({review_req.topic or 'general'}).")
    elif review_accepted and conditions:
        parts.append("Specialist conditions: " + "; ".join(conditions) + ".")

    if approvals_needed:
        labels = [
            "customer approval" if r is ApprovalRole.CUSTOMER else "business approval"
            for r in approvals_needed
        ]
        parts.append("Approvals needed: " + " and ".join(labels) + ".")
    else:
        parts.append("No external approvals required.")

    facts = ReadbackFacts(
        change_id=change_id,
        revision=revision,
        option_id=option.option_id,
        option_kind=option.kind,
        scheduled_date=option.scheduled_date.isoformat() if option.scheduled_date else None,
        total=option.total,
        items=item_summaries,
        approvals_needed=list(approvals_needed),
        review_required=option.requires_specialist and review_req.required and not review_accepted,
        review_topic=review_req.topic if option.requires_specialist else None,
        specialist_conditions=conditions,
    )
    return Readback(text=" ".join(parts), facts=facts)
