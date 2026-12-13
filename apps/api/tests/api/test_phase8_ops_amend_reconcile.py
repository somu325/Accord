from conftest import login_headers
from fastapi.testclient import TestClient

from accord_api.adapters.mockbiz_client import FakeMockbizClient


def _post_included_change(client: TestClient) -> str:
    ravi = login_headers(client, "u_worker_ravi")
    created = client.post(
        "/api/v1/changes",
        headers=ravi,
        json={
            "job_id": "WO-1001",
            "slots": {
                "change_type": {"value": "addition", "status": "proposed", "source": "manual"},
                "items": {
                    "value": [
                        {
                            "rate_code": "svc_extra_unit",
                            "description": "Extra unit",
                            "quantity": {"value": 1, "unit": "unit"},
                            "asset_ids": ["AC-B1"],
                        }
                    ],
                    "status": "proposed",
                    "source": "manual",
                },
            },
        },
    )
    change_id = str(created.json()["data"]["change"]["change_id"])
    ev = client.post(f"/api/v1/changes/{change_id}/evaluate", headers=ravi, json={"revision": 1})
    std = next(o for o in ev.json()["data"]["options"] if o["kind"] == "standard")
    batch = client.post(
        "/api/v1/approvals",
        headers=ravi,
        json={"change_id": change_id, "revision": 1, "option_id": std["option_id"]},
    )
    apr_id = batch.json()["data"]["approvals"][0]["approval_id"]
    sunrise = login_headers(client, "u_cust_sunrise")
    client.post(
        f"/api/v1/approvals/{apr_id}/decision",
        headers=sunrise,
        json={"decision": "approve", "option_hash": std["option_hash"]},
    )
    exe = client.post(
        f"/api/v1/changes/{change_id}/execute",
        headers=ravi,
        json={"revision": 1, "option_id": std["option_id"]},
    )
    assert exe.status_code == 200
    assert exe.json()["data"]["change"]["state"] == "posted"
    return change_id


def test_reconcile_discrepancy_then_match_ops_dashboards_and_amendment(
    api_client: TestClient, fake_mockbiz: FakeMockbizClient
) -> None:
    change_id = _post_included_change(api_client)
    ops = login_headers(api_client, "u_ops_priya")

    # 1. Simulate completion without invoice -> completed_not_invoiced discrepancy
    assert (
        api_client.post(
            "/api/v1/admin/simulate/complete",
            headers=ops,
            json={"job_id": "WO-1001", "completed_items": []},
        ).status_code
        == 200
    )
    rec1 = api_client.post(f"/api/v1/changes/{change_id}/reconcile", headers=ops)
    assert rec1.status_code == 200
    assert rec1.json()["data"]["change"]["state"] == "completed"
    assert rec1.json()["data"]["ledger_entry"]["discrepancies"][0]["code"] == (
        "completed_not_invoiced"
    )

    # Ops exceptions and ledger reflect the discrepancy
    exceptions = api_client.get("/api/v1/ops/exceptions", headers=ops)
    assert exceptions.status_code == 200
    assert any(
        item["code"] == "completed_not_invoiced" for item in exceptions.json()["data"]["exceptions"]
    )
    ledger = api_client.get("/api/v1/ops/ledger", headers=ops)
    assert ledger.status_code == 200
    assert ledger.json()["data"]["discrepancy_count"] == 1

    # 2. Simulate exact invoice + payment -> reconciled!
    inv_resp = api_client.post(
        "/api/v1/admin/simulate/invoice",
        headers=ops,
        json={
            "work_order_id": "WO-1001",
            "billing_item_ids": [],
            "amount_minor": 180_000,
            "currency": "INR",
        },
    )
    invoice_id = inv_resp.json()["data"]["external_id"]
    assert (
        api_client.post(
            "/api/v1/admin/simulate/payment",
            headers=ops,
            json={"invoice_id": invoice_id, "amount_minor": 180_000, "currency": "INR"},
        ).status_code
        == 200
    )
    rec2 = api_client.post(f"/api/v1/changes/{change_id}/reconcile", headers=ops)
    assert rec2.status_code == 200
    assert rec2.json()["data"]["change"]["state"] == "reconciled"
    assert rec2.json()["data"]["ledger_entry"]["reconciliation_state"] == "matched"

    # Reconciling again is idempotent
    rec3 = api_client.post(f"/api/v1/changes/{change_id}/reconcile", headers=ops)
    assert rec3.status_code == 200
    assert rec3.json()["data"]["change"]["state"] == "reconciled"

    # Ops summary, metrics, and demo-snapshot respond cleanly
    assert api_client.get("/api/v1/ops/summary", headers=ops).status_code == 200
    assert api_client.get("/api/v1/ops/metrics", headers=ops).status_code == 200
    assert api_client.get("/api/v1/ops/demo-snapshot", headers=ops).status_code == 200

    # Admin test-reset resets everything cleanly
    admin = login_headers(api_client, "u_admin")
    reset = api_client.post("/api/v1/admin/test-reset", headers=admin)
    assert reset.status_code == 200
    assert fake_mockbiz.mutation_calls == []


def test_amendment_creates_new_linked_change_and_leaves_original_immutable(
    api_client: TestClient,
) -> None:
    change_id = _post_included_change(api_client)
    ops = login_headers(api_client, "u_ops_priya")

    before = api_client.get(f"/api/v1/changes/{change_id}", headers=ops).json()["data"]
    amended = api_client.post(f"/api/v1/changes/{change_id}/amend", headers=ops)
    assert amended.status_code == 201
    amend_data = amended.json()["data"]["change"]
    assert amend_data["change_id"] != change_id
    assert amend_data["amends_change_id"] == change_id
    assert amend_data["state"] == "draft"
    assert amend_data["current_revision"] == 1

    # Original change is completely untouched
    after = api_client.get(f"/api/v1/changes/{change_id}", headers=ops).json()["data"]
    assert after == before
