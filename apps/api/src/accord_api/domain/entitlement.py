from __future__ import annotations

import re

from .models import (
    AgreementVersion,
    ChangeItem,
    ChangeSlots,
    ChangeType,
    Classification,
    ClassificationVerdict,
    Clause,
    ClauseCitation,
    ClauseKind,
    RateCard,
)


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")


def _cite(agreement_version: AgreementVersion, clause: Clause) -> ClauseCitation:
    return ClauseCitation(
        agreement_id=agreement_version.agreement_id,
        version=agreement_version.version,
        clause_id=clause.clause_id,
    )


def _item_matches_action(item: ChangeItem, action: str) -> bool:
    norm_action = _norm(action)
    if item.rate_code and _norm(item.rate_code) == norm_action:
        return True
    norm_desc = _norm(item.description)
    return norm_action in norm_desc or norm_desc == norm_action


def is_item_included(
    item: ChangeItem,
    agreement_version: AgreementVersion,
) -> tuple[bool, Clause | None]:
    covered_ids = {asset.asset_id for asset in agreement_version.covered_assets}
    if covered_ids and item.asset_ids and not set(item.asset_ids).issubset(covered_ids):
        return False, None

    covered_limit: int | None = None
    for clause in agreement_version.clauses:
        if clause.kind is ClauseKind.SCOPE:
            raw_count = clause.structured.get("covered_unit_count")
            if isinstance(raw_count, int) and not isinstance(raw_count, bool):
                covered_limit = raw_count

    if covered_limit is not None and item.quantity.value > covered_limit:
        return False, None

    for clause in agreement_version.clauses:
        if clause.kind is not ClauseKind.INCLUDED:
            continue
        services = clause.structured.get("included_services")
        if not isinstance(services, list):
            continue
        for service in services:
            if isinstance(service, str) and _item_matches_action(item, service):
                return True, clause
    return False, None


def _billable_clause_for_item(
    item: ChangeItem,
    agreement_version: AgreementVersion,
    rate_card: RateCard,
) -> tuple[bool, Clause | None]:
    rate_codes = {line.code for line in rate_card.lines}
    if item.rate_code is None or item.rate_code not in rate_codes:
        return False, None
    for clause in agreement_version.clauses:
        if clause.kind is ClauseKind.BILLABLE:
            codes = clause.structured.get("rate_codes")
            if isinstance(codes, list) and item.rate_code in codes:
                return True, clause
    return True, None


def classify(
    slots: ChangeSlots,
    agreement_version: AgreementVersion,
    rate_card: RateCard,
) -> Classification:
    """Classify a change revision deterministically against agreement structured clauses."""
    items = slots.items.value or []
    citations: list[ClauseCitation] = []
    seen_clauses: set[str] = set()

    def add_citation(clause: Clause | None) -> None:
        if clause is not None and clause.clause_id not in seen_clauses:
            seen_clauses.add(clause.clause_id)
            citations.append(_cite(agreement_version, clause))

    # 1. Restriction clauses marked prohibited -> PROHIBITED
    prohibited_reasons: list[str] = []
    for clause in agreement_version.clauses:
        if clause.kind is not ClauseKind.RESTRICTION:
            continue
        if clause.structured.get("prohibited") is not True:
            continue
        action = clause.structured.get("action")
        if not isinstance(action, str):
            continue
        matched = any(_item_matches_action(item, action) for item in items)
        if not matched and slots.notes.value and _norm(action) in _norm(slots.notes.value):
            matched = True
        if matched:
            add_citation(clause)
            prohibited_reasons.append(
                f"Requested work '{action}' is prohibited by {clause.clause_id}."
            )

    if prohibited_reasons:
        return Classification(
            verdict=ClassificationVerdict.PROHIBITED,
            reasons=prohibited_reasons,
            citations=citations,
        )

    # Handle schedule-only changes (no items)
    if not items and slots.change_type.value is ChangeType.SCHEDULE:
        for clause in agreement_version.clauses:
            if clause.kind is ClauseKind.SCHEDULE:
                add_citation(clause)
        return Classification(
            verdict=ClassificationVerdict.INCLUDED,
            reasons=["Schedule-only change evaluated under agreement schedule terms."],
            citations=citations,
        )

    if not items:
        return Classification(
            verdict=ClassificationVerdict.UNCERTAIN,
            reasons=["No service items specified to classify against the agreement."],
            citations=citations,
        )

    # 2 & 3. Classify each item as included, billable, or unknown
    included_items: list[ChangeItem] = []
    billable_items: list[ChangeItem] = []
    unknown_items: list[ChangeItem] = []

    for item in items:
        inc, inc_clause = is_item_included(item, agreement_version)
        if inc:
            included_items.append(item)
            add_citation(inc_clause)
            continue

        billable, bill_clause = _billable_clause_for_item(item, agreement_version, rate_card)
        if billable:
            billable_items.append(item)
            add_citation(bill_clause)
            continue

        unknown_items.append(item)

    if unknown_items:
        names = ", ".join(item.rate_code or item.description for item in unknown_items)
        return Classification(
            verdict=ClassificationVerdict.UNCERTAIN,
            reasons=[f"Unmapped or uncovered items require review: {names}."],
            citations=citations,
        )

    if included_items and not billable_items:
        return Classification(
            verdict=ClassificationVerdict.INCLUDED,
            reasons=["All requested items are included in the agreement for covered assets."],
            citations=citations,
        )

    reasons: list[str] = ["Billable items map to agreement rate card lines."]
    if included_items:
        reasons.append("Included items remain priced at 0.")
    return Classification(
        verdict=ClassificationVerdict.BILLABLE,
        reasons=reasons,
        citations=citations,
    )
