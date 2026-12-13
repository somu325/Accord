# Phase 8 — Reconciliation & operations

**Goal:** after posting, Accord tracks completion, invoicing and payment as independent events, flags mismatches
and unbilled authorized work, supports amendments instead of edits, and gives operations a ledger, exceptions and
performance view. Spec refs: [PRODUCT_SPEC §04 F12, §05 step 9, §07 operations dashboard, §09](../PRODUCT_SPEC.md).

---

## P8-T1 — mockbiz completion, invoice & payment
- **Depends on:** P5 · **Touches:** `apps/mockbiz/**`

**Scope**
- `POST /work-orders/{id}/complete {completed_items, completed_at}`; `POST /billing/invoices {work_order_id, billing_item_ids, amount}`
  (may differ from draft to simulate discrepancies); `POST /billing/payments {invoice_id, amount}`; `GET` endpoints for each. Idempotent like P5.

## P8-T2 — Reconciliation service & ledger
- **Depends on:** P8-T1 · **Touches:** `domain/reconciliation.py`, `services/reconciliation_service.py`, `api/v1/changes.py`, `api/v1/ops.py`, tests

**Scope**
- `POST /api/v1/changes/{id}/reconcile` (ops): reads completion/invoice/payment from mockbiz, updates `LedgerEntry` and state
  (`posted → completed → invoiced → reconciled` only as each event is actually present — never inferred from approval).
- Discrepancy codes: `invoiced_more_than_approved`, `invoiced_less_than_approved`, `completed_not_invoiced` (unbilled authorized work),
  `invoiced_not_completed`, `paid_differs_from_invoiced`, `billed_without_approval`.
- `GET /api/v1/ops/ledger` (approved / completed / invoiced / paid totals + rows) and `GET /api/v1/ops/exceptions` (adds discrepancies,
  stale approvals, failed actions, pending reviews with age).

**Tests:** each discrepancy code; reconciliation is idempotent; matched case reaches `reconciled`.

## P8-T3 — Amendments
- **Depends on:** P8-T2 · **Touches:** `services/change_service.py`, `api/v1/changes.py`, tests

**Scope**
- `POST /api/v1/changes/{id}/amend` (ops) on `posted|completed|invoiced` → new Change with `amends_change_id`, pre-filled slots; original untouched.
- Compensating actions (e.g. release reservation, credit billing item) are planned through the normal option/approval/execute flow — never direct.

**Tests:** original change's records unchanged after amendment; amendment requires its own approvals.

## P8-T4 — Ops dashboard v2
- **Depends on:** P8-T2, P6-T5 · **Touches:** `apps/web/src/features/ops/**`, `api/v1/ops.py` (`/ops/summary`, `/ops/metrics`)

**Scope**
- Tabs: Changes · Exceptions · Ledger · Performance.
- Ledger: approved vs completed vs invoiced vs paid per change and totals, discrepancy badges, "Reconcile" action, simulate completion/invoice
  buttons (non-prod only, calls mockbiz through new api admin endpoints).
- Performance: first-audio latency p50/p95, full transaction duration (created→posted, excluding human wait shown separately),
  tool latency, escalation counts, approvals pending by age.

---

## Checkpoints

| ID | Checkpoint | Verify |
|---|---|---|
| CP-8.1 | Completed/invoiced/paid tracked independently; never inferred | [agent] |
| CP-8.2 | Every discrepancy code covered by a test and visible in exceptions | [agent] |
| CP-8.3 | Unbilled authorized work flagged | [agent] |
| CP-8.4 | Posted history immutable; amendments create linked changes | [agent] |
| CP-8.5 | Dashboard e2e: complete + invoice with mismatch → discrepancy badge | [ci] e2e |

## Breakpoints (owner stops — see [END_TO_END_PLAN.md](END_TO_END_PLAN.md) for full check steps)

No task listed under **Blocks** may start until the breakpoint is ticked in [STATUS.md](STATUS.md).

| ID | Type | Blocks | Owner action | Where |
|---|---|---|---|---|
| BP-8.1 | 🔍 REVIEW | P8-T3, P8-T4 | Discrepancy rules tested | phone |
| BP-8.2 | 🛑 GATE | P9 | Ledger + metrics | phone |

## Owner verification
- [phone] Screenshot artifacts of the Ledger and Performance tabs.
