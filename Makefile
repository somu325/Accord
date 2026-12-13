# Accord monorepo task runner. CI, Codex and humans all use these targets.
# Native targets (check-*, contracts*, fmt) need: uv, pnpm (see scripts/codex-setup.sh).
# Docker targets (up, down, smoke, test-stack, e2e) need: Docker + Compose v2.

SHELL := /usr/bin/env bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help

COMPOSE ?= docker compose
API_DIR := apps/api
MOCKBIZ_DIR := apps/mockbiz
WEB_DIR := apps/web

.PHONY: help
help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

# ---------------------------------------------------------------- native checks
.PHONY: check check-api check-mockbiz check-web
check: check-api check-mockbiz check-web contracts-check ## Everything an agent must pass before a PR (no Docker)

check-api: ## Lint, type-check and test the api (in-memory backend)
	cd $(API_DIR) && uv run --frozen ruff check . && uv run --frozen ruff format --check . && uv run --frozen mypy && STORAGE_BACKEND=memory GEMINI_MODE=fake ACCORD_ENV=test uv run --frozen pytest -m "not firestore"

check-mockbiz: ## Lint, type-check and test the mock business service
	cd $(MOCKBIZ_DIR) && uv run --frozen ruff check . && uv run --frozen ruff format --check . && uv run --frozen mypy && STORAGE_BACKEND=memory ACCORD_ENV=test uv run --frozen pytest -m "not firestore"

check-web: ## Lint, type-check, unit-test and build the web app
	cd $(WEB_DIR) && pnpm lint && pnpm typecheck && pnpm test && pnpm build

.PHONY: fmt
fmt: ## Auto-format all apps
	cd $(API_DIR) && uv run --frozen ruff check --fix . && uv run --frozen ruff format .
	cd $(MOCKBIZ_DIR) && uv run --frozen ruff check --fix . && uv run --frozen ruff format .
	cd $(WEB_DIR) && pnpm format

# ---------------------------------------------------------------- contracts
.PHONY: contracts contracts-check
contracts: ## Regenerate OpenAPI specs and the web API types
	cd $(API_DIR) && ACCORD_ENV=test STORAGE_BACKEND=memory uv run --frozen python -m accord_api.export_openapi > ../../contracts/api.openapi.json
	cd $(MOCKBIZ_DIR) && ACCORD_ENV=test STORAGE_BACKEND=memory uv run --frozen python -m mockbiz.export_openapi > ../../contracts/mockbiz.openapi.json
	cd $(WEB_DIR) && pnpm gen:api

CONTRACT_OUTPUTS := contracts/api.openapi.json contracts/mockbiz.openapi.json $(WEB_DIR)/src/api/schema.d.ts

contracts-check: contracts ## Fail if generated contracts are stale
	@git ls-files --error-unmatch -- $(CONTRACT_OUTPUTS) >/dev/null && \
		git diff --exit-code HEAD -- $(CONTRACT_OUTPUTS) || \
		(echo "Contracts are stale: run 'make contracts' and commit the result." && exit 1)

# ---------------------------------------------------------------- docker stack
.PHONY: up down reset logs ps seed smoke test-stack e2e
up: ## Build and start the whole stack, wait until healthy
	$(COMPOSE) up --build --detach --wait --wait-timeout 300 --renew-anon-volumes

down: ## Stop the stack
	$(COMPOSE) down --remove-orphans

reset: ## Stop, wipe volumes, start fresh (re-seeds automatically)
	$(COMPOSE) down --volumes --remove-orphans
	$(MAKE) up

logs: ## Follow logs of all services
	$(COMPOSE) logs --follow --tail=200

ps: ## Show service status
	$(COMPOSE) ps

seed: ## Force re-seed demo data in the running stack
	$(COMPOSE) exec -T mockbiz python -m mockbiz.seed --reset
	$(COMPOSE) exec -T api python -m accord_api.seed --reset

smoke: ## Smoke-test the running stack
	./scripts/smoke.sh

test-stack: ## Run Firestore-backed tests inside the running containers
	$(COMPOSE) exec -T -e ACCORD_ENV=test mockbiz pytest -m firestore
	$(COMPOSE) exec -T -e ACCORD_ENV=test api pytest -m firestore

e2e: ## Run Playwright e2e tests against the running stack
	mkdir -p artifacts/e2e
	$(COMPOSE) --profile e2e run --rm --build e2e

# ---------------------------------------------------------------- scenarios & demo (Phase 9)
.PHONY: scenarios demo-reset
scenarios: ## Run >= 30 YAML evaluation scenarios and write artifacts/scenarios/report.{md,json}
	mkdir -p artifacts/scenarios
	cd $(API_DIR) && STORAGE_BACKEND=memory GEMINI_MODE=$${GEMINI_MODE:-fake} ACCORD_ENV=test uv run --frozen python -m accord_api.scenarios --output ../../artifacts/scenarios

demo-reset: ## Reset and re-seed running stack for a clean 5-minute demo start
	$(MAKE) seed

# ---------------------------------------------------------------- Google Cloud (owner laptop or deploy workflow)
.PHONY: gcp-setup deploy
gcp-setup: ## One-time GCP bootstrap (needs gcloud login; PROJECT_ID, GITHUB_REPO, REGION)
	bash infra/setup-gcp.sh

deploy: ## Build prod images and deploy to Cloud Run (needs Docker + gcloud login; PROJECT_ID, REGION)
	bash infra/deploy.sh
