#!/usr/bin/env bash
# Smoke test against a running stack (`make up` first). Used by CI `stack` job and humans.
# Each phase may ADD checks here (keep existing ones). Exit non-zero on the first failure.
set -euo pipefail

API="${API_URL:-http://localhost:${API_PORT:-8000}}"
MOCKBIZ="${MOCKBIZ_URL:-http://localhost:${MOCKBIZ_PORT:-8100}}"
WEB="${WEB_URL:-http://localhost:${WEB_PORT:-5173}}"

pass() { printf '  \033[32mPASS\033[0m %s\n' "$1"; }
fail() { printf '  \033[31mFAIL\033[0m %s\n' "$1"; exit 1; }

check_status() { # name url expected_status
  local code
  code=$(curl -s -o /dev/null -w '%{http_code}' "$2" || true)
  [[ "$code" == "$3" ]] && pass "$1 ($code)" || fail "$1: expected $3, got $code from $2"
}

echo "Smoke: api=$API mockbiz=$MOCKBIZ web=$WEB"

# --- Phase 0
check_status "api /health"            "$API/health"            200
check_status "api /health/ready"      "$API/health/ready"      200
check_status "mockbiz /health"        "$MOCKBIZ/health"        200
check_status "mockbiz /health/ready"  "$MOCKBIZ/health/ready"  200
check_status "web index"              "$WEB/"                  200
check_status "web -> api proxy"       "$WEB/api/v1/health"     200

# --- Phase 2
RAVI_TOKEN=$(curl -sf -X POST "$API/api/v1/auth/dev-login" \
  -H 'Content-Type: application/json' \
  -d '{"user_id":"u_worker_ravi"}' | jq -r '.data.token')
[[ -n "$RAVI_TOKEN" && "$RAVI_TOKEN" != "null" ]] && pass "dev-login u_worker_ravi" || fail "dev-login u_worker_ravi failed"

JOBS_JSON=$(curl -sf "$API/api/v1/jobs" -H "Authorization: Bearer $RAVI_TOKEN")
echo "$JOBS_JSON" | jq -e '.data.jobs[] | select(.job.job_id == "WO-1001")' >/dev/null \
  && pass "GET /api/v1/jobs includes WO-1001" \
  || fail "GET /api/v1/jobs did not include WO-1001"

# --- Phase 3-5: Full demo path (create -> evaluate -> select -> review -> approvals -> execute)
DEMO_CHG=$(curl -sf -X POST "$API/api/v1/changes" \
  -H "Authorization: Bearer $RAVI_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{
    "job_id": "WO-1001",
    "slots": {
      "change_type": {"value": "addition", "status": "proposed", "source": "manual"},
      "items": {
        "value": [
          {"rate_code": "svc_extra_unit", "description": "Banquet extra units", "quantity": {"value": 4, "unit": "unit"}, "asset_ids": ["AC-B1","AC-B2","AC-B3","AC-B4"]},
          {"rate_code": "gas_topup", "description": "Refrigerant top-up", "quantity": {"value": 1, "unit": "unit"}, "asset_ids": ["AC-07"]}
        ],
        "status": "proposed", "source": "manual"
      },
      "requested_date": {"value": "2026-12-10", "status": "proposed", "source": "manual"},
      "substitution": {"value": {"from_item": "R-22", "to_item": "R-410A"}, "status": "proposed", "source": "manual"}
    }
  }' | jq -r '.data.change.change_id')
[[ -n "$DEMO_CHG" && "$DEMO_CHG" != "null" ]] && pass "create demo change ($DEMO_CHG)" || fail "create demo change failed"

EVAL_JSON=$(curl -sf -X POST "$API/api/v1/changes/$DEMO_CHG/evaluate" \
  -H "Authorization: Bearer $RAVI_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"revision": 1}')
EXP_OPT_ID=$(echo "$EVAL_JSON" | jq -r '.data.options[] | select(.kind=="expedited") | .option_id')
EXP_OPT_HASH=$(echo "$EVAL_JSON" | jq -r '.data.options[] | select(.kind=="expedited") | .option_hash')
EXP_TOTAL=$(echo "$EVAL_JSON" | jq -r '.data.options[] | select(.kind=="expedited") | .total.amount_minor')
[[ "$EXP_TOTAL" == "1150000" ]] && pass "evaluate demo change (expedited ₹11,500)" || fail "expected expedited 1150000, got $EXP_TOTAL"

CASE_ID=$(curl -sf -X POST "$API/api/v1/changes/$DEMO_CHG/select-option" \
  -H "Authorization: Bearer $RAVI_TOKEN" \
  -H 'Content-Type: application/json' \
  -d "{\"revision\": 1, \"option_id\": \"$EXP_OPT_ID\", \"confirmed\": true}" | jq -r '.data.created_review.case_id')
[[ -n "$CASE_ID" && "$CASE_ID" != "null" ]] && pass "select-option opened specialist case ($CASE_ID)" || fail "specialist case not created"

ANIL_TOKEN=$(curl -sf -X POST "$API/api/v1/auth/dev-login" -H 'Content-Type: application/json' -d '{"user_id":"u_spec_anil"}' | jq -r '.data.token')
curl -sf -X POST "$API/api/v1/reviews/$CASE_ID/decision" \
  -H "Authorization: Bearer $ANIL_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"status":"accepted","recommendation":"Use retrofit kit","conditions":["Replace oil and seals"],"evidence_refs":["KN-001"]}' >/dev/null \
  && pass "specialist Anil accepted review" || fail "specialist decision failed"

APR_JSON=$(curl -sf -X POST "$API/api/v1/approvals" \
  -H "Authorization: Bearer $RAVI_TOKEN" \
  -H 'Content-Type: application/json' \
  -d "{\"change_id\": \"$DEMO_CHG\", \"revision\": 1, \"option_id\": \"$EXP_OPT_ID\"}")
CUST_APR=$(echo "$APR_JSON" | jq -r '.data.approvals[] | select(.required_role=="customer") | .approval_id')
BIZ_APR=$(echo "$APR_JSON" | jq -r '.data.approvals[] | select(.required_role=="approver") | .approval_id')

SUNRISE_TOKEN=$(curl -sf -X POST "$API/api/v1/auth/dev-login" -H 'Content-Type: application/json' -d '{"user_id":"u_cust_sunrise"}' | jq -r '.data.token')
MEERA_TOKEN=$(curl -sf -X POST "$API/api/v1/auth/dev-login" -H 'Content-Type: application/json' -d '{"user_id":"u_appr_meera"}' | jq -r '.data.token')

curl -sf -X POST "$API/api/v1/approvals/$CUST_APR/decision" \
  -H "Authorization: Bearer $SUNRISE_TOKEN" \
  -H 'Content-Type: application/json' \
  -d "{\"decision\":\"approve\",\"option_hash\":\"$EXP_OPT_HASH\"}" >/dev/null \
  && pass "customer Sunrise approved" || fail "customer approval failed"

curl -sf -X POST "$API/api/v1/approvals/$BIZ_APR/decision" \
  -H "Authorization: Bearer $MEERA_TOKEN" \
  -H 'Content-Type: application/json' \
  -d "{\"decision\":\"approve\",\"option_hash\":\"$EXP_OPT_HASH\"}" >/dev/null \
  && pass "approver Ibrahim approved" || fail "business approval failed"

EXEC_JSON=$(curl -sf -X POST "$API/api/v1/changes/$DEMO_CHG/execute" \
  -H "Authorization: Bearer $RAVI_TOKEN" \
  -H 'Content-Type: application/json' \
  -d "{\"revision\": 1, \"option_id\": \"$EXP_OPT_ID\"}")
EXEC_STATE=$(echo "$EXEC_JSON" | jq -r '.data.change.state')
WO_VER=$(echo "$EXEC_JSON" | jq -r '.data.verified_work_order.version')
[[ "$EXEC_STATE" == "posted" && "$WO_VER" -ge 2 ]] \
  && pass "demo change posted (WO-1001 version=$WO_VER)" \
  || fail "demo execution failed (state=$EXEC_STATE, wo_ver=$WO_VER)"

# Reset both api and mockbiz demo state cleanly after smoke run
ADMIN_TOKEN=$(curl -sf -X POST "$API/api/v1/auth/dev-login" -H 'Content-Type: application/json' -d '{"user_id":"u_admin"}' | jq -r '.data.token')
curl -sf -X POST "$API/api/v1/admin/test-reset" -H "Authorization: Bearer $ADMIN_TOKEN" >/dev/null \
  && pass "admin test-reset restored clean demo state" || true

echo "Smoke OK"


