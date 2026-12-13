from __future__ import annotations

from .models import (
    ApprovalRole,
    ChangeSlots,
    ChangeType,
    Classification,
    ClassificationVerdict,
    Option,
    OptionKind,
    Policy,
)


def required_approvals(
    option: Option,
    classification: Classification,
    policy: Policy,
    slots: ChangeSlots | None = None,
) -> list[ApprovalRole]:
    """Compute required approval roles for a selected option per DOMAIN.md §4."""
    if option.kind is OptionKind.STATUS_QUO:
        return []

    is_commercial_exception = (
        slots is not None and slots.change_type.value is ChangeType.COMMERCIAL_EXCEPTION
    )

    if (
        option.total.amount_minor == 0
        and classification.verdict is ClassificationVerdict.INCLUDED
        and not is_commercial_exception
    ):
        return []

    roles: list[ApprovalRole] = []
    if (
        classification.verdict is ClassificationVerdict.BILLABLE
        and option.total.amount_minor > 0
        and policy.customer_approval_required_for_billable
    ):
        roles.append(ApprovalRole.CUSTOMER)

    if (
        option.total.amount_minor >= policy.business_approval_threshold.amount_minor
        or is_commercial_exception
    ):
        roles.append(ApprovalRole.APPROVER)

    return roles
