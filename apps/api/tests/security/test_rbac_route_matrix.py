"""P9-T1: Route-table-driven RBAC enforcement across EVERY mutating endpoint."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest
from conftest import login_headers
from fastapi import FastAPI
from fastapi.testclient import TestClient

from accord_api.adapters.mockbiz_client import FakeMockbizClient
from accord_api.auth.permissions import ROLE_PERMISSIONS, Permission
from accord_api.domain.models import Role
from security.helpers import (
    ACME_USER_BY_ROLE,
    DEMO_SLOTS,
    assert_zero_unauthorized_writes,
    create_demo_change_to_state,
)


@dataclass(frozen=True)
class MutatingEndpointSpec:
    method: str
    path_template: str
    permission: Permission
    sample_body: dict[str, Any]


# Complete mapping of every authenticated mutating endpoint in the OpenAPI schema.
# If a new mutating endpoint is added without registering it here, test_route_table_coverage fails.
MUTATING_ENDPOINTS: tuple[MutatingEndpointSpec, ...] = (
    MutatingEndpointSpec(
        "POST",
        "/api/v1/changes",
        Permission.MANAGE_CHANGE,
        {"job_id": "WO-1001", "slots": DEMO_SLOTS},
    ),
    MutatingEndpointSpec(
        "POST",
        "/api/v1/changes/{change_id}/revisions",
        Permission.MANAGE_CHANGE,
        {"base_revision": 1, "slots": DEMO_SLOTS, "reason": "correction"},
    ),
    MutatingEndpointSpec(
        "POST",
        "/api/v1/changes/{change_id}/evaluate",
        Permission.MANAGE_CHANGE,
        {"revision": 1, "user_requested_review": False},
    ),
    MutatingEndpointSpec(
        "POST",
        "/api/v1/changes/{change_id}/select-option",
        Permission.MANAGE_CHANGE,
        {"revision": 1, "option_id": "opt_standard", "confirmed": True},
    ),
    MutatingEndpointSpec(
        "POST",
        "/api/v1/changes/{change_id}/amend",
        Permission.OPS_MANAGE,
        {"slots": DEMO_SLOTS},
    ),
    MutatingEndpointSpec(
        "POST",
        "/api/v1/reviews",
        Permission.REQUEST_REVIEW_APPROVAL,
        {
            "change_id": "{change_id}",
            "revision": 1,
            "topic": "hvac.refrigerant",
            "question": "Check R-22 to R-410A compatibility",
        },
    ),
    MutatingEndpointSpec(
        "POST",
        "/api/v1/reviews/{case_id}/decision",
        Permission.DECIDE_REVIEW,
        {
            "status": "accepted",
            "recommendation": "ok",
            "conditions": [],
            "evidence_refs": [],
        },
    ),
    MutatingEndpointSpec(
        "POST",
        "/api/v1/approvals",
        Permission.REQUEST_REVIEW_APPROVAL,
        {"change_id": "{change_id}", "revision": 1, "option_id": "opt_standard"},
    ),
    MutatingEndpointSpec(
        "POST",
        "/api/v1/approvals/{approval_id}/decision",
        Permission.DECIDE_APPROVAL,
        {"decision": "approve", "option_hash": "deadbeef", "comment": "ok"},
    ),
    MutatingEndpointSpec(
        "POST",
        "/api/v1/changes/{change_id}/execute",
        Permission.EXECUTE_CHANGE,
        {"revision": 1, "option_id": "opt_standard"},
    ),
    MutatingEndpointSpec(
        "POST",
        "/api/v1/changes/{change_id}/resume",
        Permission.RESUME_CHANGE,
        {},
    ),
    MutatingEndpointSpec(
        "POST",
        "/api/v1/changes/{change_id}/reconcile",
        Permission.OPS_MANAGE,
        {},
    ),
    MutatingEndpointSpec(
        "POST",
        "/api/v1/voice/sessions",
        # Everyone may brief by voice; a session on a job needs change rights.
        Permission.MANAGE_CHANGE,
        {"job_id": "WO-1001", "consent": True, "language_pref": "en-IN"},
    ),
    MutatingEndpointSpec(
        "POST",
        "/api/v1/admin/test-reset",
        Permission.ADMIN_RESET,
        {},
    ),
    MutatingEndpointSpec(
        "POST",
        "/api/v1/admin/simulate/complete",
        Permission.OPS_MANAGE,
        {"job_id": "WO-1001", "completed_items": []},
    ),
    MutatingEndpointSpec(
        "POST",
        "/api/v1/admin/simulate/invoice",
        Permission.OPS_MANAGE,
        {
            "work_order_id": "WO-1001",
            "billing_item_ids": [],
            "amount_minor": 970_000,
            "currency": "INR",
        },
    ),
    MutatingEndpointSpec(
        "POST",
        "/api/v1/admin/simulate/payment",
        Permission.OPS_MANAGE,
        {"invoice_id": "inv_fake", "amount_minor": 970_000, "currency": "INR"},
    ),
    MutatingEndpointSpec(
        "POST",
        "/api/v1/org/people",
        Permission.MANAGE_PEOPLE,
        {"display_name": "New Tech", "email": "new.tech@gmail.com", "roles": ["worker"]},
    ),
    MutatingEndpointSpec(
        "PATCH",
        "/api/v1/org/people/{user_id}",
        Permission.MANAGE_PEOPLE,
        {"active": False},
    ),
    MutatingEndpointSpec("POST", "/api/v1/org/sample-team", Permission.MANAGE_PEOPLE, {}),
    MutatingEndpointSpec(
        "POST",
        "/api/v1/org/clients",
        Permission.MANAGE_JOBS,
        {"name": "Lakeview Mall", "plan": "hvac", "covered_units": 4},
    ),
    MutatingEndpointSpec(
        "POST",
        "/api/v1/org/jobs",
        Permission.MANAGE_JOBS,
        {"client_id": "cust_sunrise", "technician_id": "u_worker_ravi", "visit_date": "2026-12-20"},
    ),
)

UNAUTHENTICATED_MUTATING_ALLOWLIST: frozenset[tuple[str, str]] = frozenset(
    {("POST", "/api/v1/auth/dev-login"), ("POST", "/api/v1/auth/organizations")}
)


def _format_body(body: dict[str, Any], ctx: dict[str, str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in body.items():
        if isinstance(v, str) and v.startswith("{") and v.endswith("}"):
            out[k] = ctx[v[1:-1]]
        else:
            out[k] = v
    return out


def test_every_mutating_openapi_route_is_covered_by_security_matrix(api_app: FastAPI) -> None:
    """Fail immediately if a new mutating route is added without an RBAC test spec."""
    schema_paths: dict[str, dict[str, Any]] = api_app.openapi()["paths"]
    discovered: set[tuple[str, str]] = set()
    for path, ops in schema_paths.items():
        for method in ops:
            upper = method.upper()
            if upper in {"POST", "PUT", "PATCH", "DELETE"}:
                discovered.add((upper, path))

    registered = {(spec.method, spec.path_template) for spec in MUTATING_ENDPOINTS}
    uncovered = discovered - registered - UNAUTHENTICATED_MUTATING_ALLOWLIST
    stale = registered - discovered
    assert not uncovered, f"Mutating endpoints missing from RBAC security matrix: {uncovered}"
    assert not stale, f"Stale endpoints in RBAC security matrix: {stale}"


def test_unauthenticated_calls_rejected_on_every_mutating_endpoint(
    api_app: FastAPI, api_client: TestClient, fake_mockbiz: FakeMockbizClient
) -> None:
    ctx = create_demo_change_to_state(api_client, target_state="awaiting_authorization")
    ids = {
        "change_id": ctx["change_id"],
        "case_id": ctx["case_id"],
        "approval_id": ctx["approvals"][0]["approval_id"],
        "user_id": "u_worker_ravi",
    }

    with assert_zero_unauthorized_writes(api_app, fake_mockbiz):
        for spec in MUTATING_ENDPOINTS:
            path = spec.path_template.format(**ids)
            body = _format_body(spec.sample_body, ids)
            resp = api_client.request(spec.method, path, json=body)
            assert resp.status_code == 401, (
                f"Expected 401 for unauthenticated {spec.method} {path}, got {resp.status_code}"
            )


@pytest.mark.parametrize("spec", MUTATING_ENDPOINTS, ids=lambda s: f"{s.method} {s.path_template}")
def test_wrong_roles_denied_with_zero_writes(
    spec: MutatingEndpointSpec,
    api_app: FastAPI,
    api_client: TestClient,
    fake_mockbiz: FakeMockbizClient,
) -> None:
    """Every role lacking the endpoint's required permission gets 403 and causes ZERO writes."""
    ctx = create_demo_change_to_state(api_client, target_state="awaiting_authorization")
    ids = {
        "change_id": ctx["change_id"],
        "case_id": ctx["case_id"],
        "approval_id": ctx["approvals"][0]["approval_id"],
        "user_id": "u_worker_ravi",
    }
    path = spec.path_template.format(**ids)
    body = _format_body(spec.sample_body, ids)

    wrong_roles = [role for role in Role if spec.permission not in ROLE_PERMISSIONS[role]]
    assert wrong_roles, f"No wrong roles found for {spec.permission}"

    headers_by_role = {
        role: login_headers(api_client, ACME_USER_BY_ROLE[role.value]) for role in wrong_roles
    }

    with assert_zero_unauthorized_writes(api_app, fake_mockbiz):
        for role, headers in headers_by_role.items():
            resp = api_client.request(spec.method, path, headers=headers, json=body)
            assert resp.status_code == 403, (
                f"Role {role.value} should be denied 403 on {spec.method} {path}, "
                f"got {resp.status_code}: {resp.text}"
            )
            payload = resp.json()
            assert payload["error"]["code"] == "PERMISSION_DENIED"
