# Phase 2 — Identity, tenancy & core API

**Goal:** every request is authenticated, tenant-scoped and permission-checked; responses use one error envelope;
users can read jobs/agreements and create/revise structured change records.
Spec refs: [PRODUCT_SPEC §04 F04–F05, §10, §11](../PRODUCT_SPEC.md); [DOMAIN §5, §6, §9](../DOMAIN.md).

---

## P2-T1 — Error envelope & correlation ids
- **Depends on:** P1 · **Touches:** `errors.py`, `api/v1/*`, `main.py`, tests

**Scope**
- Envelope model `ApiResponse[T]` exactly as [DOMAIN §6](../DOMAIN.md#6-error-contract); helper `ok(data, status=200)`.
- Exception handlers mapping domain errors → status/HTTP: `NotFoundError`, `PermissionDeniedError`, `StaleVersionError`,
  `ValidationError`/`RequestValidationError` (→ `invalid_input`, field list in `data.fields`), `UnavailableError`,
  `PartialFailureError`, unexpected exceptions (→ 500 `unavailable` with generic message, full error only in logs).
- `correlation_id` always present (from middleware contextvar). Health endpoints may stay plain.

**Tests:** one test per mapping; unexpected error leaks no stack trace/message.

## P2-T2 — Dev identity provider, JWT, RBAC, tenancy
- **Depends on:** P2-T1 · **Touches:** `auth/**`, `api/v1/auth.py`, `api/v1/me.py`, tests

**Scope**
- `POST /api/v1/auth/dev-login {user_id}` → `{token, user}`; `GET /api/v1/auth/dev-users` → seeded users grouped by tenant.
  Both return 404 when `ACCORD_ENV=prod`.
- JWT HS256 (`JWT_SECRET`), claims `sub, tenant_id, roles, exp (8h), iat, iss="accord-dev"`.
- `CurrentUser` dependency loads the user from the repo (inactive → 401). **Tenant comes only from the token.**
- `permissions.py`: `Permission` enum + matrix from [DOMAIN §9](../DOMAIN.md#9-permission-matrix-authpermissionspy);
  dependency `require(Permission.X)`. Resource-level checks (customer owns agreement, specialist domain, approver limit)
  live in services, not routers.
- `GET /api/v1/me`.

**Tests:** missing/expired/forged token → 401; wrong role → 403 `denied`; token for `t_globex` cannot read `t_acme` resources (404);
dev-login disabled in prod settings.

## P2-T3 — mockbiz client, jobs & agreements API
- **Depends on:** P2-T2 · **Touches:** `adapters/mockbiz_client.py`, `api/v1/jobs.py`, `api/v1/agreements.py`, mockbiz read endpoints, tests

**Scope**
- mockbiz: implement **read** endpoints `GET /work-orders?tenant_id=`, `GET /work-orders/{id}?tenant_id=` (mutations come in P5).
  mockbiz trusts the api as an internal caller; it requires header `X-Internal-Caller: accord-api` (documented limitation for MVP).
- `MockbizClient` protocol + httpx implementation (timeout 3 s, GET retries ×2 with backoff on 5xx/timeouts, maps failures to `UnavailableError`)
  + `FakeMockbizClient` for api tests.
- `GET /api/v1/jobs` (worker: assigned to me; ops: all in tenant) and `GET /api/v1/jobs/{id}` (job + agreement summary).
- `GET /api/v1/agreements`, `GET /api/v1/agreements/{id}` (current version, clauses with ids, covered assets, rate card lines);
  customers see only agreements with their `customer_id`.
- Smoke: add `dev-login u_worker_ravi` → `GET /api/v1/jobs` contains `WO-1001` to `scripts/smoke.sh`.

**Tests:** worker sees only own jobs; customer of GreenLeaf cannot read AGR-001 (404); mockbiz down → 503 `unavailable` envelope.

## P2-T4 — Changes & revisions API
- **Depends on:** P2-T3 · **Touches:** `services/change_service.py`, `api/v1/changes.py`, tests

**Scope**
- `POST /api/v1/changes {job_id, slots}` → change in `draft`, revision 1, pinned `agreement_version`; audit `change.created`.
- `POST /api/v1/changes/{id}/revisions {base_revision, slots, reason}`: stale base → 409 `stale_version`;
  creates revision N+1, transitions to `draft` via state machine, marks reviews/approvals of older revisions `invalidated`
  (repos exist; may be empty now), clears selection; audit `change.revised` with changed slot names.
- `GET /api/v1/changes?state=&job_id=`, `GET /api/v1/changes/{id}` (change, all revisions, current issues, pending items list).
- Slot validation: quantities ≥ 1, dates ISO in the future relative to clock, unknown rate codes allowed but flagged as issue `unknown_rate_code`.
- `make contracts` → regenerate.

**Tests:** create/revise happy path; stale revision; revise from `executing` refused (use repo to set state); cross-tenant get → 404;
slot changes produce correct audit details.

---

## Checkpoints

| ID | Checkpoint | Verify |
|---|---|---|
| CP-2.1 | Every non-health endpoint returns the envelope with `correlation_id` | [agent] parametrised test over the route table |
| CP-2.2 | Identity/tenant never read from body/query (grep-style test: no request model has `tenant_id`/`user_id` fields) | [agent] |
| CP-2.3 | Cross-tenant access → 404 for agreements, jobs, changes | [agent] |
| CP-2.4 | Wrong-role mutation → 403 `denied` and an audit `access.denied` event | [agent] |
| CP-2.5 | Revision with stale base → 409 | [agent] |
| CP-2.6 | Smoke logs in as Ravi and sees WO-1001 through the real stack | [ci] `stack` |
| CP-2.7 | Contracts regenerated; web types compile | [ci] `contracts`, `web` |

## Breakpoints (owner stops — see [END_TO_END_PLAN.md](END_TO_END_PLAN.md) for full check steps)

No task listed under **Blocks** may start until the breakpoint is ticked in [STATUS.md](STATUS.md).

| ID | Type | Blocks | Owner action | Where |
|---|---|---|---|---|
| BP-2.1 | 🔍 REVIEW | P2-T3 | Auth/tenant/role tests present | phone |
| BP-2.2 | 🛑 GATE | P3 | API smoke green | phone |

## Owner verification
- [phone] CI green; in the P2-T4 PR, read the example request/response pasted by the agent.
- [laptop, optional] `make up`, open http://localhost:8000/docs → `dev-login` as `u_worker_ravi` → Authorize → `GET /api/v1/jobs`.
