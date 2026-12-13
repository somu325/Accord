# Accord Operations & Developer Runbook

## 1. Lifecycle Commands (Docker Stack)

```bash
make up          # Build and start firestore-emulator, mockbiz, api, web; wait until healthy + seeded
make ps          # Check container health and port mappings
make logs        # Follow combined logs (last 200 lines)
make smoke       # Run curl smoke checks (health, login, demo WO-1001 full execution -> posted, reset)
make test-stack  # Run Firestore-backed repository tests inside mockbiz and api containers
make e2e         # Run Playwright end-to-end suite (happy path, blocked path, stale approval, voice & ops)
make demo-reset  # Wipe and re-seed demo data cleanly without rebuilding containers
make reset       # Full down --volumes + rebuild + start fresh
make down        # Stop and remove containers
```

## 2. Native Checks (No Docker Required)

```bash
make check           # Run check-api + check-mockbiz + check-web + contracts-check
make scenarios       # Run all 33 YAML scenarios and generate artifacts/scenarios/report.{md,json}
make contracts       # Regenerate contracts/*.openapi.json and apps/web/src/api/schema.d.ts
make fmt             # Auto-format Python (ruff) and Web (prettier)
```

---

## 3. Common Issues & Troubleshooting

### Firestore emulator not ready on startup
- **Symptom:** `api` or `mockbiz` logs `Unavailable` or `/health/ready` returns `503` during `make up`.
- **Fix:** Docker Compose healthchecks wait up to 300s (`--wait-timeout 300`). If the emulator image is pulling for the first time, run `make logs` and wait, or run `make reset` to clear any stale anonymous volumes.

### Port already in use (`5173`, `8000`, `8100`, `8085`)
- **Symptom:** `Bind for 0.0.0.0:8000 failed: port is already allocated`.
- **Fix:** Stop any local dev server or previous Compose project (`make down`), or check owning processes with `ss -tulpn | grep -E '5173|8000|8100|8085'` (Linux/WSL) or `lsof -i :8000` (macOS).

### Windows Docker Desktop / WSL2 file watching not picking up edits
- **Symptom:** Vite HMR or Uvicorn `--reload` does not trigger when editing files on a Windows NTFS mount (`/mnt/c/...`).
- **Fix:**
  1. Clone the repository inside the WSL2 Linux filesystem (`~/Accord`), **not** `/mnt/c/...`, for 10× faster I/O and native `inotify`.
  2. If you must run from Windows mounts, export `CHOKIDAR_USEPOLLING=true` and `WATCHFILES_FORCE_POLLING=true` in `.env` before `make up`.

### Browser microphone blocked on non-localhost origin
- **Symptom:** `navigator.mediaDevices.getUserMedia` throws `NotAllowedError` or is `undefined`.
- **Fix:** Browsers allow microphone capture only on `https://` or `http://localhost` (not raw LAN IP `http://192.168.x.x`). Use `http://localhost:5173` locally or deploy behind HTTPS Cloud Run. You can always use the Voice Panel's text input fallback without microphone permissions.

---

## 4. Operational Procedure: Resuming a `partially_failed` Change

When an external system (`mockbiz`) times out or returns a transient 5xx/409 mid-execution, Accord **never** marks the change `posted`. Instead:
- Every completed step is persisted in `execution_actions` with its deterministic `idempotency_key` (`{change_id}:{revision}:{option_id}:{action_type}:{step}`).
- The change transitions to `partially_failed` (HTTP `207 Multi-Status`) and appears in **Ops → Exceptions** (`/ops`).

### Recovery steps (Ops / Admin)

1. Sign in as **Priya Nair (`u_ops_priya`, Ops)** and open **`/ops` → Exceptions** (or `/changes/{change_id}`).
2. Inspect the **Action Journal / Timeline** to confirm which steps already `succeeded` and which step is `failed` or `unknown`.
3. Verify the downstream service (`mockbiz`) is healthy (`GET http://localhost:8100/health`).
4. Click **Resume Execution** in the UI, or call:
   ```bash
   curl -X POST "http://localhost:8000/api/v1/changes/${CHANGE_ID}/resume" \
     -H "Authorization: Bearer ${OPS_JWT}"
   ```
5. Accord skips already-verified steps, reconciles `unknown` steps via `GET /actions/{idempotency_key}` before retrying (preventing duplicate writes even on `commit_before_fault`), executes only remaining steps, re-verifies the work order, and transitions the change to **`posted`**.

---

## 5. Operational Procedure: Post-Posting Corrections

Posted changes are **immutable** (safety invariant #10). To correct an already-posted change:
1. Open the posted change in `/ops` or `/changes/{change_id}` as **Ops**.
2. Click **Create Amendment** (`POST /api/v1/changes/{change_id}/amend`).
3. A new draft change is created with `amends_change_id` pointing to the original posted record, and goes through normal evaluation, review, approval, and execution.
