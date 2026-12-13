from fastapi.testclient import TestClient

from mockbiz.config import Settings
from mockbiz.main import create_app


def test_inventory_and_schedule_read_endpoints() -> None:
    app = create_app(Settings(accord_env="test", storage_backend="memory"))
    headers = {"X-Internal-Caller": "accord-api"}
    with TestClient(app) as client:
        inv = client.get("/inventory", params={"tenant_id": "t_acme"}, headers=headers)
        assert inv.status_code == 200
        items = {item["item_id"]: item["available"] for item in inv.json()}
        assert items == {
            "filter-std": 40,
            "ref-r410a": 12_000,
            "ref-r32": 0,
            "socket-6a": 25,
        }

        slots = client.get(
            "/schedule/slots",
            params={"tenant_id": "t_acme", "user_id": "u_worker_ravi"},
            headers=headers,
        )
        assert slots.status_code == 200
        assert len(slots.json()) == 4
        assert all(s["assigned_user_id"] == "u_worker_ravi" for s in slots.json())
