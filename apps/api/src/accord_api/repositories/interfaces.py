from typing import Protocol

from ..domain.models import (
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
from .base import AppendRepository, Repository


class AgreementRepo(Repository[Agreement], Protocol):
    pass


class AgreementVersionRepo(AppendRepository[AgreementVersion], Protocol):
    pass


class RateCardRepo(AppendRepository[RateCard], Protocol):
    pass


class PolicyRepo(AppendRepository[Policy], Protocol):
    pass


class KnowledgeRepo(Repository[KnowledgeItem], Protocol):
    pass


class UserRepo(Repository[User], Protocol):
    pass


class ClientRepo(Repository[Client], Protocol):
    pass


class AccountRepo(Repository[AccountRef], Protocol):
    pass


class TenantRepo(Repository[Tenant], Protocol):
    pass


class ChangeRepo(Repository[Change], Protocol):
    pass


class RevisionRepo(Repository[ChangeRevision], Protocol):
    pass


class OptionRepo(AppendRepository[Option], Protocol):
    pass


class ReviewRepo(Repository[SpecialistCase], Protocol):
    pass


class ApprovalRepo(Repository[ApprovalRequest], Protocol):
    pass


class ExecutionRepo(Repository[ExecutionAction], Protocol):
    pass


class LedgerRepo(Repository[LedgerEntry], Protocol):
    pass


class AuditRepo(AppendRepository[AuditEvent], Protocol):
    pass


class VoiceSessionRepo(Repository[VoiceSession], Protocol):
    pass
