from __future__ import annotations

import json

from pydantic import BaseModel

from .models import (
    AgreementVersion,
    Asset,
    ChangeSlots,
    Classification,
    ClassificationVerdict,
    ClauseKind,
    CompatibilityRule,
    CompatibilityVerdict,
    KnowledgeItem,
    KnowledgeStatus,
    Policy,
)


class ReviewRequirement(BaseModel):
    required: bool
    mandatory: bool
    mandatory_reasons: list[str]
    reasons: list[str]
    topic: str | None = None
    prohibited: bool = False
    prohibited_reasons: list[str] = []


def _parse_compatibility_rules(
    knowledge_items: list[KnowledgeItem],
) -> tuple[list[tuple[KnowledgeItem, CompatibilityRule]], list[str]]:
    """Extract compatibility rules from published knowledge only and detect conflicting items."""
    published = [item for item in knowledge_items if item.status is KnowledgeStatus.PUBLISHED]
    parsed: list[tuple[KnowledgeItem, CompatibilityRule]] = []
    verdicts_by_pair: dict[tuple[str, str, str], set[CompatibilityVerdict]] = {}

    for item in published:
        structured = item.structured
        if {"from_item", "to_item", "verdict", "knowledge_id"}.issubset(structured.keys()):
            rule = CompatibilityRule.model_validate_json(json.dumps(structured))
            parsed.append((item, rule))
            key = (item.topic, rule.from_item.upper(), rule.to_item.upper())
            verdicts_by_pair.setdefault(key, set()).add(rule.verdict)

    conflicts: list[str] = []
    for (topic, from_item, to_item), verdicts in sorted(verdicts_by_pair.items()):
        if len(verdicts) > 1:
            conflicts.append(
                f"Conflicting published knowledge for {topic} ({from_item} -> {to_item})."
            )
    return parsed, conflicts


def review_requirement(
    *,
    classification: Classification,
    slots: ChangeSlots,
    agreement_version: AgreementVersion,
    assets: list[Asset],
    knowledge: list[KnowledgeItem],
    policy: Policy,
    user_requested: bool = False,
) -> ReviewRequirement:
    """Determine mandatory and optional specialist review triggers per DOMAIN.md §4."""
    mandatory_reasons: list[str] = []
    reasons: list[str] = []
    prohibited_reasons: list[str] = []
    topic: str | None = None

    def set_topic(candidate: str) -> None:
        nonlocal topic
        if topic is None:
            topic = candidate

    rules, conflicts = _parse_compatibility_rules(knowledge)
    for conflict in conflicts:
        mandatory_reasons.append(conflict)

    # 1. Check substitution against compatibility rules (published knowledge only)
    substitution = slots.substitution.value
    if substitution is not None:
        req_from = substitution.from_item.upper()
        req_to = substitution.to_item.upper()
        for item, rule in rules:
            if rule.from_item.upper() == req_from and rule.to_item.upper() == req_to:
                if rule.verdict is CompatibilityVerdict.PROHIBITED:
                    prohibited_reasons.append(
                        f"Substitution {rule.from_item} -> {rule.to_item} is prohibited "
                        f"({rule.knowledge_id}: {item.statement})."
                    )
                elif rule.verdict is CompatibilityVerdict.REQUIRES_SPECIALIST:
                    mandatory_reasons.append(
                        f"Substitution {rule.from_item} -> {rule.to_item} requires "
                        f"specialist review ({rule.knowledge_id}: {item.statement})."
                    )
                    set_topic(item.topic)

    # 2. Check referenced assets for safety_sensitive or R-22 refrigerant during gas top-up
    referenced_asset_ids: set[str] = set()
    for change_item in slots.items.value or []:
        referenced_asset_ids.update(change_item.asset_ids)

    assets_by_id = {asset.asset_id: asset for asset in assets}
    has_gas_topup = any((it.rate_code or "") == "gas_topup" for it in (slots.items.value or []))
    for asset_id in sorted(referenced_asset_ids):
        asset = assets_by_id.get(asset_id)
        if asset is None:
            continue
        if asset.attributes.get("safety_sensitive") is True:
            mandatory_reasons.append(f"Asset {asset_id} is flagged safety_sensitive.")
            asset_topic = asset.attributes.get("review_topic")
            if isinstance(asset_topic, str):
                set_topic(asset_topic)
        if has_gas_topup and str(asset.attributes.get("refrigerant", "")).upper() == "R-22":
            mandatory_reasons.append(
                f"Asset {asset_id} uses legacy R-22 refrigerant; "
                "top-up/substitution requires specialist review."
            )
            set_topic("hvac.refrigerant")

    # Also detect R-22 mention in notes/description when gas_topup is requested
    if has_gas_topup and topic is None:
        combined_text = " ".join(
            [
                slots.notes.value or "",
                *(it.description for it in (slots.items.value or [])),
            ]
        ).upper()
        if "R-22" in combined_text or "R22" in combined_text:
            mandatory_reasons.append(
                "Gas top-up involves R-22 refrigerant; specialist review is mandatory."
            )
            set_topic("hvac.refrigerant")

    # 3. Restriction clauses requiring specialist review
    for clause in agreement_version.clauses:
        if clause.kind is not ClauseKind.RESTRICTION:
            continue
        if clause.structured.get("requires_specialist") is not True:
            continue
        clause_topic = clause.structured.get("topic")
        action = clause.structured.get("action")
        triggered = False
        if isinstance(action, str):
            for change_item in slots.items.value or []:
                if (change_item.rate_code or "").lower() == action.lower() or action.replace(
                    "_", " "
                ).lower() in change_item.description.lower():
                    triggered = True
            if substitution is not None and "substitution" in action.lower():
                if not prohibited_reasons and any(
                    rule.verdict is CompatibilityVerdict.REQUIRES_SPECIALIST
                    for _, rule in rules
                    if rule.from_item.upper() == substitution.from_item.upper()
                    and rule.to_item.upper() == substitution.to_item.upper()
                ):
                    triggered = True
        if triggered and isinstance(clause_topic, str):
            msg = (
                f"Agreement clause {clause.clause_id} mandates specialist review "
                f"for {clause_topic}."
            )
            if msg not in mandatory_reasons:
                mandatory_reasons.append(msg)
            set_topic(clause_topic)

    # 4. Uncertain classification -> mandatory review
    if classification.verdict is ClassificationVerdict.UNCERTAIN:
        mandatory_reasons.append("Classification is uncertain; specialist review is required.")

    # 5. Mandatory topic from policy if topic matched
    if topic is not None and topic in policy.mandatory_review_topics:
        policy_reason = f"Topic '{topic}' is in tenant mandatory review topics."
        if policy_reason not in mandatory_reasons:
            mandatory_reasons.append(policy_reason)

    # Prohibited compatibility overrides reviewability: option is infeasible, not reviewable
    if prohibited_reasons:
        return ReviewRequirement(
            required=False,
            mandatory=False,
            mandatory_reasons=[],
            reasons=prohibited_reasons,
            topic=None,
            prohibited=True,
            prohibited_reasons=prohibited_reasons,
        )

    if mandatory_reasons:
        reasons.extend(mandatory_reasons)
        if topic is None:
            topic = (
                policy.mandatory_review_topics[0] if policy.mandatory_review_topics else "general"
            )
        return ReviewRequirement(
            required=True,
            mandatory=True,
            mandatory_reasons=mandatory_reasons,
            reasons=reasons,
            topic=topic,
        )

    if user_requested:
        default_topic = (
            policy.mandatory_review_topics[0] if policy.mandatory_review_topics else "general"
        )
        return ReviewRequirement(
            required=True,
            mandatory=False,
            mandatory_reasons=[],
            reasons=["Worker requested specialist review."],
            topic=default_topic,
        )

    return ReviewRequirement(
        required=False,
        mandatory=False,
        mandatory_reasons=[],
        reasons=[],
        topic=None,
    )
