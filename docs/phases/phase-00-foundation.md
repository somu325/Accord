# Phase 0 — Foundation & tooling

**Goal:** the three apps exist as minimal, well-tooled skeletons that satisfy the Dockerfile contracts already in
the repo, so that `make check` passes in Codex and `make up` brings up four healthy services in CI.
No business logic in this phase.

**Already provided (do not redesign):** `docker-compose.yml`, `Makefile`, `apps/*/Dockerfile`, `.github/workflows/ci.yml`,
`scripts/codex-setup.sh`, `scripts/smoke.sh`, `.env.example`. You may fix genuine defects in them; explain in the PR.

---

## P0-T1 — Python service skeletons (api, mockbiz)
- **Depends on:** – · **Parallel-safe with:** P0-T2 · **Touches:** `apps/api/**`, `apps/mockbiz/**`

**Scope**
- `uv init`-style projects with `src/` layout: packages `accord_api` and `mockbiz`, Python `>=3.12,<3.13`, committed `uv.lock`.
- Runtime deps (both): `fastapi`, `uvicorn[standard]`, `pydantic>=2`, `pydantic-settings`, `httpx`, `google-cloud-firestore`, `python-ulid`.
  api only: `pyjwt`, `google-genai`. Dev group (both): `pytest`, `pytest-asyncio`, `hypothesis`, `ruff`, `mypy`.
- `config.py` with `Settings` (pydantic-settings) covering every variable in [ARCHITECTURE §8](../ARCHITECTURE.md#8-configuration-env-vars) for that app;
  `ACCORD_ENV=prod` forces dev-only features off.
- `main.py` with `create_app(settings: Settings | None = None) -> FastAPI` and module-level `app = create_app()`.
- `logging.py`: JSON logs to stdout; middleware that reads/creates `X-Correlation-Id` and echoes it on responses.
- Endpoints: `GET /health` → `{"status":"ok","service":"api|mockbiz","env":…}`; api also `GET /api/v1/health` (same body).
  `GET /health/ready` may return `{"status":"ok","checks":{}}` for now (P0-T4 fills it).
- `pyproject.toml` config: ruff (line 100, rules `E,F,I,B,UP,S,ASYNC,RUF`, tests may ignore `S101`), mypy `strict = true`
  with `files = ["src", "tests"]`, pytest markers `firestore: needs Firestore emulator` and `asyncio_mode = "auto"`.
- `export_openapi.py` module stub printing `app.openapi()` as sorted, indented JSON (used in P0-T3).
- `apps/api/AGENTS.md` and `apps/mockbiz/AGENTS.md` already exist — follow them.

**Acceptance**
- `make check-api` and `make check-mockbiz` pass.
- `docker build --target dev apps/api` and `apps/mockbiz` would succeed (lockfile present, package importable) — verified in CI `stack`.
- Tests: health endpoints, correlation-id echo, settings validation (`ACCORD_ENV=prod` disables dev features).

## P0-T2 — Web app skeleton
- **Depends on:** – · **Parallel-safe with:** P0-T1 · **Touches:** `apps/web/**`

**Scope**
- Vite + React 19 + TypeScript (strict) app with pnpm; `package.json` has `"packageManager": "pnpm@<current>"` and
  scripts: `dev`, `build`, `preview`, `lint`, `typecheck` (`tsc -b --noEmit` or equivalent), `test` (`vitest run`),
  `test:e2e` (`playwright test`), `format` (`prettier --write .`), `gen:api` (P0-T3).
- Deps: react-router, @tanstack/react-query, tailwindcss (v4 via Vite plugin), openapi-fetch; dev: openapi-typescript,
  vitest, @testing-library/react, jsdom, @playwright/test, eslint (flat config, typescript-eslint, react-hooks), prettier.
- `vite.config.ts`: `server.host: true`, `server.allowedHosts: ["web", "localhost"]`,
  `server.watch.usePolling` from `VITE_USE_POLLING === "true"`, proxy `"/api"` → `process.env.VITE_API_PROXY_TARGET ?? "http://localhost:8000"`
  with `ws: true, changeOrigin: true` (no path rewrite).
- Routes with placeholder pages: `/login`, `/worker`, `/specialist`, `/approvals`, `/ops`. Home shows "Accord" and the
  result of `GET /api/v1/health` (status badge).
- `nginx.conf` for the prod target (SPA fallback to `index.html`, listen 8080).
- `playwright.config.ts`: baseURL from `E2E_BASE_URL` (default `http://localhost:5173`), chromium only, output dir `test-results`,
  HTML report into `test-results/report`, retries 1 on CI.
- One e2e spec `e2e/smoke.spec.ts`: home renders and the health badge shows "ok" (through the proxy → real api).
- One Vitest test for a `formatMoney(amountMinor, currency)` helper in `src/lib/money.ts` (uses `Intl.NumberFormat`, `en-IN`).

**Acceptance**
- `make check-web` passes; `pnpm-lock.yaml` committed.
- e2e smoke passes in CI `stack` (after P0-T1 exists).

## P0-T3 — Contracts pipeline
- **Depends on:** P0-T1, P0-T2 · **Touches:** `contracts/`, `apps/*/src/**/export_openapi.py`, `apps/web/package.json`, `apps/web/src/api/`

**Scope**
- `make contracts` produces `contracts/api.openapi.json`, `contracts/mockbiz.openapi.json` (deterministic: sorted keys, 2-space indent, trailing newline)
  and `apps/web/src/api/schema.d.ts` via `openapi-typescript ../../contracts/api.openapi.json -o src/api/schema.d.ts`.
- `apps/web/src/api/client.ts`: typed `openapi-fetch` client with base URL `""` (same origin, uses proxy), auth header injector (token getter param),
  and `X-Correlation-Id` generation per request.
- Generated files are committed; eslint/prettier ignore `schema.d.ts`.

**Acceptance**
- `make contracts-check` passes on a clean tree and fails if a route is added without regenerating (show this in the PR by describing the manual test).

## P0-T4 — Firestore wiring & readiness
- **Depends on:** P0-T3 · **Touches:** `apps/api`, `apps/mockbiz`, `scripts/smoke.sh` (only if needed)

**Scope**
- `firestore_client(settings)` factory in each app (uses emulator automatically via `FIRESTORE_EMULATOR_HOST`).
- `GET /health/ready`: api checks Firestore (write+read+delete a doc in `_health/{random}`) and `GET {MOCKBIZ_URL}/health`;
  mockbiz checks Firestore. Returns 200 with per-check status, or 503 with the failing check.
  With `STORAGE_BACKEND=memory` the Firestore check reports `"skipped"` and passes.
- One `@pytest.mark.firestore` test per app proving read/write against the emulator (runs in CI `make test-stack`).

**Acceptance**
- CI `stack` job green end-to-end: `make up` → `make smoke` → `make test-stack` → `make e2e`.

---

## Checkpoints

| ID | Checkpoint | Verify |
|---|---|---|
| CP-0.1 | `make check` passes in a fresh Codex environment (setup script only) | [agent] PR shows output |
| CP-0.2 | All CI jobs green on `main`: `api`, `mockbiz`, `web`, `contracts`, `stack` | [ci] [phone] |
| CP-0.3 | `make up` returns with 4 healthy services (`make ps`) | [ci] `stack` step "Start stack" |
| CP-0.4 | Web → api proxy works (`/api/v1/health` via 5173) and e2e smoke passes | [ci] `stack` |
| CP-0.5 | Readiness detects a broken dependency (test: mockbiz URL unreachable → 503) | [agent] test name in PR |
| CP-0.6 | Contracts drift check catches a stale schema | [agent] described in P0-T3 PR |
| CP-0.7 | No secrets committed; `.env` ignored; scripts are LF + executable | [agent] |

## Breakpoints (owner stops — see [END_TO_END_PLAN.md](END_TO_END_PLAN.md) for full check steps)

No task listed under **Blocks** may start until the breakpoint is ticked in [STATUS.md](STATUS.md).

| ID | Type | Blocks | Owner action | Where |
|---|---|---|---|---|
| BP-0.1 | ⏸ DECISION | P0-T1, P0-T2 | Codex env + repo settings ready | phone |
| BP-0.2 | 🔍 REVIEW | P0-T3 | App jobs green; stack starts | phone |
| BP-0.3 | 🛑 GATE | P1 | All CI green; add required checks | phone |

## Owner verification (end of phase)
- [phone] Open the latest `main` CI run → all 5 jobs green; download `stack-artifacts` once to confirm the Playwright report exists.
- [laptop, optional] `make up` → open http://localhost:5173 → health badge "ok" → `make down`.
