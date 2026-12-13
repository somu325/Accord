# Accord

**Turn spoken business changes into approved actions.**
Voice-first change management and governed execution layer for existing business commitments: it listens during a consented session, checks the agreement, evaluates grounded alternatives, escalates mandatory specialist reviews, collects version-and-hash-bound human approvals, executes idempotent writes against business systems with read-back verification, and reconciles posted changes through completion, invoicing, and payment.

> Status: **MVP feature-complete (Phases P0–P9)** — see [docs/RESULTS.md](docs/RESULTS.md) for measured verification results and [docs/phases/STATUS.md](docs/phases/STATUS.md) for task tracking.

## Quick start (Docker only)

Requirements: Docker with Compose v2, `make` (on Windows use WSL2 or Git Bash).

```bash
make up          # build + start firestore emulator, mockbiz, api, web; waits until healthy and seeded
make smoke       # end-to-end smoke checks (including WO-1001 full flow -> posted)
make demo-reset  # reset to clean demo seed state
make logs        # follow logs
make down        # stop          ·   make reset  # wipe volumes and start fresh
```

| URL | What |
|---|---|
| http://localhost:5173 | Web app (Worker, Specialist, Approver, Customer, Ops, and `/demo` side-by-side view) |
| http://localhost:8000/docs | Accord API (OpenAPI UI) |
| http://localhost:8100/docs | Mock business systems (Work Orders, Inventory, Schedule, Billing) |

Configuration is optional: copy `.env.example` to `.env` to override defaults (e.g., set `GEMINI_MODE=live` and `GEMINI_API_KEY` for live Gemini Live voice).

## Repository map

| Path | Purpose |
|---|---|
| [AGENTS.md](AGENTS.md) | Safety invariants and rules for coding agents |
| [docs/PRODUCT_SPEC.md](docs/PRODUCT_SPEC.md) | Product specification (what & why) |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design, layout, config, ADRs |
| [docs/DOMAIN.md](docs/DOMAIN.md) | Data model, state machine, API, voice tool allowlist, seed data |
| [docs/DEMO.md](docs/DEMO.md) | 5-minute Hinglish + English demo script with text fallbacks |
| [docs/RESULTS.md](docs/RESULTS.md) | Honest measured scenario & security verification results |
| [docs/RUNBOOK.md](docs/RUNBOOK.md) | Local/ops runbook, troubleshooting, resuming `partially_failed` changes |
| [docs/VOICE_MANUAL_TEST.md](docs/VOICE_MANUAL_TEST.md) | Manual live Gemini Live voice test checklist |
| [docs/DEPLOY.md](docs/DEPLOY.md) | Optional Google Cloud Run deployment guide (`infra/setup-gcp.sh` + `deploy.yml`) |
| `apps/api` | Accord workflow service, voice WS bridge, scenario harness (FastAPI) |
| `apps/mockbiz` | Simulated work-order / inventory / schedule / billing / invoicing systems |
| `apps/web` | Mobile-first React + TypeScript web app & Playwright E2E suite |
| `contracts/` | Generated OpenAPI specs (`api.openapi.json`, `mockbiz.openapi.json`) |
| `infra/` | Google Cloud Run / WIF / Firestore bootstrap script |

## Development & verification commands

```bash
make check       # lint + strict types + unit/integration/security tests + contract drift (no Docker)
make scenarios   # run all 33 YAML scenarios and generate artifacts/scenarios/report.{md,json}
make contracts   # regenerate OpenAPI + TypeScript API types
make test-stack  # Firestore-backed tests inside the running Docker stack
make e2e         # Playwright E2E tests against the running stack
make help        # list all Make targets
```

Team Inevitable · Build with Google Gemini.
