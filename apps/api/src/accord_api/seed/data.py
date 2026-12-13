from datetime import UTC, datetime

from pydantic import JsonValue

from ..domain.models import (
    Agreement,
    AgreementStatus,
    AgreementVersion,
    Asset,
    Clause,
    ClauseKind,
    Client,
    CompatibilityRule,
    CompatibilityVerdict,
    KnowledgeItem,
    KnowledgeStatus,
    Policy,
    RateCard,
    RateLine,
    Role,
    Tenant,
    User,
)
from ..domain.money import Money
from ..domain.quantities import Unit

ACME = "t_acme"
GLOBEX = "t_globex"
TIME_ZONE = "Asia/Kolkata"
EFFECTIVE_FROM = datetime(2026, 12, 1, tzinfo=UTC)


def inr(amount_minor: int) -> Money:
    return Money(amount_minor=amount_minor, currency="INR")


def tenants() -> tuple[Tenant, ...]:
    return (
        Tenant(
            tenant_id=ACME,
            name="Acme Field Services",
            currency="INR",
            time_zone=TIME_ZONE,
            active=True,
        ),
        Tenant(
            tenant_id=GLOBEX,
            name="Globex Facilities",
            currency="INR",
            time_zone=TIME_ZONE,
            active=True,
        ),
    )


def _user(
    user_id: str,
    name: str,
    role: Role,
    *,
    tenant_id: str = ACME,
    languages: tuple[str, ...] = (),
    domains: tuple[str, ...] = (),
    limit: int | None = None,
    customer_id: str | None = None,
    also: tuple[Role, ...] = (),
    email: str,
) -> User:
    return User(
        user_id=user_id,
        tenant_id=tenant_id,
        display_name=name,
        roles=[role, *also],
        languages=list(languages),
        specialist_domains=list(domains),
        approval_limit=inr(limit) if limit is not None else None,
        customer_id=customer_id,
        active=True,
        email=email,
    )


def users() -> tuple[User, ...]:
    return (
        _user(
            "u_worker_ravi",
            "Yogesh",
            Role.WORKER,
            languages=("hi-IN", "en-IN"),
            email="yogesh@gmail.com",
        ),
        _user(
            "u_worker_lakshmi",
            "Lakshmi Reddy",
            Role.WORKER,
            languages=("te-IN", "en-IN"),
            email="lakshmi@gmail.com",
        ),
        _user(
            "u_spec_anil",
            "Anil Sharma",
            Role.SPECIALIST,
            domains=("hvac.refrigerant", "hvac.electrical"),
            email="anil@gmail.com",
        ),
        _user(
            "u_spec_sara",
            "Sara Thomas",
            Role.SPECIALIST,
            domains=("electrical.panel",),
            email="sara@gmail.com",
        ),
        # The demo's approver: signs off spend and also answers the expert questions, so the
        # whole story needs only four people (worker, client, approver, admin).
        _user(
            "u_appr_meera",
            "Ibrahim",
            Role.APPROVER,
            limit=2_500_000,
            also=(Role.SPECIALIST,),
            domains=("hvac.refrigerant", "electrical.panel"),
            email="ibrahim@gmail.com",
        ),
        _user("u_appr_junior", "Arjun Rao", Role.APPROVER, limit=300_000, email="arjun@gmail.com"),
        _user(
            "u_cust_sunrise",
            "Sunrise Hotel FM",
            Role.CUSTOMER,
            customer_id="cust_sunrise",
            email="sunrisehotel.fm@gmail.com",
        ),
        _user(
            "u_cust_greenleaf",
            "GreenLeaf Office Admin",
            Role.CUSTOMER,
            customer_id="cust_greenleaf",
            email="greenleaf.office@gmail.com",
        ),
        _user("u_ops_priya", "Priya Nair", Role.OPS, email="priya@gmail.com"),
        _user("u_admin", "Somureddy", Role.ADMIN, email="somureddy@gmail.com"),
        _user(
            "u_glx_worker",
            "Globex Worker",
            Role.WORKER,
            tenant_id=GLOBEX,
            email="globex.worker@gmail.com",
        ),
        _user(
            "u_glx_approver",
            "Globex Approver",
            Role.APPROVER,
            tenant_id=GLOBEX,
            limit=10_000_000,
            email="globex.approver@gmail.com",
        ),
    )


def clients() -> tuple[Client, ...]:
    return (
        Client(customer_id="cust_sunrise", tenant_id=ACME, name="Sunrise Hotel"),
        Client(customer_id="cust_greenleaf", tenant_id=ACME, name="GreenLeaf Office"),
        Client(customer_id="cust_globex", tenant_id=GLOBEX, name="Globex Facilities"),
    )


def policy(tenant_id: str = ACME) -> Policy:
    return Policy(
        tenant_id=tenant_id,
        version=1,
        customer_approval_required_for_billable=True,
        business_approval_threshold=inr(1_000_000),
        expedite_surcharge_bp=2_500,
        standard_lead_time_business_days=5,
        approval_ttl_hours=24,
        mandatory_review_topics=["hvac.refrigerant", "electrical.panel"],
    )


def rate_cards(tenant_id: str) -> tuple[RateCard, ...]:
    if tenant_id == GLOBEX:
        return (RateCard(rate_card_id="RC-GLX", version=1, currency="INR", lines=[]),)

    return (
        RateCard(
            rate_card_id="RC-HVAC",
            version=3,
            currency="INR",
            lines=[
                RateLine(
                    code="svc_extra_unit",
                    description="Service extra HVAC unit",
                    unit=Unit.UNIT,
                    price=inr(180_000),
                    labour_hours_per_unit=90,
                    expedite_eligible=True,
                ),
                RateLine(
                    code="gas_topup",
                    description="Refrigerant gas top-up",
                    unit=Unit.UNIT,
                    price=inr(250_000),
                    labour_hours_per_unit=30,
                    expedite_eligible=False,
                ),
            ],
        ),
        RateCard(
            rate_card_id="RC-ELEC",
            version=1,
            currency="INR",
            lines=[
                RateLine(
                    code="socket_install",
                    description="Install a socket",
                    unit=Unit.PIECE,
                    price=inr(90_000),
                    labour_hours_per_unit=45,
                    expedite_eligible=False,
                )
            ],
        ),
    )


def _clause(
    clause_id: str,
    kind: ClauseKind,
    text: str,
    **structured: JsonValue,
) -> Clause:
    return Clause(clause_id=clause_id, kind=kind, text=text, structured=structured)


def hvac_clauses(unit_count: int = 10) -> list[Clause]:
    covered = "ten" if unit_count == 10 else str(unit_count)
    return [
        _clause(
            "C1",
            ClauseKind.SCOPE,
            f"Quarterly preventive maintenance of the {covered} covered units.",
            frequency="quarterly",
            covered_unit_count=unit_count,
        ),
        _clause(
            "C2",
            ClauseKind.INCLUDED,
            "Filter cleaning and pressure checks for covered units.",
            included_services=["filter_clean", "pressure_check"],
        ),
        _clause(
            "C3",
            ClauseKind.BILLABLE,
            "Extra-unit service and gas top-ups are billable.",
            rate_codes=["svc_extra_unit", "gas_topup"],
        ),
        _clause(
            "C4",
            ClauseKind.SCHEDULE,
            "Standard lead time is five business days. Expediting within 48 hours incurs "
            "a surcharge.",
            standard_lead_time_business_days=5,
            expedite_within_hours=48,
            expedite_surcharge_bp=2_500,
        ),
        _clause(
            "C5",
            ClauseKind.RESTRICTION,
            "Refrigerant substitution requires a certified specialist.",
            topic="hvac.refrigerant",
            action="refrigerant_substitution",
            requires_specialist=True,
        ),
        _clause(
            "C6",
            ClauseKind.APPROVAL,
            "Billable changes require customer approval. Changes of ₹10,000 or more also "
            "require business approval.",
            customer_approval_required_for_billable=True,
            business_approval_threshold=inr(1_000_000).model_dump(mode="json"),
        ),
    ]


def hvac_assets(unit_count: int = 10) -> list[Asset]:
    # Unit AC-07 still runs on R-22, so a refrigerant swap there needs an expert.
    return [
        Asset(
            asset_id=f"AC-{number:02}",
            kind="split_unit",
            label=f"Split unit AC-{number:02}",
            attributes={"refrigerant": "R-22" if number == 7 else "R-410A"},
        )
        for number in range(1, unit_count + 1)
    ]


def electrical_clauses() -> list[Clause]:
    return [
        _clause(
            "C1",
            ClauseKind.INCLUDED,
            "Monthly inspection is included.",
            included_services=["monthly_inspection"],
        ),
        _clause(
            "C2",
            ClauseKind.BILLABLE,
            "Socket installation is billable.",
            rate_codes=["socket_install"],
        ),
        _clause(
            "C3",
            ClauseKind.RESTRICTION,
            "Distribution panel upgrades require specialist review.",
            topic="electrical.panel",
            action="distribution_panel_upgrade",
            requires_specialist=True,
        ),
        _clause(
            "C4",
            ClauseKind.RESTRICTION,
            "Live-line work is prohibited.",
            action="live_line_work",
            prohibited=True,
        ),
    ]


def agreement_version(
    agreement_id: str,
    version: int,
    rate_card_id: str,
    rate_card_version: int,
    clauses: list[Clause],
    assets: list[Asset],
    *,
    effective_from: datetime,
) -> AgreementVersion:
    return AgreementVersion(
        agreement_id=agreement_id,
        version=version,
        effective_from=effective_from,
        effective_to=None,
        currency="INR",
        time_zone=TIME_ZONE,
        clauses=clauses,
        covered_assets=assets,
        rate_card_id=rate_card_id,
        rate_card_version=rate_card_version,
        status=AgreementStatus.ACTIVE,
    )


def _agreement_version(
    agreement_id: str,
    version: int,
    rate_card_id: str,
    rate_card_version: int,
    clauses: list[Clause],
    assets: list[Asset],
    *,
    superseded: bool = False,
) -> AgreementVersion:
    return AgreementVersion(
        agreement_id=agreement_id,
        version=version,
        effective_from=datetime(2025, 12, 1, tzinfo=UTC) if superseded else EFFECTIVE_FROM,
        effective_to=EFFECTIVE_FROM if superseded else None,
        currency="INR",
        time_zone=TIME_ZONE,
        clauses=clauses,
        covered_assets=assets,
        rate_card_id=rate_card_id,
        rate_card_version=rate_card_version,
        status=AgreementStatus.SUPERSEDED if superseded else AgreementStatus.ACTIVE,
    )


def agreements() -> tuple[tuple[Agreement, tuple[AgreementVersion, ...]], ...]:
    return (
        (
            Agreement(
                agreement_id="AGR-001",
                tenant_id=ACME,
                customer_id="cust_sunrise",
                title="Sunrise Hotel — HVAC Annual Maintenance",
                current_version=2,
            ),
            (
                _agreement_version(
                    "AGR-001",
                    1,
                    "RC-HVAC",
                    3,
                    hvac_clauses(),
                    hvac_assets(),
                    superseded=True,
                ),
                _agreement_version("AGR-001", 2, "RC-HVAC", 3, hvac_clauses(), hvac_assets()),
            ),
        ),
        (
            Agreement(
                agreement_id="AGR-002",
                tenant_id=ACME,
                customer_id="cust_greenleaf",
                title="GreenLeaf Office — Electrical & IT Maintenance",
                current_version=1,
            ),
            (_agreement_version("AGR-002", 1, "RC-ELEC", 1, electrical_clauses(), []),),
        ),
        (
            Agreement(
                agreement_id="AGR-GLX-001",
                tenant_id=GLOBEX,
                customer_id="cust_globex",
                title="Globex Facilities — Generic Maintenance",
                current_version=1,
            ),
            (_agreement_version("AGR-GLX-001", 1, "RC-GLX", 1, [], []),),
        ),
    )


def _knowledge(
    rule: CompatibilityRule,
    statement: str,
    author: str,
    limitations: list[str],
) -> KnowledgeItem:
    return KnowledgeItem(
        knowledge_id=rule.knowledge_id,
        topic="hvac.refrigerant",
        statement=statement,
        structured=rule.model_dump(mode="json"),
        author=author,
        version=1,
        applies_to={"from_item": rule.from_item, "to_item": rule.to_item},
        effective_from=EFFECTIVE_FROM,
        limitations=limitations,
        status=KnowledgeStatus.PUBLISHED,
    )


def knowledge() -> tuple[KnowledgeItem, ...]:
    return (
        _knowledge(
            CompatibilityRule(
                from_item="R-22",
                to_item="R-410A",
                verdict=CompatibilityVerdict.REQUIRES_SPECIALIST,
                knowledge_id="KN-001",
            ),
            "retrofit needed: oil + seals",
            "u_spec_anil",
            ["Requires certified specialist review."],
        ),
        _knowledge(
            CompatibilityRule(
                from_item="R-410A",
                to_item="R-32",
                verdict=CompatibilityVerdict.PROHIBITED,
                knowledge_id="KN-002",
            ),
            "Prohibited without equipment change",
            "u_spec_anil",
            ["Applies to substitution without an equipment change."],
        ),
        _knowledge(
            CompatibilityRule(
                from_item="R-410A",
                to_item="R-410A",
                verdict=CompatibilityVerdict.COMPATIBLE,
                knowledge_id="KN-003",
            ),
            "R-410A is compatible with R-410A.",
            "u_spec_anil",
            [],
        ),
    )
