# Phase 6 — Web app (non-voice)

**Goal:** every role can complete its part of the workflow in a responsive, phone-friendly UI using the typed API client.
Voice is added in P7 on top of the worker screens built here (manual entry stays as the spec's fallback).
Spec refs: [PRODUCT_SPEC §07](../PRODUCT_SPEC.md); [ARCHITECTURE §6](../ARCHITECTURE.md#6-appsweb).

**UI rules for all tasks:** mobile-first (360 px wide works), accessible (labels, focus, contrast), money always via
`formatMoney(amount_minor, currency)`, every API error shows the envelope `message` + `next_action`, loading/empty states everywhere,
no `any`, data fetching only through TanStack Query hooks in `features/*/api.ts`.
Each task adds Vitest component tests. Phone-size screenshots (390×844) are produced by the e2e specs into `test-results/screens/`
(the compose `e2e` service mounts this to `artifacts/e2e/`, uploaded by CI as `stack-artifacts`).

---

## P6-T1 — App shell, dev login, API client
- **Depends on:** P3 · **Touches:** `apps/web/src/{app,routes,auth,api,components,lib}`

**Scope**
- Login page lists seeded users from `/api/v1/auth/dev-users` grouped by tenant and role; selecting one calls dev-login;
  token in `sessionStorage`; logout.
- Role-based navigation: worker → Jobs; specialist → Reviews; approver/customer → Approvals; ops/admin → Operations.
- Shared components: `Money`, `StatusBadge` (all change states), `DateTime` (shows local tz), `ErrorBanner` (envelope), `EmptyState`, `Page`.
- Route guard redirects to `/login` on 401.

## P6-T2 — Worker change flow (manual)
- **Depends on:** P6-T1 · **Touches:** `features/worker/**`

**Scope**
- Jobs list → job detail: agreement summary (covered assets, key clauses), current changes for the job.
- "New change" form = the **change card**: change type, items (rate code picker from agreement rate card, quantity), requested date,
  substitution (from/to), notes; unset slots clearly marked.
- Evaluate → classification with clause citations, options comparison (status quo first; total, date, feasibility, missing, review needed).
- Select option → read-back panel → "Confirm" (sends `confirmed: true`) → shows next steps.
- Revise: editing a confirmed change creates a new revision and visibly states "previous approvals were invalidated".
- Execute button visible only when state is `authorized`; shows actual results (external IDs) after execution.
- `e2e/screens-worker.spec.ts`: captures phone-size (390×844) screenshots of jobs, change card, options, read-back (needed for BP-6.1).

## P6-T3 — Specialist desk
- **Depends on:** P6-T2, P4 · **Parallel-safe with:** P6-T4 · **Touches:** `features/specialist/**`

**Scope**
- Queue (open cases for my domains), case detail: exact question, evidence, agreement clauses, options, missing facts, revision.
- Decision form: accept / reject / request more info, recommendation text, conditions list. Distinct buttons; confirmation dialog.

## P6-T4 — Approval desk
- **Depends on:** P6-T2, P4 · **Parallel-safe with:** P6-T3 · **Touches:** `features/approvals/**`

**Scope**
- Queue of pending requests (customer/approver as appropriate), detail: original commitment vs selected option, financial + schedule impact,
  specialist result & conditions, revision number, expiry countdown.
- Approve / reject / request clarification (sends `option_hash`). Denied (over limit) shows the server message.

## P6-T5 — Change detail & ops dashboard v1
- **Depends on:** P6-T2, P5 · **Touches:** `features/ops/**`, `features/changes/**`

**Scope**
- Change detail page (all roles with access): revisions with diffs, selected option, reviews, approvals, current state, timeline (`/timeline`).
- Ops dashboard v1: change list filterable by state; exception list = changes in `clarification`, `specialist_review`, `awaiting_authorization`
  (with age), `expired`, `partially_failed`, `failed`; "Resume" action on partially failed.

## P6-T6 — E2E happy & blocked paths
- **Depends on:** P6-T3, P6-T4, P6-T5 · **Touches:** `apps/web/e2e/**`, api `admin` router (test-reset hook)

**Scope**
- Test isolation: e2e calls `POST /api/v1/admin/test-reset` (admin, non-prod only; add it to the api in this task) which re-seeds api + mockbiz.
- `happy-path.spec.ts`: Ravi creates the demo change manually (qty 3, then revises to 4), evaluates, selects expedited, confirms →
  Anil accepts with condition → Sunrise customer approves → Meera approves → Ravi executes → state `posted`, external IDs shown.
- `blocked-path.spec.ts`: Arjun tries to approve the ₹11,500 request → denied message; ops dashboard shows the change still awaiting authorization.
- `stale-approval.spec.ts`: approve, then revise → execute not available; approval shown as invalidated.
- Screenshots of each major screen at 390×844 (phone) saved as artifacts.

---

## Checkpoints

| ID | Checkpoint | Verify |
|---|---|---|
| CP-6.1 | All roles can log in and see only their navigation | [agent] component tests + [ci] e2e |
| CP-6.2 | Full happy path through UI ends `posted` | [ci] `stack` e2e |
| CP-6.3 | Blocked path and stale approval visible and unposted | [ci] e2e |
| CP-6.4 | No float money math in web (`grep`-style lint rule or test on `lib/money.ts` usage) | [agent] |
| CP-6.5 | Phone-size screenshots attached as CI artifacts | [phone] download `stack-artifacts` |

## Breakpoints (owner stops — see [END_TO_END_PLAN.md](END_TO_END_PLAN.md) for full check steps)

No task listed under **Blocks** may start until the breakpoint is ticked in [STATUS.md](STATUS.md).

| ID | Type | Blocks | Owner action | Where |
|---|---|---|---|---|
| BP-6.1 | 🔍 REVIEW | P6-T3, P6-T4 | Worker UX screenshots OK | phone |
| BP-6.2 | 🛑 GATE | P9 | E2E green | phone |

## Owner verification
- [phone] Download `stack-artifacts` → `e2e/screens/*.png`: review the worker, specialist, approval and ops screens.
- [laptop, optional] `make up` → http://localhost:5173 → walk the happy path yourself.
