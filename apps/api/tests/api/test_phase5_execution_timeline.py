from conftest import login_headers
from fastapi.testclient import TestClient

from accord_api.adapters.mockbiz_client import FakeMockbizClient


def _demo_slots() -> dict[str, object]:
    return {
        "change_type": {"value": "addition", "status": "proposed", "source": "manual"},
        "items": {
            "value": [
                {
                    "rate_code": "svc_extra_unit",
                    "description": "Banquet hall extra units",
                    "quantity": {"value": 4, "unit": "unit"},
                    "asset_ids": ["AC-B1", "AC-B2", "AC-B3", "AC-B4"],
                },
                {
                    "rate_code": "gas_topup",
                    "description": "Refrigerant top-up",
                    "quantity": {"value": 1, "unit": "unit"},
                    "asset_ids": ["AC-07"],
                },
            ],
            "status": "proposed",
            "source": "manual",
        },
        "requested_date": {"value": "2026-12-10", "status": "proposed", "source": "manual"},
        "substitution": {
            "value": {"from_item": "R-22", "to_item": "R-410A"},
            "status": "proposed",
            "source": "manual",
        },
    }


def _authorize_demo_change(client: TestClient) -> tuple[str, str, dict[str, str]]:
    ravi = login_headers(client, "u_worker_ravi")
    created = client.post(
        "/api/v1/changes", headers=ravi, json={"job_id": "WO-1001", "slots": _demo_slots()}
    )
    change_id = created.json()["data"]["change"]["change_id"]
    ev = client.post(f"/api/v1/changes/{change_id}/evaluate", headers=ravi, json={"revision": 1})
    exp = next(o for o in ev.json()["data"]["options"] if o["kind"] == "expedited")
    exp_id = str(exp["option_id"])
    exp_hash = str(exp["option_hash"])

    sel = client.post(
        f"/api/v1/changes/{change_id}/select-option",
        headers=ravi,
        json={"revision": 1, "option_id": exp_id, "confirmed": True},
    )
    case_id = sel.json()["data"]["created_review"]["case_id"]

    anil = login_headers(client, "u_spec_anil")
    client.post(
        f"/api/v1/reviews/{case_id}/decision",
        headers=anil,
        json={
            "status": "accepted",
            "recommendation": "Retrofit kit required",
            "conditions": ["Replace oil and seals"],
            "evidence_refs": ["KN-001"],
        },
    )
    batch = client.post(
        "/api/v1/approvals",
        headers=ravi,
        json={"change_id": change_id, "revision": 1, "option_id": exp_id},
    )
    aprs = {a["required_role"]: a["approval_id"] for a in batch.json()["data"]["approvals"]}

    sunrise = login_headers(client, "u_cust_sunrise")
    meera = login_headers(client, "u_appr_meera")
    client.post(
        f"/api/v1/approvals/{aprs['customer']}/decision",
        headers=sunrise,
        json={"decision": "approve", "option_hash": exp_hash},
    )
    client.post(
        f"/api/v1/approvals/{aprs['approver']}/decision",
        headers=meera,
        json={"decision": "approve", "option_hash": exp_hash},
    )
    return change_id, exp_id, ravi


def test_execute_happy_path_idempotent_replay_and_timeline(
    api_client: TestClient, fake_mockbiz: FakeMockbizClient
) -> None:
    change_id, exp_id, ravi = _authorize_demo_change(api_client)

    res = api_client.post(
        f"/api/v1/changes/{change_id}/execute",
        headers=ravi,
        json={"revision": 1, "option_id": exp_id},
    )
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["change"]["state"] == "posted"
    assert data["verified_work_order"]["version"] == 2
    assert data["verified_work_order"]["linked_change_id"] == change_id
    assert len(data["actions"]) == 4
    assert all(a["status"] == "succeeded" for a in data["actions"])

    calls_after_first = len(fake_mockbiz.mutation_calls)

    # Duplicate execute -> zero duplicate writes
    dup = api_client.post(
        f"/api/v1/changes/{change_id}/execute",
        headers=ravi,
        json={"revision": 1, "option_id": exp_id},
    )
    assert dup.status_code == 200
    assert dup.json()["data"]["change"]["state"] == "posted"
    assert len(fake_mockbiz.mutation_calls) == calls_after_first

    # Timeline merges audit and execution actions with external_ids
    timeline = api_client.get(f"/api/v1/changes/{change_id}/timeline", headers=ravi)
    assert timeline.status_code == 200
    entries = timeline.json()["data"]["entries"]
    assert any(e["kind"] == "audit" and e["summary"] == "change.created" for e in entries)
    assert any(e["kind"] == "execution_action" and e["external_id"] is not None for e in entries)


def test_unauthorized_execute_makes_zero_mockbiz_calls(
    api_client: TestClient, fake_mockbiz: FakeMockbizClient
) -> None:
    ravi = login_headers(api_client, "u_worker_ravi")
    created = api_client.post(
        "/api/v1/changes", headers=ravi, json={"job_id": "WO-1001", "slots": _demo_slots()}
    )
    change_id = created.json()["data"]["change"]["change_id"]
    ev = api_client.post(
        f"/api/v1/changes/{change_id}/evaluate", headers=ravi, json={"revision": 1}
    )
    exp_id = next(o["option_id"] for o in ev.json()["data"]["options"] if o["kind"] == "expedited")

    blocked = api_client.post(
        f"/api/v1/changes/{change_id}/execute",
        headers=ravi,
        json={"revision": 1, "option_id": exp_id},
    )
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "NOT_AUTHORIZED"
    assert fake_mockbiz.mutation_calls == []


def test_commit_before_fault_resolves_via_action_lookup_without_duplicates(
    api_client: TestClient, fake_mockbiz: FakeMockbizClient
) -> None:
    change_id, exp_id, ravi = _authorize_demo_change(api_client)
    fake_mockbiz.inject_fault(
        "POST /billing/items", mode="timeout", count=1, commit_before_fault=True
    )

    res = api_client.post(
        f"/api/v1/changes/{change_id}/execute",
        headers=ravi,
        json={"revision": 1, "option_id": exp_id},
    )
    assert res.status_code == 200
    assert res.json()["data"]["change"]["state"] == "posted"
    billing_calls = [c for c in fake_mockbiz.mutation_calls if c[0] == "POST /billing/items"]
    assert len(billing_calls) == 1


def test_precondition_inventory_depleted_before_execute_posts_nothing(
    api_client: TestClient, fake_mockbiz: FakeMockbizClient
) -> None:
    change_id, exp_id, ravi = _authorize_demo_change(api_client)
    fake_mockbiz.set_inventory("t_acme", "ref-r410a", 0)

    res = api_client.post(
        f"/api/v1/changes/{change_id}/execute",
        headers=ravi,
        json={"revision": 1, "option_id": exp_id},
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "PRECONDITION_INVENTORY_FAILED"
    assert fake_mockbiz.mutation_calls == []


def test_partial_failure_then_ops_resume_posts_cleanly(
    api_client: TestClient, fake_mockbiz: FakeMockbizClient
) -> None:
    change_id, exp_id, ravi = _authorize_demo_change(api_client)
    fake_mockbiz.inject_fault(
        "POST /billing/items", mode="conflict", count=1, commit_before_fault=False
    )

    partial = api_client.post(
        f"/api/v1/changes/{change_id}/execute",
        headers=ravi,
        json={"revision": 1, "option_id": exp_id},
    )
    assert partial.status_code == 207
    assert partial.json()["status"] == "partial_failure"
    assert partial.json()["data"]["change"]["state"] == "partially_failed"

    # Worker cannot resume (ops only)
    assert api_client.post(f"/api/v1/changes/{change_id}/resume", headers=ravi).status_code == 403

    # Ops resumes -> completes the remaining action with the same idempotency key -> posted!
    ops = login_headers(api_client, "u_ops_priya")
    resumed = api_client.post(f"/api/v1/changes/{change_id}/resume", headers=ops)
    assert resumed.status_code == 200
    assert resumed.json()["data"]["change"]["state"] == "posted"
    assert all(a["status"] == "succeeded" for a in resumed.json()["data"]["actions"])


def test_included_only_change_has_no_billing_action(api_client: TestClient) -> None:
    ravi = login_headers(api_client, "u_worker_ravi")
    created = api_client.post(
        "/api/v1/changes",
        headers=ravi,
        json={
            "job_id": "WO-1001",
            "slots": {
                "change_type": {"value": "addition", "status": "proposed", "source": "manual"},
                "items": {
                    "value": [
                        {
                            "rate_code": "filter_clean",
                            "description": "Filter clean AC-03",
                            "quantity": {"value": 1, "unit": "unit"},
                            "asset_ids": ["AC-03"],
                        }
                    ],
                    "status": "proposed",
                    "source": "manual",
                },
            },
        },
    )
    change_id = created.json()["data"]["change"]["change_id"]
    ev = api_client.post(
        f"/api/v1/changes/{change_id}/evaluate", headers=ravi, json={"revision": 1}
    )
    std_id = next(o["option_id"] for o in ev.json()["data"]["options"] if o["kind"] == "standard")
    sel = api_client.post(
        f"/api/v1/changes/{change_id}/select-option",
        headers=ravi,
        json={"revision": 1, "option_id": std_id, "confirmed": True},
    )
    assert sel.json()["data"]["change"]["state"] == "authorized"

    exe = api_client.post(
        f"/api/v1/changes/{change_id}/execute",
        headers=ravi,
        json={"revision": 1, "option_id": std_id},
    )
    assert exe.status_code == 200
    assert exe.json()["data"]["change"]["state"] == "posted"
    assert not any(a["type"] == "create_billing_item" for a in exe.json()["data"]["actions"])
