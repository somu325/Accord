# apps/mockbiz — agent rules (in addition to the root AGENTS.md)

Simulated customer business systems (work orders, inventory, schedule, billing). Python 3.12, FastAPI, uv.
It must behave like a **strict external system**, not like a helper of the api.

## Commands
- `make check-mockbiz` before every PR; `make contracts` after any route change.

## Rules
- Never import from `accord_api` (separate service; contract is HTTP only).
- Every mutation: requires `Idempotency-Key`; stores `(key → request hash, response)`; replays return the stored response.
- Every mutable record has `version`; updates require `expected_version` → 409 on mismatch.
- Validate all inputs; return clear 4xx errors with `{"error": {"code", "message"}}` (mockbiz does not use the api envelope).
- Fault injection and `/admin/*` exist only when `MOCKBIZ_FAULTS_ENABLED=true` and `ACCORD_ENV != prod`.
- Seed must match [docs/DOMAIN.md §8](../../docs/DOMAIN.md#8-seed-data-canonical--both-apps-must-match-these-ids) exactly.
- Same repository pattern as the api: Protocols + memory + Firestore, tenant-scoped (`tenants/{tenant_id}/…`).
