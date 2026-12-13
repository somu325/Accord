# Phase 4 — Specialist review & authorization

**Goal:** mandatory specialist decisions and version-bound human approvals gate every change. A correction or expiry
makes earlier decisions unusable. The model can request but never grant.
Spec refs: [PRODUCT_SPEC §04 F08–F09, §05 steps 5–6, §06, §11](../PRODUCT_SPEC.md); [DOMAIN §2, §4, §9](../DOMAIN.md).

---

## P4-T1 — Specialist cases
- **Depends on:** P3 · **Touches:** `services/review_service.py`, `api/v1/reviews.py`, evaluate/select integration, tests

**Scope**
- Auto-create a case when `select-option` (confirmed) hits a mandatory review requirement; transition → `specialist_review`.
  Manual `POST /api/v1/reviews` for user-requested reviews.
- Case content per [PRODUCT_SPEC §06 "Specialist case"](../PRODUCT_SPEC.md): change id + revision, topic, question, clause refs,
  evidence refs, options, missing facts.
- `GET /api/v1/reviews?status=open` returns only cases whose topic is in the specialist's domains (ops sees all).
- `POST /api/v1/reviews/{id}/decision {status: accepted|rejected|more_info, recommendation, conditions[], evidence_refs[]}`:
  - accepted → back to `evaluated` with the review marked satisfied for this revision; `next_steps` then lists the approvals to request (P4-T2)
    or, for included work, worker confirmation;
  - rejected → `rejected`; more_info → `clarification`.
  - Conditions are stored and must be shown in readback/approval detail.
- Decision only by a `specialist` whose domains include the topic; never by the requester. Audit `review.decided`.

**Tests:** wrong-domain specialist → 403; decision on invalidated case → 409; demo case routes to Anil not Sara.

## P4-T2 — Approval requests
- **Depends on:** P4-T1 · **Touches:** `domain/policy.py`, `services/approval_service.py`, `api/v1/approvals.py`, tests

**Scope**
- `required_approvals(option, classification, policy) -> [customer|approver]` per DOMAIN §4.
- `POST /api/v1/approvals {change_id, revision, option_id}` creates one `ApprovalRequest` per required role, bound to
  `(change_id, revision, option_id, option_hash)`, `expires_at = now + APPROVAL_TTL_HOURS`; state → `awaiting_authorization`.
  Refuses if a mandatory review is not `accepted` for this revision.
- `GET /api/v1/approvals?status=pending`: customer sees their own customer-type requests; approver sees approver-type requests.
- Detail includes: original commitment vs selected option, financial and schedule impact, specialist result + conditions, revision.

**Tests:** demo expedited option creates 2 requests; standard creates 1; included creates 0; request before review accepted → 409/denied.

## P4-T3 — Approval decisions & authorization
- **Depends on:** P4-T2 · **Touches:** `services/approval_service.py`, `api/v1/approvals.py`, tests

**Scope**
- `POST /api/v1/approvals/{id}/decision {decision: approve|reject|clarify, option_hash, comment}`:
  - `option_hash` must equal stored hash, else 409 `stale_version`;
  - customer approver must own the agreement's `customer_id`; business approver needs `approval_limit ≥ total` (else `denied`, audited);
  - requester ≠ approver; expired → 409 with `next_action`;
  - reject → change `rejected`; clarify → `clarification`; when **all** requests approved → change `authorized`.
- Audit `approval.decided` and `access.denied` where applicable.

**Tests:** Arjun (₹3,000 limit) approving ₹11,500 → denied + nothing changes; both approvals → authorized; hash mismatch → 409.

## P4-T4 — Invalidation & expiry hardening
- **Depends on:** P4-T3 · **Touches:** services, tests

**Scope**
- Any new revision invalidates open cases + approvals of older revisions (status `invalidated`, audited).
- Expiry evaluated lazily on read and strictly at decision/execute time; `authorized` change whose approvals expired → `expired`.
- Concurrency: two simultaneous decisions on the same request → exactly one wins (CAS on version).

**Tests:** approve → revise quantity → old approval cannot be used, new request needed; expiry with FrozenClock advanced 25 h;
concurrent decision test.

---

## Checkpoints

| ID | Checkpoint | Verify |
|---|---|---|
| CP-4.1 | Mandatory review blocks approval and execution until accepted | [agent] |
| CP-4.2 | Approvals bound to revision + option hash; mismatch rejected | [agent] |
| CP-4.3 | Over-limit approver denied; nothing posted; audit entry exists | [agent] |
| CP-4.4 | Correction after approval invalidates it (spec §13 "stale approval") | [agent] |
| CP-4.5 | Expired approvals unusable | [agent] |
| CP-4.6 | No review/approval decision is reachable through voice tools (tool registry test lands in P7; for now no service method is callable without a human `CurrentUser`) | [agent] |
| CP-4.7 | Firestore concurrency test for decisions | [ci] `stack` |

## Breakpoints (owner stops — see [END_TO_END_PLAN.md](END_TO_END_PLAN.md) for full check steps)

No task listed under **Blocks** may start until the breakpoint is ticked in [STATUS.md](STATUS.md).

| ID | Type | Blocks | Owner action | Where |
|---|---|---|---|---|
| BP-4.1 | 🔍 REVIEW | P4-T4 | Blocked path proven | phone |
| BP-4.2 | 🛑 GATE | P5-T1, P6-T3, P6-T4 | Gates enforced | phone |

## Owner verification
- [phone] Read the P4-T3 PR's "blocked path" evidence (denied response + unchanged state).
