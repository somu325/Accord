from __future__ import annotations

from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    NonNegativeInt,
    PositiveInt,
    model_validator,
)

from .money import Money
from .quantities import Quantity, Unit

CurrencyCode = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]


def to_utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


UtcDatetime = Annotated[AwareDatetime, AfterValidator(to_utc)]


class DomainModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class Role(StrEnum):
    WORKER = "worker"
    CUSTOMER = "customer"
    SPECIALIST = "specialist"
    APPROVER = "approver"
    OPS = "ops"
    ADMIN = "admin"


class AgreementStatus(StrEnum):
    ACTIVE = "active"
    SUPERSEDED = "superseded"


class ClauseKind(StrEnum):
    SCOPE = "scope"
    INCLUDED = "included"
    BILLABLE = "billable"
    SCHEDULE = "schedule"
    RESTRICTION = "restriction"
    APPROVAL = "approval"


class KnowledgeStatus(StrEnum):
    PUBLISHED = "published"
    REVOKED = "revoked"


class CompatibilityVerdict(StrEnum):
    COMPATIBLE = "compatible"
    REQUIRES_SPECIALIST = "requires_specialist"
    PROHIBITED = "prohibited"


class ChangeState(StrEnum):
    DRAFT = "draft"
    CLARIFICATION = "clarification"
    EVALUATED = "evaluated"
    SPECIALIST_REVIEW = "specialist_review"
    AWAITING_AUTHORIZATION = "awaiting_authorization"
    AUTHORIZED = "authorized"
    EXECUTING = "executing"
    PARTIALLY_FAILED = "partially_failed"
    FAILED = "failed"
    POSTED = "posted"
    COMPLETED = "completed"
    INVOICED = "invoiced"
    RECONCILED = "reconciled"
    EXPIRED = "expired"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class RevisionReason(StrEnum):
    INITIAL = "initial"
    CORRECTION = "correction"
    CLARIFICATION = "clarification"
    SPECIALIST_MORE_INFO = "specialist_more_info"


class SlotStatus(StrEnum):
    UNSET = "unset"
    PROPOSED = "proposed"
    CONFIRMED = "confirmed"


class SlotSource(StrEnum):
    VOICE = "voice"
    MANUAL = "manual"
    SYSTEM = "system"


class ChangeType(StrEnum):
    ADDITION = "addition"
    REDUCTION = "reduction"
    SUBSTITUTION = "substitution"
    SCHEDULE = "schedule"
    ENTITLEMENT = "entitlement"
    UNEXPECTED = "unexpected"
    COMMERCIAL_EXCEPTION = "commercial_exception"


class ClassificationVerdict(StrEnum):
    INCLUDED = "included"
    BILLABLE = "billable"
    UNCERTAIN = "uncertain"
    PROHIBITED = "prohibited"


class OptionKind(StrEnum):
    STATUS_QUO = "status_quo"
    STANDARD = "standard"
    EXPEDITED = "expedited"
    SUBSTITUTION = "substitution"
    ALTERNATIVE = "alternative"


class Feasibility(StrEnum):
    FEASIBLE = "feasible"
    INFEASIBLE = "infeasible"
    UNKNOWN = "unknown"


class SpecialistStatus(StrEnum):
    OPEN = "open"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    MORE_INFO = "more_info"
    INVALIDATED = "invalidated"


class ApprovalRole(StrEnum):
    CUSTOMER = "customer"
    APPROVER = "approver"


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CLARIFICATION_REQUESTED = "clarification_requested"
    EXPIRED = "expired"
    INVALIDATED = "invalidated"


class ExecutionType(StrEnum):
    UPDATE_WORK_ORDER = "update_work_order"
    RESERVE_INVENTORY = "reserve_inventory"
    RESERVE_SCHEDULE = "reserve_schedule"
    CREATE_BILLING_ITEM = "create_billing_item"


class ExecutionStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    UNKNOWN = "unknown"


class ReconciliationState(StrEnum):
    OPEN = "open"
    MATCHED = "matched"
    DISCREPANCY = "discrepancy"


class VoiceSessionStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


class VoiceSessionMode(StrEnum):
    # A worker talking through a change on one job.
    JOB = "job"
    # Anyone asking what needs them; read-only tools, never decides.
    BRIEFING = "briefing"


class Tenant(DomainModel):
    tenant_id: str
    name: str
    currency: CurrencyCode
    time_zone: str
    active: bool


class User(DomainModel):
    user_id: str
    tenant_id: str
    display_name: str
    roles: list[Role]
    languages: list[str]
    specialist_domains: list[str]
    approval_limit: Money | None = None
    customer_id: str | None = None
    active: bool
    # Work email, used only to find the account at sign-in.
    email: str | None = None


class Client(DomainModel):
    """A customer an organization serves; its agreement and sign-off people carry customer_id."""

    customer_id: str
    tenant_id: str
    name: str


class AccountRef(DomainModel):
    """The one global index: which organization and person a sign-in email belongs to.

    Stored outside every organization (see DIRECTORY_TENANT) so sign-in can find the account
    before anyone is authenticated. It holds no other personal data.
    """

    email: str
    # Named apart from tenant_id: this record lives in the directory, not in that organization.
    organization_id: str
    user_id: str


class Agreement(DomainModel):
    agreement_id: str
    tenant_id: str
    customer_id: str
    title: str
    current_version: PositiveInt


class Clause(DomainModel):
    clause_id: str
    kind: ClauseKind
    text: str
    structured: dict[str, JsonValue]


class Asset(DomainModel):
    asset_id: str
    kind: str
    label: str
    attributes: dict[str, JsonValue]


class AgreementVersion(DomainModel):
    agreement_id: str
    version: PositiveInt
    effective_from: UtcDatetime
    effective_to: UtcDatetime | None = None
    currency: CurrencyCode
    time_zone: str
    clauses: list[Clause]
    covered_assets: list[Asset]
    rate_card_id: str
    rate_card_version: PositiveInt
    status: AgreementStatus


class RateLine(DomainModel):
    code: str
    description: str
    unit: Unit
    price: Money
    labour_hours_per_unit: NonNegativeInt
    expedite_eligible: bool


class RateCard(DomainModel):
    rate_card_id: str
    version: PositiveInt
    currency: CurrencyCode
    lines: list[RateLine]


class Policy(DomainModel):
    tenant_id: str
    version: PositiveInt
    customer_approval_required_for_billable: bool
    business_approval_threshold: Money
    expedite_surcharge_bp: NonNegativeInt
    standard_lead_time_business_days: NonNegativeInt
    approval_ttl_hours: PositiveInt
    mandatory_review_topics: list[str]


class KnowledgeItem(DomainModel):
    knowledge_id: str
    topic: str
    statement: str
    structured: dict[str, JsonValue]
    author: str
    version: PositiveInt
    applies_to: dict[str, JsonValue]
    effective_from: UtcDatetime
    limitations: list[str]
    status: KnowledgeStatus


class CompatibilityRule(DomainModel):
    from_item: str
    to_item: str
    verdict: CompatibilityVerdict
    knowledge_id: str


class Change(DomainModel):
    change_id: str
    tenant_id: str
    agreement_id: str
    agreement_version: PositiveInt
    job_id: str
    state: ChangeState
    current_revision: PositiveInt
    selected_option_id: str | None = None
    created_by: str
    created_at: UtcDatetime
    amends_change_id: str | None = None
    version: PositiveInt


class Slot[T](DomainModel):
    value: T | None = None
    status: SlotStatus = SlotStatus.UNSET
    source: SlotSource = SlotSource.SYSTEM

    @model_validator(mode="after")
    def validate_status(self) -> Slot[T]:
        if (self.value is None) != (self.status is SlotStatus.UNSET):
            raise ValueError("Only an unset slot can have a null value")
        return self


class ChangeItem(DomainModel):
    rate_code: str | None = None
    description: str
    quantity: Quantity
    asset_ids: list[str]


class Substitution(DomainModel):
    from_item: str
    to_item: str


type SlotName = Literal["change_type", "items", "requested_date", "substitution", "notes"]
SLOT_NAMES: tuple[SlotName, ...] = (
    "change_type",
    "items",
    "requested_date",
    "substitution",
    "notes",
)


class ChangeSlots(DomainModel):
    change_type: Slot[ChangeType] = Field(default_factory=Slot[ChangeType])
    items: Slot[list[ChangeItem]] = Field(default_factory=Slot[list[ChangeItem]])
    requested_date: Slot[date] = Field(default_factory=Slot[date])
    substitution: Slot[Substitution] = Field(default_factory=Slot[Substitution])
    notes: Slot[str] = Field(default_factory=Slot[str])

    def missing_required_slots(self) -> list[SlotName]:
        kind = self.change_type.value
        if kind is None:
            return ["change_type"]
        if kind in (ChangeType.ADDITION, ChangeType.REDUCTION) and not self.items.value:
            return ["items"]
        if kind is ChangeType.SCHEDULE and self.requested_date.value is None:
            return ["requested_date"]
        if kind is ChangeType.SUBSTITUTION and self.substitution.value is None:
            return ["substitution"]
        return []

    def with_slot(self, name: SlotName, value: object, source: SlotSource) -> ChangeSlots:
        slots = self.model_dump()
        slots[name] = {"value": value, "status": SlotStatus.PROPOSED, "source": source}
        return ChangeSlots.model_validate(slots)

    def confirm_all(self) -> ChangeSlots:
        slots = self.model_dump()
        for name in SLOT_NAMES:
            if slots[name]["status"] == SlotStatus.PROPOSED:
                slots[name]["status"] = SlotStatus.CONFIRMED
        return ChangeSlots.model_validate(slots)


class Issue(DomainModel):
    code: str
    message: str
    slot: SlotName | None = None


class ClauseCitation(DomainModel):
    agreement_id: str
    version: PositiveInt
    clause_id: str


class Classification(DomainModel):
    verdict: ClassificationVerdict
    reasons: list[str]
    citations: list[ClauseCitation]


class ChangeRevision(DomainModel):
    revision: PositiveInt
    change_id: str
    base_revision: PositiveInt | None = None
    slots: ChangeSlots
    classification: Classification | None = None
    issues: list[Issue]
    created_by: str
    created_at: UtcDatetime
    reason: RevisionReason


class OptionLine(DomainModel):
    code: str
    description: str
    quantity: Quantity
    unit_price: Money
    amount: Money


class Option(DomainModel):
    option_id: str
    change_id: str
    revision: PositiveInt
    kind: OptionKind
    lines: list[OptionLine]
    total: Money
    labour_minutes: NonNegativeInt
    scheduled_date: date | None = None
    feasibility: Feasibility
    assumptions: list[str]
    missing: list[str]
    requires_specialist: bool
    option_hash: str


class SpecialistDecision(DomainModel):
    recommendation: str
    conditions: list[str]
    evidence_refs: list[str]
    decided_by: str
    decided_at: UtcDatetime


class SpecialistCase(DomainModel):
    case_id: str
    change_id: str
    revision: PositiveInt
    topic: str
    question: str
    evidence: list[str]
    clause_refs: list[ClauseCitation]
    options_ref: list[str]
    missing_facts: list[str]
    assigned_domain: str
    assigned_to: str | None = None
    status: SpecialistStatus
    decision: SpecialistDecision | None = None
    version: PositiveInt


class ApprovalRequest(DomainModel):
    approval_id: str
    change_id: str
    revision: PositiveInt
    option_id: str
    option_hash: str
    required_role: ApprovalRole
    status: ApprovalStatus
    decided_by: str | None = None
    decided_at: UtcDatetime | None = None
    expires_at: UtcDatetime
    version: PositiveInt


class ExecutionAction(DomainModel):
    action_id: str
    change_id: str
    revision: PositiveInt
    step: NonNegativeInt
    type: ExecutionType
    idempotency_key: str
    request: dict[str, JsonValue]
    status: ExecutionStatus
    external_id: str | None = None
    result: dict[str, JsonValue] | None = None
    error: dict[str, JsonValue] | None = None
    attempts: NonNegativeInt
    latency_ms: NonNegativeInt | None = None


class Discrepancy(DomainModel):
    code: str
    detail: str


class LedgerEntry(DomainModel):
    change_id: str
    approved_amount: Money
    completed: bool
    invoiced_amount: Money | None = None
    paid_amount: Money | None = None
    discrepancies: list[Discrepancy]
    reconciliation_state: ReconciliationState


class AuditEvent(DomainModel):
    event_id: str
    tenant_id: str
    actor_id: str
    actor_role: Role
    event_type: str
    change_id: str | None = None
    revision: PositiveInt | None = None
    correlation_id: str
    at: UtcDatetime
    details: dict[str, JsonValue]
    latency_ms: NonNegativeInt | None = None


class VoiceMetric(DomainModel):
    turn: PositiveInt
    first_audio_ms: NonNegativeInt | None = None
    tool_ms: NonNegativeInt | None = None


class VoiceTurn(DomainModel):
    role: Literal["user", "assistant"]
    text: str
    at: UtcDatetime


class VoiceSession(DomainModel):
    session_id: str
    tenant_id: str
    user_id: str
    job_id: str | None
    consent_at: UtcDatetime
    language_pref: str
    status: VoiceSessionStatus
    ticket_hash: str
    ticket_expires_at: UtcDatetime
    metrics: list[VoiceMetric]
    mode: VoiceSessionMode = VoiceSessionMode.JOB
    turns: list[VoiceTurn] = Field(default_factory=list)
    change_ids: list[str] = Field(default_factory=list)
