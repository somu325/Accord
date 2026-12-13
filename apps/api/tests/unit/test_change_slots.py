from datetime import date

import pytest
from pydantic import ValidationError

from accord_api.domain.hashing import canonical_json
from accord_api.domain.models import (
    ChangeItem,
    ChangeSlots,
    ChangeType,
    SlotName,
    SlotSource,
    SlotStatus,
    Substitution,
)
from accord_api.domain.quantities import Quantity, Unit


@pytest.mark.parametrize(
    ("kind", "name", "value"),
    [
        (
            ChangeType.ADDITION,
            "items",
            [
                ChangeItem(
                    description="Filter clean",
                    quantity=Quantity(value=1, unit=Unit.UNIT),
                    asset_ids=["AC-01"],
                )
            ],
        ),
        (ChangeType.SCHEDULE, "requested_date", date(2026, 12, 10)),
        (ChangeType.SUBSTITUTION, "substitution", Substitution(from_item="R-22", to_item="R-410A")),
    ],
)
def test_required_slot_lifecycle(kind: ChangeType, name: SlotName, value: object) -> None:
    empty = ChangeSlots()
    assert empty.missing_required_slots() == ["change_type"]
    draft = empty.with_slot("change_type", kind, SlotSource.VOICE)
    assert draft.missing_required_slots() == [name]
    proposed = draft.with_slot(name, value, SlotSource.MANUAL)
    assert proposed.missing_required_slots() == []
    confirmed = proposed.confirm_all()
    assert proposed.change_type.status is SlotStatus.PROPOSED
    assert confirmed.change_type.status is SlotStatus.CONFIRMED
    assert confirmed.notes.status is SlotStatus.UNSET
    assert getattr(confirmed, name).source is SlotSource.MANUAL
    assert getattr(confirmed, name).status is SlotStatus.CONFIRMED
    assert getattr(confirmed.with_slot(name, value, SlotSource.VOICE), name).status is (
        SlotStatus.PROPOSED
    )


def test_slot_rejects_invalid_type_or_status() -> None:
    with pytest.raises(ValidationError):
        ChangeSlots().with_slot("items", "filter clean", SlotSource.MANUAL)
    with pytest.raises(ValidationError):
        ChangeSlots().with_slot("notes", None, SlotSource.MANUAL)


def test_canonical_json_encodes_calendar_dates() -> None:
    assert canonical_json({"scheduled_date": date(2026, 12, 10)}) == (
        b'{"scheduled_date":"2026-12-10"}'
    )
