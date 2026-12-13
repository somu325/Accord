from __future__ import annotations

from dataclasses import dataclass

from .models import (
    ChangeState,
    Discrepancy,
    LedgerEntry,
    ReconciliationState,
)
from .money import Money


@dataclass(frozen=True)
class ReconciliationOutcome:
    ledger_entry: LedgerEntry
    target_state: ChangeState


def reconcile_change_data(
    *,
    change_id: str,
    current_state: ChangeState,
    approved_amount: Money,
    completed: bool,
    invoiced_amount: Money | None,
    paid_amount: Money | None,
) -> ReconciliationOutcome:
    """Independently track completion, invoicing, and payment and detect financial discrepancies."""
    discrepancies: list[Discrepancy] = []

    if completed and invoiced_amount is None and approved_amount.amount_minor > 0:
        discrepancies.append(
            Discrepancy(
                code="completed_not_invoiced",
                detail="Authorized work is marked completed but no invoice has been issued.",
            )
        )

    if invoiced_amount is not None:
        if not completed:
            discrepancies.append(
                Discrepancy(
                    code="invoiced_not_completed",
                    detail="An invoice was issued before work completion was recorded.",
                )
            )
        if approved_amount.amount_minor == 0 and invoiced_amount.amount_minor > 0:
            discrepancies.append(
                Discrepancy(
                    code="billed_without_approval",
                    detail="Work was invoiced despite ₹0 approved billable amount.",
                )
            )
        elif invoiced_amount.amount_minor > approved_amount.amount_minor:
            discrepancies.append(
                Discrepancy(
                    code="invoiced_more_than_approved",
                    detail=(
                        f"Invoiced amount ({invoiced_amount.amount_minor}) exceeds "
                        f"approved amount ({approved_amount.amount_minor})."
                    ),
                )
            )
        elif invoiced_amount.amount_minor < approved_amount.amount_minor:
            discrepancies.append(
                Discrepancy(
                    code="invoiced_less_than_approved",
                    detail=(
                        f"Invoiced amount ({invoiced_amount.amount_minor}) is below "
                        f"approved amount ({approved_amount.amount_minor})."
                    ),
                )
            )

    if (
        paid_amount is not None
        and invoiced_amount is not None
        and paid_amount.amount_minor != invoiced_amount.amount_minor
    ):
        discrepancies.append(
            Discrepancy(
                code="paid_differs_from_invoiced",
                detail=(
                    f"Paid amount ({paid_amount.amount_minor}) differs from "
                    f"invoiced amount ({invoiced_amount.amount_minor})."
                ),
            )
        )

    matched = (
        not discrepancies
        and completed
        and (
            approved_amount.amount_minor == 0
            or (
                invoiced_amount is not None
                and invoiced_amount.amount_minor == approved_amount.amount_minor
                and paid_amount is not None
                and paid_amount.amount_minor == invoiced_amount.amount_minor
            )
        )
    )
    if discrepancies:
        rec_state = ReconciliationState.DISCREPANCY
    elif matched:
        rec_state = ReconciliationState.MATCHED
    else:
        rec_state = ReconciliationState.OPEN

    target_state = current_state
    if completed and target_state is ChangeState.POSTED:
        target_state = ChangeState.COMPLETED
    if invoiced_amount is not None and target_state is ChangeState.COMPLETED:
        target_state = ChangeState.INVOICED
    if matched and target_state is ChangeState.INVOICED:
        target_state = ChangeState.RECONCILED
    elif matched and approved_amount.amount_minor == 0 and target_state is ChangeState.COMPLETED:
        target_state = ChangeState.RECONCILED

    entry = LedgerEntry(
        change_id=change_id,
        approved_amount=approved_amount,
        completed=completed,
        invoiced_amount=invoiced_amount,
        paid_amount=paid_amount,
        discrepancies=discrepancies,
        reconciliation_state=rec_state,
    )
    return ReconciliationOutcome(ledger_entry=entry, target_state=target_state)
