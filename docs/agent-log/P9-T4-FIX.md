# P9-T4-FIX — Make the Cloud Run deployment work

- **Status:** in-review
- **Agent:** Claude Code / claude-opus-5-5
- **Date:** 2026-12-12
- **Branch / PR:** p9-t4-fix/cloud-run-deploy / this PR
- **Ran in parallel with:** none

## Goal
A deploy from P9-T4's workflow gives a working app on Cloud Run: real Firestore, a private mockbiz the api can call, and a web app that reaches the api, including the voice WebSocket.

## Context read
- P2-P9-COMPLETE log (P9-T4 section), phase-09 P9-T4 scope, docs/DEPLOY.md, ARCHITECTURE §10.
- `apps/*/config.py`, `repositories/firestore/client.py`, `adapters/mockbiz_client.py`, `apps/web` client + voice panel + nginx.

## What changed
- `apps/{api,mockbiz}/.../config.py`, `repositories/firestore/client.py`: new `FIRESTORE_DATABASE` setting (default `(default)`) passed to the Firestore client. Before this, the named databases `accord`/`mockbiz` were never used.
- `apps/api/src/accord_api/adapters/google_id_token.py` (new): `GoogleIdTokenAuth`, an `httpx.Auth` that adds a cached Google ID token (refreshed off the event loop) with the mockbiz URL as audience.
- `apps/api/src/accord_api/adapters/mockbiz_client.py`: optional `auth=`, one `_client()` helper for all four call sites.
- `apps/api/src/accord_api/main.py`, `config.py`: `MOCKBIZ_AUTH=none|google_id_token` picks the auth.
- `apps/web/nginx.conf` → `nginx.conf.template`, rendered by the nginx image. It forwards `/api/` (HTTP + WebSocket upgrade, 1 h timeouts) to `${API_UPSTREAM}`. The Dockerfile sets the default to `http://api:8000`.
- `infra/deploy.sh` (new): build/push the three prod images, deploy mockbiz (private), grant `run.invoker` to the api SA, deploy the api, then deploy the web with `API_UPSTREAM`. Sets `GOOGLE_CLOUD_PROJECT` and `FIRESTORE_DATABASE`, and mounts the Gemini secret only in live mode.
- `.github/workflows/deploy.yml`: the build/deploy steps are replaced by `bash infra/deploy.sh`, with the same inputs and vars.
- `infra/setup-gcp.sh`: Accord's own WIF pool/provider (`accord-github` / `accord-github-oidc`, overridable).
- `Makefile`: `gcp-setup`, `deploy`. `.env.example`, `docs/DEPLOY.md`, `docs/ARCHITECTURE.md` updated.

## Interfaces created or changed
- Env `FIRESTORE_DATABASE` (api, mockbiz). Default `(default)`. The emulator ignores it in practice.
- Env `MOCKBIZ_AUTH` (api): `none` (default) or `google_id_token`.
- Env `API_UPSTREAM` (web prod image): base URL that nginx forwards `/api/` to.
- `MockbizClient(..., auth: httpx.Auth | None = None)`.
- `make deploy` / `bash infra/deploy.sh`: env `PROJECT_ID` (required), `REGION`, `AR_REPO`, `ACCORD_ENV`, `GEMINI_MODE`, `GEMINI_LIVE_MODEL`, `DEMO_CLOCK_ANCHOR`, `API_FIRESTORE_DB`, `MOCKBIZ_FIRESTORE_DB`, `API_RUNTIME_SA`, `MOCKBIZ_RUNTIME_SA`, `IMAGE_TAG`.

## Decisions
- Same-origin nginx proxy instead of CORS. One change fixes both REST and voice: the voice panel builds `wss://<page host>/api/...`. The web image no longer needs the api URL at build time.
- ID-token failures surface as `httpx.RequestError`. GETs become `UnavailableError`, and mutations become retryable `TRANSPORT_ERROR` / `unknown`. That is the existing safe path (invariant #9: reconcile before retrying).
- `google-auth[requests]` added as an explicit api dependency. It was already in the lock as a transitive dependency.
- One deploy script for laptop and CI, so the two paths cannot drift. **[deviation]** The P9-T4 scope says the workflow deploys. It still does, through this script.
- Dedicated WIF pool: the owner's GCP project already had a `github-pool`/`github-provider` restricted to another repo. Because the old script used `create … || true`, it would have silently reused it, and Accord's binding would never match.
- `DEMO_CLOCK_ANCHOR` (same default as compose) is passed to the api so the hosted demo matches the seeded dates. The api ignores it in prod.
- STATUS.md: no row existed for this follow-up, so a `P9-T4-FIX` row was added.

## Verification
- `make check` equivalent, run inside the apps' Docker dev images (this laptop has no `uv`/`make`, and its `pnpm` shim is broken):
  - api: ruff ok, format ok, mypy strict "no issues found in 113 source files", pytest **402 passed, 4 deselected**
  - mockbiz: ruff ok, format ok, mypy ok, pytest **15 passed, 4 deselected**
  - web: eslint ok, tsc ok, vitest **9 passed**, vite build ok
  - contracts: regenerated OpenAPI identical to committed files
- Local: the prod web image proxied `/api/v1/health` and `/api/v1/auth/dev-login` to an api container. SPA fallback returns 200.
- Live deploy to GCP project `gods-500406` (asia-south1, `ACCORD_ENV=demo`, `GEMINI_MODE=fake`): see the PR body for the URLs and checks.
- Needs CI `stack`: none (the compose stack is unchanged; `MOCKBIZ_AUTH`/`FIRESTORE_DATABASE` defaults keep local behaviour).

## Handoff (for the next agents)
- Deploy = `bash infra/deploy.sh` (or `make deploy`). Change Cloud Run flags there, not in the workflow.
- The browser only talks to `accord-web`. Keep new api routes under `/api/` or nginx will serve them `index.html`.
- mockbiz is private. Anything new that calls it must go through `MockbizClient` (which carries the ID token).
- The first deploy can show `mockbiz: failed` for about a minute while the new `run.invoker` binding propagates.

## Follow-ups / open questions
- `setup-gcp.sh` grants the deploy SA `roles/iam.serviceAccountUser` project-wide. In a shared project, scope it to the two runtime SAs.
- The GitHub Actions secrets/variables printed by `setup-gcp.sh` are not set yet (owner action), so only the laptop path has been exercised.
- `ACCORD_ENV=demo` exposes dev-login publicly (see DEPLOY.md). Restrict or tear down after demos.
