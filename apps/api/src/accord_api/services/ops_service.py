from __future__ import annotations

from pydantic import BaseModel

from ..adapters.mockbiz_client import (
    BillingItemDTO,
    InventoryItemDTO,
    MockbizClientProtocol,
    ScheduleSlotDTO,
    WorkOrderDTO,
)
from ..auth import CurrentUser
from ..domain.clock import Clock
from ..domain.models import (
    ApprovalStatus,
    Change,
    ChangeState,
    ExecutionStatus,
    LedgerEntry,
    ReconciliationState,
    SpecialistStatus,
)
from ..domain.money import Money
from ..repositories.interfaces import (
    ApprovalRepo,
    AuditRepo,
    ChangeRepo,
    ExecutionRepo,
    LedgerRepo,
    OptionRepo,
    ReviewRepo,
    VoiceSessionRepo,
)


def _percentile(values: list[int], pct: int) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, (len(ordered) * pct + 99) // 100 - 1))
    return ordered[idx]


class OpsSummaryPayload(BaseModel):
    counts_by_state: dict[str, int]
    total_changes: int
    open_reviews: int
    pending_approvals: int
    discrepancy_count: int
    approved_total: Money
    invoiced_total: Money
    paid_total: Money


class ExceptionItem(BaseModel):
    kind: str
    change_id: str
    state: str
    age_seconds: int
    summary: str
    code: str | None = None


class OpsExceptionsPayload(BaseModel):
    exceptions: list[ExceptionItem]


class OpsLedgerPayload(BaseModel):
    entries: list[LedgerEntry]
    approved_total: Money
    invoiced_total: Money
    paid_total: Money
    completed_count: int
    discrepancy_count: int


class OpsMetricsPayload(BaseModel):
    first_audio_p50_ms: int | None
    first_audio_p95_ms: int | None
    tool_p50_ms: int | None
    tool_p95_ms: int | None
    voice_turn_count: int
    escalation_count: int
    pending_approvals_count: int
    oldest_pending_approval_seconds: int
    posted_changes_count: int
    avg_transaction_seconds: int | None


class DemoSnapshotPayload(BaseModel):
    work_orders: list[WorkOrderDTO]
    inventory: list[InventoryItemDTO]
    schedule_slots: list[ScheduleSlotDTO]
    billing_items: list[BillingItemDTO]
    changes: list[Change]


class OpsService:
    def __init__(
        self,
        *,
        changes: ChangeRepo,
        reviews: ReviewRepo,
        approvals: ApprovalRepo,
        execution_actions: ExecutionRepo,
        ledger: LedgerRepo,
        audit_events: AuditRepo,
        voice_sessions: VoiceSessionRepo,
        mockbiz: MockbizClientProtocol,
        clock: Clock,
        options: OptionRepo | None = None,
    ) -> None:
        self._options = options
        self._changes = changes
        self._reviews = reviews
        self._approvals = approvals
        self._actions = execution_actions
        self._ledger = ledger
        self._audits = audit_events
        self._voice_sessions = voice_sessions
        self._mockbiz = mockbiz
        self._clock = clock

    def get_summary(self, user: CurrentUser) -> OpsSummaryPayload:
        changes = self._changes.list(user.tenant_id)
        counts: dict[str, int] = {}
        for chg in changes:
            counts[chg.state.value] = counts.get(chg.state.value, 0) + 1

        open_reviews = len(
            self._reviews.list(user.tenant_id, filters={"status": SpecialistStatus.OPEN.value})
        )
        pending_approvals = len(
            self._approvals.list(user.tenant_id, filters={"status": ApprovalStatus.PENDING.value})
        )
        entries = self._ledger.list(user.tenant_id)
        currency = entries[0].approved_amount.currency if entries else "INR"
        approved_minor = sum(e.approved_amount.amount_minor for e in entries)
        invoiced_minor = sum(
            e.invoiced_amount.amount_minor for e in entries if e.invoiced_amount is not None
        )
        paid_minor = sum(e.paid_amount.amount_minor for e in entries if e.paid_amount is not None)
        discrepancies = sum(
            1 for e in entries if e.reconciliation_state is ReconciliationState.DISCREPANCY
        )

        return OpsSummaryPayload(
            counts_by_state=counts,
            total_changes=len(changes),
            open_reviews=open_reviews,
            pending_approvals=pending_approvals,
            discrepancy_count=discrepancies,
            approved_total=Money(amount_minor=approved_minor, currency=currency),
            invoiced_total=Money(amount_minor=invoiced_minor, currency=currency),
            paid_total=Money(amount_minor=paid_minor, currency=currency),
        )

    def get_exceptions(self, user: CurrentUser) -> OpsExceptionsPayload:
        now = self._clock.now()
        items: list[ExceptionItem] = []

        # What operations reads for each stuck state, in plain words.
        exception_states = {
            ChangeState.CLARIFICATION: "needs more details",
            ChangeState.SPECIALIST_REVIEW: "is with an expert",
            ChangeState.AWAITING_AUTHORIZATION: "is waiting for sign-off",
            ChangeState.EXPIRED: "has a sign-off that expired",
            ChangeState.PARTIALLY_FAILED: "was only partly posted",
            ChangeState.FAILED: "could not be posted",
        }
        changes = self._changes.list(user.tenant_id)
        for chg in changes:
            if chg.state in exception_states:
                age = max(0, int((now - chg.created_at).total_seconds()))
                items.append(
                    ExceptionItem(
                        kind="change_state",
                        change_id=chg.change_id,
                        state=chg.state.value,
                        age_seconds=age,
                        summary=f"A change on job {chg.job_id} {exception_states[chg.state]}",
                        code=chg.state.value,
                    )
                )

        for action in self._actions.list(user.tenant_id):
            if action.status in {ExecutionStatus.FAILED, ExecutionStatus.UNKNOWN}:
                items.append(
                    ExceptionItem(
                        kind="execution_action",
                        change_id=action.change_id,
                        state=action.status.value,
                        age_seconds=0,
                        summary=(
                            f"Action {action.type.value} (step {action.step}) is "
                            f"{action.status.value}"
                        ),
                        code=str(action.error.get("code")) if action.error else action.status.value,
                    )
                )

        for entry in self._ledger.list(user.tenant_id):
            for disc in entry.discrepancies:
                items.append(
                    ExceptionItem(
                        kind="ledger_discrepancy",
                        change_id=entry.change_id,
                        state=entry.reconciliation_state.value,
                        age_seconds=0,
                        summary=disc.detail,
                        code=disc.code,
                    )
                )

        items.sort(key=lambda item: (item.kind, -item.age_seconds, item.change_id))
        return OpsExceptionsPayload(exceptions=items)

    def _unreconciled_entries(self, tenant_id: str, known: set[str]) -> list[LedgerEntry]:
        """Posted changes ops has not reconciled yet: approved money, nothing invoiced."""
        if self._options is None:
            return []
        posted = {
            ChangeState.POSTED,
            ChangeState.COMPLETED,
            ChangeState.INVOICED,
            ChangeState.RECONCILED,
        }
        out: list[LedgerEntry] = []
        for change in self._changes.list(tenant_id):
            if change.change_id in known or change.state not in posted:
                continue
            if not change.selected_option_id:
                continue
            option = self._options.get(tenant_id, change.selected_option_id)
            if option is None:
                continue
            out.append(
                LedgerEntry(
                    change_id=change.change_id,
                    approved_amount=option.total,
                    completed=False,
                    discrepancies=[],
                    reconciliation_state=ReconciliationState.OPEN,
                )
            )
        return out

    def get_ledger(
        self,
        user: CurrentUser,
        *,
        only_change_ids: set[str] | None = None,
        include_unreconciled: bool = False,
    ) -> OpsLedgerPayload:
        """Tenant ledger; ``only_change_ids`` narrows it to what one person may see."""
        entries = list(self._ledger.list(user.tenant_id))
        if include_unreconciled:
            known = {e.change_id for e in entries}
            entries += self._unreconciled_entries(user.tenant_id, known)
        entries.sort(key=lambda e: e.change_id)
        if only_change_ids is not None:
            entries = [e for e in entries if e.change_id in only_change_ids]
        currency = entries[0].approved_amount.currency if entries else "INR"
        return OpsLedgerPayload(
            entries=entries,
            approved_total=Money(
                amount_minor=sum(e.approved_amount.amount_minor for e in entries),
                currency=currency,
            ),
            invoiced_total=Money(
                amount_minor=sum(
                    e.invoiced_amount.amount_minor for e in entries if e.invoiced_amount is not None
                ),
                currency=currency,
            ),
            paid_total=Money(
                amount_minor=sum(
                    e.paid_amount.amount_minor for e in entries if e.paid_amount is not None
                ),
                currency=currency,
            ),
            completed_count=sum(1 for e in entries if e.completed),
            discrepancy_count=sum(
                1 for e in entries if e.reconciliation_state is ReconciliationState.DISCREPANCY
            ),
        )

    def get_metrics(self, user: CurrentUser) -> OpsMetricsPayload:
        now = self._clock.now()
        sessions = self._voice_sessions.list(user.tenant_id)
        first_audio_samples: list[int] = []
        tool_samples: list[int] = []
        turn_count = 0
        for sess in sessions:
            for metric in sess.metrics:
                turn_count += 1
                if metric.first_audio_ms is not None:
                    first_audio_samples.append(metric.first_audio_ms)
                if metric.tool_ms is not None:
                    tool_samples.append(metric.tool_ms)

        reviews = self._reviews.list(user.tenant_id)
        pending_aprs = self._approvals.list(
            user.tenant_id, filters={"status": ApprovalStatus.PENDING.value}
        )
        oldest_pending = 0
        for apr in pending_aprs:
            chg = self._changes.get(user.tenant_id, apr.change_id)
            if chg is not None:
                oldest_pending = max(oldest_pending, int((now - chg.created_at).total_seconds()))

        changes = self._changes.list(user.tenant_id)
        audits = self._audits.list(user.tenant_id)
        posted_times: dict[str, int] = {}
        for chg in changes:
            if chg.state in {
                ChangeState.POSTED,
                ChangeState.COMPLETED,
                ChangeState.INVOICED,
                ChangeState.RECONCILED,
            }:
                exec_events = [
                    e
                    for e in audits
                    if e.change_id == chg.change_id
                    and e.event_type in {"change.executed", "change.resumed"}
                ]
                if exec_events:
                    finished_at = max(e.at for e in exec_events)
                    posted_times[chg.change_id] = max(
                        0, int((finished_at - chg.created_at).total_seconds())
                    )

        avg_tx = sum(posted_times.values()) // len(posted_times) if posted_times else None
        return OpsMetricsPayload(
            first_audio_p50_ms=_percentile(first_audio_samples, 50),
            first_audio_p95_ms=_percentile(first_audio_samples, 95),
            tool_p50_ms=_percentile(tool_samples, 50),
            tool_p95_ms=_percentile(tool_samples, 95),
            voice_turn_count=turn_count,
            escalation_count=len(reviews),
            pending_approvals_count=len(pending_aprs),
            oldest_pending_approval_seconds=oldest_pending,
            posted_changes_count=len(posted_times),
            avg_transaction_seconds=avg_tx,
        )

    async def get_demo_snapshot(self, user: CurrentUser) -> DemoSnapshotPayload:
        work_orders = await self._mockbiz.list_work_orders(user.tenant_id)
        inventory = await self._mockbiz.list_inventory(user.tenant_id)
        slots = await self._mockbiz.list_schedule_slots(user.tenant_id)
        billing = await self._mockbiz.list_billing_items(user.tenant_id)
        changes = sorted(
            self._changes.list(user.tenant_id),
            key=lambda c: (c.created_at, c.change_id),
            reverse=True,
        )
        return DemoSnapshotPayload(
            work_orders=work_orders,
            inventory=inventory,
            schedule_slots=slots,
            billing_items=billing,
            changes=changes,
        )
