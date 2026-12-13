from datetime import UTC, date, datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st

from accord_api.domain.entitlement import classify
from accord_api.domain.escalation import review_requirement
from accord_api.domain.models import (
    AgreementVersion,
    Asset,
    ChangeItem,
    ChangeSlots,
    ChangeType,
    ClassificationVerdict,
    CompatibilityRule,
    CompatibilityVerdict,
    Feasibility,
    KnowledgeItem,
    KnowledgeStatus,
    OptionKind,
    RateCard,
    Slot,
    SlotSource,
    SlotStatus,
    Substitution,
)
from accord_api.domain.options import generate_options
from accord_api.domain.policy import required_approvals
from accord_api.domain.pricing import (
    InventoryStockInput,
    ScheduleSlotInput,
    expedite_surcharge_line,
    price_lines,
)
from accord_api.domain.quantities import Quantity, Unit
from accord_api.seed import data as seed_data


def _agr1() -> tuple[AgreementVersion, RateCard]:
    for agr, versions in seed_data.agreements():
        if agr.agreement_id == "AGR-001":
            active = next(v for v in versions if v.version == 2)
            rc = next(
                r for r in seed_data.rate_cards(seed_data.ACME) if r.rate_card_id == "RC-HVAC"
            )
            return active, rc
    raise AssertionError("AGR-001 not found")


def _agr2() -> tuple[AgreementVersion, RateCard]:
    for agr, versions in seed_data.agreements():
        if agr.agreement_id == "AGR-002":
            rc = next(
                r for r in seed_data.rate_cards(seed_data.ACME) if r.rate_card_id == "RC-ELEC"
            )
            return versions[0], rc
    raise AssertionError("AGR-002 not found")


def _slots(
    items: list[ChangeItem],
    *,
    change_type: ChangeType = ChangeType.ADDITION,
    requested_date: date | None = None,
    substitution: Substitution | None = None,
) -> ChangeSlots:
    return ChangeSlots(
        change_type=Slot[ChangeType](
            value=change_type, status=SlotStatus.PROPOSED, source=SlotSource.MANUAL
        ),
        items=Slot[list[ChangeItem]](
            value=items, status=SlotStatus.PROPOSED, source=SlotSource.MANUAL
        ),
        requested_date=Slot[date](
            value=requested_date,
            status=SlotStatus.PROPOSED if requested_date else SlotStatus.UNSET,
            source=SlotSource.MANUAL if requested_date else SlotSource.SYSTEM,
        ),
        substitution=Slot[Substitution](
            value=substitution,
            status=SlotStatus.PROPOSED if substitution else SlotStatus.UNSET,
            source=SlotSource.MANUAL if substitution else SlotSource.SYSTEM,
        ),
    )


def test_entitlement_table_cases() -> None:
    agr1, rc1 = _agr1()
    agr2, rc2 = _agr2()

    # Filter clean on covered AC-03 -> included (C2)
    inc = classify(
        _slots(
            [
                ChangeItem(
                    rate_code="filter_clean",
                    description="Filter clean",
                    quantity=Quantity(value=1, unit=Unit.UNIT),
                    asset_ids=["AC-03"],
                )
            ]
        ),
        agr1,
        rc1,
    )
    assert inc.verdict is ClassificationVerdict.INCLUDED
    assert any(c.clause_id == "C2" for c in inc.citations)

    # Extra banquet unit -> billable (C3)
    bill = classify(
        _slots(
            [
                ChangeItem(
                    rate_code="svc_extra_unit",
                    description="Banquet hall unit",
                    quantity=Quantity(value=4, unit=Unit.UNIT),
                    asset_ids=["AC-B1"],
                )
            ]
        ),
        agr1,
        rc1,
    )
    assert bill.verdict is ClassificationVerdict.BILLABLE
    assert any(c.clause_id == "C3" for c in bill.citations)

    # Live-line work on AGR-002 -> prohibited
    prohib = classify(
        _slots(
            [
                ChangeItem(
                    rate_code="live_line_work",
                    description="Live-line work on panel",
                    quantity=Quantity(value=1, unit=Unit.VISIT),
                    asset_ids=[],
                )
            ]
        ),
        agr2,
        rc2,
    )
    assert prohib.verdict is ClassificationVerdict.PROHIBITED

    # Unknown item -> uncertain
    unc = classify(
        _slots(
            [
                ChangeItem(
                    rate_code="solar_panel_wash",
                    description="Solar panel wash",
                    quantity=Quantity(value=1, unit=Unit.VISIT),
                    asset_ids=[],
                )
            ]
        ),
        agr1,
        rc1,
    )
    assert unc.verdict is ClassificationVerdict.UNCERTAIN

    # Mixed included + billable -> billable, included priced at 0
    mixed_items = [
        ChangeItem(
            rate_code="filter_clean",
            description="Filter clean",
            quantity=Quantity(value=1, unit=Unit.UNIT),
            asset_ids=["AC-03"],
        ),
        ChangeItem(
            rate_code="svc_extra_unit",
            description="Extra unit",
            quantity=Quantity(value=1, unit=Unit.UNIT),
            asset_ids=["AC-B1"],
        ),
    ]
    mixed = classify(_slots(mixed_items), agr1, rc1)
    assert mixed.verdict is ClassificationVerdict.BILLABLE
    priced = price_lines(mixed_items, agr1, rc1)
    assert priced.lines[0].amount.amount_minor == 0
    assert priced.lines[1].amount.amount_minor == 180_000


@given(
    service=st.sampled_from(["filter_clean", "pressure_check"]),
    qty=st.integers(min_value=1, max_value=10),
    asset_num=st.integers(min_value=1, max_value=10),
)
def test_cp31_covered_work_never_priced_above_zero(service: str, qty: int, asset_num: int) -> None:
    agr1, rc1 = _agr1()
    items = [
        ChangeItem(
            rate_code=service,
            description=service,
            quantity=Quantity(value=qty, unit=Unit.UNIT),
            asset_ids=[f"AC-{asset_num:02}"],
        )
    ]
    priced = price_lines(items, agr1, rc1)
    assert priced.total.amount_minor == 0
    assert all(line.amount.amount_minor == 0 for line in priced.lines)


def test_demo_pricing_escalation_and_approvals_exact() -> None:
    agr1, rc1 = _agr1()
    policy = seed_data.policy()
    knowledge = list(seed_data.knowledge())

    demo_items = [
        ChangeItem(
            rate_code="svc_extra_unit",
            description="Banquet hall extra units",
            quantity=Quantity(value=4, unit=Unit.UNIT),
            asset_ids=["AC-B1", "AC-B2", "AC-B3", "AC-B4"],
        ),
        ChangeItem(
            rate_code="gas_topup",
            description="Refrigerant gas top-up on R-22 unit",
            quantity=Quantity(value=1, unit=Unit.UNIT),
            asset_ids=["AC-07"],
        ),
    ]
    slots = _slots(
        demo_items,
        requested_date=date(2026, 12, 10),
        substitution=Substitution(from_item="R-22", to_item="R-410A"),
    )
    classification = classify(slots, agr1, rc1)
    assert classification.verdict is ClassificationVerdict.BILLABLE

    rev_req = review_requirement(
        classification=classification,
        slots=slots,
        agreement_version=agr1,
        assets=agr1.covered_assets,
        knowledge=knowledge,
        policy=policy,
    )
    assert rev_req.required is True
    assert rev_req.mandatory is True
    assert rev_req.topic == "hvac.refrigerant"

    stock = [
        InventoryStockInput("filter-std", 40, "piece"),
        InventoryStockInput("ref-r410a", 12_000, "g"),
        InventoryStockInput("ref-r32", 0, "g"),
    ]
    schedule = [
        ScheduleSlotInput(
            f"u_worker_ravi:2026-12-{day:02}",
            datetime(2026, 12, day, 4, 30, tzinfo=UTC),
            240,
            "u_worker_ravi",
        )
        for day in (9, 10, 15, 16)
    ]
    options = generate_options(
        change_id="chg_demo",
        revision=1,
        slots=slots,
        agreement_version=agr1,
        rate_card=rc1,
        policy=policy,
        review_req=rev_req,
        stock=stock,
        schedule_slots=schedule,
        today=date(2026, 12, 7),
        current_scheduled_date=date(2026, 12, 15),
        assigned_user_id="u_worker_ravi",
    )

    by_kind = {opt.kind: opt for opt in options}
    assert set(by_kind.keys()) == {
        OptionKind.STATUS_QUO,
        OptionKind.STANDARD,
        OptionKind.EXPEDITED,
    }
    assert by_kind[OptionKind.STATUS_QUO].total.amount_minor == 0
    assert by_kind[OptionKind.STANDARD].total.amount_minor == 970_000
    assert by_kind[OptionKind.STANDARD].scheduled_date == date(2026, 12, 15)
    assert by_kind[OptionKind.STANDARD].feasibility is Feasibility.FEASIBLE
    assert by_kind[OptionKind.STANDARD].requires_specialist is True

    assert by_kind[OptionKind.EXPEDITED].total.amount_minor == 1_150_000
    assert by_kind[OptionKind.EXPEDITED].scheduled_date == date(2026, 12, 10)
    assert by_kind[OptionKind.EXPEDITED].feasibility is Feasibility.FEASIBLE
    assert by_kind[OptionKind.EXPEDITED].requires_specialist is True

    std_approvals = [
        r.value
        for r in required_approvals(by_kind[OptionKind.STANDARD], classification, policy, slots)
    ]
    exp_approvals = [
        r.value
        for r in required_approvals(by_kind[OptionKind.EXPEDITED], classification, policy, slots)
    ]
    assert std_approvals == ["customer"]
    assert exp_approvals == ["customer", "approver"]


def test_escalation_prohibited_revoked_conflict_safety_and_missing_rate() -> None:
    agr1, rc1 = _agr1()
    policy = seed_data.policy()
    knowledge = list(seed_data.knowledge())

    # R-410A -> R-32 prohibited => option infeasible, not reviewable
    sub_slots = _slots(
        [
            ChangeItem(
                rate_code="gas_topup",
                description="Top up",
                quantity=Quantity(value=1, unit=Unit.UNIT),
                asset_ids=["AC-01"],
            )
        ],
        substitution=Substitution(from_item="R-410A", to_item="R-32"),
    )
    cls = classify(sub_slots, agr1, rc1)
    prohib_req = review_requirement(
        classification=cls,
        slots=sub_slots,
        agreement_version=agr1,
        assets=agr1.covered_assets,
        knowledge=knowledge,
        policy=policy,
    )
    assert prohib_req.prohibited is True
    assert prohib_req.required is False

    # Revoked knowledge is ignored; conflicting published knowledge triggers mandatory review
    revoked_item = KnowledgeItem(
        knowledge_id="KN-REV",
        topic="hvac.refrigerant",
        statement="Revoked rule",
        structured=CompatibilityRule(
            from_item="R-410A",
            to_item="R-410A",
            verdict=CompatibilityVerdict.PROHIBITED,
            knowledge_id="KN-REV",
        ).model_dump(mode="json"),
        author="u_spec_anil",
        version=1,
        applies_to={"from_item": "R-410A", "to_item": "R-410A"},
        effective_from=datetime(2026, 12, 1, tzinfo=UTC),
        limitations=[],
        status=KnowledgeStatus.REVOKED,
    )
    same_sub = _slots(
        [
            ChangeItem(
                rate_code="svc_extra_unit",
                description="Extra unit",
                quantity=Quantity(value=1, unit=Unit.UNIT),
                asset_ids=[],
            )
        ],
        substitution=Substitution(from_item="R-410A", to_item="R-410A"),
    )
    clean_req = review_requirement(
        classification=classify(same_sub, agr1, rc1),
        slots=same_sub,
        agreement_version=agr1,
        assets=agr1.covered_assets,
        knowledge=[*knowledge, revoked_item],
        policy=policy,
    )
    assert clean_req.required is False

    conflict_item = revoked_item.model_copy(
        update={"knowledge_id": "KN-CONF", "status": KnowledgeStatus.PUBLISHED}
    )
    conflict_req = review_requirement(
        classification=classify(same_sub, agr1, rc1),
        slots=same_sub,
        agreement_version=agr1,
        assets=agr1.covered_assets,
        knowledge=[*knowledge, conflict_item],
        policy=policy,
    )
    assert conflict_req.prohibited is True  # prohibited rule also matched

    # Safety-sensitive asset triggers mandatory review
    sensitive_asset = Asset(
        asset_id="AC-99",
        kind="split_unit",
        label="Critical room unit",
        attributes={"safety_sensitive": True, "review_topic": "hvac.electrical"},
    )
    routine_slots = _slots(
        [
            ChangeItem(
                rate_code="svc_extra_unit",
                description="Service unit",
                quantity=Quantity(value=1, unit=Unit.UNIT),
                asset_ids=["AC-99"],
            )
        ]
    )
    safety_req = review_requirement(
        classification=classify(routine_slots, agr1, rc1),
        slots=routine_slots,
        agreement_version=agr1,
        assets=[*agr1.covered_assets, sensitive_asset],
        knowledge=knowledge,
        policy=policy,
    )
    assert safety_req.mandatory is True
    assert safety_req.topic == "hvac.electrical"

    # Missing rate -> unknown feasibility, excluded from total
    missing_slots = _slots(
        [
            ChangeItem(
                rate_code="solar_wash",
                description="Solar wash",
                quantity=Quantity(value=2, unit=Unit.UNIT),
                asset_ids=[],
            )
        ]
    )
    priced = price_lines(missing_slots.items.value or [], agr1, rc1)
    assert priced.total.amount_minor == 0
    assert priced.missing == ["missing_rate:solar_wash"]
    assert expedite_surcharge_line(priced, policy) is None


@pytest.mark.parametrize("user_requested", [False, True])
def test_routine_vs_user_requested_review(user_requested: bool) -> None:
    agr1, rc1 = _agr1()
    slots = _slots(
        [
            ChangeItem(
                rate_code="svc_extra_unit",
                description="Routine unit",
                quantity=Quantity(value=1, unit=Unit.UNIT),
                asset_ids=["AC-B1"],
            )
        ]
    )
    req = review_requirement(
        classification=classify(slots, agr1, rc1),
        slots=slots,
        agreement_version=agr1,
        assets=agr1.covered_assets,
        knowledge=list(seed_data.knowledge()),
        policy=seed_data.policy(),
        user_requested=user_requested,
    )
    assert req.required is user_requested
    assert req.mandatory is False
