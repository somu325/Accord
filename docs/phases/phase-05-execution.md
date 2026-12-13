# Phase 5 — Execution & mock business systems

**Goal:** an authorized change is executed against mockbiz through a journaled, idempotent, re-validated plan.
Results are verified by reading back; failures are explicit and resumable; nothing is marked `posted` unless true.
Spec refs: [PRODUCT_SPEC §04 F10, §05 steps 7–8, §09 consistency rules, §11](../PRODUCT_SPEC.md); [DOMAIN §2 ExecutionAction, §5 mockbiz](../DOMAIN.md).

---

## P5-T1 — mockbiz business APIs + idempotency
- **Depends on:** P4 · **Touches:** `apps/mockbiz/**`

**Scope**
- Mutations (all require `Idempotency-Key` and `X-Internal-Caller`; tenant in query/body is acceptable here because only the api calls mockbiz):
  - `PATCH /work-orders/{id}` `{expected_version, changes: {added_items, scheduled_date, notes, linked_change_id}}` → 409 on version mismatch.
  - `POST /inventory/reservations` `{sku, quantity, work_order_id}` → 409 `insufficient_stock`.
  - `POST /schedule/reservations` `{user_id, date, minutes, work_order_id}` → 409 `slot_unavailable`.
  - `POST /billing/items` `{work_order_id, lines, total, change_id}` → status `draft` (never charged).
- `GET /actions/{idempotency_key}` → stored result or 404.
- Same key + same payload → original result (`Idempotent-Replay: true`); same key + different payload → 422.

**Tests:** each endpoint happy/conflict; replay semantics; Firestore-marked versions of the idempotency tests.

## P5-T2 — mockbiz fault injection & admin
- **Depends on:** P5-T1 · **Parallel-safe with:** P5-T3 · **Touches:** `apps/mockbiz/**`

**Scope**
- `POST /admin/faults {endpoint, mode: timeout|error_500|conflict, count, commit_before_fault: bool}`; `DELETE /admin/faults`.
  `commit_before_fault=true` simulates "write happened but response lost" (critical for unknown-outcome handling).
- `POST /admin/reset` re-seeds. Both disabled (404) unless `MOCKBIZ_FAULTS_ENABLED` and `ACCORD_ENV != prod`.

**Tests:** each fault mode; disabled in prod.

## P5-T3 — Execution plan & action journal
- **Depends on:** P5-T1 · **Parallel-safe with:** P5-T2 · **Touches:** `domain/execution_plan.py`, `repositories/*execution*`, `adapters/mockbiz_client.py`, tests

**Scope**
- `build_plan(change, revision, option, job) -> [PlannedAction]` ordered: reserve_inventory → reserve_schedule → update_work_order → create_billing_item
  (billing only when total > 0). Deterministic idempotency keys (DOMAIN §2).
- Journal: persist every action before sending (`pending`), mark `sent`, then `succeeded`/`failed`/`unknown` (timeouts).
- MockbizClient mutation methods return typed results and distinguish retryable vs non-retryable errors.

**Tests:** plan for demo option; included-only change has no billing action; keys stable.

## P5-T4 — Execute & resume endpoints
- **Depends on:** P5-T2, P5-T3 · **Touches:** `services/execution_service.py`, `api/v1/changes.py`, tests, smoke

**Scope**
- `POST /api/v1/changes/{id}/execute {revision, option_id}`:
  1. CAS transition `authorized → executing` (second concurrent call gets 409);
  2. **re-validate**: agreement version unchanged, rate card version unchanged, approvals valid & unexpired & matching hash,
     review accepted, stock/slot still available (fresh reads) — any failure → back to `authorized`/`expired` with `denied`/`stale_version` and nothing sent;
  3. run the journal; on `unknown` query `GET /actions/{key}` to resolve; retry retryable failures (max 2) with the **same** key;
  4. verify by reading the work order back (version incremented, linked_change_id present);
  5. all succeeded → `posted`; some → `partially_failed` (207); none → `failed`.
- `POST /api/v1/changes/{id}/resume` (ops): re-runs non-succeeded actions with the same keys.
- Response contains actual external IDs and statuses — this is what voice will read out later.
- Smoke: full demo path via API (create → evaluate → select → review accept → approvals → execute) ends `posted`.

**Tests:** happy path; duplicate execute → no duplicate writes; timeout with `commit_before_fault` resolves to succeeded via `/actions`;
inventory changed between approval and execute → nothing posted; partial failure then resume → posted.

## P5-T5 — Timeline API
- **Depends on:** P5-T4 · **Touches:** `services/timeline_service.py`, `api/v1/changes.py`, tests

**Scope**
- `GET /api/v1/changes/{id}/timeline` merges audit events + execution actions sorted by time: `{at, kind, actor, summary, status, external_id, latency_ms, revision}`.

---

## Checkpoints

| ID | Checkpoint | Verify |
|---|---|---|
| CP-5.1 | At least one real Firestore-backed business write per demo execute (before/after work order differs) | [ci] `stack` smoke |
| CP-5.2 | Zero duplicate posts on repeated execute / retries | [agent] + [ci] |
| CP-5.3 | Unknown outcomes resolved via idempotency lookup | [agent] |
| CP-5.4 | Preconditions re-validated immediately before writes | [agent] |
| CP-5.5 | `posted` only when all writes verified; partial failure visible and resumable | [agent] |
| CP-5.6 | Unauthorized / blocked changes never reach mockbiz (spy client asserts zero calls) | [agent] |
| CP-5.7 | Timeline shows tool name, timestamps, results, external IDs | [agent] |

## Breakpoints (owner stops — see [END_TO_END_PLAN.md](END_TO_END_PLAN.md) for full check steps)

No task listed under **Blocks** may start until the breakpoint is ticked in [STATUS.md](STATUS.md).

| ID | Type | Blocks | Owner action | Where |
|---|---|---|---|---|
| BP-5.1 | 🔍 REVIEW | P5-T2, P5-T3 | mockbiz contract strict | phone |
| BP-5.2 | 🛑 GATE | P6-T5, P7-T1, P8-T1 | Demo change posted, no duplicates | phone |

## Owner verification
- [phone] CI green; in P5-T4 PR read the smoke output showing `posted` + WO-1001 version bump.
- [laptop, optional] run `make smoke`, then http://localhost:8100/docs → GET `/work-orders/WO-1001`.
