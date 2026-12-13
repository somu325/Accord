from ..config import Settings
from ..container import Container
from ..logging import logger
from ..repositories.base import AppendRepository, RecordExistsError
from ..repositories.models import SeededTenant
from .data import ACME, GLOBEX, inventory, schedule, work_orders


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

    counts = {"work_orders": 0, "inventory": 0, "schedule": 0}
    for job in work_orders():
        counts["work_orders"] += _insert(container.work_orders, job.tenant_id, job)
    for item in inventory():
        counts["inventory"] += _insert(container.inventory, item.tenant_id, item)
    for slot in schedule():
        counts["schedule"] += _insert(container.schedule, slot.tenant_id, slot)

    # t_acme is the startup gate. Write its marker last so a failed run can be retried.
    for tenant_id in (GLOBEX, ACME):
        _insert(container.tenant_profiles, tenant_id, SeededTenant(tenant_id=tenant_id))

    logger.info("Demo seeding completed", extra={"event": "seed.completed", "counts": counts})
    return counts


def seed_on_startup(container: Container, settings: Settings) -> None:
    if not settings.seed_on_startup or settings.accord_env == "prod":
        return
    if container.tenant_profiles.get(ACME, ACME) is not None:
        logger.info("Demo data exists", extra={"event": "seed.skipped"})
        return
    seed(container, settings)
