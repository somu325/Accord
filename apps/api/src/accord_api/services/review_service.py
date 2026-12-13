from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from ..auth import CurrentUser
from ..domain.clock import Clock
from ..domain.entitlement import classify
from ..domain.escalation import ReviewRequirement, review_requirement
from ..domain.ids import IdFactory
from ..domain.models import (
    AgreementVersion,
    Change,
    ChangeRevision,
    ChangeState,
    Option,
    Policy,
    RateCard,
    Role,
    SpecialistCase,
    SpecialistDecision,
    SpecialistStatus,
)
from ..domain.policy import required_approvals
from ..domain.readback import build_next_steps
from ..domain.state_machine import transition
from ..errors import ConflictError, InvalidInputError, NotFoundError, PermissionDeniedError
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


class ReviewDetail(BaseModel):
    case: SpecialistCase
    change: Change
    revision: ChangeRevision
    options: list[Option]
    agreement_version: AgreementVersion


class ReviewDecisionPayload(BaseModel):
    case: SpecialistCase
    change: Change
    next_steps: list[str]


class ReviewService:
    def __init__(
        self,
        *,
        reviews: ReviewRepo,
        changes: ChangeRepo,
        revisions: RevisionRepo,
        options: OptionRepo,
        agreement_versions: AgreementVersionRepo,
        rate_cards: RateCardRepo,
        policies: PolicyRepo,
        knowledge: KnowledgeRepo,
        audit: AuditService,
        clock: Clock,
        ids: IdFactory,
    ) -> None:
        self._reviews = reviews
        self._changes = changes
        self._revisions = revisions
        self._options = options
        self._agreement_versions = agreement_versions
        self._rate_cards = rate_cards
        self._policies = policies
        self._knowledge = knowledge
        self._audit = audit
        self._clock = clock
        self._ids = ids

    def _load_agreement_context(
        self, tenant_id: str, change: Change
    ) -> tuple[AgreementVersion, RateCard, Policy]:
        ver_key = f"{change.agreement_id}:{change.agreement_version}"
        agr_ver = self._agreement_versions.get(tenant_id, ver_key)
        if agr_ver is None:
            raise NotFoundError(f"Agreement version {ver_key} not found")
        rc_key = f"{agr_ver.rate_card_id}:{agr_ver.rate_card_version}"
        rate_card = self._rate_cards.get(tenant_id, rc_key)
        if rate_card is None:
            raise NotFoundError(f"Rate card {rc_key} not found")
        policies = self._policies.list(tenant_id)
        if not policies:
            raise NotFoundError(f"Policy not found for tenant {tenant_id}")
        return agr_ver, rate_card, max(policies, key=lambda p: p.version)

    def _can_see_case(self, user: CurrentUser, case: SpecialistCase) -> bool:
        if user.has_role(Role.OPS) or user.has_role(Role.ADMIN):
            return True
        if user.has_role(Role.SPECIALIST):
            return case.assigned_domain in user.user.specialist_domains
        return False

    def open_case_for_mandatory_review(
        self,
        *,
        user: CurrentUser,
        change: Change,
        revision: ChangeRevision,
        option: Option,
        review_req: ReviewRequirement,
        agreement_version: AgreementVersion,
    ) -> tuple[SpecialistCase, Change]:
        """Auto-create an open specialist case when confirmed selection hits a mandatory review."""
        topic = review_req.topic or "general"
        existing = [
            c
            for c in self._reviews.list(user.tenant_id, filters={"change_id": change.change_id})
            if c.revision == revision.revision
            and c.topic == topic
            and c.status is SpecialistStatus.OPEN
        ]
        if existing:
            case = existing[0]
        else:
            clause_refs = (
                list(revision.classification.citations)
                if revision.classification is not None
                else []
            )
            options_ref = [
                opt.option_id
                for opt in self._options.list(
                    user.tenant_id,
                    filters={"change_id": change.change_id, "revision": revision.revision},
                )
            ]
            question = (
                "; ".join(review_req.mandatory_reasons)
                if review_req.mandatory_reasons
                else f"Mandatory specialist review required for {topic}."
            )
            case = self._reviews.put(
                user.tenant_id,
                SpecialistCase(
                    case_id=self._ids.new("rvw"),
                    change_id=change.change_id,
                    revision=revision.revision,
                    topic=topic,
                    question=question,
                    evidence=[f"job:{change.job_id}", f"option:{option.option_id}"],
                    clause_refs=clause_refs,
                    options_ref=options_ref,
                    missing_facts=list(option.missing),
                    assigned_domain=topic,
                    assigned_to=None,
                    status=SpecialistStatus.OPEN,
                    decision=None,
                    version=1,
                ),
            )
            self._audit.record(
                user.audit_actor(),
                "review.created",
                change_id=change.change_id,
                revision=revision.revision,
                details={"case_id": case.case_id, "topic": topic, "mandatory": True},
            )

        updated_change = change
        if change.state is ChangeState.EVALUATED:
            moved = transition(
                change, ChangeState.SPECIALIST_REVIEW, reason=f"mandatory review: {topic}"
            )
            updated_change = self._changes.update(
                user.tenant_id, moved, expected_version=change.version
            )
        return case, updated_change

    def create_review(
        self,
        user: CurrentUser,
        *,
        change_id: str,
        revision: int,
        topic: str,
        question: str,
    ) -> ReviewDetail:
        change = self._changes.get(user.tenant_id, change_id)
        if change is None:
            raise NotFoundError(f"Change {change_id} not found")
        if revision != change.current_revision:
            raise StaleVersionError(
                f"Revision mismatch for {change_id}: "
                f"expected {change.current_revision}, got {revision}"
            )
        if change.state not in {ChangeState.EVALUATED, ChangeState.SPECIALIST_REVIEW}:
            raise InvalidInputError(
                f"Cannot open specialist review in state {change.state}",
                code="INVALID_STATE",
                user_message="Specialist reviews can only be opened on an evaluated change.",
                next_action="Evaluate the change first.",
            )

        rev = self._revisions.get(user.tenant_id, f"{change_id}:{revision}")
        if rev is None:
            raise NotFoundError(f"Revision {change_id}:{revision} not found")
        agr_ver, _, _ = self._load_agreement_context(user.tenant_id, change)

        opts = sorted(
            self._options.list(
                user.tenant_id, filters={"change_id": change_id, "revision": revision}
            ),
            key=lambda o: o.option_id,
        )
        missing_facts: list[str] = []
        for opt in opts:
            for item in opt.missing:
                if item not in missing_facts:
                    missing_facts.append(item)

        # Confirming an option already opens mandatory reviews; asking again for the same
        # topic must not put a second copy of the question in front of the expert.
        open_case = next(
            (
                c
                for c in self._reviews.list(user.tenant_id, filters={"change_id": change_id})
                if c.revision == revision and c.topic == topic and c.status is SpecialistStatus.OPEN
            ),
            None,
        )
        if open_case is not None:
            return ReviewDetail(
                case=open_case,
                change=change,
                revision=rev,
                options=opts,
                agreement_version=agr_ver,
            )

        clause_refs = list(rev.classification.citations) if rev.classification is not None else []
        case = self._reviews.put(
            user.tenant_id,
            SpecialistCase(
                case_id=self._ids.new("rvw"),
                change_id=change_id,
                revision=revision,
                topic=topic,
                question=question,
                evidence=[f"job:{change.job_id}"],
                clause_refs=clause_refs,
                options_ref=[o.option_id for o in opts],
                missing_facts=missing_facts,
                assigned_domain=topic,
                assigned_to=None,
                status=SpecialistStatus.OPEN,
                decision=None,
                version=1,
            ),
        )

        updated_change = change
        if change.state is ChangeState.EVALUATED:
            moved = transition(change, ChangeState.SPECIALIST_REVIEW, reason=f"review: {topic}")
            updated_change = self._changes.update(
                user.tenant_id, moved, expected_version=change.version
            )

        self._audit.record(
            user.audit_actor(),
            "review.created",
            change_id=change_id,
            revision=revision,
            details={"case_id": case.case_id, "topic": topic, "mandatory": False},
        )
        return ReviewDetail(
            case=case,
            change=updated_change,
            revision=rev,
            options=opts,
            agreement_version=agr_ver,
        )

    def list_reviews(
        self, user: CurrentUser, *, status: SpecialistStatus | None = None
    ) -> list[SpecialistCase]:
        filters = {"status": status.value} if status is not None else None
        cases = self._reviews.list(user.tenant_id, filters=filters)
        visible = [case for case in cases if self._can_see_case(user, case)]
        return sorted(visible, key=lambda c: c.case_id)

    def get_review(self, user: CurrentUser, case_id: str) -> ReviewDetail:
        case = self._reviews.get(user.tenant_id, case_id)
        if case is None:
            raise NotFoundError(f"Review {case_id} not found")
        if not self._can_see_case(user, case):
            self._audit.record(
                user.audit_actor(),
                "access.denied",
                change_id=case.change_id,
                revision=case.revision,
                details={"reason": "specialist_domain_mismatch", "case_id": case_id},
            )
            raise PermissionDeniedError(
                f"Specialist lacks domain {case.assigned_domain}",
                code="SPECIALIST_DOMAIN_MISMATCH",
                user_message="You are not certified for this review domain.",
                next_action="Route to a specialist with the matching domain.",
            )

        change = self._changes.get(user.tenant_id, case.change_id)
        if change is None:
            raise NotFoundError(f"Change {case.change_id} not found")
        rev = self._revisions.get(user.tenant_id, f"{case.change_id}:{case.revision}")
        if rev is None:
            raise NotFoundError(f"Revision {case.change_id}:{case.revision} not found")
        agr_ver, _, _ = self._load_agreement_context(user.tenant_id, change)
        opts = sorted(
            self._options.list(
                user.tenant_id,
                filters={"change_id": case.change_id, "revision": case.revision},
            ),
            key=lambda o: o.option_id,
        )
        return ReviewDetail(
            case=case,
            change=change,
            revision=rev,
            options=opts,
            agreement_version=agr_ver,
        )

    def decide_review(
        self,
        user: CurrentUser,
        *,
        case_id: str,
        status: Literal["accepted", "rejected", "more_info"],
        recommendation: str,
        conditions: list[str],
        evidence_refs: list[str],
    ) -> ReviewDecisionPayload:
        case = self._reviews.get(user.tenant_id, case_id)
        if case is None:
            raise NotFoundError(f"Review {case_id} not found")

        if case.assigned_domain not in user.user.specialist_domains:
            self._audit.record(
                user.audit_actor(),
                "access.denied",
                change_id=case.change_id,
                revision=case.revision,
                details={
                    "reason": "specialist_domain_mismatch",
                    "case_id": case_id,
                    "required_domain": case.assigned_domain,
                },
            )
            raise PermissionDeniedError(
                f"Specialist lacks domain {case.assigned_domain}",
                code="SPECIALIST_DOMAIN_MISMATCH",
                user_message="You are not certified to decide reviews in this domain.",
                next_action="Assign to a specialist with the required domain.",
            )

        change = self._changes.get(user.tenant_id, case.change_id)
        if change is None:
            raise NotFoundError(f"Change {case.change_id} not found")

        if change.created_by == user.user_id:
            self._audit.record(
                user.audit_actor(),
                "access.denied",
                change_id=case.change_id,
                revision=case.revision,
                details={"reason": "self_review_denied", "case_id": case_id},
            )
            raise PermissionDeniedError(
                "Requester cannot decide own specialist review",
                code="SELF_REVIEW_DENIED",
                user_message="You cannot decide a specialist review on your own change.",
                next_action="Another certified specialist must decide this case.",
            )

        if case.status is not SpecialistStatus.OPEN or case.revision != change.current_revision:
            raise ConflictError(
                f"Review {case_id} is {case.status}",
                code="REVIEW_NOT_OPEN",
                user_message="This specialist case is no longer open for decision.",
                next_action="Reload the latest change revision.",
            )

        target_status = SpecialistStatus(status)
        decision = SpecialistDecision(
            recommendation=recommendation,
            conditions=list(conditions),
            evidence_refs=list(evidence_refs),
            decided_by=user.user_id,
            decided_at=self._clock.now(),
        )
        updated_case = self._reviews.update(
            user.tenant_id,
            case.model_copy(
                update={
                    "status": target_status,
                    "assigned_to": user.user_id,
                    "decision": decision,
                }
            ),
            expected_version=case.version,
        )

        updated_change = change
        if change.state is ChangeState.SPECIALIST_REVIEW:
            if target_status is SpecialistStatus.ACCEPTED:
                moved = transition(change, ChangeState.EVALUATED, reason="specialist accepted")
            elif target_status is SpecialistStatus.REJECTED:
                moved = transition(change, ChangeState.REJECTED, reason="specialist rejected")
            else:
                moved = transition(
                    change, ChangeState.CLARIFICATION, reason="specialist requested more info"
                )
            updated_change = self._changes.update(
                user.tenant_id, moved, expected_version=change.version
            )

        next_steps: list[str] = []
        if target_status is SpecialistStatus.ACCEPTED and updated_change.selected_option_id:
            selected_opt = self._options.get(user.tenant_id, updated_change.selected_option_id)
            rev = self._revisions.get(
                user.tenant_id, f"{change.change_id}:{updated_change.current_revision}"
            )
            if selected_opt is not None and rev is not None:
                agr_ver, rate_card, policy = self._load_agreement_context(
                    user.tenant_id, updated_change
                )
                cls = rev.classification or classify(rev.slots, agr_ver, rate_card)
                req = review_requirement(
                    classification=cls,
                    slots=rev.slots,
                    agreement_version=agr_ver,
                    assets=agr_ver.covered_assets,
                    knowledge=self._knowledge.list(user.tenant_id),
                    policy=policy,
                )
                approvals_needed = required_approvals(selected_opt, cls, policy, rev.slots)
                next_steps = build_next_steps(
                    option=selected_opt,
                    review_req=req,
                    review_accepted=True,
                    approvals_needed=approvals_needed,
                )

        self._audit.record(
            user.audit_actor(),
            "review.decided",
            change_id=case.change_id,
            revision=case.revision,
            details={
                "case_id": case_id,
                "decision": status,
                "conditions_count": len(conditions),
                "resulting_state": updated_change.state.value,
            },
        )
        return ReviewDecisionPayload(
            case=updated_case,
            change=updated_change,
            next_steps=next_steps,
        )
