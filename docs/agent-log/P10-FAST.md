# P10-FAST — Quicker, smoother live conversations

- **Status:** in-review
- **Agent:** Claude Code / Claude Opus 5.5
- **Date:** 2026-12-13
- **Branch / PR:** p10-fast/voice-latency / this PR
- **Ran in parallel with:** none

## Goal
The owner found live conversations laggy: a new line was picked up late and replies felt slow.
The aim was to cut the time to Accord's first word and keep audio smooth while tools run.

## What was found (measured with live Gemini)
- **Thinking.** The native-audio model thinks before each reply by default. That added about 1 s to
  typed turns in a direct probe with Accord's prompt and tools.
- **Turn detection.** With default settings, a spoken turn ended slowly.
  - Default: Accord's first audio came 4.3–5.2 s after the speech ended.
  - High end-of-speech sensitivity: 3.1 s with 400 ms of silence, 2.2 s with 200 ms.
  - On production, talking over Accord took 2.3 s to register as an interruption.
- **Event-loop blocking.** The Firestore client is synchronous and was called on the event loop.
  - Each voice tool (~385 ms p50 on production) froze the whole instance: mic audio to the model,
    audio to the browser, and every other session on it.
  - The REST refetches a conversation triggers had the same effect.
- **Missing rate codes.** The model usually skipped `get_job_context`, sent items without `rate_code`,
  and the options came back unpriced. This happened with or without thinking.

## What changed
- `voice/providers/gemini_live.py`:
  - `thinking_budget=0`;
  - automatic activity detection with high start/end sensitivity, `prefix_padding_ms=100`,
    and `SILENCE_MS = 300`.
- `off_loop.py`: `off_loop(coro)` runs a coroutine on a worker thread with its own event loop.
- Off the event loop now:
  - the bridge's tool dispatch and its audit write (`VoiceBridge._run_tool`);
  - voice session create and close;
  - `changes.py` and `jobs.py` handlers, through `off_loop`.
- `approvals`, `reviews`, `me`, `agreements`, `auth` and the conversation reads had no awaits.
  They are now plain `def`, so FastAPI runs them in its threadpool.
- `VoiceToolRegistry.job_brief`: a job call starts with the job's assets and rate-card codes in the
  prompt as JOB DATA, marked as data, never instructions.
  - Prices are left out on purpose: money is quoted only from `evaluate_options`.
  - It falls back to `get_job_context` when the job can't be read.
  - `PROMPT_VERSION` v8.
- `apps/web/src/features/voice/audio.ts`: when playback has run dry, a reply starts 60 ms ahead,
  so chunks that arrive in bursts join it without gaps.
- Docs: ARCHITECTURE §7 ("Keeping replies quick") and the DOMAIN §7 `get_job_context` note.

## Decisions
- **300 ms of silence ends a spoken turn.** 200 ms was faster, but risks cutting people off mid-thought.
- **No `min-instances` or other Cloud Run cost changes.** Cold start was not the complaint.

## Verification
- api:
  - ruff, format and mypy clean;
  - pytest 431 passed (new: `test_p10_off_loop.py`, `test_p10_fast_voice.py`, a live-config test);
  - firestore tests 4 passed against the emulator.
- web: eslint and tsc clean, vitest 17 passed, build OK. e2e: 6 passed.
- Live Gemini against the local stack:
  - **Full job flow** (propose → create → evaluate → revise 3→4 → select expedited):
    - rate codes used, ₹11,500 quoted, expert review opened;
    - first audio 1.0–2.8 s per turn, including turns with two tool calls.
  - **Typed barge-in:** `interrupted` straight away; first audio of the new answer in 1.7–1.9 s.
  - **Spoken barge-in:** the model registered the interruption about 1.5 s after the speech started
    (2.3 s before). The answer came about 1.6 s after the speech ended (about 2.7 s before).
- Contracts unchanged.

## Handoff (for the next agents)
- Blocking storage calls belong in `off_loop(...)` or in plain `def` endpoints, never directly in
  `async def` code on the event loop.
- Thinking is off. If a tool flow starts to misbehave, check the prompt before turning thinking back on.

## Follow-ups / open questions
- A real-microphone check on a phone (echo cancellation varies by device).
- `admin.py`, `ops.py` and `ledger.py` still call storage on the event loop. They are not used during a
  conversation.
