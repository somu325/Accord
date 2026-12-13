# P10-APP — Voice-first mobile app for every role

- **Status:** in-review
- **Agent:** Claude Code / Claude Opus 5.5
- **Date:** 2026-12-12
- **Branch / PR:** p10-app/voice-first-mobile / this PR (also carries P6-REDESIGN and P7-LIVE-VERTEX)
- **Ran in parallel with:** none

## Goal
Make Accord one phone app for everyone: the mic is home, "You" (profile) on the left, "Activity" (changes,
conversation transcripts, ledger) on the right, the same shell for every role.

## Context read
- P6-REDESIGN and P7-LIVE-VERTEX logs (UI language, live voice behaviour), DOMAIN §5, §7, §9, PRODUCT_SPEC voice principles.

## What changed
- `apps/api/.../domain/models.py` — `VoiceSessionMode` (job | briefing), `VoiceTurn`; sessions keep `turns` and `change_ids`.
- `apps/api/.../services/voice_session_service.py` — job is optional (briefing); job sessions need `MANAGE_CHANGE`; conversation list/detail.
- `apps/api/.../voice/{bridge,tools,prompts}.py` — transcript log, briefing prompt, read-only briefing tools `list_my_queue` + `get_change_status`.
- `apps/api/.../api/v1/voice.py`, `api/v1/ledger.py` — `GET /voice/conversations[/{id}]`, `GET /ledger`.
- `apps/api/.../services/ops_service.py` — ledger can be scoped to a person's changes and shows posted-but-unreconciled changes.
- `apps/web/src/components/app-shell.tsx` — phone frame (desktop) / full screen (phone) + bottom tab bar You · mic · Activity.
- `apps/web/src/features/voice/voice-context.tsx`, `voice-stage.tsx` — one voice session for the whole app; consent sheet; captions; typed fallback.
- `apps/web/src/features/home/talk-page.tsx` — home: the mic, then what needs this person (job desk, sign-off cards, expert cards, ops pulse).
- `apps/web/src/features/activity/*`, `features/profile/*` — Activity (Changes / Conversations / Money) and You.
- Removed the per-role pages (jobs, job detail, approvals, specialist desk, ops dashboard, voice panel); old URLs redirect to `/`.
- `apps/web/e2e/*` — specs rewritten for the new app; new coverage for briefing, transcripts, per-person ledger.

## Interfaces created or changed
- `POST /api/v1/voice/sessions` — `job_id` optional; without it the session is a read-only briefing.
- `GET /api/v1/voice/conversations`, `GET /api/v1/voice/conversations/{session_id}` — transcripts (own; ops/admin: tenant).
- `GET /api/v1/ledger` (`my_ledger`) — `OpsLedgerPayload` scoped to the caller's visible changes.
- Permissions: `VOICE_SESSION` and new `READ_LEDGER` for every role.

## Decisions
- Briefing sessions get only read tools; decisions stay on the authenticated REST buttons (invariants 5, 6).
- Customers see their sign-offs instead of the internal change list, and can only voice-query changes they sign off.
- Google Translate not added: Gemini Live already listens and speaks English, Hindi and Telugu natively, so a translation hop would add latency without value.
- Production keeps `ACCORD_ENV=dev` for the demo: prod mode disables dev sign-in, the only sign-in this demo has.

## Verification
- API: ruff, mypy --strict, pytest — 419 passed.
- Web: eslint, tsc, vitest (13 passed), vite build.
- Full stack (docker compose) Playwright e2e: 5 passed.

## Handoff (for the next agents)
- Every screen renders inside a ≤440 px column; do not use `sm:`/`md:`/`lg:` breakpoints inside the app (they react to the laptop viewport, not the phone frame). Only `app-shell.tsx` uses `lg:`.
- `useVoice()` is the single voice session; pages read `state`, `mode`, `jobId`. Workers in job mode, everyone else briefing.
- Transcripts are stored when the WebSocket closes; the Activity list refreshes on close.

## Follow-ups / open questions
- Real sign-in (OIDC) before `ACCORD_ENV=prod` can be used.
