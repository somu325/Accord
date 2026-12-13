# Status tracker

One line per task, **separated by blank lines** so that parallel PRs editing different tasks merge without conflicts.
Each line: `- [ ] **ID** title · deps: … · status: … · PR: … · log: …`

Agents: edit **only your own line** (`status: in-review`, `PR: this PR`, `log: docs/agent-log/<ID>.md`), plus `status: merged` / `[x]`
for tasks whose ID appears in a squash-commit subject on `main`. Owner: tick phases when their exit gate passes.
Statuses: `todo` · `in-progress` · `in-review` · `merged` · `blocked` · `skipped`

## Phases

- [x] P0 Foundation & tooling
- [x] P1 Domain core & persistence
- [x] P2 Identity, tenancy, core API
- [x] P3 Rules, pricing, options
- [x] P4 Specialist review & authorization
- [x] P5 Execution & mock business systems
- [x] P6 Web app (non-voice)
- [x] P7 Voice
- [x] P8 Reconciliation & operations
- [x] P9 Validation, demo, deploy

## Breakpoints

Owner ticks `[x]` only after doing the check in [END_TO_END_PLAN.md](END_TO_END_PLAN.md). Agents: if a breakpoint that
blocks your task is not `[x]`, stop and reply "Blocked by BP-x.y" (STOP-2).

- [ ] **BP-0.1** ⏸ Codex env + repo settings ready · blocks: P0-T1, P0-T2 · where: phone

- [x] **BP-0.2** 🔍 App jobs green; stack starts · blocks: P0-T3 · where: phone

- [x] **BP-0.3** 🛑 All CI green; add required checks · blocks: P1 · where: phone

  [Main CI passed](https://github.com/somu325/Accord/actions/runs/47653417188). Owner approved manual verification of green CI because GitHub rulesets are unavailable on the current private repository plan.

- [x] **BP-1.1** 🔍 State machine + models match DOMAIN · blocks: P1-T3 · where: phone

- [x] **BP-1.2** 🔍 Repo pattern green on Firestore · blocks: P1-T4, P1-T5 · where: phone

- [x] **BP-1.3** 🛑 Seed matches DOMAIN §8 · blocks: P2 · where: phone

- [ ] **BP-2.1** 🔍 Auth/tenant/role tests present · blocks: P2-T3 · where: phone

- [ ] **BP-2.2** 🛑 API smoke green · blocks: P3 · where: phone

- [ ] **BP-3.0** ⏸ Confirm policy & price values · blocks: P3-T1 · where: phone

- [ ] **BP-3.1** 🔍 Demo totals exact · blocks: P3-T4 · where: phone

- [ ] **BP-3.2** 🛑 Evaluate response correct · blocks: P4, P6-T1 · where: phone

- [ ] **BP-4.1** 🔍 Blocked path proven · blocks: P4-T4 · where: phone

- [ ] **BP-4.2** 🛑 Gates enforced · blocks: P5-T1, P6-T3, P6-T4 · where: phone

- [ ] **BP-5.1** 🔍 mockbiz contract strict · blocks: P5-T2, P5-T3 · where: phone

- [ ] **BP-5.2** 🛑 Demo change posted, no duplicates · blocks: P6-T5, P7-T1, P8-T1 · where: phone

- [ ] **BP-6.1** 🔍 Worker UX screenshots OK · blocks: P6-T3, P6-T4 · where: phone

- [ ] **BP-6.2** 🛑 E2E green · blocks: P9 · where: phone

- [ ] **BP-7.0** ⏸ Key, Live model, languages decided · blocks: P7-T1 · where: phone

- [ ] **BP-7.1** 🔍 Prompt + tool allowlist reviewed · blocks: P7-T3, P7-T4 · where: phone

- [ ] **BP-7.2** 🔍 Live voice manual test · blocks: P7-T5 · where: laptop

- [ ] **BP-7.3** 🛑 Voice MVP · blocks: P9-T2 · where: phone + laptop

- [ ] **BP-8.1** 🔍 Discrepancy rules tested · blocks: P8-T3, P8-T4 · where: phone

- [ ] **BP-8.2** 🛑 Ledger + metrics · blocks: P9 · where: phone

- [ ] **BP-9.0** ⏸ Deploy decision · blocks: P9-T4 · where: phone

- [ ] **BP-9.1** 🔍 Scenario failures triaged · blocks: P9-T3, P9-T4 · where: phone

- [ ] **BP-9.2** 🛑 MVP definition of done + demo · blocks: — · where: laptop
## Tasks

### P0

- [x] **P0-T1** Python service skeletons (api, mockbiz) · deps: – · status: merged · PR: #1 · log: docs/agent-log/P0-T1.md

- [x] **P0-T2** Web app skeleton · deps: – · status: merged · PR: #2 · log: docs/agent-log/P0-T2.md

- [x] **P0-T3** Contracts pipeline · deps: P0-T1, P0-T2 · status: merged · PR: #3 · log: docs/agent-log/P0-T3.md

- [x] **P0-T4** Firestore wiring & readiness · deps: P0-T3 · status: merged · PR: #4 · log: docs/agent-log/P0-T4.md

### P1

- [x] **P1-T1** Domain primitives (money, ids, clock, hashing) · deps: P0 · status: merged · PR: #5 · log: docs/agent-log/P1-T1.md

- [x] **P1-T2** Domain entities & state machine · deps: P1-T1 · status: merged · PR: #6 · log: docs/agent-log/P1-T2.md

- [x] **P1-T3** Repository layer (memory + Firestore) · deps: P1-T2 · status: merged · PR: #7 · log: docs/agent-log/P1-T3.md

- [x] **P1-T4** Audit service · deps: P1-T3 · status: merged · PR: #8 · log: docs/agent-log/P1-T4.md

- [x] **P1-T5** Seed data (api + mockbiz) · deps: P1-T3 · status: merged · PR: #9 · log: docs/agent-log/P1-T5.md

### P2

- [x] **P2-T1** Error envelope & correlation ids · deps: P1 · status: merged · PR: #10 · log: docs/agent-log/P2-T1.md

- [x] **P2-T2** Dev identity, JWT, RBAC, tenancy · deps: P2-T1 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P2-T3** mockbiz client, jobs & agreements API · deps: P2-T2 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P2-T4** Changes & revisions API · deps: P2-T3 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

### P3

- [x] **P3-T1** Entitlement classifier · deps: P2 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P3-T2** Pricing & impact engine · deps: P3-T1 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P3-T3** Escalation policy · deps: P3-T1 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P3-T4** Options + evaluate endpoint · deps: P3-T2, P3-T3 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P3-T5** Select option & read-back · deps: P3-T4 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

### P4

- [x] **P4-T1** Specialist cases · deps: P3 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P4-T2** Approval requests · deps: P4-T1 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P4-T3** Approval decisions & authorization · deps: P4-T2 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P4-T4** Invalidation & expiry hardening · deps: P4-T3 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

### P5

- [x] **P5-T1** mockbiz business APIs + idempotency · deps: P4 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P5-T2** mockbiz fault injection & admin · deps: P5-T1 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P5-T3** Execution plan & action journal · deps: P5-T1 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P5-T4** Execute & resume endpoints · deps: P5-T2, P5-T3 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P5-T5** Timeline API · deps: P5-T4 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

### P6

- [x] **P6-T1** App shell, dev login, API client · deps: P3 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P6-T2** Worker change flow (manual) · deps: P6-T1 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P6-T3** Specialist desk · deps: P6-T2, P4 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P6-T4** Approval desk · deps: P6-T2, P4 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P6-T5** Change detail & ops dashboard v1 · deps: P6-T2, P5 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P6-T6** E2E happy & blocked paths · deps: P6-T3, P6-T4, P6-T5 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

### P7

- [x] **P7-T1** Voice sessions & WS tickets · deps: P5, P6-T2 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P7-T2** LiveProvider, fake provider, tool bridge · deps: P7-T1 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P7-T3** Gemini Live provider · deps: P7-T2 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P7-T4** Browser audio & voice panel · deps: P7-T2 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P7-T5** Proactive detection, corrections, latency · deps: P7-T3, P7-T4 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

### P8

- [x] **P8-T1** mockbiz completion/invoice/payment · deps: P5 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P8-T2** Reconciliation service & ledger · deps: P8-T1 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P8-T3** Amendments · deps: P8-T2 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P8-T4** Ops dashboard v2 (ledger, exceptions, metrics) · deps: P8-T2, P6-T5 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

### P9

- [x] **P9-T1** Security & authorization test suite · deps: P8 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P9-T2** Scenario harness & report · deps: P7, P8 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P9-T3** Demo mode & script · deps: P9-T2 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P9-T4** Production images & Cloud Run deploy (optional) · deps: P9-T1 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P9-T5** Documentation & results write-up · deps: P9-T2, P9-T3 · status: merged · PR: #10 · log: docs/agent-log/P2-P9-COMPLETE.md

- [x] **P9-T4-FIX** Fix Cloud Run deploy (Firestore project/db, mockbiz auth, web→api proxy) · deps: P9-T4 · status: merged · PR: #12 · log: docs/agent-log/P9-T4-FIX.md

- [x] **P7-LIVE-VERTEX** Live voice on Vertex AI + API-key endpoint fix · deps: P7-T3, P9-T4-FIX · status: merged · PR: #13 · log: docs/agent-log/P7-LIVE-VERTEX.md

- [x] **P6-REDESIGN** Idea-led web UI rewrite (plain-language journey, voice-first job screen) · deps: P6, P8-T4 · status: merged · PR: #13 · log: docs/agent-log/P6-REDESIGN.md

- [x] **P10-APP** Voice-first mobile app for every role (briefings, transcripts, per-person ledger) · deps: P6-REDESIGN, P7-LIVE-VERTEX · status: merged · PR: #13 · log: docs/agent-log/P10-APP.md

- [x] **P10-FLOW** Native-app screen flow (inbox rows, full-screen decisions, success screens) + video prompt · deps: P10-APP · status: merged · PR: #15 · log: docs/agent-log/P10-FLOW.md

- [x] **P10-SIMPLE** Basic flow: Profile · Home (mic + task cards) · Dashboard, switch role in Profile, demo tasks seeded for every role · deps: P10-FLOW · status: merged · PR: #16 · log: docs/agent-log/P10-SIMPLE.md

- [x] **P10-GLASS** Four-person cast, decide by voice with a one-tap Confirm popup, glass UI with motion · deps: P10-SIMPLE · status: merged · PR: #17 · log: docs/agent-log/P10-GLASS.md

- [x] **P10-CALM** Talk over Accord (barge-in), sign in by work email with roles from the account, calm consumer UI · deps: P10-GLASS · status: merged · PR: #19 · log: docs/agent-log/P10-CALM.md

- [x] **P10-NAMES** Cast renamed (Yogesh technician, Ibrahim approver & expert, Somureddy admin), mock gmail.com sign-in emails · deps: P10-CALM · status: merged · PR: #20 · log: docs/agent-log/P10-NAMES.md

- [x] **P10-FAST** Quicker, smoother live conversations: thinking off, fast turn detection, job data in the prompt, storage off the event loop · deps: P10-NAMES · status: merged · PR: #21 · log: docs/agent-log/P10-FAST.md

- [x] **P11-ORGS** Organizations: create one, admins add people (supervisors, approvers, experts, client contacts), clients and jobs; Team tab and setup checklist · deps: P10-FAST · status: merged · PR: #22 · log: docs/agent-log/P11-ORGS.md

- [ ] **P11-EASY** One-tap sample team, sign in as each person, smart form defaults; Continue-as works in every organization · deps: P11-ORGS · status: in-review · PR: this PR · log: docs/agent-log/P11-EASY.md
