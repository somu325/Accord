# P10-GLASS — Four-person cast, decide by voice with one tap, glass UI

- **Status:** in-review
- **Agent:** Claude Code / Claude Opus 5.5
- **Date:** 2026-12-13
- **Branch / PR:** p10-glass/agent-decides / this PR
- **Ran in parallel with:** none

## Goal
Let a person decide by voice ("approve it") without letting the model authorize anything. Tell the demo with four
people instead of ten. Make the app calm, glassy and smooth.

## Context read
- P10-SIMPLE log, AGENTS §4 (invariants 5, 6, 7, 14), DOMAIN §7 voice allowlist and §8 seed.

## What changed
- Voice `propose_decision` (briefing sessions only). It checks the item is in the caller's own pending queue and the
  decision fits the item, then returns `status: awaiting_tap` with a `decision_prompt`. It writes nothing.
  The briefing prompt (v6) tells the model to call it instead of saying "tap the button". The fake provider maps
  "approve/accept/reject it" to `list_my_queue` → `propose_decision`.
- Web `features/voice/decision-sheet.tsx`: the popup. Confirm calls the normal approval/review decision endpoint as
  the signed-in person; after it, Accord is told "Done. What's next?" and reads out what is left.
- Seed: Meera is approver + specialist (`hvac.refrigerant`, `electrical.panel`), the demo's expert. Demo tasks moved
  to WO-1001 as Ravi: ₹1,800 (Sunrise), ₹10,800 (Sunrise + Meera), and an R-22 → R-410A top-up waiting on Meera.
- Web cast: `features/auth/people-list.tsx` shows Ravi · Sunrise · Meera · Admin as cards. Everyone else is under
  "More people". The sign-in screen and Profile → Switch role both use it.
- Look: `glass` / `glass-strong` utilities, aurora background, floating glass tab bar with a gliding highlight,
  glass mic orb with a spinning ring while live, staggered fade-up cards, spring sheets. Reduced motion disables all
  of it, including the delays.
- Home trimmed: no language chips (Profile has them), one hint line. The worker sees job cards plus one card per
  open change ("Open change: <next step>"); finished changes link to the Dashboard.
- "Customer" reads "Client" in the UI. Docs: DOMAIN §7/§8, DEMO.html, VIDEO_PROMPT.md, `src/README.md`.

## Interfaces created or changed
- Voice tool `propose_decision(item_id, decision)` → `awaiting_tap` | `not_found` | `invalid_input`; no writes.
- `test-reset?demo_tasks=true` now seeds WO-1001 (Ravi/Sunrise/Meera) instead of WO-2001.

## Decisions
- Option chosen by the owner: "agent prepares, one tap". The model never authorizes (invariant 6 unchanged). The
  voice path reuses the REST decision endpoints, so limit checks, option-hash binding and audit are identical.
- Roles stay as they are in the backend (permission matrix untouched); the four-person cast is a seed and UI choice.

## Verification
- API: ruff, mypy, pytest 422 passed. Web: eslint, tsc, vitest 14 passed, build ok.
- Docker stack + Playwright: 6 passed. `demo-tasks.spec.ts` covers "approve it" → popup → Confirm → Approved.

## Handoff (for the next agents)
- New decision kinds: extend `ProposeDecisionArgs`, `_propose_decision`, `DecisionPrompt` and `DecisionSheet` together.
- Cast changes: `DEMO_CAST` in `features/auth/people-list.tsx` and the seed in `seed/data.py`.
- e2e `signInAs` opens "More people" when the person is not in the cast.

## Follow-ups / open questions
- Expert decisions by voice record a fixed recommendation and no conditions. The full question screen is still the
  place to add conditions.
