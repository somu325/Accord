#!/usr/bin/env bash
# Codex cloud environment setup script (also usable on any Linux/macOS box without Docker).
# Configure it in Codex -> Environments -> <Accord> -> Setup script:  bash scripts/codex-setup.sh
# It runs with internet access; it must be idempotent and safe to re-run (also used as maintenance script).
set -euo pipefail
cd "$(dirname "$0")/.."

echo "==> Accord setup: $(pwd)"

# ---------- Python toolchain (uv)
if ! command -v uv >/dev/null 2>&1; then
  echo "==> installing uv"
  python3 -m pip install --quiet --upgrade uv || pip install --quiet --upgrade uv
fi
uv --version

for app in apps/api apps/mockbiz; do
  if [[ -f "$app/pyproject.toml" ]]; then
    echo "==> uv sync $app"
    if [[ -f "$app/uv.lock" ]]; then
      (cd "$app" && uv sync --frozen --all-groups)
    else
      (cd "$app" && uv sync --all-groups)
    fi
  else
    echo "==> skip $app (no pyproject.toml yet — Phase 0 creates it)"
  fi
done

# ---------- Node toolchain (pnpm via corepack)
if command -v corepack >/dev/null 2>&1; then
  corepack enable || true
fi
if [[ -f apps/web/package.json ]]; then
  echo "==> pnpm install apps/web"
  if [[ -f apps/web/pnpm-lock.yaml ]]; then
    (cd apps/web && pnpm install --frozen-lockfile)
  else
    (cd apps/web && pnpm install)
  fi
else
  echo "==> skip apps/web (no package.json yet — Phase 0 creates it)"
fi

# Test env vars (ACCORD_ENV=test, STORAGE_BACKEND=memory, GEMINI_MODE=fake) are set by the make targets.
echo "==> setup complete. Run: make check"
