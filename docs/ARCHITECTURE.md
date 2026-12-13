# Accord — Engineering Architecture

Status: **binding for implementation** (agents follow this; changes need an ADR entry in §9).
Product intent: [PRODUCT_SPEC.md](PRODUCT_SPEC.md). Data model and contracts: [DOMAIN.md](DOMAIN.md).

---

## 1. System overview

```
 Browser (React, apps/web)
   │  HTTPS /api/v1/*  (JSON, JWT bearer)
   │  WSS   /api/v1/voice/sessions/{id}/stream  (PCM16 audio + JSON events, one-time ticket)
   ▼
 Vite dev server (proxy)  ── in prod: nginx (static SPA + /api proxy to the Cloud Run api)
   ▼
 api  (FastAPI, apps/api)  ───────────────►  Gemini Live API   (only when GEMINI_MODE=live)
   │   • workflow + state machine            ◄── tool calls are executed HERE, never by the model
   │   • rules / pricing / escalation
   │   • review + approval gates
   │   • execution journal + idempotency
   │   • voice bridge (LiveProvider)
   │
   ├──► Firestore (project accord-local)      agreements, changes, approvals, audit, ledger …
   │
   └──► mockbiz  (FastAPI, apps/mockbiz)  REST: work orders, inventory, schedule, billing
              └──► Firestore (project accord-mockbiz)   ← "the customer's business systems"
```

Key rule from the spec: **Gemini interprets and coordinates; the api decides whether anything may execute.**
The model only ever sees allowlisted tools whose handlers run with the authenticated user's identity.

## 2. Repository layout (monorepo)

```
accord/
├─ AGENTS.md                  rules for all coding agents (read first)
├─ CLAUDE.md                  pointer to AGENTS.md
├─ README.md                  human quick start
├─ Makefile                   single entry point for every command
├─ docker-compose.yml         full local/CI stack
├─ .env.example               all configuration knobs (optional .env)
├─ .github/
│  ├─ workflows/ci.yml        detect → api, mockbiz, web, contracts, stack
│  └─ pull_request_template.md
├─ scripts/
│  ├─ codex-setup.sh          Codex cloud environment setup (deps, no Docker)
│  └─ smoke.sh                checks against a running stack
├─ contracts/                 GENERATED OpenAPI specs (api, mockbiz) — never hand-edit
├─ docs/
│  ├─ PRODUCT_SPEC.md         product source of truth
│  ├─ ARCHITECTURE.md         this file
│  ├─ DOMAIN.md               entities, state machine, API, tools, seed data
│  ├─ CODEX_PLAYBOOK.md       how the owner drives agents from a phone
│  └─ phases/                 README, STATUS tracker, phase-00 … phase-09
└─ apps/
   ├─ api/                    Accord workflow service (Python 3.12, FastAPI)
   ├─ mockbiz/                simulated business systems (Python 3.12, FastAPI)
   └─ web/                    React 19 + TypeScript + Vite (pnpm)
```

Each app is **self-contained** (own lockfile, own Dockerfile, build context = app folder).
Cross-app contracts flow only through `contracts/*.openapi.json` (generated) and the documented seed IDs.

## 3. Services, ports and health

| Service | Port | Health | Notes |
|---|---|---|---|
| firestore | 8080 | `GET /` → `Ok` | Official Google Cloud CLI emulator image, in-memory |
| mockbiz | 8100 | `GET /health` | seeds itself on start when empty |
| api | 8000 | `GET /health` (liveness), `GET /health/ready` (Firestore + mockbiz reachable), alias `GET /api/v1/health` | seeds itself on start when empty |
| web | 5173 | `GET /` | proxies `/api` (HTTP + WS) to api; no CORS needed |
| e2e | – | – | profile `e2e`; Playwright against `http://web:5173` |

`make up` = `docker compose up --build --wait`: returns only when every service is healthy and seeded.

## 4. apps/api internal layering

```
src/accord_api/
├─ main.py              create_app(settings) → FastAPI; `app = create_app()`
├─ config.py            pydantic-settings `Settings` (all env vars, validated, typed)
├─ container.py         builds repositories/services/adapters for the chosen backend (DI by constructor)
├─ errors.py            domain error types → error envelope + HTTP status mapping
├─ logging.py           JSON logging, correlation-id middleware (X-Correlation-Id)
├─ export_openapi.py    prints OpenAPI JSON (used by `make contracts`)
├─ auth/                dev identity provider, JWT, CurrentUser dependency, RBAC permissions
├─ domain/              PURE: models, money, ids, clock, state_machine, entitlement, pricing,
│                        options, escalation, policy, hashing, readback   (no I/O imports!)
├─ services/            use-cases orchestrating domain + repositories + adapters + audit
├─ repositories/        Protocols + memory/ + firestore/ implementations (tenant-scoped, versioned)
├─ adapters/            mockbiz_client.py (httpx, timeouts, typed results)
├─ api/v1/              routers: health, auth, agreements, jobs, changes, reviews, approvals,
│                        executions, reconciliation, voice, ops
├─ voice/               bridge.py, tools.py (allowlist + JSON schemas), providers/{fake,gemini_live}.py,
│                        prompts.py (system instruction), metrics.py
└─ seed/                data.py (canonical seed from DOMAIN.md §8) + __main__ (`python -m accord_api.seed`)
tests/
├─ unit/                pure domain tests (fast, majority of tests)
├─ api/                 FastAPI TestClient tests with memory backend
├─ contract/            repository contract suite parametrised over [memory, firestore]
└─ conftest.py          fixtures: settings, app, clock (frozen), seeded container, auth helpers
```

Import rules (enforced by review; optional import-linter later):
`domain` imports nothing internal except `domain`. `services` import `domain`, `repositories` (protocols),
`adapters` (protocols). `api` imports `services` and `auth`. Nothing imports `api`.

**Clock and IDs are injected** (`Clock` protocol, `IdFactory`) so tests are deterministic.

### Organizations and sign-in (P11)

An organization is a tenant. `services/org_service.py` creates one and manages its people, clients and jobs.
`api/v1/org.py` and `POST /auth/organizations` expose it.

- **Sign-in directory.** Email sign-in has to find the tenant before a token exists. So each account also has an
  `AccountRef {email, organization_id, user_id}` in the reserved partition `_directory`, keyed by the normalized email.
  This is the only record outside a tenant. It holds no business data: dev-login reads the user it points to
  tenant-scoped and refuses inactive accounts. Seeded users are indexed on startup.
- **Creating an organization** copies the starter policy, rate cards and knowledge (`seed/starter.py`) and adds the
  starter stock in mockbiz. It creates the admin, then claims the email in the directory last. If that claim races
  and loses, it returns `EMAIL_IN_USE`, and the half-built tenant is unreachable because no account points to it.
- **Clients and jobs** go through the normal stores and mockbiz. A client gets an `Agreement` and `AgreementVersion`
  from its plan. A job is a new mockbiz work order. Adding a technician opens their schedule slots. After that, the
  usual change → review → sign-off → execution path runs unchanged.
- **Permissions.** `manage_people` (admin) adds and changes people. `manage_jobs` (admin, ops) adds clients and books
  jobs. Tenant and actor always come from the token, and every write is audited (`org.created`, `org.person_added`, …).

## 5. apps/mockbiz

Small FastAPI app that behaves like the customer's existing systems. It is deliberately "dumb but strict":
versioned records (`If-Match` / `expected_version`), idempotency keys on every mutation,
and a fault-injection admin API so we can test timeouts and partial failure.
Layout mirrors api (main, config, domain, repositories memory/firestore, routers, seed, export_openapi).

## 6. apps/web

```
src/
├─ main.tsx, app.tsx                  signed-out (sign-in only) vs signed-in app
├─ routes.tsx                         the route table: path → screen, roles, which are tabs
├─ screens/                           one file per route: home (mic + task cards), profile (switch role),
│                                     dashboard, sign-off, question, change, new-change, conversation, systems,
│                                     create-organization, organization (Team tab), person, new-client, new-job
├─ api/                               schema.d.ts (GENERATED) + client.ts (openapi-fetch) + envelope helpers
├─ auth/                              dev login, token storage (sessionStorage), useCurrentUser
├─ features/<area>/                   api.ts (TanStack Query hooks) + that area's widgets
│  ├─ worker/                         jobs, job cards, change card, composer
│  ├─ changes/                        change rows, timeline, amend/resume
│  ├─ specialist/, approvals/         review and sign-off hooks
│  ├─ ops/                            pulse, ledger, metrics, demo reset
│  ├─ org/                            organization, people, clients, jobs hooks + the admin setup checklist
│  └─ voice/                          mic panel, consent, audio worklets, ws protocol
├─ components/                        shared UI with no data access (app shell + tab bar, Money, StatusBadge …)
└─ lib/                               money formatting (minor units → display), dates, labels
e2e/                                  Playwright specs
```

Stack: React 19, TypeScript strict, Vite, React Router, TanStack Query, Tailwind CSS,
openapi-typescript + openapi-fetch, Vitest + Testing Library, Playwright. Mobile-first responsive layouts.

## 7. Voice architecture

```
mic ─► AudioWorklet (16 kHz PCM16 mono) ─► WS binary frames ─► api VoiceBridge ─► LiveProvider
speaker ◄─ playback queue (24 kHz PCM16) ◄─ WS binary frames ◄─ api VoiceBridge ◄─ LiveProvider
                                         ◄─ WS JSON events: transcript, change_updated, tool_result,
                                            interrupted, latency, state, error
```

- **LiveProvider protocol** with two implementations:
  - `FakeLiveProvider` — deterministic; accepts `{"type":"text","text":…}` frames (and ignores audio),
    maps scripted utterances to tool calls. Used by all tests, CI, e2e, scenario harness.
  - `GeminiLiveProvider` — Google Gen AI SDK Live session (`GEMINI_MODE=live`), native audio,
    function calling, interruption. Model id from `GEMINI_LIVE_MODEL` (choose from current Google docs).
- **Tool execution happens in the api** using the session owner's `CurrentUser`. The model's arguments are
  validated against JSON schemas; identity/tenant fields are never accepted from the model.
- **WS auth:** browser obtains a one-time ticket (`POST /api/v1/voice/sessions` → `ticket`, TTL 60 s),
  connects with `?ticket=…`; ticket is consumed on first use.
- **Interruption:** provider signals interruption → bridge sends `interrupted` → client flushes playback.
  An interrupted turn never commits a write (tool calls only run on complete function-call messages,
  and mutating tools require prior state gates anyway).
- **Barge-in by typing or speaking (P10-CALM):** the Live model does not stop for typed input and streams
  audio faster than real time, so both sides cut the old answer off themselves. The bridge echoes each typed
  line as a `user` transcript; a line sent while a reply is still owed sends `interrupted`
  (`reason: "user_text"`) and drops that reply's remaining audio, captions and tool calls until the model
  closes the turn (a late tool call is answered `cancelled` / `SUPERSEDED_BY_USER` without running).
  The browser flushes queued audio when the person sends a line or when its mic hears them speak over
  Accord's audio.
- **Latency:** bridge timestamps user turn end (VAD/activity end) and first audio byte out → `latency`
  event + stored `SessionMetric`.
- **Keeping replies quick (P10-FAST):**
  - The Live session runs with thinking off and fast turn detection (high start/end sensitivity,
    `SILENCE_MS` = 300 ms of quiet ends a spoken turn).
  - A job call starts with the job's assets and rate-card codes (no prices) in the prompt as JOB DATA,
    so the model prices without a `get_job_context` round trip.
  - The Firestore client is synchronous, so the api never calls it on the event loop where live audio is
    relayed: voice tools, session writes and the REST endpoints a conversation triggers run on worker
    threads (`off_loop`, or plain `def` endpoints that FastAPI runs in its threadpool).
  - The browser starts a reply 60 ms ahead when playback has run dry, so chunks arriving in bursts play
    without gaps.

## 8. Configuration (env vars)

| Var | Used by | Default | Meaning |
|---|---|---|---|
| `ACCORD_ENV` | all | `dev` | `dev` / `test` / `prod`; dev-login & fault injection disabled in prod |
| `LOG_LEVEL` | py | `info` | |
| `STORAGE_BACKEND` | py | `firestore` in compose, `memory` in tests | `memory` / `firestore` |
| `FIRESTORE_EMULATOR_HOST` | py | `firestore:8080` | unset in prod (real Firestore) |
| `GOOGLE_CLOUD_PROJECT` | py | `accord-local` / `accord-mockbiz` | Firestore project id |
| `SEED_ON_STARTUP` | py | `true` | seed if store empty |
| `MOCKBIZ_URL` | api | `http://mockbiz:8100` | |
| `JWT_SECRET` | api | dev value | HS256 secret |
| `APPROVAL_TTL_HOURS` | api | `24` | approval expiry |
| `VOICE_TICKET_TTL_SECONDS` | api | `60` | |
| `GEMINI_MODE` | api | `fake` | `fake` / `live` |
| `GEMINI_API_KEY` | api | empty | required only when live |
| `GEMINI_LIVE_MODEL` | api | empty | required only when live |
| `MOCKBIZ_FAULTS_ENABLED` | mockbiz | `true` | enables `/admin/faults` (forced false in prod) |
| `VITE_API_PROXY_TARGET` | web | `http://api:8000` | dev proxy target |
| `VITE_USE_POLLING` | web | `false` | file-watch polling for Docker Desktop |

All Python settings are read **only** in `config.py`. Adding a variable = update `config.py`,
`docker-compose.yml`, `.env.example` and this table in the same PR.

## 9. Architecture decision record (ADR log)

| # | Decision | Why |
|---|---|---|
| 1 | Monorepo, self-contained apps, Make as the only entry point | Agents and CI run identical commands; simple Docker build contexts |
| 2 | Docker Compose is the only way to run the system; Codex runs native checks only | Codex cloud has no Docker daemon; CI `stack` job is the full-system gate |
| 3 | Firestore (emulator locally) behind repository Protocols + in-memory implementation | Spec chooses Firestore; memory backend makes agent tests fast and Docker-free |
| 4 | Separate `mockbiz` service instead of in-process fakes | Execution path must be a real network boundary (timeouts, idempotency, partial failure) |
| 5 | Dev identity provider (seeded users + HS256 JWT) for MVP | Spec leaves IdP open; swap to Identity Platform/Firebase Auth in pilot without touching services |
| 6 | Dedicated review/approval UI instead of Gemini Enterprise Workflow Builder | Spec allows it as transparent fallback; Enterprise is optional later integration |
| 7 | Voice audio proxied through api (not browser → Gemini directly) | Key stays server-side; tool calls execute with server-derived identity |
| 8 | Fake LiveProvider as first-class implementation | Deterministic tests/e2e/scenario harness without keys or network |
| 9 | OpenAPI generated from FastAPI; TS types generated from it; drift check in CI | Contract stays single-sourced across agents/PRs |
| 10 | INR / Asia/Kolkata seed data, integer paise | Initial market & languages (Hindi/Telugu/English) |
| 11 | Gemini Live API native audio (`gemini-2.5-flash-native-audio-preview-12-2025`, checked 2026-12-10) with `en-IN`, `hi-IN`, `te-IN` | Supports low-latency bidirectional audio, function calling, barge-in interruption, and Indian languages; fake provider stays default in CI/tests |

## 10. Deployment (Phase 9, optional)

Cloud Run services `accord-api`, `accord-mockbiz` (prod targets), web as static build (nginx container
on Cloud Run or Firebase Hosting), real Firestore in Native mode (two databases or two projects),
secrets in Secret Manager, GitHub Actions deploy via Workload Identity Federation, manual `workflow_dispatch` only.
The web nginx container forwards `/api` (REST + WebSocket) to the api, so the browser stays same-origin. mockbiz is
private and the api calls it with a Google ID token (`MOCKBIZ_AUTH=google_id_token`). Both services select their
Firestore database with `FIRESTORE_DATABASE`. Laptop and workflow share `infra/deploy.sh`; details in [DEPLOY.md](DEPLOY.md).
