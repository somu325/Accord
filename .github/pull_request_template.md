<!-- Title format: [P3-T2] Short imperative summary   (add [BLOCKED] and open as draft if blocked) -->

## Task
- **ID:** P?-T?
- **Phase doc:** docs/phases/phase-??-*.md
- **Agent log:** docs/agent-log/P?-T?.md
- **Ran in parallel with:** <!-- task IDs from the prompt, or none -->
- **One-line outcome:** <!-- what is now possible that wasn't before -->

## What changed
<!-- 3–8 bullets, plain language; mention new endpoints, tables/collections, UI screens -->
-

## Checkpoints
<!-- Copy every checkpoint for this task from the phase doc. Evidence = test name, command output, or "verified by CI: stack" -->
| Checkpoint | Status | Evidence |
|---|---|---|
| CP-?.? | ✅ / ⏳ CI / ❌ | |

## Verification
- `make check`: <!-- paste the final summary lines (passed/failed counts) -->
- Needs Docker (verified by CI `stack` job): <!-- list, or "none" -->

## Safety invariants touched (AGENTS.md §4)
<!-- e.g. "#7 approval binding — covered by tests/x.py::test_y" or "none" -->

## Contracts
- [ ] API/schema unchanged
- [ ] Changed → `make contracts` run and generated files committed; docs/DOMAIN.md updated

## Decisions made / conflicts found
-

## Follow-ups
-

## Owner phone check (≤2 min)
<!-- 1–3 things the owner can check on mobile, e.g. "CI green", "screenshot in comment", "STATUS.md row updated" -->
-
