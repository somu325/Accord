# Phase 3 — Rules, pricing, options & escalation

**Goal:** given a change revision, Accord deterministically classifies it against the agreement, prices grounded
alternatives (including status quo), flags unknowns instead of inventing values, decides whether a specialist is
mandatory, and produces a read-back for the selected option.
Spec refs: [PRODUCT_SPEC §04 F04/F06/F07/F08, §05 steps 3–4, §06](../PRODUCT_SPEC.md); [DOMAIN §4](../DOMAIN.md#4-policy-rules-deterministic-domainpolicypy-domainescalationpy).

All logic in `domain/` is **pure** (inputs → outputs). Services gather inputs from repos/mockbiz.

---

## P3-T1 — Entitlement classifier
- **Depends on:** P2 · **Touches:** `domain/entitlement.py`, tests

**Scope**
- `classify(revision_slots, agreement_version, rate_card) -> Classification` using the ordered rules in DOMAIN §4.
- Uses only `Clause.structured`; cites `clause_id`s in `citations`; reasons are short human strings.
- Covered work never becomes billable ("do not charge for included work").

**Tests (table-driven from seed):** filter clean on AC-03 → included (C2); service banquet unit → billable (C3);
live-line work on AGR-002 → prohibited; unknown item "solar panel wash" → uncertain; mixed included+billable → billable with
included lines priced at 0.

## P3-T2 — Pricing & impact engine
- **Depends on:** P3-T1 · **Parallel-safe with:** P3-T3 · **Touches:** `domain/pricing.py`, `adapters/mockbiz_client.py` (read inventory/slots), mockbiz read endpoints for inventory & slots, tests

**Scope**
- `price_lines(items, rate_card) -> [PricedLine]`, `expedite(lines, policy) -> surcharge line` (DOMAIN §4 pricing rule), totals in `Money`.
- `schedule_feasibility(requested_date, labour_minutes, slots, clock, policy)` → feasible/infeasible/unknown + earliest feasible date.
- `inventory_feasibility(required_materials, stock)`.
- mockbiz: `GET /inventory?tenant_id=`, `GET /schedule/slots?tenant_id=&user_id=` (read-only).
- Unknown rate / missing stock data → `missing` entries, never a guessed number.

**Tests:** exact demo numbers from DOMAIN §8 (₹9,700 standard, ₹11,500 expedited); rounding half-up; R-32 stock 0 → infeasible;
missing rate → missing, total excludes it and option feasibility `unknown`.

## P3-T3 — Escalation policy
- **Depends on:** P3-T1 · **Parallel-safe with:** P3-T2 · **Touches:** `domain/escalation.py`, tests

**Scope**
- `review_requirement(classification, slots, assets, compatibility_rules, knowledge, policy, user_requested) -> ReviewRequirement{required: bool, mandatory_reasons: [..], topic}`.
- Implements every mandatory trigger in DOMAIN §4; routine cases → not required.
- Conflicting knowledge (two published items for same topic with different verdicts) → mandatory.
- Revoked knowledge items are ignored.

**Tests:** R-22→R-410A requires `hvac.refrigerant`; R-410A→R-32 prohibited → option infeasible, not reviewable; routine extra-unit service → no review;
user-requested specialist → required (non-mandatory reason).

## P3-T4 — Options + evaluate endpoint
- **Depends on:** P3-T2, P3-T3 · **Touches:** `domain/options.py`, `services/evaluation_service.py`, `api/v1/changes.py`, tests, smoke

**Scope**
- `generate_options(...)` → always `status_quo` (no change, ₹0) + `standard` + `expedited` when a requested date is earlier than
  standard lead time and expedite is allowed + `substitution` variants when applicable. Each with `option_hash`, assumptions, missing.
- `POST /api/v1/changes/{id}/evaluate {revision}`: missing required slots → state `clarification` with `issues`;
  otherwise store classification + options on the revision, transition to `evaluated`, attach `review_requirement`;
  `prohibited` → `rejected` with reason. Audit `change.evaluated` with option totals.
- Re-evaluating the same revision is idempotent (same options/hashes).
- Smoke: create the demo change as Ravi and evaluate → 3+ options returned.

**Tests:** demo scenario returns status_quo/standard/expedited with exact totals and `requires_specialist=true`;
evaluation of stale revision → 409; hash stable across runs.

## P3-T5 — Select option & read-back
- **Depends on:** P3-T4 · **Touches:** `domain/readback.py`, `services/change_service.py`, `api/v1/changes.py`, tests

**Scope**
- `POST /api/v1/changes/{id}/select-option {revision, option_id, confirmed}`: validates option belongs to current revision and is feasible;
  stores `selected_option_id`; returns `readback` = deterministic text (English template + structured facts: items, quantities,
  date, total, approvals needed, review needed). `confirmed=false` returns readback without storing confirmation.
- When `confirmed=true`: slots marked `confirmed`; if no review and no approval needed (included work) → transition `authorized`.
- Returns `next_steps` (e.g. `["specialist_review:hvac.refrigerant", "customer_approval", "business_approval"]`).

**Tests:** readback mentions every material number; included-only change goes straight to `authorized`; infeasible option refused (422).

---

## Checkpoints

| ID | Checkpoint | Verify |
|---|---|---|
| CP-3.1 | Covered work is never priced (> 0) — property test over random included items | [agent] |
| CP-3.2 | Demo numbers exact: ₹9,700 / ₹11,500, approvals = customer / customer+business | [agent] |
| CP-3.3 | Missing rates/stock produce `missing`, never invented values | [agent] |
| CP-3.4 | Mandatory review triggers each have a test | [agent] |
| CP-3.5 | Status quo option always present | [agent] |
| CP-3.6 | Evaluate is idempotent; option hashes stable | [agent] |
| CP-3.7 | Smoke evaluates the demo change on real Firestore + mockbiz | [ci] `stack` |

## Breakpoints (owner stops — see [END_TO_END_PLAN.md](END_TO_END_PLAN.md) for full check steps)

No task listed under **Blocks** may start until the breakpoint is ticked in [STATUS.md](STATUS.md).

| ID | Type | Blocks | Owner action | Where |
|---|---|---|---|---|
| BP-3.0 | ⏸ DECISION | P3-T1 | Confirm policy & price values | phone |
| BP-3.1 | 🔍 REVIEW | P3-T4 | Demo totals exact | phone |
| BP-3.2 | 🛑 GATE | P4, P6-T1 | Evaluate response correct | phone |

## Owner verification
- [phone] In P3-T4 PR, check the pasted evaluate response for the demo scenario matches DOMAIN §8 numbers.
