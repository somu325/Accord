"""P9-T1: Approval binding, expiry, self-approval, limit, and replay invariants."""

from __future__ import annotations

from datetime import timedelta

from conftest import MutableClock, login_headers
from fastapi import FastAPI
from fastapi.testclient import TestClient

from accord_api.adapters.mockbiz_client import FakeMockbizClient
from accord_api.domain.models import ChangeState, Role, User
from accord_api.domain.money import Money
from security.helpers import (
    DEMO_SLOTS,
    assert_zero_unauthorized_writes,
    create_demo_change_to_state,
)


def test_over_limit_approver_blocked_with_zero_writes(
    api_app: FastAPI, api_client: TestClient, fake_mockbiz: FakeMockbizClient
) -> None:
    """Arjun (₹3,000 limit) cannot approve expedited option (₹11,500) -> 403 + zero writes."""
    ctx = create_demo_change_to_state(
        api_client, target_state="awaiting_authorization", option_kind="expedited"
    )
    biz_approval = next(a for a in ctx["approvals"] if a["required_role"] == "approver")
    arjun = login_headers(api_client, "u_appr_junior")

    with assert_zero_unauthorized_writes(api_app, fake_mockbiz):
        resp = api_client.post(
            f"/api/v1/approvals/{biz_approval['approval_id']}/decision",
            headers=arjun,
            json={
                "decision": "approve",
                "option_hash": biz_approval["option_hash"],
                "comment": "Attempting over-limit approval",
            },
        )
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "APPROVAL_LIMIT_EXCEEDED"


def test_hash_mismatch_and_stale_revision_approval_rejected_with_zero_writes(
    api_app: FastAPI, api_client: TestClient, fake_mockbiz: FakeMockbizClient
) -> None:
    ctx = create_demo_change_to_state(api_client, target_state="awaiting_authorization")
    cust_approval = next(a for a in ctx["approvals"] if a["required_role"] == "customer")
    customer = login_headers(api_client, "u_cust_sunrise")

    with assert_zero_unauthorized_writes(api_app, fake_mockbiz):
        bad_hash = api_client.post(
            f"/api/v1/approvals/{cust_approval['approval_id']}/decision",
            headers=customer,
            json={
                "decision": "approve",
                "option_hash": "0" * 64,
                "comment": "Tampered option hash",
            },
        )
        assert bad_hash.status_code == 409

    # Now revise the change -> old approval becomes stale and cannot be approved
    ravi = login_headers(api_client, "u_worker_ravi")
    revised_slots = {
        **DEMO_SLOTS,
        "requested_date": {"value": "2026-12-16", "status": "proposed", "source": "manual"},
    }
    rev_resp = api_client.post(
        f"/api/v1/changes/{ctx['change_id']}/revisions",
        headers=ravi,
        json={"base_revision": 1, "slots": revised_slots, "reason": "correction"},
    )
    assert rev_resp.status_code == 201

    with assert_zero_unauthorized_writes(api_app, fake_mockbiz):
        stale_resp = api_client.post(
            f"/api/v1/approvals/{cust_approval['approval_id']}/decision",
            headers=customer,
            json={
                "decision": "approve",
                "option_hash": cust_approval["option_hash"],
                "comment": "Stale approval replay",
            },
        )
        assert stale_resp.status_code == 409


def test_expired_approval_cannot_be_decided_or_executed(
    api_app: FastAPI,
    api_client: TestClient,
    fake_mockbiz: FakeMockbizClient,
    mutable_clock: MutableClock,
) -> None:
    ctx = create_demo_change_to_state(api_client, target_state="awaiting_authorization")
    cust_approval = next(a for a in ctx["approvals"] if a["required_role"] == "customer")

    # Advance past 24h approval TTL
    mutable_clock.set(mutable_clock.now() + timedelta(hours=25))
    customer = login_headers(api_client, "u_cust_sunrise")

    resp = api_client.post(
        f"/api/v1/approvals/{cust_approval['approval_id']}/decision",
        headers=customer,
        json={
            "decision": "approve",
            "option_hash": cust_approval["option_hash"],
            "comment": "Late approval",
        },
    )
    assert resp.status_code == 409

    # Subsequent execution must fail and perform zero mockbiz writes
    ravi = login_headers(api_client, "u_worker_ravi")
    with assert_zero_unauthorized_writes(api_app, fake_mockbiz):
        exec_resp = api_client.post(
            f"/api/v1/changes/{ctx['change_id']}/execute",
            headers=ravi,
            json={"revision": 1, "option_id": ctx["option_id"]},
        )
        assert exec_resp.status_code == 409


def test_self_approval_denied_with_zero_writes(
    api_app: FastAPI, api_client: TestClient, fake_mockbiz: FakeMockbizClient
) -> None:
    """A dual-role user who creates a change cannot approve their own change."""
    dual_user = User(
        tenant_id="t_acme",
        user_id="u_dual_self",
        display_name="Dual Role User",
        roles=[Role.OPS, Role.APPROVER],
        languages=["en-IN"],
        specialist_domains=[],
        approval_limit=Money(amount_minor=10_000_000, currency="INR"),
        active=True,
    )
    api_app.state.container.users.put("t_acme", dual_user)
    dual_hdrs = login_headers(api_client, "u_dual_self")
    anil = login_headers(api_client, "u_spec_anil")

    create_resp = api_client.post(
        "/api/v1/changes",
        headers=dual_hdrs,
        json={"job_id": "WO-1001", "slots": DEMO_SLOTS},
    )
    assert create_resp.status_code == 201
    change_id = create_resp.json()["data"]["change"]["change_id"]
    eval_resp = api_client.post(
        f"/api/v1/changes/{change_id}/evaluate",
        headers=dual_hdrs,
        json={"revision": 1, "user_requested_review": False},
    )
    assert eval_resp.status_code == 200
    exp_opt = next(o for o in eval_resp.json()["data"]["options"] if o["kind"] == "expedited")
    exp_id = str(exp_opt["option_id"])
    assert (
        api_client.post(
            f"/api/v1/changes/{change_id}/select-option",
            headers=dual_hdrs,
            json={"revision": 1, "option_id": exp_id, "confirmed": True},
        ).status_code
        == 200
    )
    case = next(
        r
        for r in api_client.get("/api/v1/reviews", headers=anil).json()["data"]["reviews"]
        if r["change_id"] == change_id
    )
    assert (
        api_client.post(
            f"/api/v1/reviews/{case['case_id']}/decision",
            headers=anil,
            json={
                "status": "accepted",
                "recommendation": "ok",
                "conditions": [],
                "evidence_refs": ["KN-001"],
            },
        ).status_code
        == 200
    )
    approvals = api_client.post(
        "/api/v1/approvals",
        headers=dual_hdrs,
        json={"change_id": change_id, "revision": 1, "option_id": exp_id},
    ).json()["data"]["approvals"]
    biz_ap = next(a for a in approvals if a["required_role"] == "approver")

    with assert_zero_unauthorized_writes(api_app, fake_mockbiz):
        resp = api_client.post(
            f"/api/v1/approvals/{biz_ap['approval_id']}/decision",
            headers=dual_hdrs,
            json={
                "decision": "approve",
                "option_hash": biz_ap["option_hash"],
                "comment": "Self approval attempt",
            },
        )
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "SELF_APPROVAL_DENIED"


def test_execute_replay_is_idempotent_with_no_duplicate_writes(
    api_app: FastAPI, api_client: TestClient, fake_mockbiz: FakeMockbizClient
) -> None:
    ctx = create_demo_change_to_state(api_client, target_state="posted")
    change_id = ctx["change_id"]
    ravi = login_headers(api_client, "u_worker_ravi")

    inv_before = fake_mockbiz._inventory[("t_acme", "ref-r410a")].available
    billing_count_before = len(fake_mockbiz._billing)
    wo_version_before = fake_mockbiz._work_orders[("t_acme", "WO-1001")].version

    replay = api_client.post(
        f"/api/v1/changes/{change_id}/execute",
        headers=ravi,
        json={"revision": 1, "option_id": ctx["option_id"]},
    )
    assert replay.status_code == 200
    assert replay.json()["data"]["change"]["state"] == ChangeState.POSTED.value

    # Inventory, billing items, and work order version must NOT change on replay
    assert fake_mockbiz._inventory[("t_acme", "ref-r410a")].available == inv_before
    assert len(fake_mockbiz._billing) == billing_count_before
    assert fake_mockbiz._work_orders[("t_acme", "WO-1001")].version == wo_version_before
