# Delivery phases

Ten phases take Accord from an empty repo to the MVP demo described in [PRODUCT_SPEC.md §12](../PRODUCT_SPEC.md).
Every phase is a set of **tasks**; every task is **one Codex run → one PR**. Progress lives in [STATUS.md](STATUS.md).

**Master plan:** [END_TO_END_PLAN.md](END_TO_END_PLAN.md) — the full ordered breakdown with step-by-step tasks,
**checkpoints** (facts that must be true) and **breakpoints** (owner stop points between tasks and phases).

| Phase | Name | Outcome you can see | Spec features |
|---|---|---|---|
| [P0](phase-00-foundation.md) | Foundation & tooling | `make up` starts 4 healthy services; CI green | – |
| [P1](phase-01-domain-core.md) | Domain core & persistence | Seeded agreements/jobs in Firestore; state machine | F04, F05 (model) |
| [P2](phase-02-identity-and-core-api.md) | Identity, tenancy, core API | Log in as a seeded user; create & revise changes via API | F05, F09 (identity) |
| [P3](phase-03-rules-pricing-options.md) | Rules, pricing, options | Evaluate a change → grounded options with prices | F04, F06, F07, F08 (routing) |
| [P4](phase-04-review-and-authorization.md) | Specialist review & authorization | Review + approval gates; stale approvals blocked | F08, F09 |
| [P5](phase-05-execution.md) | Execution & mock business systems | Authorized change writes real records; idempotent; partial failure | F10 |
| [P6](phase-06-web-app.md) | Web app (non-voice) | Full flow clickable on phone-sized screens; e2e green | F11 |
| [P7](phase-07-voice.md) | Voice | Speak to change a job; interruption; latency shown | F01, F02, F03 |
| [P8](phase-08-reconciliation-ops.md) | Reconciliation & operations | Ledger, exceptions, metrics dashboard | F12 |
| [P9](phase-09-validation-demo-deploy.md) | Validation, demo, deploy | Security suite, 30-scenario report, demo script, optional Cloud Run | §13 |
| [P11](phase-11-organizations.md) | Organizations | Create an organization; admins add people, clients and jobs; Team tab | roles, §13 |

## Dependency graph

```
P0 ─► P1 ─► P2 ─► P3 ─► P4 ─► P5 ─► P8 ─► P9
                    │           │
                    └─► P6 (T1–T2 after P3; T3–T4 after P4; T5–T6 after P5)
                                └─► P7 (after P5 + P6-T2)
```

Tasks inside a phase list their own dependencies. Tasks marked **parallel-safe** touch disjoint files and can
run as simultaneous Codex tasks. Everything else: run sequentially and merge before starting the next.

## The loop (per task)

1. Owner (phone): open Codex → environment **Accord** → new task with the prompt from [CODEX_PLAYBOOK.md](../CODEX_PLAYBOOK.md).
2. Agent: reads AGENTS.md → STATUS.md → phase file → [agent logs](../agent-log/) of its dependencies; implements; runs `make check`;
   writes `docs/agent-log/<TASK-ID>.md`; updates its STATUS.md line → opens PR.
3. CI: `api`, `mockbiz`, `web`, `contracts`, `stack` jobs.
4. Owner (phone): check CI is green, read the PR "Checkpoints" table and "Owner phone check", merge (squash).
5. If CI fails: comment on the PR `@codex fix the failing CI job <name>; keep scope to <task id>` (or start a new Codex
   task "Fix CI on PR #N") — never merge red.
6. After merge: set the STATUS row to `merged` (or let the next agent do it).

## Phase exit gate (applies to every phase)

A phase is **done** only when:
- every task row is `merged`;
- every checkpoint in the phase file is ✅ with evidence (CI run link or test name);
- `main` is green on all CI jobs;
- the owner did the "Owner verification" block at the end of the phase file (phone or laptop);
- STATUS.md phase line is ticked.

## Checkpoint legend

| Tag | Who verifies | How |
|---|---|---|
| **[agent]** | Codex during the task | `make check` / specific test names in PR |
| **[ci]** | GitHub Actions | job name in PR checks (usually `stack`) |
| **[phone]** | Owner on mobile | GitHub mobile / Codex app: CI status, PR text, screenshots/artifacts |
| **[laptop]** | Owner, optional | `make up` then a URL or command |
