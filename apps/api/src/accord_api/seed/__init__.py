from ..config import Settings
from ..container import DIRECTORY_TENANT, Container
from ..domain.models import AccountRef
from ..logging import logger
from ..repositories.base import AppendRepository, RecordExistsError
from .data import (
    ACME,
    GLOBEX,
    agreements,
    clients,
    knowledge,
    policy,
    rate_cards,
    tenants,
    users,
)


def normalize_email(email: str) -> str:
    return email.strip().lower()


def index_demo_accounts(container: Container) -> int:
    """Index every seeded sign-in email. Entries that exist (even another org's) are kept."""
    added = 0
    for user in users():
        if user.email is None:
            continue
        ref = AccountRef(
            email=normalize_email(user.email),
            organization_id=user.tenant_id,
            user_id=user.user_id,
        )
        added += _insert(container.accounts, DIRECTORY_TENANT, ref)
    return added


def _insert[T](repo: AppendRepository[T], tenant_id: str, entity: T) -> int:
    try:
        repo.put(tenant_id, entity)
    except RecordExistsError:
        # Preserve existing versions and any changes made since the original seed.
        return 0
    return 1


def seed(container: Container, settings: Settings, *, reset: bool = False) -> dict[str, int]:
    if settings.accord_env == "prod":
        raise ValueError("Demo seeding and reset require ACCORD_ENV=dev or test")

    if reset:
        for tenant_id in (ACME, GLOBEX):
            container.storage.delete_tenant(tenant_id)

    counts = {
        "tenants": 0,
        "users": 0,
        "policies": 0,
        "rate_cards": 0,
        "agreements": 0,
        "agreement_versions": 0,
        "knowledge": 0,
        "clients": 0,
    }
    for tenant_id in (ACME, GLOBEX):
        for rate_card in rate_cards(tenant_id):
            counts["rate_cards"] += _insert(container.rate_cards, tenant_id, rate_card)
    for agreement, versions in agreements():
        for version in versions:
            counts["agreement_versions"] += _insert(
                container.agreement_versions,
                agreement.tenant_id,
                version,
            )
        counts["agreements"] += _insert(container.agreements, agreement.tenant_id, agreement)
    for user in users():
        counts["users"] += _insert(container.users, user.tenant_id, user)
    for client in clients():
        counts["clients"] += _insert(container.clients, client.tenant_id, client)
    index_demo_accounts(container)
    counts["policies"] += _insert(container.policies, ACME, policy())
    for item in knowledge():
        counts["knowledge"] += _insert(container.knowledge, ACME, item)

    # t_acme is the startup gate. Write its profile last so a failed run can be retried.
    for tenant in reversed(tenants()):
        counts["tenants"] += _insert(container.tenant_profiles, tenant.tenant_id, tenant)

    logger.info("Demo seeding completed", extra={"event": "seed.completed", "counts": counts})
    return counts


def seed_on_startup(container: Container, settings: Settings) -> None:
    if not settings.seed_on_startup or settings.accord_env == "prod":
        return
    if container.tenant_profiles.get(ACME, ACME) is not None:
        # Data from before the sign-in directory existed: index its emails once.
        index_demo_accounts(container)
        logger.info("Demo data exists", extra={"event": "seed.skipped"})
        return
    seed(container, settings)
