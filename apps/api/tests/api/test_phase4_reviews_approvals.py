from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from conftest import MutableClock, login_headers
from fastapi import FastAPI
from fastapi.testclient import TestClient


def _demo_slots(qty: int = 4) -> dict[str, object]:
    return {
        "change_type": {"value": "addition", "status": "proposed", "source": "manual"},
        "items": {
            "value": [
                {
                    "rate_code": "svc_extra_unit",
                    "description": "Banquet hall extra units",
                    "quantity": {"value": qty, "unit": "unit"},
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


def _setup_demo_change(client: TestClient) -> tuple[str, dict[str, object], dict[str, str]]:
    ravi = login_headers(client, "u_worker_ravi")
    created = client.post(
        "/api/v1/changes",
        headers=ravi,
        json={"job_id": "WO-1001", "slots": _demo_slots()},
    )
    assert created.status_code == 201
    change_id = created.json()["data"]["change"]["change_id"]
    ev = client.post(f"/api/v1/changes/{change_id}/evaluate", headers=ravi, json={"revision": 1})
    assert ev.status_code == 200
    exp_opt = next(o for o in ev.json()["data"]["options"] if o["kind"] == "expedited")
    return change_id, exp_opt, ravi


def test_full_review_blocked_arjun_and_authorized_meera_flow(
    api_client: TestClient, api_app: FastAPI
) -> None:
    change_id, exp_opt, ravi = _setup_demo_change(api_client)
    exp_id = str(exp_opt["option_id"])
    exp_hash = str(exp_opt["option_hash"])

    # Cannot request approval before mandatory specialist review is accepted
    premature = api_client.post(
        "/api/v1/approvals",
        headers=ravi,
        json={"change_id": change_id, "revision": 1, "option_id": exp_id},
    )
    assert premature.status_code == 409
    assert premature.json()["error"]["code"] == "REVIEW_REQUIRED"

    # Confirm selection -> auto-creates mandatory specialist case and enters specialist_review
    sel = api_client.post(
        f"/api/v1/changes/{change_id}/select-option",
        headers=ravi,
        json={"revision": 1, "option_id": exp_id, "confirmed": True},
    )
    assert sel.status_code == 200
    assert sel.json()["data"]["change"]["state"] == "specialist_review"
    case_id = sel.json()["data"]["created_review"]["case_id"]

    # Routes to Anil (hvac.refrigerant), NOT Sara (electrical.panel)
    anil = login_headers(api_client, "u_spec_anil")
    sara = login_headers(api_client, "u_spec_sara")
    assert [
        r["case_id"]
        for r in api_client.get("/api/v1/reviews?status=open", headers=anil).json()["data"][
            "reviews"
        ]
    ] == [case_id]
    assert (
        api_client.get("/api/v1/reviews?status=open", headers=sara).json()["data"]["reviews"] == []
    )

    # Wrong-domain specialist decision -> 403 denied
    wrong_domain = api_client.post(
        f"/api/v1/reviews/{case_id}/decision",
        headers=sara,
        json={"status": "accepted", "recommendation": "ok", "conditions": [], "evidence_refs": []},
    )
    assert wrong_domain.status_code == 403

    # Anil accepts with condition -> change returns to evaluated
    accepted = api_client.post(
        f"/api/v1/reviews/{case_id}/decision",
        headers=anil,
        json={
            "status": "accepted",
            "recommendation": "Use approved retrofit kit",
            "conditions": ["Replace oil and seals before charging R-410A"],
            "evidence_refs": ["KN-001"],
        },
    )
    assert accepted.status_code == 200
    assert accepted.json()["data"]["change"]["state"] == "evaluated"
    assert accepted.json()["data"]["next_steps"] == ["customer_approval", "business_approval"]

    # Request approvals -> creates customer + business approver requests
    batch = api_client.post(
        "/api/v1/approvals",
        headers=ravi,
        json={"change_id": change_id, "revision": 1, "option_id": exp_id},
    )
    assert batch.status_code == 201
    assert batch.json()["data"]["change"]["state"] == "awaiting_authorization"
    approvals = {a["required_role"]: a for a in batch.json()["data"]["approvals"]}
    assert set(approvals.keys()) == {"customer", "approver"}
    cust_apr_id = approvals["customer"]["approval_id"]
    biz_apr_id = approvals["approver"]["approval_id"]

    # Approval detail includes specialist conditions
    sunrise = login_headers(api_client, "u_cust_sunrise")
    detail = api_client.get(f"/api/v1/approvals/{cust_apr_id}", headers=sunrise)
    assert detail.status_code == 200
    assert detail.json()["data"]["specialist_conditions"] == [
        "Replace oil and seals before charging R-410A"
    ]

    # Hash mismatch -> 409
    bad_hash = api_client.post(
        f"/api/v1/approvals/{cust_apr_id}/decision",
        headers=sunrise,
        json={"decision": "approve", "option_hash": "deadbeef"},
    )
    assert bad_hash.status_code == 409
    assert bad_hash.json()["error"]["code"] == "OPTION_HASH_MISMATCH"

    # Blocked path: Arjun (limit ₹3,000) approving ₹11,500 -> 403 denied, state unchanged, audited
    arjun = login_headers(api_client, "u_appr_junior")
    blocked = api_client.post(
        f"/api/v1/approvals/{biz_apr_id}/decision",
        headers=arjun,
        json={"decision": "approve", "option_hash": exp_hash},
    )
    assert blocked.status_code == 403
    assert blocked.json()["status"] == "denied"
    assert blocked.json()["error"]["code"] == "APPROVAL_LIMIT_EXCEEDED"
    assert (
        api_client.get(f"/api/v1/changes/{change_id}", headers=ravi).json()["data"]["change"][
            "state"
        ]
        == "awaiting_authorization"
    )
    audits = api_app.state.container.audit_events.list("t_acme")
    assert any(
        e.event_type == "access.denied"
        and e.actor_id == "u_appr_junior"
        and e.details.get("reason") == "approval_limit_exceeded"
        for e in audits
    )

    # Sunrise approves customer request; Ibrahim approves business request -> authorized
    cust_ok = api_client.post(
        f"/api/v1/approvals/{cust_apr_id}/decision",
        headers=sunrise,
        json={"decision": "approve", "option_hash": exp_hash},
    )
    assert cust_ok.status_code == 200
    assert cust_ok.json()["data"]["change"]["state"] == "awaiting_authorization"

    meera = login_headers(api_client, "u_appr_meera")
    biz_ok = api_client.post(
        f"/api/v1/approvals/{biz_apr_id}/decision",
        headers=meera,
        json={"decision": "approve", "option_hash": exp_hash},
    )
    assert biz_ok.status_code == 200
    assert biz_ok.json()["data"]["change"]["state"] == "authorized"


def test_revision_invalidates_approvals_and_expiry_blocks_use(
    api_client: TestClient, mutable_clock: MutableClock
) -> None:
    change_id, exp_opt, ravi = _setup_demo_change(api_client)
    exp_id = str(exp_opt["option_id"])
    exp_hash = str(exp_opt["option_hash"])

    sel = api_client.post(
        f"/api/v1/changes/{change_id}/select-option",
        headers=ravi,
        json={"revision": 1, "option_id": exp_id, "confirmed": True},
    )
    case_id = sel.json()["data"]["created_review"]["case_id"]

    # Revise while specialist case is open -> case becomes invalidated, decision returns 409
    rev2 = api_client.post(
        f"/api/v1/changes/{change_id}/revisions",
        headers=ravi,
        json={"base_revision": 1, "slots": _demo_slots(qty=3), "reason": "correction"},
    )
    assert rev2.status_code == 201
    anil = login_headers(api_client, "u_spec_anil")
    stale_case = api_client.post(
        f"/api/v1/reviews/{case_id}/decision",
        headers=anil,
        json={"status": "accepted", "recommendation": "ok", "conditions": [], "evidence_refs": []},
    )
    assert stale_case.status_code == 409

    # Re-evaluate rev 2, accept review, request approvals, then verify expiry blocks use
    ev2 = api_client.post(
        f"/api/v1/changes/{change_id}/evaluate", headers=ravi, json={"revision": 2}
    )
    opt2 = next(o for o in ev2.json()["data"]["options"] if o["kind"] == "standard")
    sel2 = api_client.post(
        f"/api/v1/changes/{change_id}/select-option",
        headers=ravi,
        json={"revision": 2, "option_id": opt2["option_id"], "confirmed": True},
    )
    case2_id = sel2.json()["data"]["created_review"]["case_id"]
    assert (
        api_client.post(
            f"/api/v1/reviews/{case2_id}/decision",
            headers=anil,
            json={
                "status": "accepted",
                "recommendation": "ok",
                "conditions": [],
                "evidence_refs": [],
            },
        ).status_code
        == 200
    )
    batch2 = api_client.post(
        "/api/v1/approvals",
        headers=ravi,
        json={"change_id": change_id, "revision": 2, "option_id": opt2["option_id"]},
    )
    assert len(batch2.json()["data"]["approvals"]) == 1  # standard < ₹10,000 => customer only
    apr_id = batch2.json()["data"]["approvals"][0]["approval_id"]

    # Advance clock 25h -> expired!
    mutable_clock.set(mutable_clock.now() + timedelta(hours=25))
    sunrise = login_headers(api_client, "u_cust_sunrise")
    expired_attempt = api_client.post(
        f"/api/v1/approvals/{apr_id}/decision",
        headers=sunrise,
        json={"decision": "approve", "option_hash": opt2["option_hash"]},
    )
    assert expired_attempt.status_code == 409
    assert expired_attempt.json()["error"]["code"] == "APPROVAL_EXPIRED"
    ravi_fresh = login_headers(api_client, "u_worker_ravi")
    assert (
        api_client.get(f"/api/v1/changes/{change_id}", headers=ravi_fresh).json()["data"]["change"][
            "state"
        ]
        == "expired"
    )
    assert exp_hash != opt2["option_hash"]


def test_concurrent_approval_decisions_only_one_wins(api_client: TestClient) -> None:
    ravi = login_headers(api_client, "u_worker_ravi")
    # Routine billable change (no specialist needed)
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
    change_id = created.json()["data"]["change"]["change_id"]
    ev = api_client.post(
        f"/api/v1/changes/{change_id}/evaluate", headers=ravi, json={"revision": 1}
    )
    std = next(o for o in ev.json()["data"]["options"] if o["kind"] == "standard")
    batch = api_client.post(
        "/api/v1/approvals",
        headers=ravi,
        json={"change_id": change_id, "revision": 1, "option_id": std["option_id"]},
    )
    apr_id = batch.json()["data"]["approvals"][0]["approval_id"]
    sunrise = login_headers(api_client, "u_cust_sunrise")

    def decide() -> int:
        r = api_client.post(
            f"/api/v1/approvals/{apr_id}/decision",
            headers=sunrise,
            json={"decision": "approve", "option_hash": std["option_hash"]},
        )
        return r.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = sorted(pool.map(lambda _: decide(), range(2)))
    assert results == [200, 409]
    pytest.approx(results)


def test_asking_again_for_an_open_review_topic_returns_the_same_case(
    api_client: TestClient,
) -> None:
    change_id, exp_opt, ravi = _setup_demo_change(api_client)
    sel = api_client.post(
        f"/api/v1/changes/{change_id}/select-option",
        headers=ravi,
        json={"revision": 1, "option_id": exp_opt["option_id"], "confirmed": True},
    )
    auto_case = sel.json()["data"]["created_review"]

    again = api_client.post(
        "/api/v1/reviews",
        headers=ravi,
        json={
            "change_id": change_id,
            "revision": 1,
            "topic": auto_case["topic"],
            "question": "Is R-410A OK here?",
        },
    )
    assert again.status_code in (200, 201), again.text
    assert again.json()["data"]["case"]["case_id"] == auto_case["case_id"]

    anil = login_headers(api_client, "u_spec_anil")
    open_cases = api_client.get("/api/v1/reviews?status=open", headers=anil).json()["data"]
    assert [r["case_id"] for r in open_cases["reviews"]] == [auto_case["case_id"]]
