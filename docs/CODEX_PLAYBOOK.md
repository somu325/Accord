# Codex playbook — run the whole build from your phone

This is the owner's operating manual. Agents: you don't need this file, but it explains how your PRs are used.

---

## 1. One-time setup (≈ 20 min, do it once on a laptop or phone browser)

### 1.1 GitHub repository settings (`somu325/Accord` → Settings)
1. **General → Pull Requests:** allow *Squash merging* only; enable *Default to PR title for squash commits*;
   enable *Automatically delete head branches*. (Squash commits keep the `[P3-T2]` title in `main` history,
   which agents use to update STATUS.md.)
2. **Branches → Add branch ruleset for `main`:**
   - Require a pull request before merging (0 approvals needed, since you are the only reviewer).
   - Require status checks to pass: `detect`, `api`, `mockbiz`, `web`, `contracts`, `stack`.
     (They appear in the picker after CI has run once, e.g. after merging this setup.)
   - Block force pushes; restrict deletions.
3. **Actions → General:** allow GitHub Actions; workflow permissions "Read repository contents".

### 1.2 Connect Codex (chatgpt.com/codex)
1. Connect your GitHub account and grant access to `somu325/Accord`.
2. **Create environment** → name `Accord`, repository `somu325/Accord`:
   - **Container image:** the default universal image. Set Python **3.12** and Node.js **24** if version pickers are offered.
   - **Setup script:**
     ```bash
     bash scripts/codex-setup.sh
     ```
   - **Maintenance script** (if offered; runs when a cached container is reused): same command.
   - **Environment variables:** `ACCORD_ENV=test`, `STORAGE_BACKEND=memory`, `GEMINI_MODE=fake`, `JWT_SECRET=test-only-secret`.
   - **Secrets:** none. Never give agents a Gemini key or GCP credentials.
   - **Agent internet access:** **On, limited to the "common dependencies" allowlist** (package registries: PyPI, npm, GitHub).
     Agents need it to add packages and regenerate lockfiles. Allow all HTTP methods only if `uv`/`pnpm` fail with GET-only.
3. (Optional) Turn on **Codex code review** for the repo so every PR gets an automatic review comment.

Codex UI details change over time; if a field above isn't present, the intent is what matters:
dependencies installed by `scripts/codex-setup.sh`, no secrets, package registries reachable.

### 1.3 Push this setup
This setup itself should be merged to `main` first (it contains AGENTS.md, docs, compose, CI). CI will show
only `detect` until Phase 0 creates the apps — that is expected.

---

## 2. Daily loop on the phone

```
ChatGPT app → Codex → Accord environment → "New task" (paste prompt) → wait
→ review diff summary → "Create PR" → GitHub mobile: CI checks → merge (squash) → next task
```

### 2.1 Standard task prompt (copy–paste; change the task ID and the Parallel line)

```
Task: P0-T1
Parallel: P0-T2   (other tasks running right now, or "none")

Implement this task exactly as specified in docs/phases/ (STATUS.md shows which file).
Follow AGENTS.md strictly. Before coding, read docs/agent-log/README.md, the logs of this task's
dependencies, and the Handoff section of every other log. Do not touch files listed under
"Touches" of the Parallel tasks. Run `make check` until it passes. Write docs/agent-log/P0-T1.md
from the template, update your line in docs/phases/STATUS.md, and fill the PR template.
If blocked, open a draft PR titled [P0-T1][BLOCKED] explaining the decision you need.
```

### 2.2 Running several agents at once

How agents share context: each agent reads `main` (docs + all merged [agent logs](agent-log/)) when it starts, and writes
its own `docs/agent-log/<TASK-ID>.md`. Agents running *at the same time* can't see each other — you tell them via the
`Parallel:` line, and they stay out of each other's files. So: **merge often**, because a log only helps others once it's on `main`.

Safe parallel "waves" (start everything in a wave together; start the next wave after the previous one is merged):

| Wave | Run together |
|---|---|
| 1 | P0-T1 · P0-T2 |
| 2 | P0-T3 → then P0-T4 (sequential) |
| 3 | P1-T1 → P1-T2 → P1-T3 (sequential), then P1-T4 · P1-T5 |
| 4 | P2-T1 → T2 → T3 → T4 (sequential) |
| 5 | P3-T1, then P3-T2 · P3-T3, then P3-T4 → P3-T5 |
| 6 | P4-T1 → … → P4-T4 (api lane) · P6-T1 → P6-T2 (web lane, in parallel) |
| 7 | P5-T1 · P6-T3 · P6-T4, then P5-T2 · P5-T3, then P5-T4 → P5-T5 |
| 8 | P6-T5 · P8-T1 · P7-T1, then P6-T6 · P8-T2 · P7-T2 |
| 9 | P7-T3 · P7-T4 · P8-T3 · P8-T4, then P7-T5 |
| 10 | P9-T1 · P9-T2, then P9-T3 · P9-T4, then P9-T5 |

**Breakpoints** sit between these waves (owner stop points: decisions, reviews, phase gates). Before launching a task,
make sure every breakpoint that blocks it is ticked in STATUS.md — the order is drawn in
[END_TO_END_PLAN.md §2](phases/END_TO_END_PLAN.md#2-roadmap-at-a-glance).

Always check each task's **Depends on** line first. If two PRs conflict, merge one, then comment on the other:
`@codex rebase on main and resolve conflicts; keep STATUS.md edits to your own line.`

### 2.3 Using "best of N" / multiple attempts
For the hard tasks (P5-T4, P7-T2, P7-T3, P9-T2) ask Codex for 2–4 attempts if offered, and pick the version with
green `make check` output and the smallest diff.

### 2.4 When CI fails
Comment on the PR (GitHub mobile):
```
@codex CI job "<job name>" fails. Read the job log, fix the root cause within the scope of <task id>, and push to this PR.
```
If the PR comment trigger isn't available, start a new Codex task: `Fix failing CI on PR #<n> (<task id>) without widening scope.`
Never merge red. If the `stack` job fails and the cause is unrelated to the task (flaky emulator start), re-run the job once.

### 2.5 When an agent opens a [BLOCKED] draft
Answer the question as a PR comment, then: `@codex continue with: <your decision>`. If it changes a rule,
ask the agent to also update `docs/DOMAIN.md` or `docs/ARCHITECTURE.md` (ADR table) in the same PR.

---

## 3. Two-minute PR review checklist (phone)

1. **Title** has exactly one task ID; changed files match the task's "Touches" list.
2. **CI:** all checks green (✅ `stack` matters most — it's the real Docker system).
3. **Checkpoints table:** every CP for the task is ✅ or "verified by CI".
4. **Safety invariants touched:** if any, the PR names the test covering it.
5. **Contracts:** if API changed, `contracts/` and `schema.d.ts` changed too.
6. **STATUS.md** row updated.
7. Red flags → request changes: floats for money, `tenant_id` in a request body, a new generic "update" endpoint,
   skipped/xfail tests, `# type: ignore` without reason, secrets, deleted tests, scope creep.

Then **Squash and merge**.

---

## 4. Phase gates

At the end of each phase, open the phase file on GitHub mobile, go through the **Checkpoints** table and the
**Owner verification** block, then tick the phase in `STATUS.md` (edit file in GitHub mobile → commit to a branch → PR → merge,
or let the next agent do it by including "also tick phase PX complete in STATUS.md" in its prompt).

## 5. Laptop moments (only these need a computer)

| When | What |
|---|---|
| Any time (optional) | `make up` → http://localhost:5173, `make down` |
| P7 end | Live Gemini voice test (`docs/VOICE_MANUAL_TEST.md`) — needs mic + API key |
| P9 | Demo rehearsal; optional GCP one-time deploy setup |

## 6. Recovery

- **Bad merge:** GitHub → the merged PR → *Revert* → merge the revert PR. Then re-run the task with a sharper prompt.
- **Agent drifted from docs:** prompt `Re-read AGENTS.md and docs/phases/phase-XX…; list every deviation in this PR and fix them.`
- **Docs need to change:** do it in a dedicated PR titled `[DOCS] …` (you or an agent), never hidden inside a feature PR.
