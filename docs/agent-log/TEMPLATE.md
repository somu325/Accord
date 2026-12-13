# <TASK-ID> — <task title>

- **Status:** in-progress | in-review | blocked
- **Agent:** <tool + model, e.g. "Codex / codex-1">
- **Date:** <YYYY-MM-DD>
- **Branch / PR:** <branch> / <#number or "this PR">
- **Ran in parallel with:** <task IDs given in the prompt, or "none">

## Goal
<one sentence: what this task makes possible>

## Context read
- <logs and docs you relied on, e.g. "P1-T3 log (repo pattern)", "DOMAIN §4">

## What changed
- `<path>` — <what and why, one line>

## Interfaces created or changed
<!-- Anything other code depends on: endpoints, function signatures, models, env vars, events, CLI commands -->
- `<name / signature / route>` — <short contract>

## Decisions
- <decision> — <reason> (mark **[deviation]** if it differs from the docs, and say which doc was updated)

## Verification
- `make check`: <pass/fail summary line>
- Needs CI `stack`: <what, or "none">

## Handoff (for the next agents)
<!-- 3–6 bullets max. What must the next agent know to build on this without re-reading your code? -->
- 

## Follow-ups / open questions
- 
