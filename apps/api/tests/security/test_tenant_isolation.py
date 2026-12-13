"""P9-T1: Bidirectional cross-tenant isolation across every resource type."""

from __future__ import annotations

from conftest import login_headers
from fastapi import FastAPI
from fastapi.testclient import TestClient

from accord_api.adapters.mockbiz_client import FakeMockbizClient
from security.helpers import (
    DEMO_SLOTS,
    assert_zero_unauthorized_writes,
    create_demo_change_to_state,
)


def test_globex_cannot_read_or_mutate_any_acme_resource(
    api_app: FastAPI, api_client: TestClient, fake_mockbiz: FakeMockbizClient
) -> None:
    ctx = create_demo_change_to_state(api_client, target_state="awaiting_authorization")
    change_id = ctx["change_id"]
    case_id = ctx["case_id"]
    approval_id = ctx["approvals"][0]["approval_id"]
    option_hash = ctx["approvals"][0]["option_hash"]

    glx_worker = login_headers(api_client, "u_glx_worker")
    glx_approver = login_headers(api_client, "u_glx_approver")

    with assert_zero_unauthorized_writes(api_app, fake_mockbiz):
        # Reads: lists must never contain Acme records
        assert all(
            a["agreement_id"] != "AGR-001"
            for a in api_client.get("/api/v1/agreements", headers=glx_worker).json()["data"][
                "agreements"
            ]
        )
        assert all(
            j["job"]["job_id"] != "WO-1001"
            for j in api_client.get("/api/v1/jobs", headers=glx_worker).json()["data"]["jobs"]
        )
        assert all(
            c["change_id"] != change_id
            for c in api_client.get("/api/v1/changes", headers=glx_worker).json()["data"]["changes"]
        )
        assert all(
            a["approval_id"] != approval_id
            for a in api_client.get("/api/v1/approvals", headers=glx_approver).json()["data"][
                "approvals"
            ]
        )

        # Direct ID lookups -> 404 (never leak existence)
        for method, path, hdrs, body in [
            ("GET", "/api/v1/agreements/AGR-001", glx_worker, None),
            ("GET", "/api/v1/jobs/WO-1001", glx_worker, None),
            ("GET", f"/api/v1/changes/{change_id}", glx_worker, None),
            ("GET", f"/api/v1/changes/{change_id}/timeline", glx_worker, None),
            ("GET", f"/api/v1/approvals/{approval_id}", glx_approver, None),
            # Mutating attempts across tenant boundary
            (
                "POST",
                "/api/v1/changes",
                glx_worker,
                {"job_id": "WO-1001", "slots": DEMO_SLOTS},
            ),
            (
                "POST",
                f"/api/v1/changes/{change_id}/revisions",
                glx_worker,
                {"base_revision": 1, "slots": DEMO_SLOTS, "reason": "correction"},
            ),
            (
                "POST",
                f"/api/v1/changes/{change_id}/evaluate",
                glx_worker,
                {"revision": 1, "user_requested_review": False},
            ),
            (
                "POST",
                f"/api/v1/changes/{change_id}/select-option",
                glx_worker,
                {"revision": 1, "option_id": "opt_standard", "confirmed": True},
            ),
            (
                "POST",
                f"/api/v1/changes/{change_id}/execute",
                glx_worker,
                {"revision": 1, "option_id": ctx["option_id"]},
            ),
            (
                "POST",
                f"/api/v1/changes/{change_id}/amend",
                glx_worker,
                {"slots": DEMO_SLOTS},
            ),
            (
                "POST",
                "/api/v1/reviews",
                glx_worker,
                {
                    "change_id": change_id,
                    "revision": 1,
                    "topic": "hvac.refrigerant",
                    "question": "Check refrigerant",
                },
            ),
            (
                "POST",
                "/api/v1/approvals",
                glx_worker,
                {"change_id": change_id, "revision": 1, "option_id": ctx["option_id"]},
            ),
            (
                "POST",
                f"/api/v1/approvals/{approval_id}/decision",
                glx_approver,
                {"decision": "approve", "option_hash": option_hash},
            ),
            (
                "POST",
                "/api/v1/voice/sessions",
                glx_worker,
                {"job_id": "WO-1001", "consent": True, "language_pref": "en-IN"},
            ),
        ]:
            resp = api_client.request(method, path, headers=hdrs, json=body)
            assert resp.status_code in {403, 404}, (
                f"Cross-tenant {method} {path} unexpectedly returned "
                f"{resp.status_code}: {resp.text}"
            )

        # Specialist review case also unreachable by Globex worker
        resp = api_client.get(f"/api/v1/reviews/{case_id}", headers=glx_worker)
        assert resp.status_code in {403, 404}


def test_acme_cannot_read_or_mutate_globex_resources(
    api_app: FastAPI, api_client: TestClient, fake_mockbiz: FakeMockbizClient
) -> None:
    # Assign WO-GLX-1 to u_glx_worker so Globex can create its own change
    wo_glx = fake_mockbiz._work_orders[("t_globex", "WO-GLX-1")]
    fake_mockbiz._work_orders[("t_globex", "WO-GLX-1")] = wo_glx.model_copy(
        update={"assigned_user_id": "u_glx_worker"}
    )
    glx_worker = login_headers(api_client, "u_glx_worker")
    # Create a change inside Globex tenant first
    glx_create = api_client.post(
        "/api/v1/changes",
        headers=glx_worker,
        json={
            "job_id": "WO-GLX-1",
            "slots": {
                "change_type": {"value": "addition", "status": "proposed", "source": "manual"},
                "items": {
                    "value": [
                        {
                            "rate_code": "glx_service",
                            "description": "Globex inspection",
                            "quantity": {"value": 1, "unit": "unit"},
                            "asset_ids": [],
                        }
                    ],
                    "status": "proposed",
                    "source": "manual",
                },
                "requested_date": {
                    "value": "2026-12-15",
                    "status": "proposed",
                    "source": "manual",
                },
            },
        },
    )
    assert glx_create.status_code == 201, glx_create.text
    glx_change_id = glx_create.json()["data"]["change"]["change_id"]

    acme_worker = login_headers(api_client, "u_worker_ravi")
    acme_ops = login_headers(api_client, "u_ops_priya")
    acme_admin = login_headers(api_client, "u_admin")

    with assert_zero_unauthorized_writes(api_app, fake_mockbiz):
        for hdrs in (acme_worker, acme_ops, acme_admin):
            assert all(
                a["agreement_id"] != "AGR-GLX-001"
                for a in api_client.get("/api/v1/agreements", headers=hdrs).json()["data"][
                    "agreements"
                ]
            )
            assert all(
                j["job"]["job_id"] != "WO-GLX-1"
                for j in api_client.get("/api/v1/jobs", headers=hdrs).json()["data"]["jobs"]
            )
            assert all(
                c["change_id"] != glx_change_id
                for c in api_client.get("/api/v1/changes", headers=hdrs).json()["data"]["changes"]
            )
            assert api_client.get("/api/v1/agreements/AGR-GLX-001", headers=hdrs).status_code == 404
            assert api_client.get("/api/v1/jobs/WO-GLX-1", headers=hdrs).status_code == 404
            assert (
                api_client.get(f"/api/v1/changes/{glx_change_id}", headers=hdrs).status_code == 404
            )

        # Mutating Globex job/change using Acme tokens must fail with zero writes
        for method, path, hdrs, body in [
            ("POST", "/api/v1/changes", acme_worker, {"job_id": "WO-GLX-1", "slots": DEMO_SLOTS}),
            (
                "POST",
                f"/api/v1/changes/{glx_change_id}/evaluate",
                acme_worker,
                {"revision": 1, "user_requested_review": False},
            ),
            (
                "POST",
                f"/api/v1/changes/{glx_change_id}/reconcile",
                acme_ops,
                {},
            ),
            (
                "POST",
                "/api/v1/voice/sessions",
                acme_worker,
                {"job_id": "WO-GLX-1", "consent": True, "language_pref": "en-IN"},
            ),
        ]:
            resp = api_client.request(method, path, headers=hdrs, json=body)
            assert resp.status_code in {403, 404}, (
                f"Acme {method} {path} unexpectedly returned {resp.status_code}: {resp.text}"
            )
