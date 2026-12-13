# Accord — End-to-end delivery plan

The master plan from empty repo to demo-ready MVP. It covers every phase: objective, entry criteria,
step-by-step task breakdown, **checkpoints**, **breakpoints**, exit criteria, risks and rollback.

- Task scope and acceptance criteria: the phase files `phase-XX-*.md` (authoritative for *what* to build).
- This document: *order, steps, stop points and verification* (authoritative for *how and when*).
- Progress: [STATUS.md](STATUS.md) (tasks **and** breakpoints).

---

## 1. Checkpoints vs breakpoints

| | **Checkpoint (CP-x.y)** | **Breakpoint (BP-x.y)** |
|---|---|---|
| What | A verifiable fact that must be true ("stale approvals cannot post") | A **stop**: no further tasks start until the owner clears it |
| Who verifies | Agent (tests), CI, or owner | Always the **owner** |
| Where recorded | PR "Checkpoints" table | STATUS.md "Breakpoints" list (`[x]` = cleared) |
| If it fails | The PR is not merged | Work pauses; owner fixes direction (fix task, doc change or decision) |

### Breakpoint types
| Icon | Type | Meaning |
|---|---|---|
| ⏸ | **DECISION** | The owner must decide or provide something (key, policy value, cloud project) |
| 🔍 | **REVIEW** | A foundational pattern was just built; check it *before* other tasks copy it |
| 🛑 | **GATE** | End of phase: exit criteria must hold before the next phase starts |

### How a breakpoint works
1. Each breakpoint lists **Blocks:** the tasks that may not start until it's cleared.
2. Agents check STATUS.md before starting: if a breakpoint blocking their task is not `[x]`, they **stop** and reply
   "Blocked by BP-x.y" (no PR).
3. The owner does the **Check** steps (mostly on the phone), then ticks the breakpoint in STATUS.md (GitHub mobile:
   edit file → commit directly to a `bp/…` branch → PR → merge; or include "tick BP-x.y" in the next task's prompt).
4. **If the check fails:** follow "If it fails". Usually: start a fix task `[P3-FIX-1] …` with the same Codex prompt
   shape, or a `[DOCS] …` PR that changes the rule. Never clear a breakpoint you have not actually checked.

### Automatic stop rules (breakpoints that can trigger at any time)
| ID | Trigger | Who stops | What happens |
|---|---|---|---|
| STOP-1 | A task would change a safety invariant (AGENTS.md §4), PRODUCT_SPEC, or the state machine beyond its task | Agent | Draft `[BLOCKED]` PR with the exact decision needed |
| STOP-2 | A dependency task is not merged, or a blocking breakpoint is not cleared | Agent | No PR; reply "Blocked by …" |
| STOP-3 | Work would touch files owned by a task in the `Parallel:` line | Agent | `[BLOCKED]` PR |
| STOP-4 | `make check` cannot pass for reasons outside the task (environment, upstream bug) | Agent | `[BLOCKED]` PR with log excerpt; owner launches a fix task |
| STOP-5 | `main` CI is red | Owner | Launch no new feature tasks; only a fix task until green |
| STOP-6 | The same task failed twice (red CI or scope drift) | Owner | Split the task into smaller tasks in the phase file (`[DOCS]` PR), then retry |
| STOP-7 | A merged change contradicts a previous agent log's Handoff | Agent | Note it in its log under Decisions as **[deviation]**; if it breaks callers → STOP-1 |

---

## 2. Roadmap at a glance

| Phase | Tasks | Breakpoints | Milestone reached at exit |
|---|---|---|---|
| P0 Foundation | 4 | BP-0.1 ⏸ · BP-0.2 🔍 · BP-0.3 🛑 | **M0 Walking skeleton**: 4 services healthy, CI green |
| P1 Domain core | 5 | BP-1.1 🔍 · BP-1.2 🔍 · BP-1.3 🛑 | Seeded data, state machine, repositories |
| P2 Identity & core API | 4 | BP-2.1 🔍 · BP-2.2 🛑 | Authenticated, tenant-safe API |
| P3 Rules & options | 5 | BP-3.0 ⏸ · BP-3.1 🔍 · BP-3.2 🛑 | Grounded, priced options |
| P4 Review & authorization | 4 | BP-4.1 🔍 · BP-4.2 🛑 | Human gates enforced |
| P5 Execution | 5 | BP-5.1 🔍 · BP-5.2 🛑 | **M1 Backend MVP**: real, idempotent writes |
| P6 Web app | 6 | BP-6.1 🔍 · BP-6.2 🛑 | **M2 Clickable MVP** on phone screens |
| P7 Voice | 5 | BP-7.0 ⏸ · BP-7.1 🔍 · BP-7.2 🔍 · BP-7.3 🛑 | **M3 Voice MVP** |
| P8 Reconciliation & ops | 4 | BP-8.1 🔍 · BP-8.2 🛑 | Ledger + exceptions + metrics |
| P9 Validation & demo | 5 | BP-9.0 ⏸ · BP-9.1 🔍 · BP-9.2 🛑 | **M4 Demo-ready MVP** (spec §12 definition of done) |

Execution order and parallel waves: [CODEX_PLAYBOOK.md §2.2](../CODEX_PLAYBOOK.md). Breakpoints sit *between* waves.

```
BP-0.1 → [P0-T1 ∥ P0-T2] → BP-0.2 → P0-T3 → P0-T4 → BP-0.3
→ P1-T1 → P1-T2 → BP-1.1 → P1-T3 → BP-1.2 → [P1-T4 ∥ P1-T5] → BP-1.3
→ P2-T1 → P2-T2 → BP-2.1 → P2-T3 → P2-T4 → BP-2.2
→ BP-3.0 → P3-T1 → [P3-T2 ∥ P3-T3] → BP-3.1 → P3-T4 → P3-T5 → BP-3.2
→ [P4-T1 → P4-T2 → P4-T3 → BP-4.1 → P4-T4]  ∥  [P6-T1 → P6-T2 → BP-6.1]  → BP-4.2
→ [P5-T1 → BP-5.1 → (P5-T2 ∥ P5-T3) → P5-T4 → P5-T5]  ∥  [P6-T3 ∥ P6-T4] → BP-5.2
→ [P6-T5 → P6-T6 → BP-6.2]  ∥  [BP-7.0 → P7-T1 → P7-T2 → BP-7.1 → (P7-T3 ∥ P7-T4) → BP-7.2 → P7-T5 → BP-7.3]
   ∥  [P8-T1 → P8-T2 → BP-8.1 → (P8-T3 ∥ P8-T4) → BP-8.2]
→ BP-9.0 → [P9-T1 ∥ P9-T2] → BP-9.1 → [P9-T3 ∥ P9-T4] → P9-T5 → BP-9.2
```

---

## 3. Phase P0 — Foundation & tooling

**Objective:** three app skeletons that satisfy the existing Dockerfile contracts; `make check` passes in Codex and
`make up` brings up 4 healthy services in CI. Details: [phase-00-foundation.md](phase-00-foundation.md).

**Entry criteria:** setup PR merged to `main`; BP-0.1 cleared.

### ⏸ BP-0.1 — Environment ready (DECISION) · Blocks: P0-T1, P0-T2
- **Check (phone/browser):** setup PR merged; Codex environment `Accord` exists with setup script `bash scripts/codex-setup.sh`,
  env vars set, no secrets, internet limited to common dependencies ([playbook §1.2](../CODEX_PLAYBOOK.md)); GitHub squash-merge only.
- **Clear:** tick BP-0.1.
- **If it fails:** fix the setting; nothing to code.

### Task breakdown
**P0-T1 Python skeletons** (parallel with T2)
1. Create `apps/api` and `apps/mockbiz` projects with uv, `src/` layout, pinned Python 3.12; add runtime + dev dependencies; commit `uv.lock`.
2. `config.py` (`Settings`), `logging.py` (JSON + correlation-id middleware), `main.py` (`create_app`), health routes.
3. ruff/mypy/pytest configuration in `pyproject.toml`; markers `firestore`.
4. `export_openapi.py` stub.
5. Tests: health, correlation id, prod disables dev features. Run `make check-api check-mockbiz`.
6. Log + STATUS + PR.

**P0-T2 Web skeleton** (parallel with T1)
1. Vite React-TS with pnpm; set `packageManager`; add deps; commit `pnpm-lock.yaml`.
2. `vite.config.ts` (host, allowedHosts, polling flag, `/api` proxy with ws).
3. Router + placeholder pages + health badge; `src/lib/money.ts` + Vitest test.
4. ESLint flat config, Prettier, `nginx.conf`, `playwright.config.ts`, `e2e/smoke.spec.ts`.
5. Run `make check-web`; log + STATUS + PR.

### 🔍 BP-0.2 — Skeletons build in Docker (REVIEW) · Blocks: P0-T3
- **When:** P0-T1 and P0-T2 both merged (the `stack` CI job starts running only now).
- **Check (phone):** latest `main` CI run: `api`, `mockbiz`, `web` green; `stack` at least reaches "Start stack" successfully
  (smoke may still fail on `/health/ready` details; that's P0-T4).
- **If it fails:** launch `[P0-FIX-1] Make docker compose up healthy` with the failing log step pasted in the prompt.

**P0-T3 Contracts pipeline**
1. Implement deterministic `export_openapi` in both services.
2. Add `gen:api` script (openapi-typescript), generate `schema.d.ts`, add `client.ts` with auth + correlation id.
3. Run `make contracts`, commit outputs; prove drift detection (describe in PR).

**P0-T4 Firestore wiring & readiness**
1. Firestore client factory honoring the emulator; readiness checks (Firestore round-trip, mockbiz reachability).
2. `@pytest.mark.firestore` round-trip test per app.
3. Confirm the full `stack` job is green (up → smoke → test-stack → e2e).

**Checkpoints:** CP-0.1 … CP-0.7 (phase file).

### 🛑 BP-0.3 — Phase 0 gate · Blocks: all P1 tasks
- **Check (phone):** all CI jobs green on `main` (`detect`, `api`, `mockbiz`, `web`, `contracts`, `stack`); download `stack-artifacts`
  once and confirm the Playwright report exists.
- **Do now:** GitHub → branch ruleset → **add these jobs as required status checks** (they only became selectable now).
- **Optional (laptop):** `make up` → http://localhost:5173 shows health "ok" → `make down`.
- **If it fails:** fix task; P1 must not start on a red or flaky stack.

**Exit criteria:** CP-0.x all ✅; required checks configured; **M0 Walking skeleton**.
**Risks:** emulator image slow to start (healthcheck has 40 retries); Windows CRLF (`.gitattributes` forces LF); uv/pnpm lockfile drift
(`--frozen` everywhere). **Rollback:** revert the offending PR; skeleton tasks are independent.

---

## 4. Phase P1 — Domain core & persistence

**Objective:** pure domain layer, versioned tenant-scoped repositories (memory + Firestore), audit trail, canonical seed.
Details: [phase-01-domain-core.md](phase-01-domain-core.md). **Entry:** BP-0.3 cleared.

### Task breakdown
**P1-T1 Domain primitives**
1. `Money` with int-only construction, same-currency arithmetic, `apply_bp` half-up.
2. `Quantity`, `IdFactory` (ULID + sequential), `Clock` (system + frozen).
3. `canonical_json` + `sha256_hex` with encoders.
4. Hypothesis property tests; `make check-api`.

**P1-T2 Entities & state machine**
1. All DOMAIN §2 models (`extra="forbid"`), enums.
2. Transition table exactly as DOMAIN §3; `transition()`, `requires_new_revision()`, `is_terminal()`.
3. Slot helpers; exhaustive cross-product transition test.

### 🔍 BP-1.1 — Domain model review (REVIEW) · Blocks: P1-T3
- **Why here:** every later task builds on these models and transitions; changing them later is expensive.
- **Check (phone, ~5 min):** in the P1-T2 PR/log, compare the transition table with [DOMAIN §3](../DOMAIN.md#3-change-state-machine);
  check `Money` has no float path; skim the Handoff in `docs/agent-log/P1-T2.md`.
- **If it fails:** `[P1-FIX-n]` task, or `[DOCS]` PR if the doc is what's wrong.

**P1-T3 Repository layer**
1. Protocols per aggregate (tenant-first signatures, `expected_version` on update).
2. Memory implementation (deep copies), Firestore implementation (transactions, `tenants/{t}/…` layout).
3. `container.py` backend selection.
4. Contract test suite parametrized `[memory, firestore]`; same pattern in mockbiz.

### 🔍 BP-1.2 — Repository pattern review (REVIEW) · Blocks: P1-T4, P1-T5
- **Check (phone):** CI `stack` → "Firestore-backed tests" step green (proves both backends behave the same);
  P1-T3 log lists the repo method conventions in Handoff (later agents copy them).
- **If it fails:** fix task before anything else uses repositories.

**P1-T4 Audit service** (parallel with T5)
1. `AuditService.record` with correlation contextvar; 2. `redact()`; 3. append-only repo; 4. tests.

**P1-T5 Seed data** (parallel with T4)
1. Encode DOMAIN §8 as typed data in both apps. 2. `python -m … seed [--reset]`, idempotent, prod-refused.
3. Seed on startup if empty; structured `seed.completed` log. 4. Integrity tests.

### 🛑 BP-1.3 — Phase 1 gate · Blocks: all P2 tasks
- **Check (phone):** CI green; compare the seed table in the P1-T5 PR with [DOMAIN §8](../DOMAIN.md#8-seed-data-canonical--both-apps-must-match-these-ids)
  (user limits, prices, R-22 on AC-07, slots).
- **If it fails:** fix the seed now; every later test and the demo depend on it.

**Exit:** CP-1.1 … CP-1.8 ✅. **Risks:** Firestore async vs sync client inconsistency (decide once in P1-T3, record in Handoff);
over-broad repo interfaces (keep only needed methods). **Rollback:** revert per task; models are additive.

---

## 5. Phase P2 — Identity, tenancy & core API

**Objective:** authenticated, tenant-scoped, permission-checked API with a single error envelope; jobs/agreements readable;
changes creatable and revisable. Details: [phase-02-identity-and-core-api.md](phase-02-identity-and-core-api.md). **Entry:** BP-1.3.

### Task breakdown
**P2-T1 Error envelope**
1. `ApiResponse[T]` + `ok()`. 2. Exception handlers for every status. 3. Tests per mapping; no stack-trace leakage.

**P2-T2 Identity, JWT, RBAC**
1. Dev-login + dev-users (404 in prod). 2. JWT issue/verify. 3. `CurrentUser` dependency.
4. Permission enum + matrix + `require()`. 5. Tests: 401/403/404 cross-tenant; prod disable.

### 🔍 BP-2.1 — Security baseline review (REVIEW) · Blocks: P2-T3
- **Check (phone):** the P2-T2 PR shows tests for missing/forged/expired tokens, wrong role, cross-tenant; no request model contains
  `tenant_id`/`user_id`/`role`.
- **If it fails:** fix before any endpoint is built on top.

**P2-T3 mockbiz client, jobs & agreements**
1. mockbiz read endpoints + internal-caller header. 2. `MockbizClient` (timeouts, GET retries) + fake.
3. Jobs and agreements routes with resource-level checks. 4. Extend `smoke.sh` (login as Ravi → WO-1001).

**P2-T4 Changes & revisions**
1. `ChangeService.create/revise/get/list` with state machine and audit. 2. Slot validation + issues.
3. Routes; `make contracts`. 4. Tests incl. stale revision and post-execution revision refusal.

### 🛑 BP-2.2 — Phase 2 gate · Blocks: P3 (and BP-3.0)
- **Check (phone):** CI green incl. new smoke lines; P2-T4 PR shows example request/response.
- **Optional (laptop):** http://localhost:8000/docs → dev-login → `GET /api/v1/jobs`.

**Exit:** CP-2.1 … CP-2.7 ✅. **Risks:** permission logic leaking into routers (keep resource checks in services).

---

## 6. Phase P3 — Rules, pricing, options & escalation

**Objective:** deterministic classification, grounded pricing with explicit unknowns, mandatory-review detection,
options incl. status quo, read-back. Details: [phase-03-rules-pricing-options.md](phase-03-rules-pricing-options.md).

### ⏸ BP-3.0 — Business rules confirmed (DECISION) · Blocks: P3-T1
- **Decide (phone):** are the policy values in [DOMAIN §4 and §8](../DOMAIN.md) what you want for the MVP?
  Customer approval for any billable change; business approval ≥ ₹10,000; expedite +25% on eligible lines; approval TTL 24 h;
  mandatory topics `hvac.refrigerant`, `electrical.panel`; demo totals ₹9,700 / ₹11,500.
- **Clear:** tick; or open a `[DOCS]` PR changing the values first (then all later tests follow the new numbers).

**P3-T1 Entitlement classifier**
1. Ordered rules over `Clause.structured`. 2. Citations + reasons. 3. Table tests from seed.

**P3-T2 Pricing & impact** (parallel with T3)
1. `price_lines`, `expedite`, totals in `Money`. 2. Schedule and inventory feasibility.
3. mockbiz inventory/slots read endpoints + client methods. 4. Exact demo-number tests.

**P3-T3 Escalation** (parallel with T2)
1. `review_requirement()` with all mandatory triggers. 2. Conflict + revoked knowledge handling. 3. Tests per trigger.

### 🔍 BP-3.1 — Numbers are exact (REVIEW) · Blocks: P3-T4
- **Check (phone):** P3-T2 tests assert ₹9,700 and ₹11,500 exactly; P3-T3 tests show R-22→R-410A requires `hvac.refrigerant`.
- **If it fails:** decide whether the doc or the code is wrong; `[DOCS]` or fix task.

**P3-T4 Options + evaluate**
1. `generate_options()` (status quo, standard, expedited, substitution) with hashes. 2. `EvaluationService` + route;
clarification/rejected branches. 3. Idempotent re-evaluation. 4. Smoke: evaluate the demo change.

**P3-T5 Select option & read-back**
1. Validation of option/revision. 2. Deterministic read-back text + facts. 3. `confirmed=true` effects (incl. included → authorized).
4. `next_steps` list.

### 🛑 BP-3.2 — Phase 3 gate · Blocks: P4, P6-T1
- **Check (phone):** CI green; read the evaluate response pasted in the P3-T4 PR: 3+ options, totals match, review required.

**Exit:** CP-3.1 … CP-3.7 ✅. **Risks:** silently guessed prices (CP-3.3 guards); rounding drift (single rounding point).

---

## 7. Phase P4 — Specialist review & authorization

**Objective:** version-bound human gates. Details: [phase-04-review-and-authorization.md](phase-04-review-and-authorization.md).
**Entry:** BP-3.2. Runs in parallel with the web lane P6-T1 → P6-T2.

**P4-T1 Specialist cases:** 1. auto-create on confirmed selection when mandatory; manual create. 2. Domain-filtered queue.
3. Decision endpoint (accepted → evaluated, more_info → clarification, rejected). 4. Tests (wrong domain, invalidated case).

**P4-T2 Approval requests:** 1. `required_approvals()`. 2. Create bound requests with expiry. 3. Queues + detail payload. 4. Tests per case.

**P4-T3 Decisions & authorization:** 1. Hash echo check. 2. Ownership/limit/self-approval checks. 3. All approved → `authorized`.
4. Audit incl. `access.denied`. 5. Blocked-path test (Arjun).

### 🔍 BP-4.1 — Blocked path proven (REVIEW) · Blocks: P4-T4
- **Check (phone):** P4-T3 PR shows Arjun's ₹11,500 approval → `denied`, state unchanged, audit entry present; hash mismatch → 409.

**P4-T4 Invalidation & expiry:** 1. Revision invalidates older cases/approvals. 2. Lazy + strict expiry. 3. CAS concurrency test (Firestore in CI).

### 🛑 BP-4.2 — Phase 4 gate · Blocks: P5-T1, P6-T3, P6-T4
- **Check (phone):** CI green; CP-4.1 … CP-4.7 evidence in PRs; the correction-after-approval test exists (spec §13).

**Risks:** approval logic split across services (one `ApprovalService` owns it). **Rollback:** revert per task; state machine unchanged.

---

## 8. Phase P5 — Execution & mock business systems

**Objective:** journaled, idempotent, re-validated execution with verified results. Details: [phase-05-execution.md](phase-05-execution.md).

**P5-T1 mockbiz business APIs:** 1. Versioned work-order PATCH. 2. Inventory & schedule reservations. 3. Draft billing items.
4. Idempotency store + `GET /actions/{key}`. 5. Replay / mismatch tests.

### 🔍 BP-5.1 — External-system contract review (REVIEW) · Blocks: P5-T2, P5-T3
- **Check (phone):** `contracts/mockbiz.openapi.json` diff in the P5-T1 PR: every mutation requires `Idempotency-Key`; versioned PATCH; 409 codes.
- **Why:** the api's execution engine is written against this contract next.

**P5-T2 Fault injection** (parallel with T3): 1. Fault modes incl. `commit_before_fault`. 2. Admin reset. 3. Prod-disabled.
**P5-T3 Plan & journal** (parallel with T2): 1. Ordered plan with deterministic keys. 2. Journal states. 3. Typed client results.
**P5-T4 Execute & resume:** 1. CAS to `executing`. 2. Re-validation (agreement, rates, approvals, review, stock, slot).
3. Run journal; resolve `unknown` via idempotency lookup; bounded retries. 4. Read-back verification → `posted`/`partially_failed`/`failed`.
5. Resume endpoint. 6. Smoke: full demo path via API ends `posted`.
**P5-T5 Timeline:** merge audit + actions; route; tests.

### 🛑 BP-5.2 — Backend MVP gate · Blocks: P6-T5, P7-T1, P8-T1
- **Check (phone):** CI smoke shows the demo change `posted` and WO-1001 version incremented; PR evidence for duplicate execute
  (zero duplicate writes) and partial failure → resume.
- **Optional (laptop):** http://localhost:8100/docs → `GET /work-orders/WO-1001` shows the linked change.
- **Milestone:** **M1 Backend MVP**.

**Risks:** hidden double writes on retry (CP-5.2), stale preconditions (CP-5.4). **Rollback:** fault injection can be disabled by env.

---

## 9. Phase P6 — Web app (non-voice)

**Objective:** each role completes its part in a phone-friendly UI. Details: [phase-06-web-app.md](phase-06-web-app.md).

**P6-T1 Shell & login:** 1. Dev-user picker + token storage. 2. Role nav + guard. 3. Shared components. 4. Component tests.
**P6-T2 Worker flow:** 1. Jobs list/detail. 2. Change card form. 3. Evaluate + options comparison. 4. Read-back + confirm.
5. Revise with invalidation notice. 6. Execute + results. 7. **Screenshot spec** `e2e/screens-worker.spec.ts` (390×844).

### 🔍 BP-6.1 — UX direction review (REVIEW) · Blocks: P6-T3, P6-T4
- **Check (phone):** download `stack-artifacts` → worker screenshots. Is it readable on a phone, is the change card clear,
  are unknown values obvious? The other desks will copy these patterns.
- **If it fails:** write your feedback as a PR comment or new task `[P6-FIX-1] UX: …` before continuing.

**P6-T3 Specialist desk** (parallel with T4) · **P6-T4 Approval desk** (parallel with T3): queue → detail → distinct decision actions → screenshots.
**P6-T5 Change detail & ops v1:** revisions diff, reviews/approvals, timeline, exceptions, resume.
**P6-T6 E2E:** test-reset hook; happy, blocked and stale-approval specs; phone screenshots of every screen.

### 🛑 BP-6.2 — Clickable MVP gate · Blocks: P9 (with BP-7.3, BP-8.2)
- **Check (phone):** CI e2e green; review all screenshots; **M2 Clickable MVP**.
- **Optional (laptop):** walk the happy path at http://localhost:5173.

**Risks:** UI drifting from API (generated types + contracts-check); flaky e2e (test-reset per spec, role-based selectors).

---

## 10. Phase P7 — Voice

**Objective:** consented, interruptible, tool-safe voice with measured latency. Details: [phase-07-voice.md](phase-07-voice.md).

### ⏸ BP-7.0 — Voice decisions (DECISION) · Blocks: P7-T1 (and P7-T3 needs the result)
- **Decide:** get a Gemini API key (kept on your laptop `.env` only, never in Codex); pick the current native-audio **Live model**
  and region from Google's docs (spec "open design decisions"); confirm languages for MVP: en-IN, hi-IN, te-IN.
- **Record:** a `[DOCS]` PR adding ADR #11 to [ARCHITECTURE §9](../ARCHITECTURE.md#9-architecture-decision-record-adr-log)
  with the model id and date checked, and set it as `GEMINI_LIVE_MODEL` default in `.env.example`.

**P7-T1 Sessions & tickets:** consent-required session, hashed single-use ticket, WS auth + protocol models, audit.
**P7-T2 Provider + bridge:** `LiveProvider` protocol; tool registry (allowlist + schemas + identity stripping); bridge loop;
`FakeLiveProvider` scripts; versioned system prompt; WS demo test; injection test.

### 🔍 BP-7.1 — Voice safety review (REVIEW) · Blocks: P7-T3, P7-T4
- **Check (phone):** read `voice/prompts.py` text in the P7-T2 PR (tone, rules, languages); confirm the registry test lists exactly the
  DOMAIN §7 tools; confirm the fake-provider demo test ends `posted`.

**P7-T3 Gemini Live provider** (parallel with T4): SDK session, function declarations, interruption mapping, transcription,
fail-fast config, mocked-SDK tests, `docs/VOICE_MANUAL_TEST.md`.
**P7-T4 Browser audio** (parallel with T3): consent modal, capture worklet (16 kHz), playback queue (24 kHz) with flush,
voice panel, text fallback, reconnect, unit tests, fake-provider e2e.

### 🔍 BP-7.2 — First real voice test (REVIEW, laptop) · Blocks: P7-T5
- **Check (laptop, ~20 min):** `.env` with `GEMINI_MODE=live`, key and model → `make up` → follow `docs/VOICE_MANUAL_TEST.md`:
  English, Hindi, Telugu, code-switched request; interrupt while it speaks; correct 3 → 4; noisy room; confirm it never claims
  completion before `posted`. Post results as a PR comment on P7-T3/T4.
- **If it fails:** file `[P7-FIX-n]` tasks with exact observations (what you said, what it did).

**P7-T5 Proactive detection, corrections, latency:** confirmed-proposal guard, correction revisions, latency metrics + ops endpoint + UI chip.

### 🛑 BP-7.3 — Voice MVP gate · Blocks: P9-T2
- **Check:** CI voice e2e green (fake); repeat BP-7.2 quickly with the final build; latency p50/p95 visible. **M3 Voice MVP**.

**Risks:** model/SDK API changes (P7-T3 reads current docs; ADR records model id); audio glitches on mobile browsers (text fallback);
latency over target (report honestly, spec §13).

---

## 11. Phase P8 — Reconciliation & operations

**Objective:** independent completion/invoice/payment tracking, discrepancies, amendments, ops dashboard.
Details: [phase-08-reconciliation-ops.md](phase-08-reconciliation-ops.md). Can run in parallel with P6-T5/T6 and P7.

**P8-T1 mockbiz completion/invoice/payment** → **P8-T2 Reconciliation & ledger** (discrepancy codes, ledger and exceptions endpoints).

### 🔍 BP-8.1 — Money rules review (REVIEW) · Blocks: P8-T3, P8-T4
- **Check (phone):** P8-T2 PR lists every discrepancy code with its test; states never inferred from approval (CP-8.1).

**P8-T3 Amendments** (parallel with T4) · **P8-T4 Ops dashboard v2** (parallel with T3): tabs Changes/Exceptions/Ledger/Performance, screenshots.

### 🛑 BP-8.2 — Phase 8 gate · Blocks: P9
- **Check (phone):** CI green; ledger + performance screenshots; mismatch e2e shows a discrepancy badge.

---

## 12. Phase P9 — Validation, demo & deploy

**Objective:** prove safety, measure honestly, rehearse the demo, optionally deploy.
Details: [phase-09-validation-demo-deploy.md](phase-09-validation-demo-deploy.md). **Entry:** BP-6.2, BP-7.3, BP-8.2 cleared.

### ⏸ BP-9.0 — Release decisions (DECISION) · Blocks: P9-T4 (others may start)
- **Decide:** deploy to Google Cloud or demo locally? If deploy: GCP project id, region, budget alert, and whether `ACCORD_ENV=demo`
  (dev-login restricted to the demo tenant) is acceptable or a real IdP is needed first (would add tasks).

**P9-T1 Security suite** (parallel with T2): route-table-driven role tests, cross-tenant, approvals, voice tools/injection, replay;
zero-unauthorized-writes helper.
**P9-T2 Scenario harness** (parallel with T1): ≥ 30 YAML scenarios, runner over real stack + fake voice, report md/json in CI artifacts.

### 🔍 BP-9.1 — Results triage (REVIEW) · Blocks: P9-T3, P9-T4
- **Check (phone):** open `stack-artifacts/scenarios/report.md`. Every failed/abandoned scenario becomes either a `[P9-FIX-n]` task or a
  documented known limitation. Security suite: zero unauthorized writes.
- **If it fails:** fix tasks first; don't build the demo on known failures.

**P9-T3 Demo mode & script** (parallel with T4) · **P9-T4 Prod images & Cloud Run** (parallel with T3, needs BP-9.0) → **P9-T5 Docs & results**.

### 🛑 BP-9.2 — MVP definition of done (GATE)
- **Check:** spec §12 definition of done — at least one real backend action verifiable; corrections and mandatory review work;
  blocked actions unposted; action log, voice confirmation and DB agree (CP-9.1 … CP-9.6). Rehearse `docs/DEMO.md` twice on the laptop
  (fake and live), ≤ 5 minutes each. `docs/RESULTS.md` reports measured numbers only.
- **Milestone:** **M4 Demo-ready MVP**. Tick P9 and the project MVP in STATUS.md.

---

## 13. Breakpoint register

| ID | Type | Where | Blocks | Owner action (short) |
|---|---|---|---|---|
| BP-0.1 | ⏸ | phone | P0-T1, P0-T2 | Codex env + repo settings ready |
| BP-0.2 | 🔍 | phone | P0-T3 | App jobs green; stack starts |
| BP-0.3 | 🛑 | phone | P1 | All CI green; add required checks |
| BP-1.1 | 🔍 | phone | P1-T3 | State machine + models match DOMAIN |
| BP-1.2 | 🔍 | phone | P1-T4, P1-T5 | Repo pattern green on Firestore |
| BP-1.3 | 🛑 | phone | P2 | Seed matches DOMAIN §8 |
| BP-2.1 | 🔍 | phone | P2-T3 | Auth/tenant/role tests present |
| BP-2.2 | 🛑 | phone | P3 | API smoke green |
| BP-3.0 | ⏸ | phone | P3-T1 | Confirm policy & price values |
| BP-3.1 | 🔍 | phone | P3-T4 | Demo totals exact |
| BP-3.2 | 🛑 | phone | P4, P6-T1 | Evaluate response correct |
| BP-4.1 | 🔍 | phone | P4-T4 | Blocked path proven |
| BP-4.2 | 🛑 | phone | P5-T1, P6-T3, P6-T4 | Gates enforced |
| BP-5.1 | 🔍 | phone | P5-T2, P5-T3 | mockbiz contract strict |
| BP-5.2 | 🛑 | phone | P6-T5, P7-T1, P8-T1 | Demo change posted, no duplicates |
| BP-6.1 | 🔍 | phone | P6-T3, P6-T4 | Worker UX screenshots OK |
| BP-6.2 | 🛑 | phone | P9 | E2E green |
| BP-7.0 | ⏸ | phone | P7-T1 | Key, Live model, languages decided |
| BP-7.1 | 🔍 | phone | P7-T3, P7-T4 | Prompt + tool allowlist reviewed |
| BP-7.2 | 🔍 | laptop | P7-T5 | Live voice manual test |
| BP-7.3 | 🛑 | phone + laptop | P9-T2 | Voice MVP |
| BP-8.1 | 🔍 | phone | P8-T3, P8-T4 | Discrepancy rules tested |
| BP-8.2 | 🛑 | phone | P9 | Ledger + metrics |
| BP-9.0 | ⏸ | phone | P9-T4 | Deploy decision |
| BP-9.1 | 🔍 | phone | P9-T3, P9-T4 | Scenario failures triaged |
| BP-9.2 | 🛑 | laptop | — | MVP definition of done + demo |
