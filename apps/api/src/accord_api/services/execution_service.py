from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from pydantic import BaseModel, JsonValue

from ..adapters.mockbiz_client import (
    MockbizClientProtocol,
    MutationOutcome,
    WorkOrderDTO,
    _extract_external_id,
)
from ..auth import CurrentUser
from ..domain.clock import Clock
from ..domain.entitlement import classify
from ..domain.escalation import review_requirement
from ..domain.execution_plan import build_plan
from ..domain.ids import IdFactory
from ..domain.models import (
    ApprovalStatus,
    Change,
    ChangeState,
    ExecutionAction,
    ExecutionStatus,
    ExecutionType,
    OptionKind,
    Role,
    SpecialistStatus,
)
from ..domain.policy import required_approvals
from ..domain.pricing import (
    InventoryStockInput,
    ScheduleSlotInput,
    inventory_feasibility,
    required_materials_for_slots,
    schedule_feasibility,
)
from ..domain.state_machine import transition
from ..errors import (
    ConflictError,
    NotFoundError,
    PartialFailureError,
    PermissionDeniedError,
    UnavailableError,
)
from ..repositories.base import StaleVersionError
from ..repositories.interfaces import (
    AgreementRepo,
    AgreementVersionRepo,
    ApprovalRepo,
    ChangeRepo,
    ExecutionRepo,
    KnowledgeRepo,
    OptionRepo,
    PolicyRepo,
    RateCardRepo,
    ReviewRepo,
    RevisionRepo,
)
from .approval_service import ApprovalService
from .audit_service import AuditService
from .job_service import JobService

MAX_RETRY_ATTEMPTS = 2


class ExecutionResultPayload(BaseModel):
    change: Change
    actions: list[ExecutionAction]
    verified_work_order: WorkOrderDTO | None = None
    external_ids: dict[str, str]


class ExecutionService:
    def __init__(
        self,
        *,
        changes: ChangeRepo,
        revisions: RevisionRepo,
        options: OptionRepo,
        reviews: ReviewRepo,
        approvals: ApprovalRepo,
        execution_actions: ExecutionRepo,
        agreements: AgreementRepo,
        agreement_versions: AgreementVersionRepo,
        rate_cards: RateCardRepo,
        policies: PolicyRepo,
        knowledge: KnowledgeRepo,
        mockbiz: MockbizClientProtocol,
        jobs: JobService,
        approval_service: ApprovalService,
        audit: AuditService,
        clock: Clock,
        ids: IdFactory,
    ) -> None:
        self._changes = changes
        self._revisions = revisions
        self._options = options
        self._reviews = reviews
        self._approvals = approvals
        self._actions = execution_actions
        self._agreements = agreements
        self._agreement_versions = agreement_versions
        self._rate_cards = rate_cards
        self._policies = policies
        self._knowledge = knowledge
        self._mockbiz = mockbiz
        self._jobs = jobs
        self._approval_service = approval_service
        self._audit = audit
        self._clock = clock
        self._ids = ids

    async def _dispatch_action(self, tenant_id: str, action: ExecutionAction) -> MutationOutcome:
        req = action.request
        if action.type is ExecutionType.RESERVE_INVENTORY:
            return await self._mockbiz.reserve_inventory(
                tenant_id,
                sku=str(req["sku"]),
                quantity=int(str(req["quantity"])),
                work_order_id=str(req["work_order_id"]),
                idempotency_key=action.idempotency_key,
            )
        if action.type is ExecutionType.RESERVE_SCHEDULE:
            return await self._mockbiz.reserve_schedule(
                tenant_id,
                user_id=str(req["user_id"]),
                scheduled_date=str(req["date"]),
                minutes=int(str(req["minutes"])),
                work_order_id=str(req["work_order_id"]),
                idempotency_key=action.idempotency_key,
            )
        if action.type is ExecutionType.UPDATE_WORK_ORDER:
            raw_changes = req["changes"]
            changes_dict = raw_changes if isinstance(raw_changes, dict) else {}
            return await self._mockbiz.patch_work_order(
                tenant_id,
                job_id=str(req["job_id"]),
                expected_version=int(str(req["expected_version"])),
                changes=changes_dict,
                idempotency_key=action.idempotency_key,
            )
        if action.type is ExecutionType.CREATE_BILLING_ITEM:
            raw_lines = req["lines"]
            raw_total = req["total"]
            lines_list = raw_lines if isinstance(raw_lines, list) else []
            total_dict = raw_total if isinstance(raw_total, dict) else {}
            return await self._mockbiz.create_billing_item(
                tenant_id,
                work_order_id=str(req["work_order_id"]),
                lines=lines_list,
                total=total_dict,
                change_id=str(req["change_id"]),
                idempotency_key=action.idempotency_key,
            )
        raise UnavailableError(f"Unsupported action type {action.type}")

    async def _run_action_with_recovery(
        self, tenant_id: str, action: ExecutionAction
    ) -> ExecutionAction:
        current = action
        ver = self._actions.version(tenant_id, current.action_id) or 1

        for attempt_idx in range(MAX_RETRY_ATTEMPTS + 1):
            current = self._actions.update(
                tenant_id,
                current.model_copy(
                    update={
                        "status": ExecutionStatus.SENT,
                        "attempts": current.attempts + 1,
                    }
                ),
                expected_version=ver,
            )
            ver += 1

            outcome = await self._dispatch_action(tenant_id, current)
            if outcome.ok:
                return self._actions.update(
                    tenant_id,
                    current.model_copy(
                        update={
                            "status": ExecutionStatus.SUCCEEDED,
                            "external_id": outcome.external_id,
                            "result": outcome.payload,
                            "error": None,
                            "latency_ms": outcome.latency_ms,
                        }
                    ),
                    expected_version=ver,
                )

            if outcome.unknown:
                recovered = await self._mockbiz.get_action(tenant_id, current.idempotency_key)
                if recovered is not None:
                    return self._actions.update(
                        tenant_id,
                        current.model_copy(
                            update={
                                "status": ExecutionStatus.SUCCEEDED,
                                "external_id": _extract_external_id(recovered),
                                "result": recovered,
                                "error": None,
                                "latency_ms": outcome.latency_ms,
                            }
                        ),
                        expected_version=ver,
                    )

            err_payload: dict[str, JsonValue] = {
                "code": outcome.error_code or "EXECUTION_ERROR",
                "message": outcome.error_message or "External call failed",
                "status_code": outcome.status_code,
            }
            if outcome.retryable and attempt_idx < MAX_RETRY_ATTEMPTS:
                continue

            final_status = ExecutionStatus.UNKNOWN if outcome.unknown else ExecutionStatus.FAILED
            return self._actions.update(
                tenant_id,
                current.model_copy(
                    update={
                        "status": final_status,
                        "error": err_payload,
                        "latency_ms": outcome.latency_ms,
                    }
                ),
                expected_version=ver,
            )
        return current

    async def _finalize_journal(
        self,
        *,
        user: CurrentUser,
        executing_change: Change,
        actions: list[ExecutionAction],
        initial_wo_version: int | None,
        audit_event_type: str,
    ) -> ExecutionResultPayload:
        succeeded = [a for a in actions if a.status is ExecutionStatus.SUCCEEDED]
        all_ok = len(succeeded) == len(actions)
        verified_wo: WorkOrderDTO | None = None

        if all_ok and any(a.type is ExecutionType.UPDATE_WORK_ORDER for a in actions):
            wo = await self._mockbiz.get_work_order(user.tenant_id, executing_change.job_id)
            version_ok = initial_wo_version is None or wo.version > initial_wo_version
            linked_ok = wo.linked_change_id == executing_change.change_id
            if version_ok and linked_ok:
                verified_wo = wo
            else:
                all_ok = False

        if all_ok:
            target_state = ChangeState.POSTED
        elif succeeded:
            target_state = ChangeState.PARTIALLY_FAILED
        else:
            target_state = ChangeState.FAILED

        moved = transition(
            executing_change, target_state, reason=f"execution outcome: {target_state.value}"
        )
        stored_change = self._changes.update(
            user.tenant_id, moved, expected_version=executing_change.version
        )
        external_ids = {a.type.value: a.external_id for a in actions if a.external_id is not None}
        payload = ExecutionResultPayload(
            change=stored_change,
            actions=actions,
            verified_work_order=verified_wo,
            external_ids=external_ids,
        )

        self._audit.record(
            user.audit_actor(),
            audit_event_type,
            change_id=stored_change.change_id,
            revision=stored_change.current_revision,
            details={
                "state": stored_change.state.value,
                "total_actions": len(actions),
                "succeeded_actions": len(succeeded),
                "external_ids": dict(external_ids),
            },
        )

        if target_state is ChangeState.PARTIALLY_FAILED:
            raise PartialFailureError(
                data=payload.model_dump(mode="json"),
                code="EXECUTION_PARTIALLY_FAILED",
                user_message="Some external writes succeeded while others failed or are unknown.",
                next_action="Ops should review the action journal and resume execution.",
            )
        if target_state is ChangeState.FAILED:
            raise UnavailableError(
                "All execution actions failed",
                code="EXECUTION_FAILED",
                user_message="Execution failed and nothing was posted.",
                next_action="Inspect the error details and retry when dependencies recover.",
                data=payload.model_dump(mode="json"),
            )
        return payload

    async def execute_change(
        self,
        user: CurrentUser,
        *,
        change_id: str,
        revision: int,
        option_id: str,
    ) -> ExecutionResultPayload:
        change = self._changes.get(user.tenant_id, change_id)
        if change is None:
            raise NotFoundError(f"Change {change_id} not found")
        if user.has_role(Role.WORKER) and not (
            user.has_role(Role.OPS) or user.has_role(Role.ADMIN)
        ):
            await self._jobs.get_job(user, change.job_id)

        # Idempotent read if already posted for the exact same revision & option
        if (
            change.state is ChangeState.POSTED
            and change.current_revision == revision
            and change.selected_option_id == option_id
        ):
            existing_actions = sorted(
                self._actions.list(
                    user.tenant_id, filters={"change_id": change_id, "revision": revision}
                ),
                key=lambda a: a.step,
            )
            wo = await self._mockbiz.get_work_order(user.tenant_id, change.job_id)
            return ExecutionResultPayload(
                change=change,
                actions=existing_actions,
                verified_work_order=wo,
                external_ids={
                    a.type.value: a.external_id
                    for a in existing_actions
                    if a.external_id is not None
                },
            )

        # Check approval expiry strictly before anything else
        checked_change, _ = self._approval_service.expire_change_approvals_if_needed(
            user.tenant_id, change_id, user
        )
        if checked_change is not None:
            change = checked_change

        if revision != change.current_revision:
            raise StaleVersionError(
                f"Revision mismatch for {change_id}: "
                f"expected {change.current_revision}, got {revision}"
            )
        if change.state is ChangeState.EXPIRED:
            raise ConflictError(
                "Approvals expired",
                code="APPROVAL_EXPIRED",
                user_message="Approvals for this change have expired.",
                next_action="Create a new revision and obtain fresh approvals.",
            )
        if change.state is not ChangeState.AUTHORIZED:
            self._audit.record(
                user.audit_actor(),
                "access.denied",
                change_id=change_id,
                revision=revision,
                details={"reason": "change_not_authorized", "state": change.state.value},
            )
            raise PermissionDeniedError(
                f"Change {change_id} is in state {change.state}, not authorized",
                code="NOT_AUTHORIZED",
                user_message="Change must be authorized before execution.",
                next_action="Complete mandatory reviews and approvals first.",
            )
        if change.selected_option_id != option_id:
            raise ConflictError(
                "Selected option mismatch",
                code="OPTION_MISMATCH",
                user_message="Execution option does not match the confirmed selected option.",
                next_action="Reload the change and execute the authorized option.",
            )

        option = self._options.get(user.tenant_id, option_id)
        rev = self._revisions.get(user.tenant_id, f"{change_id}:{revision}")
        if option is None or rev is None:
            raise NotFoundError("Change revision or option missing")

        # --- Re-validate ALL preconditions immediately before writes ---
        agreement = self._agreements.get(user.tenant_id, change.agreement_id)
        if agreement is None or agreement.current_version != change.agreement_version:
            raise ConflictError(
                "Agreement version changed",
                code="AGREEMENT_CHANGED",
                user_message="The underlying agreement version has changed since evaluation.",
                next_action="Create a new revision to re-evaluate against the latest agreement.",
            )
        agr_ver = self._agreement_versions.get(
            user.tenant_id, f"{change.agreement_id}:{change.agreement_version}"
        )
        if agr_ver is None:
            raise NotFoundError("Agreement version missing")
        rate_card = self._rate_cards.get(
            user.tenant_id, f"{agr_ver.rate_card_id}:{agr_ver.rate_card_version}"
        )
        if rate_card is None:
            raise NotFoundError("Rate card missing")
        policies = self._policies.list(user.tenant_id)
        if not policies:
            raise NotFoundError("Policy missing")
        policy = max(policies, key=lambda p: p.version)

        classification = rev.classification or classify(rev.slots, agr_ver, rate_card)
        rev_req = review_requirement(
            classification=classification,
            slots=rev.slots,
            agreement_version=agr_ver,
            assets=agr_ver.covered_assets,
            knowledge=self._knowledge.list(user.tenant_id),
            policy=policy,
        )
        if option.requires_specialist and rev_req.mandatory:
            cases = [
                c
                for c in self._reviews.list(user.tenant_id, filters={"change_id": change_id})
                if c.revision == revision
            ]
            if not any(c.status is SpecialistStatus.ACCEPTED for c in cases):
                raise ConflictError(
                    "Mandatory review not accepted",
                    code="REVIEW_REQUIRED",
                    user_message="Mandatory specialist review is not accepted for this revision.",
                    next_action="Obtain specialist acceptance before executing.",
                )

        needed_roles = required_approvals(option, classification, policy, rev.slots)
        if needed_roles:
            now: datetime = self._clock.now()
            current_approvals = [
                a
                for a in self._approvals.list(user.tenant_id, filters={"change_id": change_id})
                if a.revision == revision and a.option_id == option.option_id
            ]
            approved_roles = {
                a.required_role
                for a in current_approvals
                if a.status is ApprovalStatus.APPROVED
                and a.option_hash == option.option_hash
                and now < a.expires_at
            }
            if not set(needed_roles).issubset(approved_roles):
                raise ConflictError(
                    "Required approvals missing or stale",
                    code="APPROVAL_STALE",
                    user_message="Required approvals are missing, expired, or stale.",
                    next_action="Re-request approvals for the current option.",
                )

        # Fresh reads from mockbiz to re-validate stock & schedule before any write!
        work_order = await self._mockbiz.get_work_order(user.tenant_id, change.job_id)
        inv_items = await self._mockbiz.list_inventory(user.tenant_id)
        sched_items = await self._mockbiz.list_schedule_slots(
            user.tenant_id, user_id=work_order.assigned_user_id
        )

        if option.kind is not OptionKind.STATUS_QUO:
            mat_reqs = required_materials_for_slots(rev.slots)
            inv_check = inventory_feasibility(
                mat_reqs,
                [
                    InventoryStockInput(item_id=i.item_id, available=i.available, unit=i.unit)
                    for i in inv_items
                ],
            )
            if inv_check.feasibility.value != "feasible":
                raise ConflictError(
                    "Inventory no longer available",
                    code="PRECONDITION_INVENTORY_FAILED",
                    user_message="Required inventory is no longer available in stock.",
                    next_action="Revise the change or replenish inventory before executing.",
                )

            today = self._clock.now().astimezone(ZoneInfo(agr_ver.time_zone)).date()
            sched_check = schedule_feasibility(
                option.scheduled_date,
                option.labour_minutes,
                [
                    ScheduleSlotInput(
                        slot_id=s.slot_id,
                        starts_at=s.starts_at,
                        capacity_minutes=s.capacity_minutes,
                        assigned_user_id=s.assigned_user_id,
                    )
                    for s in sched_items
                ],
                time_zone=agr_ver.time_zone,
                today=today,
                policy=policy,
                assigned_user_id=work_order.assigned_user_id,
            )
            if sched_check.feasibility.value != "feasible":
                raise ConflictError(
                    "Schedule slot no longer available",
                    code="PRECONDITION_SCHEDULE_FAILED",
                    user_message="The scheduled technician slot is no longer available.",
                    next_action="Choose another date and re-evaluate.",
                )

        # CAS transition AUTHORIZED -> EXECUTING (blocks concurrent executions)
        executing_change = self._changes.update(
            user.tenant_id,
            transition(change, ChangeState.EXECUTING, reason="execute authorized change"),
            expected_version=change.version,
        )

        # Build plan and persist journal entries in PENDING state BEFORE sending any write
        planned = build_plan(
            change=executing_change,
            revision=rev,
            option=option,
            work_order_version=work_order.version,
            assigned_user_id=work_order.assigned_user_id,
            schedule_slots=[
                ScheduleSlotInput(
                    slot_id=s.slot_id,
                    starts_at=s.starts_at,
                    capacity_minutes=s.capacity_minutes,
                    assigned_user_id=s.assigned_user_id,
                )
                for s in sched_items
            ],
            time_zone=agr_ver.time_zone,
        )
        journal: list[ExecutionAction] = []
        for item in planned:
            action = self._actions.put(
                user.tenant_id,
                ExecutionAction(
                    action_id=self._ids.new("act"),
                    change_id=change_id,
                    revision=revision,
                    step=item.step,
                    type=item.type,
                    idempotency_key=item.idempotency_key,
                    request=item.request,
                    status=ExecutionStatus.PENDING,
                    external_id=None,
                    result=None,
                    error=None,
                    attempts=0,
                    latency_ms=None,
                ),
            )
            journal.append(action)

        # Execute each action in order
        final_actions: list[ExecutionAction] = []
        for action in journal:
            done = await self._run_action_with_recovery(user.tenant_id, action)
            final_actions.append(done)

        return await self._finalize_journal(
            user=user,
            executing_change=executing_change,
            actions=final_actions,
            initial_wo_version=work_order.version,
            audit_event_type="change.executed",
        )

    async def resume_change(self, user: CurrentUser, *, change_id: str) -> ExecutionResultPayload:
        change = self._changes.get(user.tenant_id, change_id)
        if change is None:
            raise NotFoundError(f"Change {change_id} not found")
        if change.state not in {ChangeState.PARTIALLY_FAILED, ChangeState.FAILED}:
            raise ConflictError(
                f"Cannot resume change in state {change.state}",
                code="INVALID_STATE",
                user_message="Only failed or partially failed changes can be resumed.",
                next_action="Check the current change status.",
            )

        executing_change = self._changes.update(
            user.tenant_id,
            transition(change, ChangeState.EXECUTING, reason="ops resumed execution"),
            expected_version=change.version,
        )

        actions = sorted(
            self._actions.list(
                user.tenant_id,
                filters={"change_id": change_id, "revision": change.current_revision},
            ),
            key=lambda a: a.step,
        )
        updated_actions: list[ExecutionAction] = []
        for action in actions:
            if action.status is ExecutionStatus.SUCCEEDED:
                updated_actions.append(action)
            else:
                done = await self._run_action_with_recovery(user.tenant_id, action)
                updated_actions.append(done)

        return await self._finalize_journal(
            user=user,
            executing_change=executing_change,
            actions=updated_actions,
            initial_wo_version=None,
            audit_event_type="change.resumed",
        )
