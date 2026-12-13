"""What a new organization starts with: the same terms, prices and stock as the demo company.

An organization created from the sign-in screen gets a working setup at once, so its admin can
add people, clients and jobs and try the whole flow. Clients get one of two service plans.
"""

from dataclasses import dataclass
from datetime import datetime

from ..domain.models import Agreement, AgreementVersion, Clause, KnowledgeItem, Policy, RateCard
from .data import (
    ACME,
    agreement_version,
    electrical_clauses,
    hvac_assets,
    hvac_clauses,
    knowledge,
    policy,
    rate_cards,
)


@dataclass(frozen=True)
class Plan:
    plan_id: str
    label: str
    rate_card_id: str
    rate_card_version: int
    covers_units: bool


PLANS: dict[str, Plan] = {
    "hvac": Plan("hvac", "HVAC maintenance", "RC-HVAC", 3, covers_units=True),
    "electrical": Plan("electrical", "Electrical maintenance", "RC-ELEC", 1, covers_units=False),
}

# Stock the store like the demo company's, so materials for a change can be reserved.
STARTER_STOCK: tuple[tuple[str, int, str], ...] = (
    ("filter-std", 40, "piece"),
    ("ref-r410a", 12_000, "g"),
    ("ref-r32", 0, "g"),
    ("socket-6a", 25, "piece"),
)


def starter_policy(tenant_id: str) -> Policy:
    return policy(tenant_id)


def starter_rate_cards() -> tuple[RateCard, ...]:
    return rate_cards(ACME)


def starter_knowledge() -> tuple[KnowledgeItem, ...]:
    return knowledge()


def plan_agreement(
    plan: Plan,
    *,
    tenant_id: str,
    agreement_id: str,
    customer_id: str,
    client_name: str,
    unit_count: int,
    effective_from: datetime,
) -> tuple[Agreement, AgreementVersion]:
    clauses: list[Clause] = (
        hvac_clauses(unit_count) if plan.plan_id == "hvac" else electrical_clauses()
    )
    assets = hvac_assets(unit_count) if plan.covers_units else []
    agreement = Agreement(
        agreement_id=agreement_id,
        tenant_id=tenant_id,
        customer_id=customer_id,
        title=f"{client_name} — {plan.label}",
        current_version=1,
    )
    version = agreement_version(
        agreement_id,
        1,
        plan.rate_card_id,
        plan.rate_card_version,
        clauses,
        assets,
        effective_from=effective_from,
    )
    return agreement, version
