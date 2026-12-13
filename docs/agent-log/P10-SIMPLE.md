# P10-SIMPLE — Basic flow: Profile · Home · Dashboard, switch role, demo tasks

- **Status:** in-review
- **Agent:** Claude Code / Claude Opus 5.5
- **Date:** 2026-12-13
- **Branch / PR:** p10-simple/basic-flow / this PR
- **Ran in parallel with:** none

## Goal
Make the app a plain phone app anyone can follow: three tabs (Profile · Home · Dashboard), Home is the mic plus
your task cards, Profile switches role, and every demo person can start with work already waiting.

## Context read
- P10-APP and P10-FLOW logs (tabs, voice provider, screens), DOMAIN §7 (voice tools) and §8 (seed data).

## What changed
- `apps/web/src/components/app-shell.tsx`: removed the desktop story panel and the phone bezel. The app is one
  centred phone-width column. The tab bar is Profile | Home (mic) | Dashboard.
- `apps/web/src/routes.tsx` (new): the whole route table in one place, with a diagram of the flow. `app.tsx` builds the router from it.
  Signed out, the only screen is `/login`; signed in, `/login` goes home.
- `apps/web/src/screens/` (new): one file per route. Screens moved out of `features/` with `git mv`:
  `home`, `profile`, `dashboard` (was Activity), `sign-off`, `question` (was expert), `change`, `new-change`,
  `conversation`, `systems`, `sign-in`. `src/README.md` maps tabs → screens → folders.
- Home: a greeting plus a one-line "what needs you", then the mic panel, then task cards for the role:
  - technician: job cards (the mic talks about the job you pick) and the change on that job;
  - customer and approver: sign-offs;
  - expert: questions;
  - ops: the pulse.
- Profile: a **Switch role** list of every demo person (dev-login, then their home); voice language; conversations;
  systems; sign out. For admins it also has **Reset with demo tasks** and **Reset to empty**.
- `features/voice/mic-panel.tsx` (was `voice-stage.tsx`): a compact mic card, with no greeting inside it.
- `features/changes/change-row.tsx` (moved from components): shows what the change is about (item description), not the raw id.
- `auth/auth-context.tsx`: `setSession` clears the query cache, so the next person never sees the previous person's data.
- API `seed/demo_tasks.py` + `POST /admin/test-reset?demo_tasks=true`: as Lakshmi on WO-2001, three changes are created
  through the normal services. One is ₹1,800 (GreenLeaf signs). One is ₹10,800 (GreenLeaf and Meera sign). The third
  is a distribution panel socket waiting on Sara's `electrical.panel` review.
- Voice `list_my_queue` now also lists a worker's assigned jobs (`kind: my_job`).
- mockbiz seed (both the service and the API's in-memory fake): Lakshmi gets free slots on 14 and 15 Dec as well as 12 and 13.
  Without them her standard option was infeasible under the test clock (standard lead time lands on 14 Dec).
- Docs: DOMAIN §7/§8, ARCHITECTURE §6, DEMO.html, VIDEO_PROMPT.md updated to the new names.

## Interfaces created or changed
- `POST /api/v1/admin/test-reset?demo_tasks=<bool>` (default false). The response counts add `demo_changes`, `demo_sign_offs` and `demo_reviews`.
- `list_my_queue` voice tool: adds `{"kind": "my_job", job_id, agreement, visit}` items for workers.
- Web routes: `/profile` (was `/you`), `/dashboard` (was `/activity`). The old paths redirect.

## Decisions
- Demo tasks live on WO-2001 only, so Ravi's WO-1001 stays clean for the scripted live-voice story and the e2e specs.
- Default reset stays empty, so every existing test and the video script keep their exact numbers.
- Removed the first-visit coach card and the desktop story: the sign-in screen already explains the idea.

## Verification
- API: ruff, mypy, pytest: 420 passed. mockbiz: 15 passed. Web: eslint, tsc, vitest 13 passed, build ok.
- Full compose stack + Playwright: 6 passed, including the new `demo-tasks.spec.ts`.

## Handoff (for the next agents)
- Add a screen: create `screens/<name>-screen.tsx`, add one line to `ROUTES` in `routes.tsx`. Tabs are the `TABS` array.
- Data hooks stay in `features/<area>/api.ts`; screens never call the HTTP client directly.
- e2e `signInAs` goes through `/profile`. It clicks `Sign in as X` when signed out, or `Switch to X` when signed in.
- For a live demo with work waiting for everyone: Admin → Profile → Reset with demo tasks.

## Follow-ups / open questions
- Mockbiz seed dates are fixed in December 2026; the demo clock anchor keeps them valid. A rolling seed would remove that coupling.
