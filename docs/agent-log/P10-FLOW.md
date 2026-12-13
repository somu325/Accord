# P10-FLOW — Native-app screen flow and the product-video prompt

- **Status:** in-review
- **Agent:** Claude Code / Claude Opus 5.5
- **Date:** 2026-12-12
- **Branch / PR:** p10-flow/native-screen-flow / this PR
- **Ran in parallel with:** none

## Goal
Every action leads somewhere: tap what needs you, decide on a full screen, see what happens next.

## Context read
- P10-APP log (app shell, voice context, Activity), DOMAIN §5 and §9.

## What changed
- `apps/web/src/components/flow.tsx` — `TaskRow` (inbox row) and `SuccessPanel` (tick, title, "What happens next").
- `apps/web/src/components/ui.tsx` — `Screen` gains a sticky `footer` action bar; pushed screens slide in.
- `apps/web/src/features/approvals/sign-off-screen.tsx` — `/sign-offs/:id`: full-screen sign-off, then Approved / Declined / Question sent with next sign-off or back home.
- `apps/web/src/features/specialist/expert-screen.tsx` — `/questions/:id`: same pattern for expert decisions.
- `apps/web/src/features/worker/worker-desk.tsx` — "Current change" card with price and the one next step; earlier changes as rows.
- `apps/web/src/features/worker/new-change-screen.tsx` — `/jobs/:id/new`: write a change; saving opens it.
- `apps/web/src/features/changes/change-detail-page.tsx` — technicians get "Next step" and "History" tabs.
- `apps/web/src/features/voice/*` — "Open the change" chip while talking; "Conversation saved" sheet on stop; transcript polls until stored.
- `apps/web/src/components/app-shell.tsx` — tab bar only on the three tab roots; sheets open inside the phone frame on a laptop.
- `apps/web/src/features/home/talk-page.tsx` — inbox rows and a one-time tip card per person.
- `apps/web/e2e/*`, `docs/DEMO.html` — updated for the tap-through flow; `docs/VIDEO_PROMPT.md` — Antigravity prompt for the product video.

## Interfaces created or changed
- Web routes: `/sign-offs/:approvalId`, `/questions/:caseId`, `/jobs/:jobId/new`. No API change.

## Decisions
- Detail screens hide the tab bar, like native push navigation; back returns to home.
- The tip card is non-blocking and remembered per person in localStorage.

## Verification
- Web: eslint, tsc, vitest (13 passed), vite build.
- Full stack (docker compose) Playwright e2e: 5 passed.

## Handoff (for the next agents)
- Only `/`, `/activity`, `/you` show the tab bar (`TAB_ROOTS` in `app-shell.tsx`); every other route is a pushed screen built with `Screen back=… footer=…`.
- Decision screens key their state by route param, so "Next sign-off" always starts fresh.

## Follow-ups / open questions
- None.
