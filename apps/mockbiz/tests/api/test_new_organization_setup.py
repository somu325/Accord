from fastapi.testclient import TestClient

from mockbiz.config import Settings
from mockbiz.main import create_app

H = {"X-Internal-Caller": "accord-api"}
NEW = "t_neworg"


def _client() -> TestClient:
    return TestClient(create_app(Settings(accord_env="test", storage_backend="memory")))


def test_a_new_organization_gets_stock_a_calendar_and_a_job() -> None:
    with _client() as client:
        stock = client.post(
            "/inventory/items",
            json={
                "tenant_id": NEW,
                "items": [{"item_id": "ref-r410a", "available": 12000, "unit": "g"}],
            },
            headers=H,
        )
        assert stock.json() == {"created": 1}
        again = client.post(
            "/inventory/items",
            json={
                "tenant_id": NEW,
                "items": [{"item_id": "ref-r410a", "available": 5, "unit": "g"}],
            },
            headers=H,
        )
        # Restocking never overwrites a live count.
        assert again.json() == {"created": 0}
        inv = client.get("/inventory", params={"tenant_id": NEW}, headers=H).json()
        assert [(i["item_id"], i["available"]) for i in inv] == [("ref-r410a", 12000)]

        slots = client.post(
            "/schedule/slots",
            json={"tenant_id": NEW, "user_id": "u_tech", "dates": ["2026-12-15", "2026-12-16"]},
            headers=H,
        )
        assert slots.json() == {"created": 2}
        assert client.post(
            "/schedule/slots",
            json={"tenant_id": NEW, "user_id": "u_tech", "dates": ["2026-12-16"]},
            headers=H,
        ).json() == {"created": 0}
        listed = client.get(
            "/schedule/slots", params={"tenant_id": NEW, "user_id": "u_tech"}, headers=H
        ).json()
        assert [s["slot_id"] for s in listed] == ["u_tech:2026-12-15", "u_tech:2026-12-16"]
        assert listed[0]["starts_at"] == "2026-12-15T04:30:00Z"

        job = {
            "tenant_id": NEW,
            "job_id": "WO-1001",
            "agreement_id": "AGR-001",
            "asset_ids": ["AC-01"],
            "scheduled_date": "2026-12-15",
            "assigned_user_id": "u_tech",
        }
        created = client.post("/work-orders", json=job, headers=H)
        assert created.status_code == 201
        assert created.json()["status"] == "scheduled"
        assert created.json()["version"] == 1
        dup = client.post("/work-orders", json=job, headers=H)
        assert dup.status_code == 409
        assert dup.json()["error"]["code"] == "ALREADY_EXISTS"

        # The demo company's WO-1001 is a different record.
        acme = client.get("/work-orders/WO-1001", params={"tenant_id": "t_acme"}, headers=H)
        assert acme.json()["assigned_user_id"] == "u_worker_ravi"


def test_setup_endpoints_need_the_internal_caller() -> None:
    with _client() as client:
        for path in ("/work-orders", "/schedule/slots", "/inventory/items"):
            assert client.post(path, json={}).status_code == 403
