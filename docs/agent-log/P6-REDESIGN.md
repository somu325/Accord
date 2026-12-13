# P6-REDESIGN — Idea-led web UI rewrite

- **Status:** in-review
- **Agent:** Claude Code / Claude Opus 5.5
- **Date:** 2026-12-12
- **Branch / PR:** p6-redesign/idea-led-ui / this PR
- **Ran in parallel with:** P7-LIVE-VERTEX (backend only, no shared files except STATUS.md)

## Goal
Make the web app read like the product idea — "say what changed, Accord gets it agreed" — instead of a
screen-per-spec-section admin UI. Every role sees one plain-language journey for each change.

## Context read
- PRODUCT_SPEC (idea, roles, safety invariants), DOMAIN §3–§7, P6/P8 phase files, P2-P9-COMPLETE log.

## What changed
- `src/styles.css` — Tailwind v4 theme tokens (paper/ink/accent, card shadows, breathe/ripple animations, reduced motion).
- `src/lib/labels.ts` — status → plain words + tone; copy for roles, options, verdicts, change types; `splitReasons`.
- `src/components/ui.tsx` — rewritten primitives (Page, Card, Button, Pill, StatusBadge, Notice, Loading with `data-loading`, Stat, Field, icons).
- `src/components/journey.tsx` — `journeySteps()` + `Journey`: Heard → Checked → Expert (only if needed) → Signed off → Posted → Settled.
- `src/components/brand.tsx` — logo mark and wordmark.
- `src/app.tsx` — role-aware header/nav; signed-in users land on their role home.
- `features/auth/login-page.tsx` — explains the idea in four steps; persona cards to step into a role.
- `features/worker/*` — jobs list with journey preview; job screen = voice panel + one change card that always shows the next step (check → choose option → read back → send for sign-off → post). New `change-composer.tsx` (write/correct a change) and `change-card.tsx`.
- `features/voice/voice-panel.tsx`, `protocol.ts` — voice stage with consent dialog, language chips, captions that merge streamed chunks into turns (same audio/WS logic).
- `features/approvals`, `features/specialist`, `features/ops`, `features/changes` — rewritten around the decision each person has to make; ops tabs Changes / Needs attention / Money / Speed.
- `docs/DEMO.html` — click-by-click recording run sheet for the hosted demo (timer, voice lines, fallbacks, narration); linked from `docs/DEMO.md`.
- Voice captions drop markdown marks (`**`, backticks) the live model sometimes adds.
- `e2e/*` — specs updated for the new copy; `snap()` helper waits for loaders; `signInAs` waits for navigation; `playwright.config.ts` pins `workers: 1`.

## Interfaces created or changed
- No API/contract changes. `make contracts-check` unaffected (no schema edits).

## Decisions
- Specialist evidence refs now come from the case's own evidence instead of a hard-coded `KN-001`.
- Specialist form is not prefilled with a recommendation (the model never authorizes; the human writes it).
- Playwright runs with one worker: every spec calls `/admin/test-reset`, and parallel resets time out against the emulator.
- Money still flows only through `MoneyDisplay`/`formatMoney` (int minor units).

## Verification
- web: eslint ok, tsc ok, vitest 13 passed, vite build ok (run in the `apps/web` dev image; no make/uv on this laptop).
- e2e (docker compose stack, local): 5 passed — smoke, happy path, stale approval, blocked path, voice + ops.
- Needs CI `stack`: e2e re-run in CI.

## Handoff (for the next agents)
- All status wording goes through `statusLabel()` in `lib/labels.ts`; add new states there, not in components.
- `Journey` is the single progress visual; pass `involvesExpert` / `rejectedByExpert` when known.
- e2e screenshots: use `snap(page, name)` so shots are never taken mid-load.

## Follow-ups / open questions
- Review question text is a `;`-joined string from the backend; a structured `reasons[]` field would remove `splitReasons`.
