# P7-LIVE-VERTEX — Live voice on Vertex AI

- **Status:** in-review
- **Agent:** Claude Code / claude-opus-5-5
- **Date:** 2026-12-12
- **Branch / PR:** p7-live-vertex/gemini-live-on-vertex / this PR
- **Ran in parallel with:** none

## Goal
`GEMINI_MODE=live` works on the deployed Cloud Run stack.

## Context read
- P2-P9-COMPLETE log (P7-T3), `voice/providers/gemini_live.py`, `voice/bridge.py`, P9-T4-FIX log.

## What changed
- `voice/providers/gemini_live.py`: `GeminiLiveProvider(model, client_factory | session_opener)`. Adds `api_key_client` and `vertex_client`.
- `config.py`: `GEMINI_BACKEND` (`api_key` default | `vertex`) and `GEMINI_VERTEX_LOCATION` (default `us-central1`). An API key is only required for `api_key`.
- `main.py`: `gemini_client_factory(settings)` picks the client.
- `infra/deploy.sh`: `GEMINI_BACKEND` (default `vertex`) and a model default per backend. The key secret is mounted only for `api_key`.
- `infra/setup-gcp.sh`: enables `aiplatform.googleapis.com` and grants `roles/aiplatform.user` to the api runtime SA.
- Workflow, `.env.example`, `DEPLOY.md` updated.

## Interfaces created or changed
- Env `GEMINI_BACKEND`, `GEMINI_VERTEX_LOCATION`.
- `GeminiLiveProvider.__init__(*, model, client_factory=None, session_opener=None)`. The `api_key=` argument is removed.

## Decisions
- F03 gate: if Accord's own speech asks to "open a change record", that counts as the proposal (the worker heard the question), so their next yes confirms it. Hindi/Telugu still go through `propose_change_record`.
- Voice tool output adds a `display` string next to every Money (the integer stays the source of truth): the model was reading paise as rupees ("₹11,50,000").
- `ReviewService.create_review` returns the existing open case for the same change/revision/topic, so a model re-requesting a mandatory review does not create a duplicate.
- A blank `change_id` from the model means "create", and any unexpected tool failure returns a `TOOL_FAILED` envelope; before, a repository `ValueError` killed the provider task and the session went silent.
- Native-audio Live models ignore `parameters_json_schema`, so the model guessed argument names. `gemini_schema()` converts each Pydantic schema to an OpenAPI `types.Schema` (refs inlined, Optional → nullable), and the tool args now carry field descriptions.
- google-genai's `receive()` ends after every `turn_complete`; `events()` now loops so the session keeps answering after turn 1.
- The system instruction now states today's date from the app clock (demo anchor 2026-12-04), so "the 10th" is not treated as past.
- The native-audio preview model streams its reasoning as `thought` text parts; `map_sdk_message` drops them so captions show only speech.
- Root causes on the deployed stack:
  1. google-genai 3.7 opens the Live socket on a default API version that returns **HTTP 404**. `api_version="v1beta"` fixes it.
  2. Even on v1beta, the project's Gemini Developer API key fails with "prepayment credits are depleted".
- Vertex AI bills to the GCP billing account and authenticates with the runtime SA, so there is no key to rotate. Probed models/regions: only `gemini-live-2.5-flash-native-audio` in `us-central1` answered. The `*-preview-*` names and `asia-south1` returned 1008 "model not found".
- Local compose keeps `api_key` as default (docker-compose.yml is unchanged).

## Verification
- api: ruff ok, mypy strict ok, pytest **406 passed, 4 deselected** (run in the api Docker image).
- Live check on `gods-500406`: a voice WebSocket through the web proxy got assistant audio (76 KB), first audio **856 ms**, and transcript "Shall I open a change record?".

## Handoff (for the next agents)
- Vertex Live streams the transcript **in word chunks**. The web reducer should merge consecutive same-role chunks, or each word shows as its own bubble.
- To change the region or model: `GEMINI_VERTEX_LOCATION` / `GEMINI_LIVE_MODEL` in `deploy.sh` env.

## Follow-ups / open questions
- The unused `accord-gemini-api-key` secret and the `accord-gemini-live` API key can be deleted if `api_key` mode is never needed.
