# P10-NAMES — Cast names and gmail.com sign-in emails

- **Status:** in-review
- **Agent:** Claude Code / Claude Opus 5.5
- **Date:** 2026-12-13
- **Branch / PR:** p10-names/cast-names-gmail / this PR
- **Ran in parallel with:** none

## Goal
Use the owner's names for the demo cast, and give every seeded account a mock gmail.com address.

## What changed
- `apps/api/src/accord_api/seed/data.py` — display names: `u_worker_ravi` → **Yogesh** (technician), `u_appr_meera` → **Ibrahim**
  (approver & expert), `u_admin` → **Somureddy** (admin). Emails: `yogesh@gmail.com`, `ibrahim@gmail.com`,
  `somureddy@gmail.com`, `sunrisehotel.fm@gmail.com`, `greenleaf.office@gmail.com`, `<firstname>@gmail.com` for the
  rest, `globex.worker@` / `globex.approver@gmail.com`. User ids are unchanged.
- Tests, e2e (`signInAs` name → email map), docs (DOMAIN, DEMO.html, VIDEO_PROMPT, web README), the video capture script
  and narration follow the new names; narration uses names instead of gendered pronouns.

## Decisions
- Ids such as `u_worker_ravi` stay: they are internal keys used by tests, scenarios and stored data.
- The addresses are mock: Accord never sends mail, and sign-in only looks the account up (dev-login gate).

## Verification
- api: ruff, format, mypy clean; pytest 425 passed. web: eslint, tsc clean; vitest 17 passed. e2e: 6 passed.
- Spoken barge-in checked live on production (before this rename): speech over a long briefing got
  `interrupted` from Gemini and the new question was answered.

## Handoff (for the next agents)
- Sign in as Yogesh / Ibrahim / Somureddy with the emails above; production needs a reset after deploy so stored users get the new names.

## Follow-ups / open questions
- Re-record the product video with the new names and UI.
