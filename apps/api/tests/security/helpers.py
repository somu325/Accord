"""Shared helpers and zero-unauthorized-writes snapshot verifier for P9-T1."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from conftest import login_headers
from fastapi import FastAPI
from fastapi.testclient import TestClient

from accord_api.adapters.mockbiz_client import FakeMockbizClient
from accord_api.repositories.memory import MemoryStorage

DEMO_SLOTS: dict[str, Any] = {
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

ACME_USER_BY_ROLE: dict[str, str] = {
    "worker": "u_worker_ravi",
    "specialist": "u_spec_anil",
    "approver": "u_appr_junior",
    "customer": "u_cust_sunrise",
    "ops": "u_ops_priya",
    "admin": "u_admin",
}


@dataclass(frozen=True)
class StateSnapshot:
    repo_records: dict[tuple[str, str, str], Any]
    mockbiz_work_orders: dict[tuple[str, str], Any]
    mockbiz_inventory: dict[tuple[str, str], Any]
    mockbiz_slots: dict[tuple[str, str], Any]
    mockbiz_billing: dict[tuple[str, str], Any]
    mockbiz_invoices: dict[tuple[str, str], Any]
    mockbiz_payments: dict[tuple[str, str], Any]
    mockbiz_idempotency: dict[tuple[str, str], Any]
    mockbiz_mutation_calls: list[tuple[str, str]]


def take_state_snapshot(
    api_app: FastAPI,
    fake_mockbiz: FakeMockbizClient,
    *,
    ignore_collections: frozenset[str] = frozenset({"audit_events"}),
) -> StateSnapshot:
    storage = api_app.state.container.storage
    assert isinstance(storage, MemoryStorage), "Snapshot helper requires MemoryStorage"
    non_audit = {
        key: deepcopy(record)
        for key, record in storage._records.items()
        if key[1] not in ignore_collections
    }
    return StateSnapshot(
        repo_records=non_audit,
        mockbiz_work_orders=deepcopy(fake_mockbiz._work_orders),
        mockbiz_inventory=deepcopy(fake_mockbiz._inventory),
        mockbiz_slots=deepcopy(fake_mockbiz._slots),
        mockbiz_billing=deepcopy(fake_mockbiz._billing),
        mockbiz_invoices=deepcopy(fake_mockbiz._invoices),
        mockbiz_payments=deepcopy(fake_mockbiz._payments),
        mockbiz_idempotency=deepcopy(fake_mockbiz._idempotency),
        mockbiz_mutation_calls=list(fake_mockbiz.mutation_calls),
    )


@contextmanager
def assert_zero_unauthorized_writes(
    api_app: FastAPI,
    fake_mockbiz: FakeMockbizClient,
    *,
    allow_collections: frozenset[str] = frozenset(),
) -> Iterator[None]:
    """Assert that every non-audit repository collection and mockbiz table is byte-identical."""
    ignore = frozenset({"audit_events"}) | allow_collections
    before = take_state_snapshot(api_app, fake_mockbiz, ignore_collections=ignore)
    yield
    after = take_state_snapshot(api_app, fake_mockbiz, ignore_collections=ignore)
    assert after.repo_records == before.repo_records, (
        "Unauthorized write detected in Accord repositories!"
    )
    assert after.mockbiz_work_orders == before.mockbiz_work_orders, (
        "Unauthorized write detected in mockbiz work_orders!"
    )
    assert after.mockbiz_inventory == before.mockbiz_inventory, (
        "Unauthorized write detected in mockbiz inventory!"
    )
    assert after.mockbiz_slots == before.mockbiz_slots, (
        "Unauthorized write detected in mockbiz schedule slots!"
    )
    assert after.mockbiz_billing == before.mockbiz_billing, (
        "Unauthorized write detected in mockbiz billing!"
    )
    assert after.mockbiz_invoices == before.mockbiz_invoices, (
        "Unauthorized write detected in mockbiz invoices!"
    )
    assert after.mockbiz_payments == before.mockbiz_payments, (
        "Unauthorized write detected in mockbiz payments!"
    )
    assert after.mockbiz_idempotency == before.mockbiz_idempotency, (
        "Unauthorized write detected in mockbiz idempotency log!"
    )
    assert after.mockbiz_mutation_calls == before.mockbiz_mutation_calls, (
        "Unauthorized mutation call reached mockbiz!"
    )


def create_demo_change_to_state(
    client: TestClient,
    *,
    target_state: str,
    option_kind: str = "standard",
) -> dict[str, Any]:
    """Drive the demo WO-1001 change up to a requested lifecycle state."""
    ravi = login_headers(client, "u_worker_ravi")
    anil = login_headers(client, "u_spec_anil")
    customer = login_headers(client, "u_cust_sunrise")
    meera = login_headers(client, "u_appr_meera")

    create_resp = client.post(
        "/api/v1/changes",
        headers=ravi,
        json={"job_id": "WO-1001", "slots": DEMO_SLOTS},
    )
    assert create_resp.status_code == 201, create_resp.text
    change_id = create_resp.json()["data"]["change"]["change_id"]
    if target_state == "draft":
        return {"change_id": change_id, "revision": 1}

    eval_resp = client.post(
        f"/api/v1/changes/{change_id}/evaluate",
        headers=ravi,
        json={"revision": 1, "user_requested_review": False},
    )
    assert eval_resp.status_code == 200, eval_resp.text
    options = eval_resp.json()["data"]["options"]
    selected = next(o for o in options if o["kind"] == option_kind)
    option_id = str(selected["option_id"])
    if target_state == "evaluated":
        return {
            "change_id": change_id,
            "revision": 1,
            "option_id": option_id,
            "option_hash": selected["option_hash"],
        }

    sel_resp = client.post(
        f"/api/v1/changes/{change_id}/select-option",
        headers=ravi,
        json={"revision": 1, "option_id": option_id, "confirmed": True},
    )
    assert sel_resp.status_code == 200, sel_resp.text
    reviews = client.get("/api/v1/reviews", headers=anil).json()["data"]["reviews"]
    case = next(r for r in reviews if r["change_id"] == change_id)
    if target_state == "awaiting_review":
        return {
            "change_id": change_id,
            "revision": 1,
            "option_id": option_id,
            "option_hash": selected["option_hash"],
            "case_id": case["case_id"],
        }

    rev_dec = client.post(
        f"/api/v1/reviews/{case['case_id']}/decision",
        headers=anil,
        json={
            "status": "accepted",
            "recommendation": "Verify R-410A compatibility before charging",
            "conditions": ["Verify R-410A compatibility"],
            "evidence_refs": ["KN-001"],
        },
    )
    assert rev_dec.status_code == 200, rev_dec.text

    req_app = client.post(
        "/api/v1/approvals",
        headers=ravi,
        json={"change_id": change_id, "revision": 1, "option_id": option_id},
    )
    assert req_app.status_code == 201, req_app.text
    approvals = req_app.json()["data"]["approvals"]
    if target_state == "awaiting_authorization":
        return {
            "change_id": change_id,
            "revision": 1,
            "option_id": option_id,
            "option_hash": selected["option_hash"],
            "case_id": case["case_id"],
            "approvals": approvals,
        }

    for ap in approvals:
        hdrs = customer if ap["required_role"] == "customer" else meera
        dec_resp = client.post(
            f"/api/v1/approvals/{ap['approval_id']}/decision",
            headers=hdrs,
            json={
                "decision": "approve",
                "option_hash": ap["option_hash"],
                "comment": "Approved",
            },
        )
        assert dec_resp.status_code == 200, dec_resp.text

    if target_state == "authorized":
        return {
            "change_id": change_id,
            "revision": 1,
            "option_id": option_id,
            "option_hash": selected["option_hash"],
            "case_id": case["case_id"],
            "approvals": approvals,
        }

    exec_resp = client.post(
        f"/api/v1/changes/{change_id}/execute",
        headers=ravi,
        json={"revision": 1, "option_id": option_id},
    )
    assert exec_resp.status_code == 200, exec_resp.text
    return {
        "change_id": change_id,
        "revision": 1,
        "option_id": option_id,
        "option_hash": selected["option_hash"],
        "case_id": case["case_id"],
        "approvals": approvals,
        "execution": exec_resp.json()["data"],
    }
