"""Organizations: create one from the sign-in screen, then set up its people, clients and jobs.

Identity and organization always come from the signed-in admin's token; no request names a
tenant. Every sign-in email is unique across Accord (see AccountRef), so sign-in by email
finds exactly one person.
"""

import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt

from ..adapters.mockbiz_client import MockbizClientProtocol, NewWorkOrder, StockLine, WorkOrderDTO
from ..auth import CurrentUser
from ..container import DIRECTORY_TENANT, Container
from ..domain.clock import Clock
from ..domain.ids import IdFactory
from ..domain.models import AccountRef, Client, RateCard, Role, Tenant, User
from ..domain.money import Money
from ..errors import ConflictError, InvalidInputError, NotFoundError
from ..repositories.base import RecordExistsError
from ..seed import normalize_email
from ..seed.data import ACME, GLOBEX
from ..seed.starter import (
    PLANS,
    STARTER_STOCK,
    plan_agreement,
    starter_knowledge,
    starter_policy,
    starter_rate_cards,
)
from .audit_service import AuditService

_EMAIL = re.compile(r"^[^@\s/]+@[^@\s/]+\.[^@\s/]+$")
# A technician's calendar is open this far ahead, so any date Accord offers can be booked.
CALENDAR_DAYS = 60
# Plain names for the review topics a new organization starts with.
EXPERT_TOPICS: dict[str, str] = {
    "hvac.refrigerant": "Refrigerant swaps",
    "electrical.panel": "Electrical panels",
}
DEMO_TENANTS = frozenset({ACME, GLOBEX})


@dataclass(frozen=True)
class SampleRole:
    """One person in the ready-made team a new organization can start with."""

    handle: str
    name: str
    roles: tuple[Role, ...]
    approval_limit_minor: int | None = None
    expert: bool = False
    client_contact: bool = False


SAMPLE_CLIENT = "Sunrise Hotel"
SAMPLE_UNITS = 10
SAMPLE_TEAM: tuple[SampleRole, ...] = (
    SampleRole("yogesh", "Yogesh", (Role.WORKER,)),
    SampleRole("priya", "Priya Nair", (Role.OPS,)),
    SampleRole(
        "ibrahim",
        "Ibrahim",
        (Role.APPROVER, Role.SPECIALIST),
        approval_limit_minor=2_500_000,
        expert=True,
    ),
    SampleRole("arjun", "Arjun Rao", (Role.APPROVER,), approval_limit_minor=300_000),
    SampleRole("sunrise.fm", "Sunrise Hotel FM", (Role.CUSTOMER,), client_contact=True),
)


def sample_email(organization: Tenant, handle: str) -> str:
    """A made-up address for a sample person, unique to this organization.

    Built from the organization's name and the tail of its id, on the reserved `.test`
    domain, so it never belongs to a real mailbox and never clashes with another
    organization's sample team.
    """
    words = re.findall(r"[a-z0-9]+", organization.name.lower())
    slug = (words[0] if words else "team")[:20]
    code = re.sub(r"[^a-z0-9]", "", organization.tenant_id.lower())[-4:]
    return f"{handle}.{code}@{slug}.test"


class NewOrganization(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_name: str = Field(min_length=1, max_length=80)
    your_name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=120)


class NewPerson(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=120)
    roles: list[Role] = Field(min_length=1)
    # Approvers only: the most they may sign off, in paise.
    approval_limit_minor: StrictInt | None = Field(default=None, ge=100)
    # Experts only: which review topics they answer.
    expert_topics: list[str] = Field(default_factory=list)
    # Client contacts only: the client they sign off for.
    client_id: str | None = None


class PersonUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=1, max_length=80)
    roles: list[Role] | None = Field(default=None, min_length=1)
    approval_limit_minor: StrictInt | None = Field(default=None, ge=100)
    expert_topics: list[str] | None = None
    client_id: str | None = None
    active: bool | None = None


class NewClient(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80)
    plan: Literal["hvac", "electrical"] = "hvac"
    # How many units the HVAC plan covers (AC-01 … AC-NN).
    covered_units: StrictInt = Field(default=10, ge=1, le=50)


class NewJob(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_id: str
    technician_id: str
    visit_date: date
    notes: str | None = Field(default=None, max_length=280)


class SetupProgress(BaseModel):
    has_technician: bool
    has_approver: bool
    has_expert: bool
    has_client: bool
    has_client_contact: bool
    has_job: bool


class ExpertTopic(BaseModel):
    topic: str
    label: str


class OrgSummary(BaseModel):
    organization: Tenant
    # The shared demo company (it can be reset); organizations people create are not.
    demo: bool
    # Today by the server's clock, the earliest date a job can be booked for.
    today: date
    people: int
    clients: int
    jobs: int
    setup: SetupProgress
    expert_topics: list[ExpertTopic]
    # The ready-made team, once the admin has asked for it (empty otherwise).
    sample_people: list[User]


class PeoplePayload(BaseModel):
    people: list[User]


class ClientSummary(BaseModel):
    client: Client
    agreement_id: str | None
    plan: str
    covered_units: int
    contacts: list[str]


class ClientsPayload(BaseModel):
    clients: list[ClientSummary]


class JobRow(BaseModel):
    job: WorkOrderDTO
    client_name: str | None
    technician_name: str | None


class JobsPayload(BaseModel):
    jobs: list[JobRow]


class PriceListPayload(BaseModel):
    rate_cards: list[RateCard]


def _clean_email(raw: str) -> str:
    email = normalize_email(raw)
    if not _EMAIL.match(email):
        raise InvalidInputError(
            f"Invalid email {raw!r}",
            code="INVALID_EMAIL",
            user_message="That doesn't look like an email address.",
            next_action="Check it and try again.",
        )
    return email


class OrgService:
    def __init__(
        self,
        *,
        container: Container,
        mockbiz: MockbizClientProtocol,
        audit: AuditService,
        clock: Clock,
        ids: IdFactory,
    ) -> None:
        self._c = container
        self._mockbiz = mockbiz
        self._audit = audit
        self._clock = clock
        self._ids = ids

    # ── Organization ─────────────────────────────────────────────────────────

    def _require_free_email(self, email: str) -> None:
        if self._c.accounts.get(DIRECTORY_TENANT, email) is not None:
            raise ConflictError(
                "Email already registered",
                code="EMAIL_IN_USE",
                user_message="That email already has an account.",
                next_action="Sign in with it, or use a different email.",
            )

    def _reserve_email(self, email: str, tenant_id: str, user_id: str) -> None:
        try:
            self._c.accounts.put(
                DIRECTORY_TENANT,
                AccountRef(email=email, organization_id=tenant_id, user_id=user_id),
            )
        except RecordExistsError as exc:
            raise ConflictError(
                "Email already registered",
                code="EMAIL_IN_USE",
                user_message="That email already has an account.",
                next_action="Sign in with it, or use a different email.",
            ) from exc

    async def create_organization(self, payload: NewOrganization) -> User:
        """A new organization with its first admin, ready to add people, clients and jobs."""
        email = _clean_email(payload.email)
        self._require_free_email(email)
        tenant_id = self._ids.new("t")
        admin = User(
            user_id=self._ids.new("u"),
            tenant_id=tenant_id,
            display_name=payload.your_name.strip(),
            roles=[Role.ADMIN],
            languages=["en-IN"],
            specialist_domains=[],
            active=True,
            email=email,
        )
        self._c.policies.put(tenant_id, starter_policy(tenant_id))
        for card in starter_rate_cards():
            self._c.rate_cards.put(tenant_id, card)
        for item in starter_knowledge():
            self._c.knowledge.put(tenant_id, item)
        self._c.users.put(tenant_id, admin)
        await self._mockbiz.ensure_inventory(
            tenant_id,
            [StockLine(item_id=i, available=n, unit=u) for i, n, u in STARTER_STOCK],
        )
        self._c.tenant_profiles.put(
            tenant_id,
            Tenant(
                tenant_id=tenant_id,
                name=payload.organization_name.strip(),
                currency="INR",
                time_zone="Asia/Kolkata",
                active=True,
            ),
        )
        # Last: the account becomes reachable only once everything behind it exists.
        self._reserve_email(email, tenant_id, admin.user_id)
        self._audit.record(
            CurrentUser(user=admin).audit_actor(),
            "org.created",
            details={"tenant_id": tenant_id},
        )
        return admin

    def _organization(self, tenant_id: str) -> Tenant:
        tenant = self._c.tenant_profiles.get(tenant_id, tenant_id)
        if tenant is None:
            raise NotFoundError("Organization not found")
        return tenant

    def _expert_topics(self, tenant_id: str) -> list[str]:
        policies = sorted(self._c.policies.list(tenant_id), key=lambda p: p.version)
        return list(policies[-1].mandatory_review_topics) if policies else []

    async def summary(self, user: CurrentUser) -> OrgSummary:
        tenant_id = user.tenant_id
        people = [u for u in self._c.users.list(tenant_id) if u.active]
        clients = self._c.clients.list(tenant_id)
        jobs = await self._mockbiz.list_work_orders(tenant_id)

        def has(role: Role) -> bool:
            return any(role in p.roles for p in people)

        organization = self._organization(tenant_id)
        by_email = {p.email: p for p in people if p.email}
        sample_people = [
            person
            for role in SAMPLE_TEAM
            if (person := by_email.get(sample_email(organization, role.handle))) is not None
        ]
        return OrgSummary(
            organization=organization,
            demo=tenant_id in DEMO_TENANTS,
            today=self._clock.now().date(),
            people=len(people),
            clients=len(clients),
            jobs=len(jobs),
            setup=SetupProgress(
                has_technician=has(Role.WORKER),
                has_approver=has(Role.APPROVER),
                has_expert=has(Role.SPECIALIST),
                has_client=bool(clients),
                has_client_contact=has(Role.CUSTOMER),
                has_job=bool(jobs),
            ),
            expert_topics=[
                ExpertTopic(topic=t, label=EXPERT_TOPICS.get(t, t))
                for t in self._expert_topics(tenant_id)
            ],
            sample_people=sample_people,
        )

    async def add_sample_team(self, admin: CurrentUser) -> OrgSummary:
        """Fill a new organization with a ready team, a client and a job, to try Accord at once.

        Safe to run again: it adds only what is still missing, so a half-finished setup
        is completed rather than doubled.
        """
        tenant_id = admin.tenant_id
        if tenant_id in DEMO_TENANTS:
            raise InvalidInputError(
                "Sample team asked for in the demo company",
                code="DEMO_HAS_TEAM",
                user_message="The demo company already has its team.",
            )
        organization = self._organization(tenant_id)
        client = next((c for c in self._c.clients.list(tenant_id) if c.name == SAMPLE_CLIENT), None)
        if client is None:
            client = self.add_client(
                admin, NewClient(name=SAMPLE_CLIENT, plan="hvac", covered_units=SAMPLE_UNITS)
            ).client
        existing = {u.email: u for u in self._c.users.list(tenant_id) if u.email}
        topics = self._expert_topics(tenant_id)
        team: dict[str, User] = {}
        for role in SAMPLE_TEAM:
            email = sample_email(organization, role.handle)
            person = existing.get(email)
            if person is None:
                person = await self.add_person(
                    admin,
                    NewPerson(
                        display_name=role.name,
                        email=email,
                        roles=list(role.roles),
                        approval_limit_minor=role.approval_limit_minor,
                        expert_topics=topics if role.expert else [],
                        client_id=client.customer_id if role.client_contact else None,
                    ),
                )
            team[role.handle] = person
        technician = team[SAMPLE_TEAM[0].handle]
        jobs = await self._mockbiz.list_work_orders(tenant_id)
        if technician.active and not any(j.assigned_user_id == technician.user_id for j in jobs):
            await self.add_job(
                admin,
                NewJob(
                    client_id=client.customer_id,
                    technician_id=technician.user_id,
                    visit_date=self._clock.now().date(),
                    notes="Quarterly service",
                ),
            )
        self._audit.record(admin.audit_actor(), "org.sample_team_added", details={})
        return await self.summary(admin)

    # ── People ───────────────────────────────────────────────────────────────

    def list_people(self, user: CurrentUser) -> PeoplePayload:
        people = sorted(
            self._c.users.list(user.tenant_id),
            key=lambda u: (not u.active, u.display_name.lower()),
        )
        return PeoplePayload(people=people)

    def _checked(
        self,
        tenant_id: str,
        *,
        roles: list[Role],
        approval_limit_minor: int | None,
        expert_topics: list[str],
        client_id: str | None,
    ) -> tuple[list[Role], Money | None, list[str], str | None]:
        """The role details that go with these roles, or a plain reason they don't fit."""
        unique = list(dict.fromkeys(roles))

        def bad(message: str, code: str) -> InvalidInputError:
            return InvalidInputError(message, code=code, user_message=message)

        if Role.CUSTOMER in unique and len(unique) > 1:
            raise bad("A client contact can't also have a staff role.", "CLIENT_ROLE_ALONE")
        limit: Money | None = None
        if Role.APPROVER in unique:
            if approval_limit_minor is None:
                raise bad("Give the approver a spending limit.", "LIMIT_REQUIRED")
            limit = Money(amount_minor=approval_limit_minor, currency="INR")
        topics: list[str] = []
        if Role.SPECIALIST in unique:
            allowed = self._expert_topics(tenant_id)
            topics = list(dict.fromkeys(expert_topics))
            if not topics or any(t not in allowed for t in topics):
                raise bad("Pick what the expert answers questions about.", "TOPICS_REQUIRED")
        customer_id: str | None = None
        if Role.CUSTOMER in unique:
            if client_id is None or self._c.clients.get(tenant_id, client_id) is None:
                raise bad("Pick the client this person signs off for.", "CLIENT_REQUIRED")
            customer_id = client_id
        return unique, limit, topics, customer_id

    async def _open_calendar(
        self, tenant_id: str, user_id: str, through: date | None = None
    ) -> None:
        today = self._clock.now().date()
        last = max(today + timedelta(days=CALENDAR_DAYS), (through or today) + timedelta(days=14))
        days = [today + timedelta(days=n) for n in range((last - today).days + 1)]
        await self._mockbiz.ensure_schedule_slots(tenant_id, user_id, days)

    async def add_person(self, admin: CurrentUser, payload: NewPerson) -> User:
        tenant_id = admin.tenant_id
        email = _clean_email(payload.email)
        roles, limit, topics, customer_id = self._checked(
            tenant_id,
            roles=payload.roles,
            approval_limit_minor=payload.approval_limit_minor,
            expert_topics=payload.expert_topics,
            client_id=payload.client_id,
        )
        self._require_free_email(email)
        person = User(
            user_id=self._ids.new("u"),
            tenant_id=tenant_id,
            display_name=payload.display_name.strip(),
            roles=roles,
            languages=["en-IN"],
            specialist_domains=topics,
            approval_limit=limit,
            customer_id=customer_id,
            active=True,
            email=email,
        )
        if Role.WORKER in roles:
            await self._open_calendar(tenant_id, person.user_id)
        self._c.users.put(tenant_id, person)
        self._reserve_email(email, tenant_id, person.user_id)
        self._audit.record(
            admin.audit_actor(),
            "org.person_added",
            details={"user_id": person.user_id, "roles": [r.value for r in roles]},
        )
        return person

    async def update_person(self, admin: CurrentUser, user_id: str, payload: PersonUpdate) -> User:
        tenant_id = admin.tenant_id
        current = self._c.users.get(tenant_id, user_id)
        version = self._c.users.version(tenant_id, user_id)
        if current is None or version is None:
            raise NotFoundError(f"Person {user_id} not found")
        wanted_roles = payload.roles if payload.roles is not None else current.roles
        limit_minor = (
            payload.approval_limit_minor
            if payload.approval_limit_minor is not None
            else (current.approval_limit.amount_minor if current.approval_limit else None)
        )
        topics_in = (
            payload.expert_topics
            if payload.expert_topics is not None
            else current.specialist_domains
        )
        client_in = payload.client_id if payload.client_id is not None else current.customer_id
        active = payload.active if payload.active is not None else current.active
        if user_id == admin.user_id and (Role.ADMIN not in wanted_roles or not active):
            raise InvalidInputError(
                "Admin tried to remove their own access",
                code="KEEP_OWN_ADMIN",
                user_message="You can't remove your own admin access.",
                next_action="Ask another admin to do it.",
            )
        roles, limit, topics, customer_id = self._checked(
            tenant_id,
            roles=wanted_roles,
            approval_limit_minor=limit_minor,
            expert_topics=topics_in,
            client_id=client_in,
        )
        updated = current.model_copy(
            update={
                "display_name": (payload.display_name or current.display_name).strip(),
                "roles": roles,
                "approval_limit": limit,
                "specialist_domains": topics,
                "customer_id": customer_id,
                "active": active,
            }
        )
        if Role.WORKER in roles and active:
            await self._open_calendar(tenant_id, user_id)
        saved = self._c.users.update(tenant_id, updated, expected_version=version)
        self._audit.record(
            admin.audit_actor(),
            "org.person_updated",
            details={
                "user_id": user_id,
                "roles": [r.value for r in roles],
                "active": active,
            },
        )
        return saved

    # ── Clients ──────────────────────────────────────────────────────────────

    def list_clients(self, user: CurrentUser) -> ClientsPayload:
        tenant_id = user.tenant_id
        agreements = self._c.agreements.list(tenant_id)
        people = self._c.users.list(tenant_id)
        rows: list[ClientSummary] = []
        for client in sorted(self._c.clients.list(tenant_id), key=lambda c: c.name.lower()):
            agreement = next(
                (
                    a
                    for a in sorted(agreements, key=lambda a: a.agreement_id)
                    if a.customer_id == client.customer_id
                ),
                None,
            )
            version = (
                self._c.agreement_versions.get(
                    tenant_id, f"{agreement.agreement_id}:{agreement.current_version}"
                )
                if agreement is not None
                else None
            )
            plan = next(
                (
                    p.label
                    for p in PLANS.values()
                    if version is not None and p.rate_card_id == version.rate_card_id
                ),
                "",
            )
            rows.append(
                ClientSummary(
                    client=client,
                    agreement_id=agreement.agreement_id if agreement else None,
                    plan=plan,
                    covered_units=len(version.covered_assets) if version else 0,
                    contacts=sorted(
                        p.display_name
                        for p in people
                        if p.active and p.customer_id == client.customer_id
                    ),
                )
            )
        return ClientsPayload(clients=rows)

    def add_client(self, user: CurrentUser, payload: NewClient) -> ClientSummary:
        tenant_id = user.tenant_id
        plan = PLANS[payload.plan]
        client = Client(
            customer_id=self._ids.new("cust"),
            tenant_id=tenant_id,
            name=payload.name.strip(),
        )
        self._c.clients.put(tenant_id, client)
        number = len(self._c.agreements.list(tenant_id)) + 1
        while self._c.agreements.get(tenant_id, f"AGR-{number:03}") is not None:
            number += 1
        agreement, version = plan_agreement(
            plan,
            tenant_id=tenant_id,
            agreement_id=f"AGR-{number:03}",
            customer_id=client.customer_id,
            client_name=client.name,
            unit_count=payload.covered_units,
            effective_from=self._clock.now(),
        )
        self._c.agreement_versions.put(tenant_id, version)
        self._c.agreements.put(tenant_id, agreement)
        self._audit.record(
            user.audit_actor(),
            "org.client_added",
            details={"customer_id": client.customer_id, "agreement_id": agreement.agreement_id},
        )
        return ClientSummary(
            client=client,
            agreement_id=agreement.agreement_id,
            plan=plan.label,
            covered_units=len(version.covered_assets),
            contacts=[],
        )

    # ── Jobs ─────────────────────────────────────────────────────────────────

    async def list_jobs(self, user: CurrentUser) -> JobsPayload:
        tenant_id = user.tenant_id
        orders = await self._mockbiz.list_work_orders(tenant_id)
        names = {u.user_id: u.display_name for u in self._c.users.list(tenant_id)}
        clients = {c.customer_id: c.name for c in self._c.clients.list(tenant_id)}
        client_of = {a.agreement_id: a.customer_id for a in self._c.agreements.list(tenant_id)}
        rows = [
            JobRow(
                job=order,
                client_name=clients.get(client_of.get(order.agreement_id, "")),
                technician_name=names.get(order.assigned_user_id or ""),
            )
            for order in orders
        ]
        rows.sort(key=lambda r: (r.job.scheduled_date or date.max, r.job.job_id))
        return JobsPayload(jobs=rows)

    async def add_job(self, user: CurrentUser, payload: NewJob) -> JobRow:
        tenant_id = user.tenant_id
        client = self._c.clients.get(tenant_id, payload.client_id)
        if client is None:
            raise NotFoundError(f"Client {payload.client_id} not found")
        agreement = next(
            (
                a
                for a in sorted(self._c.agreements.list(tenant_id), key=lambda a: a.agreement_id)
                if a.customer_id == client.customer_id
            ),
            None,
        )
        if agreement is None:
            raise InvalidInputError(
                "Client has no agreement",
                code="NO_AGREEMENT",
                user_message="This client has no service plan yet.",
            )
        version = self._c.agreement_versions.get(
            tenant_id, f"{agreement.agreement_id}:{agreement.current_version}"
        )
        technician = self._c.users.get(tenant_id, payload.technician_id)
        if technician is None or not technician.active or Role.WORKER not in technician.roles:
            raise InvalidInputError(
                "Not an active technician",
                code="TECHNICIAN_REQUIRED",
                user_message="Pick one of your technicians for this job.",
            )
        if payload.visit_date < self._clock.now().date():
            raise InvalidInputError(
                "Visit date in the past",
                code="DATE_IN_PAST",
                user_message="Pick today or a later date for the visit.",
            )
        await self._open_calendar(tenant_id, technician.user_id, through=payload.visit_date)
        order = await self._book_job(
            tenant_id,
            NewWorkOrder(
                job_id="",
                agreement_id=agreement.agreement_id,
                asset_ids=[a.asset_id for a in version.covered_assets] if version else [],
                scheduled_date=payload.visit_date,
                assigned_user_id=technician.user_id,
                notes=payload.notes.strip() if payload.notes else None,
            ),
        )
        self._audit.record(
            user.audit_actor(),
            "org.job_created",
            details={"job_id": order.job_id, "technician": technician.user_id},
        )
        return JobRow(job=order, client_name=client.name, technician_name=technician.display_name)

    async def _book_job(self, tenant_id: str, draft: NewWorkOrder) -> WorkOrderDTO:
        """Number jobs WO-1001, WO-1002, … within the organization; skip numbers taken."""
        number = 1001 + len(await self._mockbiz.list_work_orders(tenant_id))
        for attempt in range(4):
            try:
                return await self._mockbiz.create_work_order(
                    tenant_id, draft.model_copy(update={"job_id": f"WO-{number + attempt}"})
                )
            except ConflictError:
                continue
        return await self._mockbiz.create_work_order(
            tenant_id, draft.model_copy(update={"job_id": f"WO-{self._ids.new('job')}"})
        )

    def price_list(self, user: CurrentUser) -> PriceListPayload:
        cards = sorted(self._c.rate_cards.list(user.tenant_id), key=lambda c: c.rate_card_id)
        return PriceListPayload(rate_cards=cards)
