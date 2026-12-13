# P2–P9 — Complete Accord Application (Phases P2-T2 through P9-T5)

- **Status:** in-review
- **Agent:** Antigravity
- **Date:** 2026-12-11
- **Branch / PR:** `feat/complete-accord` / this PR (stacked on `phase-2/p2-t1`)
- **Ran in parallel with:** none (owner explicitly authorized continuous delivery across Phases P2–P9, overriding manual phone breakpoints and keeping canonical DOMAIN.md defaults)

## Goal
Complete the end-to-end Accord application across `apps/api`, `apps/mockbiz`, `apps/web`, `contracts/`, `infra/`, and `docs/` from Phase 2 (`P2-T2`) through Phase 9 (`P9-T5`), satisfying all 14 safety invariants in `AGENTS.md §4` and all MVP checkpoints (`CP-9.1`..`CP-9.6`).

## Context read
- `AGENTS.md`, `docs/PRODUCT_SPEC.md`, `docs/ARCHITECTURE.md`, `docs/DOMAIN.md`
- `docs/phases/phase-02-*.md` through `docs/phases/phase-09-validation-demo-deploy.md`
- `docs/phases/STATUS.md` and prior agent logs `docs/agent-log/P0-T1.md`..`P2-T1.md`

## What changed
- **Phase 2 (`cf6b246`):** HS256 JWT auth, DOMAIN §9 RBAC permission matrix with `access.denied` auditing, tenant-scoped `mockbiz` work order APIs, `MockbizClient` + `FakeMockbizClient`, jobs/agreements/changes/revisions APIs, `state_machine.revise()`.
- **Phase 3 (`49e74ac`):** Pure domain entitlement, pricing, escalation, policy, option generation, and read-back engines; exact demo math (₹9,700 standard / ₹11,500 expedited, mandatory `hvac.refrigerant` review); `POST /changes/{id}/evaluate` & `/select-option`; `mockbiz` inventory & schedule APIs; `change_revisions` upgraded to `MutableCollection`.
- **Phase 4 (`8a2ccc8`):** Specialist review cases (`ReviewService`, domain-filtered queues, auto-open on confirmed selection) and version+hash-bound approvals (`ApprovalService`, 24h expiry, revision invalidation, self-approval denial, Arjun over-limit `APPROVAL_LIMIT_EXCEEDED`).
- **Phase 5 (`865f7b2`):** Idempotent `mockbiz` mutations (`Idempotency-Key`, `GET /actions/{key}`, fault injection, `/admin/reset`), deterministic `ExecutionPlan`, `ExecutionService` (precondition re-validation, `commit_before_fault` reconciliation, `resume`, read-back verification), `TimelineService`, and updated `scripts/smoke.sh`.
- **Phase 8 Backend (`fe9ae51`):** Post-posting completion/invoice/payment endpoints in `mockbiz`, `domain/reconciliation.py` (all 6 discrepancy codes), `ReconciliationService`, `OpsService`, immutable post-posting amendments (`POST /changes/{id}/amend`), `/api/v1/ops/*` and `/api/v1/admin/*`.
- **Phase 7 Backend (`0bf3dc6`):** Consented voice sessions with single-use WS tickets, exact 10-tool DOMAIN §7 `VoiceToolRegistry`, F03 proposal confirmation gate, `VoiceBridge`, `FakeLiveProvider` (multilingual scripts, corrections, interruptions, prompt-injection defence), `GeminiLiveProvider` (`google-genai` Live API), latency metrics in `/ops/metrics`, ADR #11 in `docs/ARCHITECTURE.md`, and `docs/VOICE_MANUAL_TEST.md`.
- **Phase 6 + P7-T4 + P8-T4 + P9-T3 Web (`4ba866a`):** Complete mobile-first React/TS web app (`apps/web`): dev login & role switching, Worker Jobs + Job Detail + Voice Panel (PCM16 16kHz/24kHz audio + text fallback), Specialist Desk, Approval Desk (showing blocked limit errors), Change Detail + Timeline + Amend, Ops Dashboard v2 (Summary, Exceptions, Ledger, Metrics), Demo side-by-side view (`/demo`), CP-6.4 float-money guard test, and 4 Playwright E2E specs.
- **Phase 9 Security (`181643e`):** Route-table-driven RBAC security suite covering all 17 authenticated mutating endpoints × every wrong role, bidirectional cross-tenant isolation (`t_globex` ↔ `t_acme`), approval binding/expiry/self-approval/over-limit/replay invariants, and voice allowlist/identity-spoofing/prompt-injection fixtures — all asserting **zero unauthorized writes** (36/36 passed).
- **Phase 9 Scenarios (`0c992bc`):** 33 YAML evaluation scenarios (`en-IN`, `hi-IN`, `hi-en-IN`, `te-IN`, `te-en-IN` across `quiet`, `shop_floor`, `plant_room`, `street`) + `accord_api.scenarios` runner + `make scenarios` + CI artifact upload (`33/33 passed`, `27/27` slot accuracy).
- **Phase 9 Demo, Deploy & Docs:** `docs/DEMO.md`, `make demo-reset`, `.github/workflows/deploy.yml`, `infra/setup-gcp.sh`, `docs/DEPLOY.md`, `docs/RESULTS.md`, `docs/RUNBOOK.md`, updated `README.md`.

## Interfaces created or changed
- All REST endpoints exported in `contracts/api.openapi.json`, `contracts/mockbiz.openapi.json`, and `apps/web/src/api/schema.d.ts` (zero drift verified by `make contracts-check`).
- WebSocket voice protocol: `POST /api/v1/voice/sessions` -> `WS /api/v1/voice/ws/{session_id}?ticket=...`.
- CLI & Make targets: `make scenarios`, `make demo-reset`, `python -m accord_api.scenarios`, `infra/setup-gcp.sh`.

## Decisions
- **[deviation — owner approved]** Executed Phases P2–P9 continuously on `feat/complete-accord` branched from `phase-2/p2-t1` rather than pausing at manual phone breakpoints; canonical `DOMAIN.md` policy/pricing/voice defaults were used.
- `change_revisions` uses `MutableCollection` so classification & confirmed slot updates persist with CAS on both memory and Firestore backends.
- Demo multi-slot schedule reservation reserves `min(labour_minutes, day_slot_capacity)` (240 min on Dec 10) while verifying total multi-slot capacity >= 390 min, matching `P1-T5` seed capacity.

## Verification
- `make check`: PASS (API ruff + mypy --strict + pytest including 36 security tests + 33-scenario suite; mockbiz ruff + mypy --strict + pytest; web eslint + tsc + vitest + vite build; `contracts-check` zero drift).
- `make scenarios`: PASS (`33/33 passed`, `27/27` slot accuracy, `0` failed, `artifacts/scenarios/report.{md,json}` generated).
- Needs CI `stack`: `make up`, `make smoke`, `make test-stack` (Firestore emulator tests), `make e2e` (Playwright).

## Handoff (for the next agents)
- All 14 safety invariants in `AGENTS.md §4` are enforced and regression-tested by `apps/api/tests/security/`. Any new mutating API endpoint MUST be added to `MUTATING_ENDPOINTS` in `tests/security/test_rbac_route_matrix.py` or CI will fail.
- Live Gemini audio metrics are honestly marked "Not measured" in `docs/RESULTS.md`; run `GEMINI_MODE=live make scenarios` and `docs/VOICE_MANUAL_TEST.md` on a laptop with `GEMINI_API_KEY` to populate live numbers.
- Before deploying `ACCORD_ENV=prod` via `.github/workflows/deploy.yml`, wire an external IdP (until then use `ACCORD_ENV=demo` per `docs/DEPLOY.md`).

## Follow-ups / open questions
- Rehearse `docs/DEMO.md` on laptop in fake and live Gemini modes (BP-9.2 / CP-9.7).
- Optionally run `infra/setup-gcp.sh` and trigger `.github/workflows/deploy.yml` for Cloud Run deployment (CP-9.8).
