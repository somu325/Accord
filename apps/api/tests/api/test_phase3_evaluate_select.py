from conftest import login_headers
from fastapi.testclient import TestClient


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


def test_evaluate_demo_change_idempotent_and_select_readback(api_client: TestClient) -> None:
    ravi = login_headers(api_client, "u_worker_ravi")
    created = api_client.post(
        "/api/v1/changes",
        headers=ravi,
        json={"job_id": "WO-1001", "slots": _demo_slots()},
    )
    assert created.status_code == 201
    change_id = created.json()["data"]["change"]["change_id"]

    first_eval = api_client.post(
        f"/api/v1/changes/{change_id}/evaluate",
        headers=ravi,
        json={"revision": 1},
    )
    assert first_eval.status_code == 200
    eval_data = first_eval.json()["data"]
    assert eval_data["change"]["state"] == "evaluated"
    assert eval_data["classification"]["verdict"] == "billable"
    assert eval_data["review_requirement"]["mandatory"] is True
    assert eval_data["review_requirement"]["topic"] == "hvac.refrigerant"

    options = {opt["kind"]: opt for opt in eval_data["options"]}
    assert set(options.keys()) == {"status_quo", "standard", "expedited"}
    assert options["standard"]["total"]["amount_minor"] == 970_000
    assert options["expedited"]["total"]["amount_minor"] == 1_150_000

    # Idempotent re-evaluation produces identical hashes and IDs
    second_eval = api_client.post(
        f"/api/v1/changes/{change_id}/evaluate",
        headers=ravi,
        json={"revision": 1},
    )
    assert second_eval.status_code == 200
    assert second_eval.json()["data"]["options"] == eval_data["options"]

    # Stale revision evaluation -> 409
    stale_eval = api_client.post(
        f"/api/v1/changes/{change_id}/evaluate",
        headers=ravi,
        json={"revision": 2},
    )
    assert stale_eval.status_code == 409

    # Preview read-back (confirmed=False)
    exp_id = options["expedited"]["option_id"]
    preview = api_client.post(
        f"/api/v1/changes/{change_id}/select-option",
        headers=ravi,
        json={"revision": 1, "option_id": exp_id, "confirmed": False},
    )
    assert preview.status_code == 200
    preview_data = preview.json()["data"]
    assert preview_data["confirmed"] is False
    assert "₹11,500" in preview_data["readback"]["text"]
    assert "2026-12-10" in preview_data["readback"]["text"]
    assert preview_data["next_steps"] == [
        "specialist_review:hvac.refrigerant",
        "customer_approval",
        "business_approval",
    ]


def test_included_only_change_authorizes_on_confirm_and_prohibited_rejects(
    api_client: TestClient,
) -> None:
    ravi = login_headers(api_client, "u_worker_ravi")
    inc_slots = {
        "change_type": {"value": "addition", "status": "proposed", "source": "manual"},
        "items": {
            "value": [
                {
                    "rate_code": "filter_clean",
                    "description": "Filter clean on AC-03",
                    "quantity": {"value": 1, "unit": "unit"},
                    "asset_ids": ["AC-03"],
                }
            ],
            "status": "proposed",
            "source": "manual",
        },
    }
    created = api_client.post(
        "/api/v1/changes", headers=ravi, json={"job_id": "WO-1001", "slots": inc_slots}
    )
    assert created.status_code == 201
    change_id = created.json()["data"]["change"]["change_id"]

    ev = api_client.post(
        f"/api/v1/changes/{change_id}/evaluate", headers=ravi, json={"revision": 1}
    )
    assert ev.status_code == 200
    std_opt = next(o for o in ev.json()["data"]["options"] if o["kind"] == "standard")
    assert std_opt["total"]["amount_minor"] == 0

    sel = api_client.post(
        f"/api/v1/changes/{change_id}/select-option",
        headers=ravi,
        json={"revision": 1, "option_id": std_opt["option_id"], "confirmed": True},
    )
    assert sel.status_code == 200
    assert sel.json()["data"]["change"]["state"] == "authorized"
    assert sel.json()["data"]["next_steps"] == ["execute"]

    # Missing required slots -> clarification
    incomplete = api_client.post(
        "/api/v1/changes",
        headers=ravi,
        json={
            "job_id": "WO-1001",
            "slots": {
                "change_type": {"value": "addition", "status": "proposed", "source": "manual"}
            },
        },
    )
    inc_id = incomplete.json()["data"]["change"]["change_id"]
    clar = api_client.post(f"/api/v1/changes/{inc_id}/evaluate", headers=ravi, json={"revision": 1})
    assert clar.status_code == 200
    assert clar.json()["data"]["change"]["state"] == "clarification"
    assert clar.json()["data"]["issues"][0]["slot"] == "items"

    # Prohibited work on AGR-002 -> rejected
    lakshmi = login_headers(api_client, "u_worker_lakshmi")
    prohib = api_client.post(
        "/api/v1/changes",
        headers=lakshmi,
        json={
            "job_id": "WO-2001",
            "slots": {
                "change_type": {"value": "addition", "status": "proposed", "source": "manual"},
                "items": {
                    "value": [
                        {
                            "rate_code": "live_line_work",
                            "description": "Live line work",
                            "quantity": {"value": 1, "unit": "visit"},
                            "asset_ids": [],
                        }
                    ],
                    "status": "proposed",
                    "source": "manual",
                },
            },
        },
    )
    prohib_id = prohib.json()["data"]["change"]["change_id"]
    rej = api_client.post(
        f"/api/v1/changes/{prohib_id}/evaluate", headers=lakshmi, json={"revision": 1}
    )
    assert rej.status_code == 200
    assert rej.json()["data"]["change"]["state"] == "rejected"


def test_infeasible_option_refused_with_422(api_client: TestClient) -> None:
    ravi = login_headers(api_client, "u_worker_ravi")
    r32_slots = {
        "change_type": {"value": "addition", "status": "proposed", "source": "manual"},
        "items": {
            "value": [
                {
                    "rate_code": "gas_topup",
                    "description": "Top-up R-32",
                    "quantity": {"value": 1, "unit": "unit"},
                    "asset_ids": ["AC-01"],
                }
            ],
            "status": "proposed",
            "source": "manual",
        },
        "substitution": {
            "value": {"from_item": "R-410A", "to_item": "R-32"},
            "status": "proposed",
            "source": "manual",
        },
    }
    created = api_client.post(
        "/api/v1/changes", headers=ravi, json={"job_id": "WO-1001", "slots": r32_slots}
    )
    change_id = created.json()["data"]["change"]["change_id"]
    ev = api_client.post(
        f"/api/v1/changes/{change_id}/evaluate", headers=ravi, json={"revision": 1}
    )
    std = next(o for o in ev.json()["data"]["options"] if o["kind"] == "standard")
    assert std["feasibility"] == "infeasible"

    sel = api_client.post(
        f"/api/v1/changes/{change_id}/select-option",
        headers=ravi,
        json={"revision": 1, "option_id": std["option_id"], "confirmed": True},
    )
    assert sel.status_code == 422
    assert sel.json()["error"]["code"] == "OPTION_INFEASIBLE"
