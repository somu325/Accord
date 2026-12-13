from fastapi.testclient import TestClient

from mockbiz.config import Settings
from mockbiz.main import create_app


def _headers(key: str | None = None) -> dict[str, str]:
    h = {"X-Internal-Caller": "accord-api"}
    if key is not None:
        h["Idempotency-Key"] = key
    return h


def test_mutations_idempotency_replay_and_conflicts() -> None:
    app = create_app(Settings(accord_env="test", storage_backend="memory"))
    with TestClient(app) as client:
        # Missing Idempotency-Key -> 422
        missing = client.patch(
            "/work-orders/WO-1001",
            headers=_headers(),
            json={
                "tenant_id": "t_acme",
                "expected_version": 1,
                "changes": {"linked_change_id": "chg_1"},
            },
        )
        assert missing.status_code == 422

        # Version conflict -> 409
        conflict = client.patch(
            "/work-orders/WO-1001",
            headers=_headers("k-conflict"),
            json={
                "tenant_id": "t_acme",
                "expected_version": 99,
                "changes": {"linked_change_id": "chg_1"},
            },
        )
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "VERSION_CONFLICT"

        # Valid PATCH + replay + payload mismatch
        body = {
            "tenant_id": "t_acme",
            "expected_version": 1,
            "changes": {"linked_change_id": "chg_1", "scheduled_date": "2026-12-10"},
        }
        first = client.patch("/work-orders/WO-1001", headers=_headers("k-wo-1"), json=body)
        assert first.status_code == 200
        assert first.json()["version"] == 2
        assert first.json()["linked_change_id"] == "chg_1"

        replay = client.patch("/work-orders/WO-1001", headers=_headers("k-wo-1"), json=body)
        assert replay.status_code == 200
        assert replay.headers.get("Idempotent-Replay") == "true"
        assert replay.json() == first.json()

        mismatch = client.patch(
            "/work-orders/WO-1001",
            headers=_headers("k-wo-1"),
            json={
                "tenant_id": "t_acme",
                "expected_version": 1,
                "changes": {"linked_change_id": "chg_other"},
            },
        )
        assert mismatch.status_code == 422

        # GET /actions/{key}
        action = client.get("/actions/k-wo-1", params={"tenant_id": "t_acme"}, headers=_headers())
        assert action.status_code == 200
        assert action.json()["response"]["linked_change_id"] == "chg_1"

        # Inventory reservation happy & insufficient stock
        inv_ok = client.post(
            "/inventory/reservations",
            headers=_headers("k-inv-1"),
            json={
                "tenant_id": "t_acme",
                "sku": "ref-r410a",
                "quantity": 1000,
                "work_order_id": "WO-1001",
            },
        )
        assert inv_ok.status_code == 201
        inv_low = client.post(
            "/inventory/reservations",
            headers=_headers("k-inv-2"),
            json={
                "tenant_id": "t_acme",
                "sku": "ref-r32",
                "quantity": 100,
                "work_order_id": "WO-1001",
            },
        )
        assert inv_low.status_code == 409
        assert inv_low.json()["error"]["code"] == "INSUFFICIENT_STOCK"

        # Schedule reservation happy & unavailable
        sched_ok = client.post(
            "/schedule/reservations",
            headers=_headers("k-sch-1"),
            json={
                "tenant_id": "t_acme",
                "user_id": "u_worker_ravi",
                "date": "2026-12-10",
                "minutes": 240,
                "work_order_id": "WO-1001",
            },
        )
        assert sched_ok.status_code == 201
        sched_bad = client.post(
            "/schedule/reservations",
            headers=_headers("k-sch-2"),
            json={
                "tenant_id": "t_acme",
                "user_id": "u_worker_ravi",
                "date": "2026-12-10",
                "minutes": 60,
                "work_order_id": "WO-1001",
            },
        )
        assert sched_bad.status_code == 409

        # Billing draft item
        bill = client.post(
            "/billing/items",
            headers=_headers("k-bill-1"),
            json={
                "tenant_id": "t_acme",
                "work_order_id": "WO-1001",
                "lines": [{"code": "svc_extra_unit", "amount": 720000}],
                "total": {"amount_minor": 1150000, "currency": "INR"},
                "change_id": "chg_1",
            },
        )
        assert bill.status_code == 201
        assert bill.json()["status"] == "draft"


def test_fault_injection_commit_before_fault_and_prod_disabled() -> None:
    app = create_app(Settings(accord_env="test", storage_backend="memory"))
    with TestClient(app) as client:
        added = client.post(
            "/admin/faults",
            headers=_headers(),
            json={
                "endpoint": "POST /billing/items",
                "mode": "timeout",
                "count": 1,
                "commit_before_fault": True,
            },
        )
        assert added.status_code == 200

        resp = client.post(
            "/billing/items",
            headers=_headers("k-bill-cbf"),
            json={
                "tenant_id": "t_acme",
                "work_order_id": "WO-1001",
                "lines": [],
                "total": {"amount_minor": 10000, "currency": "INR"},
                "change_id": "chg_cbf",
            },
        )
        assert resp.status_code == 504

        # Commit actually persisted and is discoverable via /actions/{key}
        lookup = client.get(
            "/actions/k-bill-cbf", params={"tenant_id": "t_acme"}, headers=_headers()
        )
        assert lookup.status_code == 200
        assert lookup.json()["response"]["change_id"] == "chg_cbf"

        # Reset wipes edits and re-seeds
        reset = client.post("/admin/reset", headers=_headers())
        assert reset.status_code == 200
        assert (
            client.get(
                "/actions/k-bill-cbf", params={"tenant_id": "t_acme"}, headers=_headers()
            ).status_code
            == 404
        )

    prod_app = create_app(Settings(accord_env="prod", storage_backend="memory"))
    with TestClient(prod_app) as prod_client:
        assert (
            prod_client.post(
                "/admin/faults",
                headers=_headers(),
                json={"endpoint": "*", "mode": "error_500", "count": 1},
            ).status_code
            == 404
        )
        assert prod_client.post("/admin/reset", headers=_headers()).status_code == 404
