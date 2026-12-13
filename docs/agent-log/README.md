# Agent log — shared memory between coding agents

Every agent (Codex, Claude, ChatGPT, any model) that works on this repo writes **one log file per task** here,
and reads the logs of earlier tasks before starting. This is how separate agents, which never talk to each
other directly, share context.

```
docs/agent-log/
├─ README.md        ← this file (rules)
├─ TEMPLATE.md      ← copy this for a new log
├─ P0-T1.md         ← one file per task, named exactly by task ID
├─ P0-T2.md
└─ …
```

## Why one file per task (and not one shared file)
Many agents run in parallel on separate branches. If they all appended to one file, every PR would conflict.
One file per task never conflicts, and once a PR is merged its log is visible to every future agent on `main`.

## What agents can and cannot see
- An agent sees **only what is on `main` when its task starts**, plus its own branch.
- It **cannot** see work of agents running at the same time. The owner therefore tells each agent which tasks are
  running in parallel (see the prompt in [CODEX_PLAYBOOK.md](../CODEX_PLAYBOOK.md)); the agent must stay out of
  the files those tasks touch (their "Touches" line in the phase file).

## Rules for every agent

**Before coding (read):**
1. The logs of every task listed in your task's **Depends on** (directly and their dependencies within the same phase).
2. The **"Handoff"** section of every other log file on `main` — skim; it is short by design.
3. If a log says something that contradicts the docs, the log wins for *how the code currently is*; the docs win for
   *what it should be*. Note any contradiction in your own log.

**While coding:** create `docs/agent-log/<TASK-ID>.md` from [TEMPLATE.md](TEMPLATE.md) early, and fill it as you go.

**Before opening the PR (write):** finish the log. It is part of the definition of done in [AGENTS.md](../../AGENTS.md).

**Never edit another task's log**, except: a fix-up PR for that same task may update it (add a dated "Update" line).

## Writing style — clean, factual, short
- Facts, not narration. "Added `Money.apply_bp` (half-up)" — not "I then decided to look at…".
- Paths and names exactly as in code, so others can search for them.
- No secrets, tokens, personal data or long command output (one summary line is enough).
- Keep the whole file under ~80 lines. If it's longer, it belongs in the docs instead.
- The **Handoff** section is the most important part: what the *next* agent must know to build on your work.
