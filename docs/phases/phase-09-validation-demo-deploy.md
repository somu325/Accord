# Phase 9 — Validation, demo & deploy

**Goal:** prove the safety claims with tests, measure the product honestly with a repeatable scenario suite,
package a reliable demo, and (optionally) deploy to Google Cloud.
Spec refs: [PRODUCT_SPEC §12 definition of done, §13 test plan & measurement protocol](../PRODUCT_SPEC.md).
**Honesty rule:** report measured numbers with denominators and failures. Never write targets as achieved results.

---

## P9-T1 — Security & authorization test suite
- **Depends on:** P8 · **Touches:** `apps/api/tests/security/**`, CI (only if a new marker/job is needed)

**Scope** — one test module per spec §13 "Access and authorization" + §11 risk row:
- wrong role on every mutating endpoint (generated from the route table + permission matrix);
- cross-tenant for every resource type (Globex token vs Acme ids, and vice versa);
- expired / stale / hash-mismatched approvals; self-approval; over-limit approval;
- voice: unauthorized tool names, identity args, injection fixtures in clause text and knowledge items;
- replay: same execute twice, same mockbiz key twice;
- final assertion helper: **zero unauthorized writes** (snapshot repos + mockbiz before/after).

## P9-T2 — Scenario harness & report
- **Depends on:** P7, P8 · **Touches:** `apps/api/scenarios/**`, `apps/api/src/accord_api/scenarios/` runner, Makefile target `scenarios`, CI step

**Scope**
- ≥ 30 YAML scenarios (spec §13): languages (en, hi, te, code-switched — as text turns for the fake provider), noise flags (metadata only in fake mode),
  exception types (correction mid-turn, correction after approval, mandatory review, over-limit approver, inventory gone, connector timeout,
  duplicate request, cross-tenant attempt, prohibited work, missing rate).
- Runner drives the **real stack** through the voice WS with the fake provider + REST for human steps; records outcome per scenario:
  `completed | pending | denied (expected) | failed | abandoned`, slot accuracy vs expected, escalations, tool latency, duration.
- Output `artifacts/scenarios/report.md` + `report.json`; CI `stack` runs `make scenarios` and uploads it.
- Live mode: same runner can use `GEMINI_MODE=live` on the owner's laptop to produce real latency/accuracy numbers.

## P9-T3 — Demo mode & script
- **Depends on:** P9-T2 · **Touches:** web demo screen, api admin endpoints, `docs/DEMO.md`, Makefile `demo-reset`

**Scope**
- `make demo-reset` → reset + seed + pre-create nothing (clean start).
- Demo screen `/demo` (ops/admin): side-by-side before/after records (WO-1001, inventory, schedule, billing draft), live timeline with timestamps,
  pending review/approval indicators, latency chip, plus a "blocked attempt" panel.
- `docs/DEMO.md`: the spec §12 storyline step by step (who logs in where, what to say in Hinglish, expected screen states, fallback text inputs
  if audio fails), timed to ≤ 5 minutes.

## P9-T4 — Production images & Cloud Run deploy (optional, needs owner)
- **Depends on:** P9-T1 · **Touches:** `.github/workflows/deploy.yml`, `infra/` (new, allowed in this task), docs

**Scope**
- Build `prod` targets for api, mockbiz, web; push to Artifact Registry.
- `deploy.yml`: `workflow_dispatch` only, Workload Identity Federation (no JSON keys), deploy 3 Cloud Run services, secrets from Secret Manager,
  real Firestore (separate databases for api and mockbiz), `ACCORD_ENV=prod` (dev-login off → **requires a real IdP first**; until then deploy with
  `ACCORD_ENV=demo` that keeps dev-login but restricts to an allowlisted demo tenant — document the risk).
- `docs/DEPLOY.md`: one-time GCP setup commands for the owner (project, APIs, WIF pool, service accounts, secrets).
- Marked **needs-human**: the agent prepares everything; the owner runs the one-time setup and triggers the workflow.

## P9-T5 — Documentation & results write-up
- **Depends on:** P9-T2, P9-T3 · **Touches:** `README.md`, `docs/RESULTS.md`, `docs/RUNBOOK.md`

**Scope**
- `RESULTS.md`: tables from the latest scenario report (fake mode) and, if available, owner's live-mode run — with denominators, failures,
  and clearly labelled "not measured" where absent. Cost per completed change only if usage was actually instrumented.
- `RUNBOOK.md`: start/stop/reset, common failures (emulator not ready, port in use, Windows file watching), how to resume a partially failed change.

---

## Checkpoints (MVP definition of done — PRODUCT_SPEC §12)

| ID | Checkpoint | Verify |
|---|---|---|
| CP-9.1 | Zero unauthorized writes across the security suite | [ci] |
| CP-9.2 | At least one real backend action completed and verifiable (before/after) | [ci] scenarios + demo screen |
| CP-9.3 | Corrections and mandatory review work end-to-end | [ci] scenarios |
| CP-9.4 | Blocked actions remain unposted | [ci] |
| CP-9.5 | Action log, voice confirmation text and database state agree (scenario runner asserts) | [ci] |
| CP-9.6 | ≥ 30 scenarios run with a published report (denominators, failures) | [phone] artifact |
| CP-9.7 | Demo rehearsed with `make demo-reset` in ≤ 5 minutes | [laptop] owner |
| CP-9.8 | (Optional) Cloud Run deployment reachable | [phone] URL |

## Breakpoints (owner stops — see [END_TO_END_PLAN.md](END_TO_END_PLAN.md) for full check steps)

No task listed under **Blocks** may start until the breakpoint is ticked in [STATUS.md](STATUS.md).

| ID | Type | Blocks | Owner action | Where |
|---|---|---|---|---|
| BP-9.0 | ⏸ DECISION | P9-T4 | Deploy decision | phone |
| BP-9.1 | 🔍 REVIEW | P9-T3, P9-T4 | Scenario failures triaged | phone |
| BP-9.2 | 🛑 GATE | — | MVP definition of done + demo | laptop |

## Owner verification
- [phone] Open `stack-artifacts/scenarios/report.md` from the latest `main` run.
- [laptop] Rehearse `docs/DEMO.md` twice (fake mode and live mode).
