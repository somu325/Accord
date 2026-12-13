from __future__ import annotations

from datetime import timedelta
from typing import Literal

from pydantic import BaseModel

from ..auth import CurrentUser
from ..config import Settings
from ..domain.clock import Clock
from ..domain.entitlement import classify
from ..domain.escalation import review_requirement
from ..domain.ids import IdFactory
from ..domain.models import (
    Agreement,
    AgreementVersion,
    ApprovalRequest,
    ApprovalRole,
    ApprovalStatus,
    Change,
    ChangeRevision,
    ChangeState,
    Feasibility,
    Option,
    Policy,
    RateCard,
    RevisionReason,
    Role,
    SpecialistCase,
    SpecialistStatus,
)
from ..domain.money import Money
from ..domain.policy import required_approvals
from ..domain.state_machine import transition
from ..errors import ConflictError, InvalidInputError, NotFoundError, PermissionDeniedError
from ..repositories.base import StaleVersionError
from ..repositories.interfaces import (
    AgreementRepo,
    AgreementVersionRepo,
    ApprovalRepo,
    ChangeRepo,
    KnowledgeRepo,
    OptionRepo,
    PolicyRepo,
    RateCardRepo,
    ReviewRepo,
    RevisionRepo,
)
from .audit_service import AuditService


class ApprovalRequestBatch(BaseModel):
    change: Change
    approvals: list[ApprovalRequest]


class ApprovalDetail(BaseModel):
    approval: ApprovalRequest
    change: Change
    revision: ChangeRevision
    option: Option
    agreement: Agreement
    agreement_version: AgreementVersion
    specialist_reviews: list[SpecialistCase]
    specialist_conditions: list[str]
    financial_impact: Money
    schedule_impact: str | None
    remaining_seconds: int


class ApprovalDecisionPayload(BaseModel):
    approval: ApprovalRequest
    change: Change


class ApprovalService:
    def __init__(
        self,
        *,
        approvals: ApprovalRepo,
        changes: ChangeRepo,
        revisions: RevisionRepo,
        options: OptionRepo,
        reviews: ReviewRepo,
        agreements: AgreementRepo,
        agreement_versions: AgreementVersionRepo,
        rate_cards: RateCardRepo,
        policies: PolicyRepo,
        knowledge: KnowledgeRepo,
        audit: AuditService,
        clock: Clock,
        ids: IdFactory,
        settings: Settings,
    ) -> None:
        self._approvals = approvals
        self._changes = changes
        self._revisions = revisions
        self._options = options
        self._reviews = reviews
        self._agreements = agreements
        self._agreement_versions = agreement_versions
        self._rate_cards = rate_cards
        self._policies = policies
        self._knowledge = knowledge
        self._audit = audit
        self._clock = clock
        self._ids = ids
        self._settings = settings

    def _load_context(
        self, tenant_id: str, change: Change
    ) -> tuple[Agreement, AgreementVersion, RateCard, Policy]:
        agreement = self._agreements.get(tenant_id, change.agreement_id)
        if agreement is None:
            raise NotFoundError(f"Agreement {change.agreement_id} not found")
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
        return agreement, agr_ver, rate_card, max(policies, key=lambda p: p.version)

    def expire_change_approvals_if_needed(
        self, tenant_id: str, change_id: str, actor: CurrentUser | None = None
    ) -> tuple[Change | None, list[ApprovalRequest]]:
        """Lazily expire pending or approved requests past expires_at and expire the change."""
        now = self._clock.now()
        change = self._changes.get(tenant_id, change_id)
        requests = self._approvals.list(tenant_id, filters={"change_id": change_id})
        updated_requests: list[ApprovalRequest] = []
        any_expired_for_current = False

        for req in requests:
            if req.status is ApprovalStatus.PENDING and now >= req.expires_at:
                try:
                    req = self._approvals.update(
                        tenant_id,
                        req.model_copy(update={"status": ApprovalStatus.EXPIRED}),
                        expected_version=req.version,
                    )
                except StaleVersionError:
                    refreshed = self._approvals.get(tenant_id, req.approval_id)
                    if refreshed is not None:
                        req = refreshed
                if actor is not None:
                    self._audit.record(
                        actor.audit_actor(),
                        "approval.expired",
                        change_id=change_id,
                        revision=req.revision,
                        details={"approval_id": req.approval_id},
                    )
            if (
                change is not None
                and req.revision == change.current_revision
                and (
                    req.status is ApprovalStatus.EXPIRED
                    or (req.status is ApprovalStatus.APPROVED and now >= req.expires_at)
                )
            ):
                any_expired_for_current = True
            updated_requests.append(req)

        if (
            change is not None
            and any_expired_for_current
            and change.state in {ChangeState.AWAITING_AUTHORIZATION, ChangeState.AUTHORIZED}
        ):
            moved = transition(change, ChangeState.EXPIRED, reason="approval expired")
            try:
                change = self._changes.update(tenant_id, moved, expected_version=change.version)
            except StaleVersionError:
                change = self._changes.get(tenant_id, change_id)
        return change, updated_requests

    def _can_see_approval(
        self, user: CurrentUser, approval: ApprovalRequest, agreement: Agreement | None
    ) -> bool:
        if user.has_role(Role.OPS) or user.has_role(Role.ADMIN):
            return True
        if user.has_role(Role.CUSTOMER) and approval.required_role is ApprovalRole.CUSTOMER:
            return (
                agreement is not None
                and user.user.customer_id is not None
                and agreement.customer_id == user.user.customer_id
            )
        if user.has_role(Role.APPROVER) and approval.required_role is ApprovalRole.APPROVER:
            return True
        return False

    def request_approvals(
        self,
        user: CurrentUser,
        *,
        change_id: str,
        revision: int,
        option_id: str,
    ) -> ApprovalRequestBatch:
        change = self._changes.get(user.tenant_id, change_id)
        if change is None:
            raise NotFoundError(f"Change {change_id} not found")
        if revision != change.current_revision:
            raise StaleVersionError(
                f"Revision mismatch for {change_id}: "
                f"expected {change.current_revision}, got {revision}"
            )
        if change.state not in {ChangeState.EVALUATED, ChangeState.AWAITING_AUTHORIZATION}:
            raise ConflictError(
                f"Cannot request approvals in state {change.state}",
                code="INVALID_STATE",
                user_message="Approvals can only be requested on an evaluated change.",
                next_action="Complete evaluation or specialist review first.",
            )

        option = self._options.get(user.tenant_id, option_id)
        if option is None or option.change_id != change_id or option.revision != revision:
            raise NotFoundError(f"Option {option_id} not found")
        if option.feasibility is not Feasibility.FEASIBLE:
            raise InvalidInputError(
                f"Option {option_id} is {option.feasibility}",
                code="OPTION_INFEASIBLE",
                user_message="Cannot request approval for an infeasible option.",
                next_action="Select a feasible option.",
            )

        rev = self._revisions.get(user.tenant_id, f"{change_id}:{revision}")
        if rev is None:
            raise NotFoundError(f"Revision {change_id}:{revision} not found")
        _, agr_ver, rate_card, policy = self._load_context(user.tenant_id, change)
        classification = rev.classification or classify(rev.slots, agr_ver, rate_card)
        rev_req = review_requirement(
            classification=classification,
            slots=rev.slots,
            agreement_version=agr_ver,
            assets=agr_ver.covered_assets,
            knowledge=self._knowledge.list(user.tenant_id),
            policy=policy,
        )

        # Mandatory specialist review must be accepted for this revision first
        if option.requires_specialist and rev_req.mandatory:
            cases = [
                c
                for c in self._reviews.list(user.tenant_id, filters={"change_id": change_id})
                if c.revision == revision
            ]
            if not any(c.status is SpecialistStatus.ACCEPTED for c in cases):
                raise ConflictError(
                    "Mandatory specialist review not accepted",
                    code="REVIEW_REQUIRED",
                    user_message="Mandatory specialist review must be accepted before approval.",
                    next_action="Wait for a certified specialist to accept the review case.",
                )

        roles = required_approvals(option, classification, policy, rev.slots)
        if not roles:
            return ApprovalRequestBatch(change=change, approvals=[])

        ttl_hours = min(policy.approval_ttl_hours, self._settings.approval_ttl_hours)
        expires_at = self._clock.now() + timedelta(hours=ttl_hours)

        existing = [
            a
            for a in self._approvals.list(user.tenant_id, filters={"change_id": change_id})
            if a.revision == revision
            and a.option_id == option_id
            and a.status in {ApprovalStatus.PENDING, ApprovalStatus.APPROVED}
        ]
        existing_by_role = {a.required_role: a for a in existing}

        created_or_existing: list[ApprovalRequest] = []
        for role in roles:
            if role in existing_by_role:
                created_or_existing.append(existing_by_role[role])
                continue
            req = self._approvals.put(
                user.tenant_id,
                ApprovalRequest(
                    approval_id=self._ids.new("apr"),
                    change_id=change_id,
                    revision=revision,
                    option_id=option.option_id,
                    option_hash=option.option_hash,
                    required_role=role,
                    status=ApprovalStatus.PENDING,
                    decided_by=None,
                    decided_at=None,
                    expires_at=expires_at,
                    version=1,
                ),
            )
            created_or_existing.append(req)

        updated_change = change.model_copy(update={"selected_option_id": option.option_id})
        if updated_change.state is ChangeState.EVALUATED:
            updated_change = transition(
                updated_change,
                ChangeState.AWAITING_AUTHORIZATION,
                reason="approval requests created",
            )
        if updated_change != change:
            updated_change = self._changes.update(
                user.tenant_id, updated_change, expected_version=change.version
            )

        self._audit.record(
            user.audit_actor(),
            "approval.requested",
            change_id=change_id,
            revision=revision,
            details={
                "option_id": option.option_id,
                "option_hash": option.option_hash,
                "roles": [r.value for r in roles],
                "approval_ids": [a.approval_id for a in created_or_existing],
            },
        )
        return ApprovalRequestBatch(change=updated_change, approvals=created_or_existing)

    def list_approvals(
        self, user: CurrentUser, *, status: ApprovalStatus | None = None
    ) -> list[ApprovalRequest]:
        all_requests = self._approvals.list(user.tenant_id)
        seen_changes: set[str] = set()
        for req in all_requests:
            if req.change_id not in seen_changes:
                seen_changes.add(req.change_id)
                self.expire_change_approvals_if_needed(user.tenant_id, req.change_id, user)

        filters = {"status": status.value} if status is not None else None
        requests = self._approvals.list(user.tenant_id, filters=filters)
        agreements_by_change: dict[str, Agreement | None] = {}
        visible: list[ApprovalRequest] = []
        for req in requests:
            if req.change_id not in agreements_by_change:
                chg = self._changes.get(user.tenant_id, req.change_id)
                agreements_by_change[req.change_id] = (
                    self._agreements.get(user.tenant_id, chg.agreement_id)
                    if chg is not None
                    else None
                )
            if self._can_see_approval(user, req, agreements_by_change[req.change_id]):
                visible.append(req)
        return sorted(visible, key=lambda a: a.approval_id)

    def get_approval(self, user: CurrentUser, approval_id: str) -> ApprovalDetail:
        approval = self._approvals.get(user.tenant_id, approval_id)
        if approval is None:
            raise NotFoundError(f"Approval {approval_id} not found")
        self.expire_change_approvals_if_needed(user.tenant_id, approval.change_id, user)
        approval = self._approvals.get(user.tenant_id, approval_id)
        if approval is None:
            raise NotFoundError(f"Approval {approval_id} not found")

        change = self._changes.get(user.tenant_id, approval.change_id)
        if change is None:
            raise NotFoundError(f"Change {approval.change_id} not found")
        agreement, agr_ver, _, _ = self._load_context(user.tenant_id, change)

        if not self._can_see_approval(user, approval, agreement):
            raise NotFoundError(f"Approval {approval_id} not found")

        rev = self._revisions.get(user.tenant_id, f"{change.change_id}:{approval.revision}")
        option = self._options.get(user.tenant_id, approval.option_id)
        if rev is None or option is None:
            raise NotFoundError("Approval context missing")

        reviews = [
            c
            for c in self._reviews.list(user.tenant_id, filters={"change_id": change.change_id})
            if c.revision == approval.revision
        ]
        conditions: list[str] = []
        for case in reviews:
            if case.decision is not None:
                conditions.extend(case.decision.conditions)

        remaining = max(0, int((approval.expires_at - self._clock.now()).total_seconds()))
        return ApprovalDetail(
            approval=approval,
            change=change,
            revision=rev,
            option=option,
            agreement=agreement,
            agreement_version=agr_ver,
            specialist_reviews=reviews,
            specialist_conditions=conditions,
            financial_impact=option.total,
            schedule_impact=option.scheduled_date.isoformat() if option.scheduled_date else None,
            remaining_seconds=remaining,
        )

    def decide_approval(
        self,
        user: CurrentUser,
        *,
        approval_id: str,
        decision: Literal["approve", "reject", "clarify"],
        option_hash: str,
        comment: str | None = None,
    ) -> ApprovalDecisionPayload:
        approval = self._approvals.get(user.tenant_id, approval_id)
        if approval is None:
            raise NotFoundError(f"Approval {approval_id} not found")

        change, _ = self.expire_change_approvals_if_needed(user.tenant_id, approval.change_id, user)
        approval = self._approvals.get(user.tenant_id, approval_id)
        if approval is None or change is None:
            raise NotFoundError(f"Approval {approval_id} not found")

        agreement, _, _, _ = self._load_context(user.tenant_id, change)
        option = self._options.get(user.tenant_id, approval.option_id)
        if option is None:
            raise NotFoundError(f"Option {approval.option_id} not found")

        # Expiry check first
        if approval.status is ApprovalStatus.EXPIRED or self._clock.now() >= approval.expires_at:
            raise ConflictError(
                f"Approval {approval_id} expired",
                code="APPROVAL_EXPIRED",
                user_message="This approval request has expired.",
                next_action="Re-request approval or create a new revision.",
            )

        # Active & current revision check
        if (
            approval.status is not ApprovalStatus.PENDING
            or approval.revision != change.current_revision
        ):
            raise ConflictError(
                f"Approval {approval_id} is {approval.status}",
                code="APPROVAL_STALE",
                user_message="This approval request is no longer active for the current revision.",
                next_action=f"Re-request approval for revision {change.current_revision}.",
            )

        # Option hash echo check
        if option_hash != approval.option_hash:
            raise ConflictError(
                "Option hash mismatch",
                code="OPTION_HASH_MISMATCH",
                user_message="The option hash does not match the approval request.",
                next_action="Reload the approval detail and confirm the exact option.",
            )

        # Self-approval forbidden
        if change.created_by == user.user_id:
            self._audit.record(
                user.audit_actor(),
                "access.denied",
                change_id=change.change_id,
                revision=approval.revision,
                details={"reason": "self_approval_denied", "approval_id": approval_id},
            )
            raise PermissionDeniedError(
                "Requester cannot approve own change",
                code="SELF_APPROVAL_DENIED",
                user_message="You cannot approve your own change request.",
                next_action="Another authorized person must decide this approval.",
            )

        # Role ownership and approval limit enforcement
        if approval.required_role is ApprovalRole.CUSTOMER:
            if not user.has_role(Role.CUSTOMER) or user.user.customer_id != agreement.customer_id:
                self._audit.record(
                    user.audit_actor(),
                    "access.denied",
                    change_id=change.change_id,
                    revision=approval.revision,
                    details={"reason": "customer_ownership_mismatch", "approval_id": approval_id},
                )
                raise PermissionDeniedError(
                    "Customer does not own agreement",
                    code="CUSTOMER_OWNERSHIP_DENIED",
                    user_message="You are not authorized to approve changes for this customer.",
                    next_action="Sign in as the agreement's customer contact.",
                )
        elif approval.required_role is ApprovalRole.APPROVER:
            if not user.has_role(Role.APPROVER):
                self._audit.record(
                    user.audit_actor(),
                    "access.denied",
                    change_id=change.change_id,
                    revision=approval.revision,
                    details={"reason": "approver_role_required", "approval_id": approval_id},
                )
                raise PermissionDeniedError(
                    "Approver role required",
                    code="APPROVER_ROLE_REQUIRED",
                    user_message="Business approver role is required for this request.",
                    next_action="Sign in as a business approver.",
                )
            limit = user.user.approval_limit
            if decision == "approve" and (
                limit is None or limit.amount_minor < option.total.amount_minor
            ):
                self._audit.record(
                    user.audit_actor(),
                    "access.denied",
                    change_id=change.change_id,
                    revision=approval.revision,
                    details={
                        "reason": "approval_limit_exceeded",
                        "approval_id": approval_id,
                        "limit_minor": limit.amount_minor if limit else 0,
                        "total_minor": option.total.amount_minor,
                    },
                )
                raise PermissionDeniedError(
                    "Approval amount exceeds approver limit",
                    code="APPROVAL_LIMIT_EXCEEDED",
                    user_message="This change total exceeds your approval limit.",
                    next_action="Escalate to an approver with a sufficient approval limit.",
                )

        target_status = {
            "approve": ApprovalStatus.APPROVED,
            "reject": ApprovalStatus.REJECTED,
            "clarify": ApprovalStatus.CLARIFICATION_REQUESTED,
        }[decision]

        updated_approval = self._approvals.update(
            user.tenant_id,
            approval.model_copy(
                update={
                    "status": target_status,
                    "decided_by": user.user_id,
                    "decided_at": self._clock.now(),
                }
            ),
            expected_version=approval.version,
        )

        updated_change = change
        if decision == "reject":
            if change.state is ChangeState.AWAITING_AUTHORIZATION:
                moved = transition(change, ChangeState.REJECTED, reason="approval rejected")
                updated_change = self._changes.update(
                    user.tenant_id, moved, expected_version=change.version
                )
        elif decision == "clarify":
            if change.state is ChangeState.AWAITING_AUTHORIZATION:
                # Move AWAITING_AUTHORIZATION -> DRAFT (new rev) -> CLARIFICATION per state machine
                draft_change = transition(
                    change, ChangeState.DRAFT, reason="approver requested clarification"
                )
                clar_change = transition(
                    draft_change,
                    ChangeState.CLARIFICATION,
                    reason="approver requested clarification",
                )
                prev_rev = self._revisions.get(
                    user.tenant_id, f"{change.change_id}:{change.current_revision}"
                )
                if prev_rev is not None:
                    self._revisions.put(
                        user.tenant_id,
                        ChangeRevision(
                            revision=clar_change.current_revision,
                            change_id=change.change_id,
                            base_revision=change.current_revision,
                            slots=prev_rev.slots,
                            classification=None,
                            issues=[],
                            created_by=user.user_id,
                            created_at=self._clock.now(),
                            reason=RevisionReason.CLARIFICATION,
                        ),
                    )
                updated_change = self._changes.update(
                    user.tenant_id, clar_change, expected_version=change.version
                )
                # Invalidate sibling pending approvals for older revision
                for other in self._approvals.list(
                    user.tenant_id, filters={"change_id": change.change_id}
                ):
                    if (
                        other.approval_id != updated_approval.approval_id
                        and other.revision < updated_change.current_revision
                        and other.status is ApprovalStatus.PENDING
                    ):
                        self._approvals.update(
                            user.tenant_id,
                            other.model_copy(update={"status": ApprovalStatus.INVALIDATED}),
                            expected_version=other.version,
                        )
        elif decision == "approve":
            current_reqs = [
                a
                for a in self._approvals.list(
                    user.tenant_id, filters={"change_id": change.change_id}
                )
                if a.revision == approval.revision and a.option_id == approval.option_id
            ]
            if current_reqs and all(a.status is ApprovalStatus.APPROVED for a in current_reqs):
                if change.state is ChangeState.AWAITING_AUTHORIZATION:
                    moved = transition(
                        change, ChangeState.AUTHORIZED, reason="all approvals granted"
                    )
                    updated_change = self._changes.update(
                        user.tenant_id, moved, expected_version=change.version
                    )

        self._audit.record(
            user.audit_actor(),
            "approval.decided",
            change_id=change.change_id,
            revision=approval.revision,
            details={
                "approval_id": approval_id,
                "decision": decision,
                "required_role": approval.required_role.value,
                "option_hash": option_hash,
                "has_comment": bool(comment),
                "resulting_state": updated_change.state.value,
            },
        )
        return ApprovalDecisionPayload(approval=updated_approval, change=updated_change)
