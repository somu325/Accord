from dataclasses import dataclass

from .config import Settings
from .domain.models import (
    AccountRef,
    Agreement,
    AgreementVersion,
    ApprovalRequest,
    AuditEvent,
    Change,
    ChangeRevision,
    Client,
    ExecutionAction,
    KnowledgeItem,
    LedgerEntry,
    Option,
    Policy,
    RateCard,
    SpecialistCase,
    Tenant,
    User,
    VoiceSession,
)
from .repositories.base import Collection, MutableCollection, Storage
from .repositories.firestore.client import firestore_client
from .repositories.firestore.storage import FirestoreStorage
from .repositories.interfaces import (
    AccountRepo,
    AgreementRepo,
    AgreementVersionRepo,
    ApprovalRepo,
    AuditRepo,
    ChangeRepo,
    ClientRepo,
    ExecutionRepo,
    KnowledgeRepo,
    LedgerRepo,
    OptionRepo,
    PolicyRepo,
    RateCardRepo,
    ReviewRepo,
    RevisionRepo,
    TenantRepo,
    UserRepo,
    VoiceSessionRepo,
)
from .repositories.memory import MemoryStorage

# The sign-in directory (email -> organization and person) lives outside every organization.
DIRECTORY_TENANT = "_directory"


@dataclass(frozen=True)
class Container:
    storage: Storage
    agreements: AgreementRepo
    agreement_versions: AgreementVersionRepo
    rate_cards: RateCardRepo
    policies: PolicyRepo
    knowledge: KnowledgeRepo
    users: UserRepo
    tenant_profiles: TenantRepo
    changes: ChangeRepo
    change_revisions: RevisionRepo
    options: OptionRepo
    reviews: ReviewRepo
    approvals: ApprovalRepo
    execution_actions: ExecutionRepo
    ledger: LedgerRepo
    audit_events: AuditRepo
    voice_sessions: VoiceSessionRepo
    clients: ClientRepo
    # Keyed by normalized email under DIRECTORY_TENANT; see AccountRef.
    accounts: AccountRepo


def build_container(settings: Settings) -> Container:
    storage: Storage
    if settings.storage_backend == "firestore":
        storage = FirestoreStorage(firestore_client(settings))
    else:
        storage = MemoryStorage()
    return Container(
        storage=storage,
        agreements=MutableCollection(
            storage, "agreements", Agreement, lambda item: item.agreement_id
        ),
        agreement_versions=Collection(
            storage,
            "agreement_versions",
            AgreementVersion,
            lambda item: f"{item.agreement_id}:{item.version}",
        ),
        rate_cards=Collection(
            storage, "rate_cards", RateCard, lambda item: f"{item.rate_card_id}:{item.version}"
        ),
        policies=Collection(
            storage, "policies", Policy, lambda item: f"{item.tenant_id}:{item.version}"
        ),
        knowledge=MutableCollection(
            storage, "knowledge", KnowledgeItem, lambda item: item.knowledge_id
        ),
        users=MutableCollection(storage, "users", User, lambda item: item.user_id),
        tenant_profiles=MutableCollection(
            storage, "tenant_profiles", Tenant, lambda item: item.tenant_id
        ),
        changes=MutableCollection(storage, "changes", Change, lambda item: item.change_id),
        change_revisions=MutableCollection(
            storage,
            "change_revisions",
            ChangeRevision,
            lambda item: f"{item.change_id}:{item.revision}",
        ),
        options=Collection(storage, "options", Option, lambda item: item.option_id),
        reviews=MutableCollection(storage, "reviews", SpecialistCase, lambda item: item.case_id),
        approvals=MutableCollection(
            storage, "approvals", ApprovalRequest, lambda item: item.approval_id
        ),
        execution_actions=MutableCollection(
            storage, "execution_actions", ExecutionAction, lambda item: item.action_id
        ),
        ledger=MutableCollection(storage, "ledger", LedgerEntry, lambda item: item.change_id),
        audit_events=Collection(storage, "audit_events", AuditEvent, lambda item: item.event_id),
        voice_sessions=MutableCollection(
            storage, "voice_sessions", VoiceSession, lambda item: item.session_id
        ),
        clients=MutableCollection(storage, "clients", Client, lambda item: item.customer_id),
        accounts=MutableCollection(storage, "accounts", AccountRef, lambda item: item.email),
    )
