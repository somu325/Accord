# Phase 1 — Domain core & persistence

**Goal:** a pure, well-tested domain layer (money, IDs, entities, state machine), tenant-scoped versioned
repositories with in-memory and Firestore implementations, an append-only audit trail, and canonical seed data
in both services. Spec refs: [PRODUCT_SPEC §09](../PRODUCT_SPEC.md), [DOMAIN §1–3, §8](../DOMAIN.md).

---

## P1-T1 — Domain primitives
- **Depends on:** P0 · **Touches:** `apps/api/src/accord_api/domain/{money,ids,clock,hashing,quantities}.py`, tests

**Scope**
- `Money` (frozen Pydantic/dataclass): `amount_minor: int`, `currency: str` (ISO-4217, 3 upper letters);
  `+`/`-` same currency only (else `CurrencyMismatchError`); `multiply(qty:int)`; `apply_bp(bp:int)` with half-up rounding;
  `zero(currency)`; rejects `float` and `bool` input at construction.
- `Quantity` (`value:int ≥ 0`, `unit` enum per DOMAIN §1).
- `IdFactory` protocol + `UlidIdFactory` + `SequentialIdFactory` (tests) producing prefixed IDs.
- `Clock` protocol + `SystemClock` + `FrozenClock` (default `2026-12-07T04:30:00Z`), always tz-aware UTC.
- `canonical_json(obj) -> bytes` and `sha256_hex(obj) -> str` (sorted keys, no whitespace, Money/datetime/Enum encoders).

**Tests:** hypothesis property tests (associativity of addition, rounding never off by > 1 minor unit,
float rejection); canonical JSON stable across key order.

## P1-T2 — Domain entities & state machine
- **Depends on:** P1-T1 · **Touches:** `domain/models.py`, `domain/state_machine.py`, `domain/errors.py`, tests

**Scope**
- Pydantic v2 models for every entity in DOMAIN §2 (strict types, `extra="forbid"`), enums for all states/kinds.
- `state_machine.py`: transition table exactly as DOMAIN §3; `transition(change, to_state, *, reason) -> Change`
  raises `IllegalTransitionError`; helper `requires_new_revision(state) -> bool`; `is_terminal(state)`.
- `ChangeSlots` helpers: `missing_required_slots()`, `with_slot(name, value, source)` (new slot status `proposed`),
  `confirm_all()`.

**Tests:** table-driven: every allowed transition passes, every other pair fails (generate the full cross product);
revision from `executing`/`posted` refused.

## P1-T3 — Repository layer (memory + Firestore)
- **Depends on:** P1-T2 · **Touches:** `repositories/**`, `container.py`, `tests/contract/**`

**Scope**
- Protocols per aggregate: `AgreementRepo`, `RateCardRepo`, `PolicyRepo`, `KnowledgeRepo`, `UserRepo`, `TenantRepo`,
  `ChangeRepo` (change + revisions + options), `ReviewRepo`, `ApprovalRepo`, `ExecutionRepo`, `LedgerRepo`, `AuditRepo`, `VoiceSessionRepo`
  (later phases may extend; start with the methods needed by P1–P2 plus `get/list/put`).
- Every method takes `tenant_id: str` first. Writes use optimistic concurrency: `update(tenant_id, entity, expected_version)`
  raises `StaleVersionError`. Firestore implementation uses transactions; layout `tenants/{tenant_id}/{collection}/{id}`.
- `memory/` implementation with the same semantics (deep copies on read/write — no shared mutable objects).
- `container.py`: builds repos from `settings.storage_backend`.
- **Contract test suite** in `tests/contract/` parametrised over `["memory", "firestore"]`; Firestore param is marked
  `firestore` (runs only in CI `stack`). Must cover: CRUD, stale version, cross-tenant read returns `None`/not found, list filters.
- Same pattern in mockbiz for `WorkOrderRepo`, `InventoryRepo`, `ScheduleRepo`, `BillingRepo`, `IdempotencyRepo` (interfaces + memory + Firestore; endpoints come in P5).

## P1-T4 — Audit service
- **Depends on:** P1-T3 · **Touches:** `services/audit_service.py`, `domain/redaction.py`, tests

**Scope**
- `AuditService.record(actor, event_type, *, change_id=None, revision=None, details={}, latency_ms=None)`;
  correlation id taken from request context (contextvar set by middleware).
- `redact(details)`: masks keys matching `token|secret|password|api_key|authorization|audio` and phone/email patterns.
- Audit repo is append-only: no update/delete methods exist.

**Tests:** redaction, append-only behaviour, correlation id propagation.

## P1-T5 — Seed data (api + mockbiz)
- **Depends on:** P1-T3 · **Parallel-safe with:** P1-T4 · **Touches:** `apps/api/src/accord_api/seed/**`, `apps/mockbiz/src/mockbiz/seed/**`

**Scope**
- Encode **exactly** the seed in [DOMAIN §8](../DOMAIN.md#8-seed-data-canonical--both-apps-must-match-these-ids) as typed Python data.
- `python -m accord_api.seed [--reset]` and `python -m mockbiz.seed [--reset]`; idempotent upsert; `--reset` wipes tenant data first
  (refused when `ACCORD_ENV=prod`).
- On startup: if `SEED_ON_STARTUP` and the store has no `t_acme` tenant → seed.
- Temporary read-only debug endpoints are **not** allowed; verification is via tests and P2 APIs.
- Startup emits one structured log line `event=seed.completed` with entity counts (or `event=seed.skipped` when data exists).

**Tests:** seed integrity (every agreement references an existing rate card version; every work order references an existing agreement id;
user roles/limits as in table; AGR-001 has AC-07 with R-22); seeding twice yields identical data.

---

## Checkpoints

| ID | Checkpoint | Verify |
|---|---|---|
| CP-1.1 | No float can enter `Money`; mixed-currency arithmetic raises | [agent] property tests |
| CP-1.2 | State machine table matches DOMAIN §3 exactly (exhaustive test) | [agent] |
| CP-1.3 | Repository contract suite passes on memory | [agent] |
| CP-1.4 | Same suite passes on Firestore emulator | [ci] `stack` → `make test-stack` |
| CP-1.5 | Cross-tenant read through any repo returns not-found | [agent] + [ci] |
| CP-1.6 | Stale-version update raises on both backends | [agent] + [ci] |
| CP-1.7 | Stack starts seeded (api + mockbiz logs show seeding once; restart doesn't duplicate) | [ci] |
| CP-1.8 | Audit repo has no mutation besides append; secrets redacted | [agent] |

## Breakpoints (owner stops — see [END_TO_END_PLAN.md](END_TO_END_PLAN.md) for full check steps)

No task listed under **Blocks** may start until the breakpoint is ticked in [STATUS.md](STATUS.md).

| ID | Type | Blocks | Owner action | Where |
|---|---|---|---|---|
| BP-1.1 | 🔍 REVIEW | P1-T3 | State machine + models match DOMAIN | phone |
| BP-1.2 | 🔍 REVIEW | P1-T4, P1-T5 | Repo pattern green on Firestore | phone |
| BP-1.3 | 🛑 GATE | P2 | Seed matches DOMAIN §8 | phone |

## Owner verification
- [phone] CI green; skim P1-T5 PR's seed table against DOMAIN §8 (names, limits, prices).
- [laptop, optional] `make reset` then open the Firestore emulator data via `make logs` (seed log lines).
