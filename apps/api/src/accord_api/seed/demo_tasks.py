"""Work already in flight, so every person in the demo cast opens the app to something to do.

Built through the same services the REST API uses, as the technician who would do it, so every
change, option, review and sign-off is real and passes the same rules. The cast is four people:
Yogesh (worker), Sunrise Hotel (client), Ibrahim (approver, also the expert) and Admin.
"""

from __future__ import annotations

from ..auth import CurrentUser
from ..container import Container
from ..domain.models import (
    ChangeItem,
    ChangeSlots,
    ChangeType,
    OptionKind,
    Slot,
    SlotSource,
    SlotStatus,
    Substitution,
)
from ..domain.quantities import Quantity, Unit
from ..services.approval_service import ApprovalService
from ..services.change_service import ChangeService
from ..services.evaluation_service import EvaluationService
from .data import ACME

DEMO_JOB = "WO-1001"
DEMO_WORKER = "u_worker_ravi"


def _item(rate_code: str, description: str, quantity: int, assets: list[str]) -> ChangeItem:
    return ChangeItem(
        rate_code=rate_code,
        description=description,
        quantity=Quantity(value=quantity, unit=Unit.UNIT),
        asset_ids=assets,
    )


def _slots(item: ChangeItem, substitution: Substitution | None = None) -> ChangeSlots:
    manual = SlotSource.MANUAL
    confirmed = SlotStatus.CONFIRMED
    slots = ChangeSlots(
        change_type=Slot[ChangeType](value=ChangeType.ADDITION, status=confirmed, source=manual),
        items=Slot[list[ChangeItem]](value=[item], status=confirmed, source=manual),
    )
    if substitution is None:
        return slots
    return slots.model_copy(
        update={
            "substitution": Slot[Substitution](value=substitution, status=confirmed, source=manual)
        }
    )


async def seed_demo_tasks(
    container: Container,
    changes: ChangeService,
    evaluation: EvaluationService,
    approvals: ApprovalService,
) -> dict[str, int]:
    """Three changes by Yogesh: two waiting for sign-off, one waiting for the expert."""
    worker_user = container.users.get(ACME, DEMO_WORKER)
    if worker_user is None:
        raise ValueError("Seed users must exist before demo tasks")
    worker = CurrentUser(user=worker_user)

    plans = (
        # ₹1,800: under the business threshold, so only the client signs.
        (_slots(_item("svc_extra_unit", "Service the lobby unit", 1, ["AC-L1"])), True),
        # ₹10,800: over ₹10,000, so the client and the approver both sign.
        (
            _slots(
                _item(
                    "svc_extra_unit",
                    "Service the six conference-floor units",
                    6,
                    [f"AC-C{n}" for n in range(1, 7)],
                )
            ),
            True,
        ),
        # R-22 topped up with R-410A needs the refrigerant expert before anyone signs.
        (
            _slots(
                _item("gas_topup", "Gas top-up on AC-07", 1, ["AC-07"]),
                Substitution(from_item="R-22", to_item="R-410A"),
            ),
            False,
        ),
    )
    counts = {"demo_changes": 0, "demo_sign_offs": 0, "demo_reviews": 0}
    for slots, send_for_sign_off in plans:
        created = await changes.create_change(worker, job_id=DEMO_JOB, slots=slots)
        change_id = created.change.change_id
        evaluated = await evaluation.evaluate_change(worker, change_id=change_id, revision=1)
        standard = next(o for o in evaluated.options if o.kind is OptionKind.STANDARD)
        selected = await evaluation.select_option(
            worker,
            change_id=change_id,
            revision=1,
            option_id=standard.option_id,
            confirmed=True,
        )
        counts["demo_changes"] += 1
        if selected.created_review is not None:
            counts["demo_reviews"] += 1
        elif send_for_sign_off:
            batch = approvals.request_approvals(
                worker, change_id=change_id, revision=1, option_id=standard.option_id
            )
            counts["demo_sign_offs"] += len(batch.approvals)
    return counts
