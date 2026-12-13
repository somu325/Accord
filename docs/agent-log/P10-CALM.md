# P10-CALM — Talk over Accord, sign in by work email, calm consumer UI

- **Status:** in-review
- **Agent:** Claude Code / Claude Opus 5.5
- **Date:** 2026-12-13
- **Branch / PR:** p10-calm/voice-barge-in-and-calm-ui / this PR
- **Ran in parallel with:** none

## Goal
Let people cut Accord off mid-answer (typing or speaking) and get an answer to their new words. Sign in by
work email, with roles taken from the account. Restyle the app as a calm consumer app, with no "demo" wording.

## Context read
- P10-GLASS log (voice popups, four-person cast), DOMAIN §7 (voice tools), ARCHITECTURE §7 (voice bridge)
- A live probe against Gemini Live (native audio, API key) comparing `send_client_content` and `send_realtime_input(text=)`

## What changed
- `apps/api/src/accord_api/voice/providers/gemini_live.py`: typed lines are now sent as realtime text instead of client content.
- `apps/api/src/accord_api/voice/bridge.py`: barge-in handling.
  - Each typed line is echoed to the client as a `user` transcript.
  - A line that arrives while a reply is still owed:
    - sends `interrupted` with `reason: "user_text"`;
    - drops the rest of the old reply (audio and captions);
    - answers any late tool call with `cancelled` / `SUPERSEDED_BY_USER` without running it.
- `voice/prompts.py` (v7): new rule to drop a cut-off answer and respond only to the newest words.
- `voice/tools.py`: the `say` text of the popup now reads "Tap Yes to approve it".
- `domain/models.py`, `seed/data.py`, `api/v1/auth.py`:
  - `User.email` added; every seeded user has `<name>@acme.example` (or `@sunrise`, `@greenleaf`, `@globex`).
  - `/auth/dev-login` takes `{email}` or `{user_id}`; an unknown email returns 404 `ACCOUNT_NOT_FOUND`.
- `services/ops_service.py`: exception summaries are plain words ("A change on job WO-1001 is waiting for sign-off").
- Web voice:
  - `features/voice/audio.ts`: `BargeInDetector` (loud mic frames during playback) and `Pcm24kPlayer.isPlaying()`.
  - `voice-context.tsx`: flushes playback when a line is sent or speech is heard over Accord.
  - `voice-screen.tsx` (was `mic-panel.tsx`): Home's **Start talking** button, plus a full-screen conversation with chat bubbles, a text box, suggestions and a round Stop button.
- Web sign-in:
  - `screens/sign-in-screen.tsx`: work email only, plus "Continue as" for accounts this device knows (`auth/known-accounts.ts`). `people-list.tsx` is deleted.
  - `screens/profile-screen.tsx`: shows identity, email and roles from the account; has **Switch account** and **Sign out**.
  - The workspace reset moved to Systems (admin only), labelled "Reset workspace".
- Web look:
  - `styles.css`: canvas, `card` and `surface-raised` replace glass and the aurora; the system font is used; motion is quieter.
  - Bottom tab bar, large titles, list rows with SVG icons (no emoji), a shared `Sheet`, solid buttons.
  - Money drops `.00` on whole amounts.
  - Raw ids are hidden on consumer screens.
- Docs: `DOMAIN.md` (User.email, dev-login, cast), `ARCHITECTURE.md` §7 (barge-in), `DEMO.html`, `VIDEO_PROMPT.md`, `apps/web/src/README.md`, `accord-video/capture` selectors.

## Interfaces created or changed
- `POST /api/v1/auth/dev-login` `{email}` | `{user_id}`, exactly one; otherwise 422. `User.email: str | None`.
- WS server events:
  - `interrupted` may carry `reason: "user_text"`;
  - typed lines now come back as `transcript` with `role: "user"` from the bridge on every provider. Echoes from the provider are swallowed.
- Tool result `status: "cancelled"`, `error.code: "SUPERSEDED_BY_USER"`, for tool calls from a reply that was cut off.

## Decisions
- **Realtime text, not client content.** Probed live:
  - client content let Gemini finish the whole old answer, then start the new turn about 14 s later (paced behind the old audio);
  - realtime text gave `interrupted` in about 0.4 s and the new answer about 1.6 s later.
- **Bookkeeping errs on the safe side.** If the model's turn signals are classified wrongly, the cost is only metrics or bookkeeping, never dropped words of the new reply.
- **Email sign-in stays behind the dev-login gate.** The roles come from the account, never from the screen. This is not real auth; production still disables it.
- **Local barge-in uses an energy threshold.** 0.05 RMS for 4 frames (about 170 ms), only while Accord's audio is playing. The browser's echo cancellation keeps Accord's own voice under it.

## Verification
- api:
  - ruff, format and mypy all clean;
  - pytest 425 passed;
  - the new barge-in test runs for both endings of the cut-off reply;
  - the email sign-in test passes.
- web:
  - eslint and tsc clean;
  - vitest 17 passed;
  - build ok.
- e2e (docker compose): 6/6 passed, run twice.
- contracts: regenerated (DevLoginRequest, User.email).
- Live Gemini, local stack:
  - typing over a briefing cut it at once, and the answer to the new line came in about 1.6 s;
  - a job conversation still opens, revises and evaluates changes over realtime text.

## Handoff (for the next agents)
- Seeded emails are `<firstname>@acme.example`, with `facilities@sunrise.example` and `office@greenleaf.example`. e2e `signInAs(page, name)` maps names to emails.
- The full-screen `VoiceScreen` is rendered by `VoiceProvider` while connecting, live or in error, so Home only holds `TalkButton`.
- The bridge state `reply_owed`, `superseded` and `closing_cut_turn` is all in `VoiceBridge.run`. Unit-test new provider behaviour with `_ScriptedSession`.

## Follow-ups / open questions
- Real authentication (OTP or SSO) to replace the dev-login email gate before any non-demo use.
- Re-record the product video: the capture selectors are updated, but the clips in `accord-video/clips` still show the old glass UI.
