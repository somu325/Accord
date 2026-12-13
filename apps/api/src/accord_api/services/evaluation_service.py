from __future__ import annotations

from typing import Protocol
from zoneinfo import ZoneInfo

from pydantic import BaseModel, JsonValue

from ..adapters.mockbiz_client import MockbizClientProtocol
from ..auth import CurrentUser
from ..domain.clock import Clock
from ..domain.entitlement import classify
from ..domain.escalation import ReviewRequirement, review_requirement
from ..domain.models import (
    AgreementVersion,
    Change,
    ChangeRevision,
    ChangeState,
    Classification,
    ClassificationVerdict,
    Feasibility,
    Issue,
    Option,
    Policy,
    RateCard,
    Role,
    SpecialistCase,
    SpecialistStatus,
)
from ..domain.options import generate_options
from ..domain.policy import required_approvals
from ..domain.pricing import InventoryStockInput, ScheduleSlotInput
from ..domain.readback import Readback, build_next_steps, build_readback
from ..domain.state_machine import transition
from ..errors import InvalidInputError, NotFoundError, UnavailableError
from ..repositories.base import StaleVersionError
from ..repositories.interfaces import (
    AgreementVersionRepo,
    ChangeRepo,
    KnowledgeRepo,
    OptionRepo,
    PolicyRepo,
    RateCardRepo,
    ReviewRepo,
    RevisionRepo,
)
from .audit_service import AuditService
from .job_service import JobService


class ReviewOpenerProtocol(Protocol):
    def open_case_for_mandatory_review(
        self,
        *,
        user: CurrentUser,
        change: Change,
        revision: ChangeRevision,
        option: Option,
        review_req: ReviewRequirement,
        agreement_version: AgreementVersion,
    ) -> tuple[SpecialistCase, Change]: ...


class EvaluatePayload(BaseModel):
    change: Change
    revision: ChangeRevision
    classification: Classification | None
    options: list[Option]
    review_requirement: ReviewRequirement
    issues: list[Issue]


class SelectOptionPayload(BaseModel):
    change: Change
    option: Option
    readback: Readback
    next_steps: list[str]
    confirmed: bool
    created_review: SpecialistCase | None = None


class EvaluationService:
    def __init__(
        self,
        *,
        changes: ChangeRepo,
        revisions: RevisionRepo,
        options: OptionRepo,
        reviews: ReviewRepo,
        agreement_versions: AgreementVersionRepo,
        rate_cards: RateCardRepo,
        policies: PolicyRepo,
        knowledge: KnowledgeRepo,
        mockbiz: MockbizClientProtocol,
        jobs: JobService,
        audit: AuditService,
        clock: Clock,
    ) -> None:
        self._changes = changes
        self._revisions = revisions
        self._options = options
        self._reviews = reviews
        self._agreement_versions = agreement_versions
        self._rate_cards = rate_cards
        self._policies = policies
        self._knowledge = knowledge
        self._mockbiz = mockbiz
        self._jobs = jobs
        self._audit = audit
        self._clock = clock
        self._auto_review_opener: ReviewOpenerProtocol | None = None

    def set_review_opener(self, opener: ReviewOpenerProtocol) -> None:
        """Attach ReviewService in Phase 4 to auto-create mandatory specialist cases on confirm."""
        self._auto_review_opener = opener

    def _load_context(
        self, tenant_id: str, change: Change
    ) -> tuple[AgreementVersion, RateCard, Policy]:
        ver_key = f"{change.agreement_id}:{change.agreement_version}"
        agreement_version = self._agreement_versions.get(tenant_id, ver_key)
        if agreement_version is None:
            raise NotFoundError(f"Agreement version {ver_key} not found")

        rc_key = f"{agreement_version.rate_card_id}:{agreement_version.rate_card_version}"
        rate_card = self._rate_cards.get(tenant_id, rc_key)
        if rate_card is None:
            raise NotFoundError(f"Rate card {rc_key} not found")

        tenant_policies = self._policies.list(tenant_id)
        if not tenant_policies:
            raise NotFoundError(f"Policy not found for tenant {tenant_id}")
        policy = max(tenant_policies, key=lambda p: p.version)
        return agreement_version, rate_card, policy

    async def _require_change_access(self, user: CurrentUser, change_id: str) -> Change:
        change = self._changes.get(user.tenant_id, change_id)
        if change is None:
            raise NotFoundError(f"Change {change_id} not found")
        if user.has_role(Role.WORKER) and not (
            user.has_role(Role.OPS) or user.has_role(Role.ADMIN)
        ):
            await self._jobs.get_job(user, change.job_id)
        return change

    async def evaluate_change(
        self,
        user: CurrentUser,
        *,
        change_id: str,
        revision: int,
        user_requested_review: bool = False,
    ) -> EvaluatePayload:
        change = await self._require_change_access(user, change_id)
        if revision != change.current_revision:
            raise StaleVersionError(
                f"Revision mismatch for {change_id}: "
                f"expected {change.current_revision}, got {revision}"
            )

        rev_key = f"{change_id}:{revision}"
        rev = self._revisions.get(user.tenant_id, rev_key)
        if rev is None:
            raise NotFoundError(f"Revision {rev_key} not found")
        rev_version = self._revisions.version(user.tenant_id, rev_key) or 1

        missing_slots = rev.slots.missing_required_slots()
        if missing_slots:
            issues = [
                Issue(
                    code="missing_required_slot",
                    message=f"Required slot '{slot}' is missing.",
                    slot=slot,
                )
                for slot in missing_slots
            ]
            updated_rev = rev.model_copy(update={"issues": issues})
            self._revisions.update(user.tenant_id, updated_rev, expected_version=rev_version)
            updated_change = change
            if change.state is ChangeState.DRAFT:
                moved = transition(change, ChangeState.CLARIFICATION, reason="missing slots")
                updated_change = self._changes.update(
                    user.tenant_id, moved, expected_version=change.version
                )
            empty_req = ReviewRequirement(
                required=False, mandatory=False, mandatory_reasons=[], reasons=[]
            )
            self._audit.record(
                user.audit_actor(),
                "change.evaluated",
                change_id=change_id,
                revision=revision,
                details={"outcome": "clarification", "missing_slots": list(missing_slots)},
            )
            return EvaluatePayload(
                change=updated_change,
                revision=updated_rev,
                classification=None,
                options=[],
                review_requirement=empty_req,
                issues=issues,
            )

        agreement_version, rate_card, policy = self._load_context(user.tenant_id, change)
        knowledge_items = self._knowledge.list(user.tenant_id)

        classification = classify(rev.slots, agreement_version, rate_card)
        rev_req = review_requirement(
            classification=classification,
            slots=rev.slots,
            agreement_version=agreement_version,
            assets=agreement_version.covered_assets,
            knowledge=knowledge_items,
            policy=policy,
            user_requested=user_requested_review,
        )

        work_order = await self._mockbiz.get_work_order(user.tenant_id, change.job_id)

        stock_inputs: list[InventoryStockInput] | None
        try:
            inv_items = await self._mockbiz.list_inventory(user.tenant_id)
            stock_inputs = [
                InventoryStockInput(item_id=i.item_id, available=i.available, unit=i.unit)
                for i in inv_items
            ]
        except UnavailableError:
            stock_inputs = None

        slot_inputs: list[ScheduleSlotInput] | None
        try:
            sched_items = await self._mockbiz.list_schedule_slots(
                user.tenant_id, user_id=work_order.assigned_user_id
            )
            slot_inputs = [
                ScheduleSlotInput(
                    slot_id=s.slot_id,
                    starts_at=s.starts_at,
                    capacity_minutes=s.capacity_minutes,
                    assigned_user_id=s.assigned_user_id,
                )
                for s in sched_items
            ]
        except UnavailableError:
            slot_inputs = None

        today = self._clock.now().astimezone(ZoneInfo(agreement_version.time_zone)).date()
        computed_options = generate_options(
            change_id=change_id,
            revision=revision,
            slots=rev.slots,
            agreement_version=agreement_version,
            rate_card=rate_card,
            policy=policy,
            review_req=rev_req,
            stock=stock_inputs,
            schedule_slots=slot_inputs,
            today=today,
            current_scheduled_date=work_order.scheduled_date,
            assigned_user_id=work_order.assigned_user_id,
        )

        # Persist classification on revision
        updated_rev = rev.model_copy(update={"classification": classification})
        self._revisions.update(user.tenant_id, updated_rev, expected_version=rev_version)

        # Persist options idempotently
        stored_options: list[Option] = []
        for opt in computed_options:
            existing = self._options.get(user.tenant_id, opt.option_id)
            if existing is not None:
                stored_options.append(existing)
            else:
                stored_options.append(self._options.put(user.tenant_id, opt))

        # State transition
        updated_change = change
        if classification.verdict is ClassificationVerdict.PROHIBITED:
            moved = change
            if moved.state in {ChangeState.DRAFT, ChangeState.CLARIFICATION}:
                moved = transition(moved, ChangeState.EVALUATED, reason="evaluated")
            if moved.state is ChangeState.EVALUATED:
                moved = transition(moved, ChangeState.REJECTED, reason="prohibited by agreement")
            if moved != change:
                updated_change = self._changes.update(
                    user.tenant_id, moved, expected_version=change.version
                )
        elif change.state in {ChangeState.DRAFT, ChangeState.CLARIFICATION}:
            moved = transition(change, ChangeState.EVALUATED, reason="evaluated")
            updated_change = self._changes.update(
                user.tenant_id, moved, expected_version=change.version
            )

        option_totals: dict[str, JsonValue] = {
            opt.kind.value: opt.total.amount_minor for opt in stored_options
        }
        self._audit.record(
            user.audit_actor(),
            "change.evaluated",
            change_id=change_id,
            revision=revision,
            details={
                "verdict": classification.verdict.value,
                "option_totals": option_totals,
                "review_required": rev_req.required,
                "review_topic": rev_req.topic,
            },
        )
        return EvaluatePayload(
            change=updated_change,
            revision=updated_rev,
            classification=classification,
            options=stored_options,
            review_requirement=rev_req,
            issues=updated_rev.issues,
        )

    async def select_option(
        self,
        user: CurrentUser,
        *,
        change_id: str,
        revision: int,
        option_id: str,
        confirmed: bool,
    ) -> SelectOptionPayload:
        change = await self._require_change_access(user, change_id)
        if revision != change.current_revision:
            raise StaleVersionError(
                f"Revision mismatch for {change_id}: "
                f"expected {change.current_revision}, got {revision}"
            )
        if change.state not in {ChangeState.EVALUATED, ChangeState.AUTHORIZED}:
            raise InvalidInputError(
                f"Cannot select option in state {change.state}",
                code="INVALID_STATE",
                user_message="Options can only be selected after evaluation.",
                next_action="Evaluate the change first.",
            )

        option = self._options.get(user.tenant_id, option_id)
        if option is None or option.change_id != change_id or option.revision != revision:
            raise NotFoundError(f"Option {option_id} not found for {change_id} rev {revision}")

        if option.feasibility is not Feasibility.FEASIBLE:
            raise InvalidInputError(
                f"Option {option_id} is {option.feasibility}",
                code="OPTION_INFEASIBLE",
                user_message=(
                    f"Option '{option.kind.value}' is {option.feasibility.value} "
                    "and cannot be selected."
                ),
                next_action="Choose a feasible option or revise the change.",
            )

        rev_key = f"{change_id}:{revision}"
        rev = self._revisions.get(user.tenant_id, rev_key)
        if rev is None:
            raise NotFoundError(f"Revision {rev_key} not found")
        rev_version = self._revisions.version(user.tenant_id, rev_key) or 1

        agreement_version, rate_card, policy = self._load_context(user.tenant_id, change)
        classification = rev.classification or classify(rev.slots, agreement_version, rate_card)
        knowledge_items = self._knowledge.list(user.tenant_id)
        rev_req = review_requirement(
            classification=classification,
            slots=rev.slots,
            agreement_version=agreement_version,
            assets=agreement_version.covered_assets,
            knowledge=knowledge_items,
            policy=policy,
        )

        # Check specialist review status for this revision
        rev_cases = [
            c
            for c in self._reviews.list(user.tenant_id, filters={"change_id": change_id})
            if c.revision == revision
        ]
        accepted_cases = [c for c in rev_cases if c.status is SpecialistStatus.ACCEPTED]
        review_accepted = len(accepted_cases) > 0
        conditions: list[str] = []
        for case in accepted_cases:
            if case.decision is not None:
                conditions.extend(case.decision.conditions)

        approvals_needed = required_approvals(option, classification, policy, rev.slots)
        readback = build_readback(
            change_id=change_id,
            revision=revision,
            option=option,
            review_req=rev_req,
            review_accepted=review_accepted,
            approvals_needed=approvals_needed,
            specialist_conditions=conditions,
        )
        next_steps = build_next_steps(
            option=option,
            review_req=rev_req,
            review_accepted=review_accepted,
            approvals_needed=approvals_needed,
        )

        if not confirmed:
            return SelectOptionPayload(
                change=change,
                option=option,
                readback=readback,
                next_steps=next_steps,
                confirmed=False,
                created_review=None,
            )

        # Confirm slots on the revision
        confirmed_rev = rev.model_copy(update={"slots": rev.slots.confirm_all()})
        self._revisions.update(user.tenant_id, confirmed_rev, expected_version=rev_version)

        updated_change = change.model_copy(update={"selected_option_id": option.option_id})
        created_review: SpecialistCase | None = None

        needs_mandatory_review = (
            option.requires_specialist and rev_req.mandatory and not review_accepted
        )
        if needs_mandatory_review and self._auto_review_opener is not None:
            # First persist selected_option_id, then let ReviewService open the case & transition
            updated_change = self._changes.update(
                user.tenant_id, updated_change, expected_version=change.version
            )
            opener = self._auto_review_opener
            open_fn = opener.open_case_for_mandatory_review
            created_review, updated_change = open_fn(
                user=user,
                change=updated_change,
                revision=confirmed_rev,
                option=option,
                review_req=rev_req,
                agreement_version=agreement_version,
            )
        else:
            if (
                not needs_mandatory_review
                and not approvals_needed
                and updated_change.state is ChangeState.EVALUATED
            ):
                updated_change = transition(
                    updated_change,
                    ChangeState.AUTHORIZED,
                    reason="no review or approval required",
                )
            updated_change = self._changes.update(
                user.tenant_id, updated_change, expected_version=change.version
            )

        self._audit.record(
            user.audit_actor(),
            "change.option_selected",
            change_id=change_id,
            revision=revision,
            details={
                "option_id": option.option_id,
                "option_kind": option.kind.value,
                "option_hash": option.option_hash,
                "total_minor": option.total.amount_minor,
                "confirmed": True,
                "next_steps": list(next_steps),
                "resulting_state": updated_change.state.value,
            },
        )
        return SelectOptionPayload(
            change=updated_change,
            option=option,
            readback=readback,
            next_steps=next_steps,
            confirmed=True,
            created_review=created_review,
        )
