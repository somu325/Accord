# apps/api — agent rules (in addition to the root AGENTS.md)

Accord workflow service: Python 3.12, FastAPI, Pydantic v2, uv. Layout and layering: [docs/ARCHITECTURE.md §4](../../docs/ARCHITECTURE.md#4-appsapi-internal-layering).

## Commands (run from repo root)
- `make check-api` — must pass before every PR.
- `make fmt` — format.
- `make contracts` — after any route/schema change.

## Rules
- `domain/` is pure: no imports from `fastapi`, `google.*`, `httpx`, `repositories`, `services`. Pass data in, return data out.
- Routers are thin: parse → `require(permission)` → call one service method → wrap in envelope. No business rules in routers.
- Services receive dependencies via constructor (built in `container.py`); never instantiate clients inside functions.
- All time via injected `Clock`; all IDs via injected `IdFactory`. Tests use `FrozenClock` + `SequentialIdFactory`.
- All Firestore access goes through `repositories/firestore/*`; all mockbiz access through `adapters/mockbiz_client.py`.
- Every state change uses `domain/state_machine.transition` and writes with `expected_version`.
- mypy `--strict` clean; no `Any` in public signatures; no bare `except`.
- Async: route handlers and adapters are `async`; Firestore calls use the async client or run in a threadpool — be consistent per repo.

## Tests
- Location: `tests/unit` (pure), `tests/api` (TestClient + memory backend + `FakeMockbizClient`), `tests/contract` (repos, both backends),
  `tests/security` (P9).
- Firestore-only tests: `@pytest.mark.firestore` (run in CI `stack`, skipped by `make check-api`).
- Use seeded fixtures (`seeded_container` fixture) and the canonical IDs from DOMAIN §8. Don't invent new seed IDs in tests without adding them to the seed.
- Never call the network; `GEMINI_MODE=fake` always in tests.
