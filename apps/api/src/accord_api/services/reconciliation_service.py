from __future__ import annotations

from pydantic import BaseModel

from ..adapters.mockbiz_client import MockbizClientProtocol
from ..auth import CurrentUser
from ..domain.models import Change, ChangeState, LedgerEntry
from ..domain.money import Money
from ..domain.reconciliation import reconcile_change_data
from ..domain.state_machine import transition
from ..errors import ConflictError, NotFoundError
from ..repositories.interfaces import ChangeRepo, LedgerRepo, OptionRepo
from .audit_service import AuditService


class ReconcilePayload(BaseModel):
    change: Change
    ledger_entry: LedgerEntry


class ReconciliationService:
    def __init__(
        self,
        *,
        changes: ChangeRepo,
        options: OptionRepo,
        ledger: LedgerRepo,
        mockbiz: MockbizClientProtocol,
        audit: AuditService,
    ) -> None:
        self._changes = changes
        self._options = options
        self._ledger = ledger
        self._mockbiz = mockbiz
        self._audit = audit

    async def reconcile_change(self, user: CurrentUser, change_id: str) -> ReconcilePayload:
        change = self._changes.get(user.tenant_id, change_id)
        if change is None:
            raise NotFoundError(f"Change {change_id} not found")
        if change.state not in {
            ChangeState.POSTED,
            ChangeState.COMPLETED,
            ChangeState.INVOICED,
            ChangeState.RECONCILED,
        }:
            raise ConflictError(
                f"Cannot reconcile change in state {change.state}",
                code="INVALID_STATE",
                user_message="Only posted, completed, or invoiced changes can be reconciled.",
                next_action="Execute and post the change first.",
            )

        selected_opt = (
            self._options.get(user.tenant_id, change.selected_option_id)
            if change.selected_option_id
            else None
        )
        approved_amount = selected_opt.total if selected_opt is not None else Money.zero("INR")
        currency = approved_amount.currency

        wo = await self._mockbiz.get_work_order(user.tenant_id, change.job_id)
        completed = wo.status == "completed" or wo.completed_at is not None

        billing_items = await self._mockbiz.list_billing_items(
            user.tenant_id, work_order_id=change.job_id, change_id=change_id
        )
        billing_ids = {item.billing_id for item in billing_items}

        all_invoices = await self._mockbiz.list_invoices(
            user.tenant_id, work_order_id=change.job_id
        )
        matched_invoices = [
            inv
            for inv in all_invoices
            if not billing_ids
            or not inv.billing_item_ids
            or bool(billing_ids.intersection(inv.billing_item_ids))
        ]
        invoiced_amount: Money | None = None
        if matched_invoices:
            invoiced_amount = Money(
                amount_minor=sum(inv.amount_minor for inv in matched_invoices),
                currency=currency,
            )

        paid_total = 0
        has_payment = False
        for inv in matched_invoices:
            payments = await self._mockbiz.list_payments(user.tenant_id, invoice_id=inv.invoice_id)
            if payments:
                has_payment = True
                paid_total += sum(p.amount_minor for p in payments)
        paid_amount = Money(amount_minor=paid_total, currency=currency) if has_payment else None

        outcome = reconcile_change_data(
            change_id=change_id,
            current_state=change.state,
            approved_amount=approved_amount,
            completed=completed,
            invoiced_amount=invoiced_amount,
            paid_amount=paid_amount,
        )

        # Upsert ledger entry cleanly
        existing_ver = self._ledger.version(user.tenant_id, change_id)
        if existing_ver is None:
            saved_entry = self._ledger.put(user.tenant_id, outcome.ledger_entry)
        else:
            saved_entry = self._ledger.update(
                user.tenant_id, outcome.ledger_entry, expected_version=existing_ver
            )

        # Advance state strictly along legal state machine edges
        updated_change = change
        progression = [ChangeState.COMPLETED, ChangeState.INVOICED, ChangeState.RECONCILED]
        if outcome.target_state != updated_change.state:
            cur = updated_change
            for step_state in progression:
                if cur.state is outcome.target_state:
                    break
                if (
                    (cur.state is ChangeState.POSTED and step_state is ChangeState.COMPLETED)
                    or (cur.state is ChangeState.COMPLETED and step_state is ChangeState.INVOICED)
                    or (cur.state is ChangeState.INVOICED and step_state is ChangeState.RECONCILED)
                ):
                    cur = transition(cur, step_state, reason="reconciliation update")
            if cur.state != updated_change.state:
                updated_change = self._changes.update(
                    user.tenant_id, cur, expected_version=change.version
                )

        self._audit.record(
            user.audit_actor(),
            "change.reconciled",
            change_id=change_id,
            revision=updated_change.current_revision,
            details={
                "reconciliation_state": saved_entry.reconciliation_state.value,
                "discrepancies": [d.code for d in saved_entry.discrepancies],
                "resulting_state": updated_change.state.value,
            },
        )
        return ReconcilePayload(change=updated_change, ledger_entry=saved_entry)
