from fastapi.testclient import TestClient

from mockbiz.config import Settings
from mockbiz.main import create_app


def _headers() -> dict[str, str]:
    return {"X-Internal-Caller": "accord-api"}


def test_work_orders_require_internal_caller() -> None:
    app = create_app(Settings(accord_env="test", storage_backend="memory"))
    with TestClient(app) as client:
        resp = client.get("/work-orders", params={"tenant_id": "t_acme"})
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "UNAUTHORIZED_CALLER"


def test_work_orders_list_get_and_tenant_scoping() -> None:
    app = create_app(Settings(accord_env="test", storage_backend="memory"))
    with TestClient(app) as client:
        acme = client.get("/work-orders", params={"tenant_id": "t_acme"}, headers=_headers())
        assert acme.status_code == 200
        assert [wo["job_id"] for wo in acme.json()] == ["WO-1001", "WO-2001"]

        wo = client.get("/work-orders/WO-1001", params={"tenant_id": "t_acme"}, headers=_headers())
        assert wo.status_code == 200
        assert wo.json()["agreement_id"] == "AGR-001"

        cross = client.get(
            "/work-orders/WO-1001", params={"tenant_id": "t_globex"}, headers=_headers()
        )
        assert cross.status_code == 404
        assert cross.json()["error"]["code"] == "NOT_FOUND"
