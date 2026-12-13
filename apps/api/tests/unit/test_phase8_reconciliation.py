from accord_api.domain.models import ChangeState, ReconciliationState
from accord_api.domain.money import Money
from accord_api.domain.reconciliation import reconcile_change_data


def _inr(minor: int) -> Money:
    return Money(amount_minor=minor, currency="INR")


def test_every_discrepancy_code_and_independent_state_tracking() -> None:
    # 1. Posted without completion/invoice -> stays posted, OPEN (never inferred from approval!)
    r0 = reconcile_change_data(
        change_id="chg_1",
        current_state=ChangeState.POSTED,
        approved_amount=_inr(1_150_000),
        completed=False,
        invoiced_amount=None,
        paid_amount=None,
    )
    assert r0.target_state is ChangeState.POSTED
    assert r0.ledger_entry.reconciliation_state is ReconciliationState.OPEN
    assert r0.ledger_entry.discrepancies == []

    # 2. completed_not_invoiced (unbilled authorized work)
    r1 = reconcile_change_data(
        change_id="chg_1",
        current_state=ChangeState.POSTED,
        approved_amount=_inr(1_150_000),
        completed=True,
        invoiced_amount=None,
        paid_amount=None,
    )
    assert r1.target_state is ChangeState.COMPLETED
    assert [d.code for d in r1.ledger_entry.discrepancies] == ["completed_not_invoiced"]
    assert r1.ledger_entry.reconciliation_state is ReconciliationState.DISCREPANCY

    # 3. invoiced_not_completed + invoiced_more_than_approved
    r2 = reconcile_change_data(
        change_id="chg_1",
        current_state=ChangeState.POSTED,
        approved_amount=_inr(1_150_000),
        completed=False,
        invoiced_amount=_inr(1_250_000),
        paid_amount=None,
    )
    codes2 = {d.code for d in r2.ledger_entry.discrepancies}
    assert codes2 == {"invoiced_not_completed", "invoiced_more_than_approved"}

    # 4. invoiced_less_than_approved + paid_differs_from_invoiced
    r3 = reconcile_change_data(
        change_id="chg_1",
        current_state=ChangeState.COMPLETED,
        approved_amount=_inr(1_150_000),
        completed=True,
        invoiced_amount=_inr(900_000),
        paid_amount=_inr(800_000),
    )
    codes3 = {d.code for d in r3.ledger_entry.discrepancies}
    assert codes3 == {"invoiced_less_than_approved", "paid_differs_from_invoiced"}

    # 5. billed_without_approval
    r4 = reconcile_change_data(
        change_id="chg_inc",
        current_state=ChangeState.COMPLETED,
        approved_amount=_inr(0),
        completed=True,
        invoiced_amount=_inr(180_000),
        paid_amount=None,
    )
    assert [d.code for d in r4.ledger_entry.discrepancies] == ["billed_without_approval"]

    # 6. Fully matched -> reconciled
    r5 = reconcile_change_data(
        change_id="chg_1",
        current_state=ChangeState.POSTED,
        approved_amount=_inr(1_150_000),
        completed=True,
        invoiced_amount=_inr(1_150_000),
        paid_amount=_inr(1_150_000),
    )
    assert r5.target_state is ChangeState.RECONCILED
    assert r5.ledger_entry.reconciliation_state is ReconciliationState.MATCHED
    assert r5.ledger_entry.discrepancies == []
