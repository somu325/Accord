from datetime import date

import httpx
import pytest
from conftest import login_headers
from fastapi import FastAPI
from fastapi.testclient import TestClient

from accord_api.adapters.mockbiz_client import FakeMockbizClient, MockbizClient
from accord_api.domain.models import ChangeState


def _demo_slots(qty: int = 3, requested: str = "2026-12-10") -> dict[str, object]:
    return {
        "change_type": {"value": "addition", "status": "proposed", "source": "manual"},
        "items": {
            "value": [
                {
                    "rate_code": "svc_extra_unit",
                    "description": "Banquet hall split units",
                    "quantity": {"value": qty, "unit": "unit"},
                    "asset_ids": ["AC-B1", "AC-B2", "AC-B3"],
                }
            ],
            "status": "proposed",
            "source": "manual",
        },
        "requested_date": {"value": requested, "status": "proposed", "source": "manual"},
    }


def test_worker_sees_only_assigned_jobs_and_ops_sees_all(api_client: TestClient) -> None:
    ravi = login_headers(api_client, "u_worker_ravi")
    jobs = api_client.get("/api/v1/jobs", headers=ravi)
    assert jobs.status_code == 200
    assert [item["job"]["job_id"] for item in jobs.json()["data"]["jobs"]] == ["WO-1001"]
    assert api_client.get("/api/v1/jobs/WO-2001", headers=ravi).status_code == 404

    ops = login_headers(api_client, "u_ops_priya")
    all_jobs = api_client.get("/api/v1/jobs", headers=ops)
    assert all_jobs.status_code == 200
    assert [item["job"]["job_id"] for item in all_jobs.json()["data"]["jobs"]] == [
        "WO-1001",
        "WO-2001",
    ]


def test_customer_agreement_scoping(api_client: TestClient) -> None:
    greenleaf = login_headers(api_client, "u_cust_greenleaf")
    list_resp = api_client.get("/api/v1/agreements", headers=greenleaf)
    assert list_resp.status_code == 200
    assert [a["agreement_id"] for a in list_resp.json()["data"]["agreements"]] == ["AGR-002"]
    assert api_client.get("/api/v1/agreements/AGR-001", headers=greenleaf).status_code == 404

    detail = api_client.get("/api/v1/agreements/AGR-002", headers=greenleaf)
    assert detail.status_code == 200
    assert detail.json()["data"]["current_version"]["version"] == 1
    assert detail.json()["data"]["rate_card"]["rate_card_id"] == "RC-ELEC"


def test_mockbiz_down_returns_503_envelope(
    api_client: TestClient, fake_mockbiz: FakeMockbizClient
) -> None:
    fake_mockbiz.unavailable = True
    ravi = login_headers(api_client, "u_worker_ravi")
    resp = api_client.get("/api/v1/jobs", headers=ravi)
    assert resp.status_code == 503
    assert resp.json()["status"] == "unavailable"
    assert resp.json()["correlation_id"]


@pytest.mark.asyncio
async def test_mockbiz_client_retries_get_on_5xx() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert request.headers["X-Internal-Caller"] == "accord-api"
        if calls == 1:
            return httpx.Response(503, json={"error": {"code": "BUSY", "message": "retry"}})
        return httpx.Response(
            200,
            json=[
                {
                    "tenant_id": "t_acme",
                    "job_id": "WO-1001",
                    "agreement_id": "AGR-001",
                    "status": "scheduled",
                    "asset_ids": ["AC-01"],
                    "scheduled_date": "2026-12-15",
                    "assigned_user_id": "u_worker_ravi",
                    "version": 1,
                }
            ],
        )

    client = MockbizClient(
        "http://mockbiz.test",
        backoff_seconds=0.0,
        transport=httpx.MockTransport(handler),
    )
    orders = await client.list_work_orders("t_acme")
    assert calls == 2
    assert len(orders) == 1
    assert orders[0].scheduled_date == date(2026, 12, 15)


def test_change_create_revise_stale_and_post_execution_refusal(
    api_client: TestClient, api_app: FastAPI
) -> None:
    ravi = login_headers(api_client, "u_worker_ravi")
    created = api_client.post(
        "/api/v1/changes",
        headers=ravi,
        json={"job_id": "WO-1001", "slots": _demo_slots(qty=3)},
    )
    assert created.status_code == 201
    data = created.json()["data"]
    change_id = data["change"]["change_id"]
    assert data["change"]["state"] == "draft"
    assert data["change"]["current_revision"] == 1
    assert data["change"]["agreement_version"] == 2

    # Revise qty 3 -> 4
    revised = api_client.post(
        f"/api/v1/changes/{change_id}/revisions",
        headers=ravi,
        json={
            "base_revision": 1,
            "slots": _demo_slots(qty=4),
            "reason": "correction",
        },
    )
    assert revised.status_code == 201
    assert revised.json()["data"]["change"]["current_revision"] == 2
    assert len(revised.json()["data"]["revisions"]) == 2

    # Audit includes changed slot names
    audits = api_app.state.container.audit_events.list("t_acme")
    rev_events = [
        e for e in audits if e.event_type == "change.revised" and e.change_id == change_id
    ]
    assert len(rev_events) == 1
    assert rev_events[0].details["changed_slots"] == ["items"]

    # Stale base revision -> 409
    stale = api_client.post(
        f"/api/v1/changes/{change_id}/revisions",
        headers=ravi,
        json={"base_revision": 1, "slots": _demo_slots(qty=5), "reason": "correction"},
    )
    assert stale.status_code == 409
    assert stale.json()["status"] == "stale_version"

    # Cross-tenant get -> 404
    glx = login_headers(api_client, "u_glx_worker")
    assert api_client.get(f"/api/v1/changes/{change_id}", headers=glx).status_code == 404

    # Revise from executing refused -> 422
    repo = api_app.state.container.changes
    stored = repo.get("t_acme", change_id)
    assert stored is not None
    repo.update(
        "t_acme",
        stored.model_copy(update={"state": ChangeState.EXECUTING}),
        expected_version=stored.version,
    )
    refused = api_client.post(
        f"/api/v1/changes/{change_id}/revisions",
        headers=ravi,
        json={"base_revision": 2, "slots": _demo_slots(qty=5), "reason": "correction"},
    )
    assert refused.status_code == 422
    assert refused.json()["status"] == "invalid_input"


def test_change_slot_validation_and_unknown_rate_issue(api_client: TestClient) -> None:
    ravi = login_headers(api_client, "u_worker_ravi")

    # Past date rejected
    past = api_client.post(
        "/api/v1/changes",
        headers=ravi,
        json={"job_id": "WO-1001", "slots": _demo_slots(qty=2, requested="2026-12-06")},
    )
    assert past.status_code == 422

    # Quantity 0 rejected
    zero_qty = api_client.post(
        "/api/v1/changes",
        headers=ravi,
        json={"job_id": "WO-1001", "slots": _demo_slots(qty=0)},
    )
    assert zero_qty.status_code == 422

    # Unknown rate code allowed but flagged as issue
    unknown_slots = {
        "change_type": {"value": "addition", "status": "proposed", "source": "manual"},
        "items": {
            "value": [
                {
                    "rate_code": "solar_panel_wash",
                    "description": "Solar panel wash",
                    "quantity": {"value": 1, "unit": "visit"},
                    "asset_ids": [],
                }
            ],
            "status": "proposed",
            "source": "manual",
        },
    }
    created = api_client.post(
        "/api/v1/changes",
        headers=ravi,
        json={"job_id": "WO-1001", "slots": unknown_slots},
    )
    assert created.status_code == 201
    issues = created.json()["data"]["current_issues"]
    assert any(issue["code"] == "unknown_rate_code" for issue in issues)
