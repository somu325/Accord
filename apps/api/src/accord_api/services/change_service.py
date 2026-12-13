from __future__ import annotations

from zoneinfo import ZoneInfo

from pydantic import BaseModel, JsonValue

from ..auth import CurrentUser
from ..domain.clock import Clock
from ..domain.ids import IdFactory
from ..domain.models import (
    SLOT_NAMES,
    AgreementVersion,
    ApprovalRequest,
    ApprovalStatus,
    Change,
    ChangeRevision,
    ChangeSlots,
    ChangeState,
    ClauseKind,
    Issue,
    Option,
    RateCard,
    RevisionReason,
    Role,
    SpecialistCase,
    SpecialistStatus,
)
from ..domain.state_machine import revise as state_machine_revise
from ..errors import InvalidInputError, NotFoundError
from ..repositories.base import StaleVersionError
from ..repositories.interfaces import (
    AgreementVersionRepo,
    ApprovalRepo,
    ChangeRepo,
    OptionRepo,
    RateCardRepo,
    ReviewRepo,
    RevisionRepo,
)
from .audit_service import AuditService
from .job_service import JobService


class PendingItem(BaseModel):
    kind: str
    item_id: str
    status: str
    summary: str


class ChangeDetail(BaseModel):
    change: Change
    revisions: list[ChangeRevision]
    options: list[Option]
    reviews: list[SpecialistCase]
    approvals: list[ApprovalRequest]
    current_issues: list[Issue]
    pending_items: list[PendingItem]


def _known_service_codes(agreement_version: AgreementVersion, rate_card: RateCard) -> set[str]:
    codes: set[str] = {line.code for line in rate_card.lines}
    for clause in agreement_version.clauses:
        if clause.kind is ClauseKind.INCLUDED:
            raw = clause.structured.get("included_services")
            if isinstance(raw, list):
                codes.update(item for item in raw if isinstance(item, str))
        elif clause.kind is ClauseKind.RESTRICTION:
            action = clause.structured.get("action")
            if isinstance(action, str):
                codes.add(action)
    return codes


def validate_slots(
    slots: ChangeSlots,
    agreement_version: AgreementVersion,
    rate_card: RateCard,
    clock: Clock,
) -> list[Issue]:
    issues: list[Issue] = []

    if slots.requested_date.value is not None:
        today = clock.now().astimezone(ZoneInfo(agreement_version.time_zone)).date()
        if slots.requested_date.value <= today:
            raise InvalidInputError(
                "Requested date must be in the future",
                code="INVALID_REQUESTED_DATE",
                user_message="Requested date must be in the future.",
                next_action="Choose a future calendar date.",
            )

    known_codes = _known_service_codes(agreement_version, rate_card)
    if slots.items.value is not None:
        for item in slots.items.value:
            if item.quantity.value < 1:
                raise InvalidInputError(
                    "Item quantity must be at least 1",
                    code="INVALID_QUANTITY",
                    user_message="Item quantities must be at least 1.",
                    next_action="Set each item quantity to 1 or more.",
                )
            if item.rate_code is not None and item.rate_code not in known_codes:
                issues.append(
                    Issue(
                        code="unknown_rate_code",
                        message=f"Unknown rate code '{item.rate_code}'.",
                        slot="items",
                    )
                )

    return issues


def changed_slot_names(previous: ChangeSlots, updated: ChangeSlots) -> list[str]:
    prev_dump = previous.model_dump(mode="json")
    next_dump = updated.model_dump(mode="json")
    return [name for name in SLOT_NAMES if prev_dump[name] != next_dump[name]]


class ChangeService:
    def __init__(
        self,
        *,
        changes: ChangeRepo,
        revisions: RevisionRepo,
        options: OptionRepo,
        reviews: ReviewRepo,
        approvals: ApprovalRepo,
        agreement_versions: AgreementVersionRepo,
        rate_cards: RateCardRepo,
        jobs: JobService,
        audit: AuditService,
        clock: Clock,
        ids: IdFactory,
    ) -> None:
        self._changes = changes
        self._revisions = revisions
        self._options = options
        self._reviews = reviews
        self._approvals = approvals
        self._agreement_versions = agreement_versions
        self._rate_cards = rate_cards
        self._jobs = jobs
        self._audit = audit
        self._clock = clock
        self._ids = ids

    def _pinned_agreement_and_rates(
        self, tenant_id: str, change: Change
    ) -> tuple[AgreementVersion, RateCard]:
        version_key = f"{change.agreement_id}:{change.agreement_version}"
        agreement_version = self._agreement_versions.get(tenant_id, version_key)
        if agreement_version is None:
            raise NotFoundError(f"Agreement version {version_key} not found")
        rate_key = f"{agreement_version.rate_card_id}:{agreement_version.rate_card_version}"
        rate_card = self._rate_cards.get(tenant_id, rate_key)
        if rate_card is None:
            raise NotFoundError(f"Rate card {rate_key} not found")
        return agreement_version, rate_card

    def _build_detail(self, tenant_id: str, change: Change) -> ChangeDetail:
        revisions = sorted(
            self._revisions.list(tenant_id, filters={"change_id": change.change_id}),
            key=lambda rev: rev.revision,
        )
        options = sorted(
            self._options.list(
                tenant_id,
                filters={"change_id": change.change_id, "revision": change.current_revision},
            ),
            key=lambda opt: opt.option_id,
        )
        reviews = sorted(
            self._reviews.list(tenant_id, filters={"change_id": change.change_id}),
            key=lambda item: (item.revision, item.case_id),
        )
        approvals = sorted(
            self._approvals.list(tenant_id, filters={"change_id": change.change_id}),
            key=lambda item: (item.revision, item.approval_id),
        )

        current_issues = revisions[-1].issues if revisions else []
        pending_items: list[PendingItem] = []
        for review in reviews:
            if (
                review.revision == change.current_revision
                and review.status is SpecialistStatus.OPEN
            ):
                pending_items.append(
                    PendingItem(
                        kind="specialist_review",
                        item_id=review.case_id,
                        status=review.status.value,
                        summary=f"Specialist review ({review.topic})",
                    )
                )
        for approval in approvals:
            if (
                approval.revision == change.current_revision
                and approval.status is ApprovalStatus.PENDING
            ):
                pending_items.append(
                    PendingItem(
                        kind="approval",
                        item_id=approval.approval_id,
                        status=approval.status.value,
                        summary=f"Pending {approval.required_role.value} approval",
                    )
                )

        return ChangeDetail(
            change=change,
            revisions=revisions,
            options=options,
            reviews=reviews,
            approvals=approvals,
            current_issues=current_issues,
            pending_items=pending_items,
        )

    def _invalidate_prior_decisions(
        self, user: CurrentUser, change_id: str, new_revision: int
    ) -> tuple[int, int]:
        invalidated_reviews = 0
        for case in self._reviews.list(user.tenant_id, filters={"change_id": change_id}):
            if case.revision < new_revision and case.status not in {
                SpecialistStatus.INVALIDATED,
                SpecialistStatus.REJECTED,
            }:
                updated = case.model_copy(update={"status": SpecialistStatus.INVALIDATED})
                self._reviews.update(user.tenant_id, updated, expected_version=case.version)
                invalidated_reviews += 1
                self._audit.record(
                    user.audit_actor(),
                    "review.invalidated",
                    change_id=change_id,
                    revision=case.revision,
                    details={"case_id": case.case_id, "superseded_by_revision": new_revision},
                )

        invalidated_approvals = 0
        for approval in self._approvals.list(user.tenant_id, filters={"change_id": change_id}):
            if approval.revision < new_revision and approval.status not in {
                ApprovalStatus.INVALIDATED,
                ApprovalStatus.REJECTED,
                ApprovalStatus.EXPIRED,
            }:
                updated_appr = approval.model_copy(update={"status": ApprovalStatus.INVALIDATED})
                self._approvals.update(
                    user.tenant_id, updated_appr, expected_version=approval.version
                )
                invalidated_approvals += 1
                self._audit.record(
                    user.audit_actor(),
                    "approval.invalidated",
                    change_id=change_id,
                    revision=approval.revision,
                    details={
                        "approval_id": approval.approval_id,
                        "superseded_by_revision": new_revision,
                    },
                )

        return invalidated_reviews, invalidated_approvals

    async def create_change(
        self,
        user: CurrentUser,
        *,
        job_id: str,
        slots: ChangeSlots,
        amends_change_id: str | None = None,
    ) -> ChangeDetail:
        job_detail = await self._jobs.get_job(user, job_id)
        issues = validate_slots(
            slots, job_detail.agreement_version, job_detail.rate_card, self._clock
        )

        now = self._clock.now()
        change_id = self._ids.new("chg")
        change = Change(
            change_id=change_id,
            tenant_id=user.tenant_id,
            agreement_id=job_detail.agreement.agreement_id,
            agreement_version=job_detail.agreement_version.version,
            job_id=job_detail.job.job_id,
            state=ChangeState.DRAFT,
            current_revision=1,
            selected_option_id=None,
            created_by=user.user_id,
            created_at=now,
            amends_change_id=amends_change_id,
            version=1,
        )
        revision = ChangeRevision(
            revision=1,
            change_id=change_id,
            base_revision=None,
            slots=slots,
            classification=None,
            issues=issues,
            created_by=user.user_id,
            created_at=now,
            reason=RevisionReason.INITIAL,
        )
        stored_change = self._changes.put(user.tenant_id, change)
        self._revisions.put(user.tenant_id, revision)

        self._audit.record(
            user.audit_actor(),
            "change.created",
            change_id=change_id,
            revision=1,
            details={
                "job_id": job_id,
                "agreement_id": change.agreement_id,
                "agreement_version": change.agreement_version,
                "amends_change_id": amends_change_id,
                "issue_count": len(issues),
            },
        )
        return self._build_detail(user.tenant_id, stored_change)

    async def revise_change(
        self,
        user: CurrentUser,
        *,
        change_id: str,
        base_revision: int,
        slots: ChangeSlots,
        reason: RevisionReason,
    ) -> ChangeDetail:
        change = self._changes.get(user.tenant_id, change_id)
        if change is None:
            raise NotFoundError(f"Change {change_id} not found")
        if user.has_role(Role.WORKER) and not (
            user.has_role(Role.OPS) or user.has_role(Role.ADMIN)
        ):
            await self._jobs.get_job(user, change.job_id)

        if base_revision != change.current_revision:
            raise StaleVersionError(
                f"Revision mismatch for {change_id}: "
                f"expected {change.current_revision}, got {base_revision}"
            )

        revised_change = state_machine_revise(change, reason=reason.value)
        agreement_version, rate_card = self._pinned_agreement_and_rates(user.tenant_id, change)
        issues = validate_slots(slots, agreement_version, rate_card, self._clock)

        prev_rev = self._revisions.get(user.tenant_id, f"{change_id}:{base_revision}")
        changed_slots: list[JsonValue] = (
            list(changed_slot_names(prev_rev.slots, slots)) if prev_rev is not None else []
        )

        new_revision = ChangeRevision(
            revision=revised_change.current_revision,
            change_id=change_id,
            base_revision=base_revision,
            slots=slots,
            classification=None,
            issues=issues,
            created_by=user.user_id,
            created_at=self._clock.now(),
            reason=reason,
        )
        stored_change = self._changes.update(
            user.tenant_id, revised_change, expected_version=change.version
        )
        self._revisions.put(user.tenant_id, new_revision)
        inv_reviews, inv_approvals = self._invalidate_prior_decisions(
            user, change_id, stored_change.current_revision
        )

        self._audit.record(
            user.audit_actor(),
            "change.revised",
            change_id=change_id,
            revision=stored_change.current_revision,
            details={
                "base_revision": base_revision,
                "reason": reason.value,
                "changed_slots": changed_slots,
                "invalidated_reviews": inv_reviews,
                "invalidated_approvals": inv_approvals,
            },
        )
        return self._build_detail(user.tenant_id, stored_change)

    async def list_changes(
        self,
        user: CurrentUser,
        *,
        state: ChangeState | None = None,
        job_id: str | None = None,
    ) -> list[Change]:
        filters: dict[str, JsonValue] = {}
        if state is not None:
            filters["state"] = state.value
        if job_id is not None:
            filters["job_id"] = job_id
        changes = self._changes.list(user.tenant_id, filters=filters or None)

        if user.has_role(Role.WORKER) and not (
            user.has_role(Role.OPS) or user.has_role(Role.ADMIN)
        ):
            visible_jobs = {summary.job.job_id for summary in await self._jobs.list_jobs(user)}
            changes = [
                c for c in changes if c.job_id in visible_jobs or c.created_by == user.user_id
            ]
        return sorted(changes, key=lambda c: (c.created_at, c.change_id), reverse=True)

    async def get_change(self, user: CurrentUser, change_id: str) -> ChangeDetail:
        change = self._changes.get(user.tenant_id, change_id)
        if change is None:
            raise NotFoundError(f"Change {change_id} not found")
        if user.has_role(Role.WORKER) and not (
            user.has_role(Role.OPS) or user.has_role(Role.ADMIN)
        ):
            if change.created_by != user.user_id:
                await self._jobs.get_job(user, change.job_id)
        return self._build_detail(user.tenant_id, change)

    async def amend_change(
        self,
        user: CurrentUser,
        *,
        change_id: str,
        slots: ChangeSlots | None = None,
    ) -> ChangeDetail:
        original = self._changes.get(user.tenant_id, change_id)
        if original is None:
            raise NotFoundError(f"Change {change_id} not found")
        if original.state not in {
            ChangeState.POSTED,
            ChangeState.COMPLETED,
            ChangeState.INVOICED,
        }:
            raise InvalidInputError(
                f"Cannot amend change in state {original.state}",
                code="INVALID_STATE",
                user_message="Only posted, completed, or invoiced changes can be amended.",
                next_action="Revise the draft change directly before posting.",
            )

        if slots is None:
            latest_rev = self._revisions.get(
                user.tenant_id, f"{original.change_id}:{original.current_revision}"
            )
            if latest_rev is None:
                raise NotFoundError("Original revision missing")
            slots = latest_rev.slots

        amended = await self.create_change(
            user,
            job_id=original.job_id,
            slots=slots,
            amends_change_id=original.change_id,
        )
        self._audit.record(
            user.audit_actor(),
            "change.amended",
            change_id=original.change_id,
            revision=original.current_revision,
            details={"amendment_change_id": amended.change.change_id},
        )
        return amended
