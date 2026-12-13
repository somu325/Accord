from datetime import timedelta

import jwt
from conftest import MutableClock, login_headers
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from accord_api.adapters.mockbiz_client import FakeMockbizClient
from accord_api.auth.jwt import JWT_ALGORITHM
from accord_api.config import Settings
from accord_api.main import create_app


def test_dev_users_and_me_roundtrip(api_client: TestClient) -> None:
    users_resp = api_client.get("/api/v1/auth/dev-users")
    assert users_resp.status_code == 200
    body = users_resp.json()
    assert body["status"] == "success"
    assert body["correlation_id"]
    tenant_ids = [group["tenant"]["tenant_id"] for group in body["data"]["tenants"]]
    assert tenant_ids == ["t_acme", "t_globex"]

    headers = login_headers(api_client, "u_worker_ravi")
    me_resp = api_client.get("/api/v1/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["data"]["user_id"] == "u_worker_ravi"
    assert me_resp.json()["data"]["tenant_id"] == "t_acme"


def test_missing_forged_expired_and_inactive_tokens_rejected(
    api_client: TestClient,
    api_app: FastAPI,
    mutable_clock: MutableClock,
) -> None:
    missing = api_client.get("/api/v1/me")
    assert missing.status_code == 401
    assert missing.headers["WWW-Authenticate"] == "Bearer"
    assert missing.json()["status"] == "denied"

    forged = jwt.encode(
        {
            "sub": "u_worker_ravi",
            "tenant_id": "t_acme",
            "roles": ["worker"],
            "iat": int(mutable_clock.now().timestamp()),
            "exp": int((mutable_clock.now() + timedelta(hours=1)).timestamp()),
            "iss": "accord-dev",
        },
        "wrong-secret-key-that-is-at-least-32-bytes",
        algorithm=JWT_ALGORITHM,
    )
    assert (
        api_client.get("/api/v1/me", headers={"Authorization": f"Bearer {forged}"}).status_code
        == 401
    )

    headers = login_headers(api_client, "u_worker_ravi")
    mutable_clock.set(mutable_clock.now() + timedelta(hours=9))
    expired = api_client.get("/api/v1/me", headers=headers)
    assert expired.status_code == 401

    mutable_clock.set(mutable_clock.now() - timedelta(hours=9))
    container = api_app.state.container
    user = container.users.get("t_acme", "u_worker_ravi")
    assert user is not None
    container.users.update("t_acme", user.model_copy(update={"active": False}), expected_version=1)
    inactive = api_client.get("/api/v1/me", headers=headers)
    assert inactive.status_code == 401


def test_wrong_role_denied_and_audited(api_client: TestClient, api_app: FastAPI) -> None:
    headers = login_headers(api_client, "u_cust_sunrise")
    resp = api_client.post(
        "/api/v1/changes",
        headers=headers,
        json={
            "job_id": "WO-1001",
            "slots": {
                "change_type": {"value": "addition", "status": "proposed", "source": "manual"}
            },
        },
    )
    assert resp.status_code == 403
    assert resp.json()["status"] == "denied"

    events = api_app.state.container.audit_events.list("t_acme")
    assert any(e.event_type == "access.denied" and e.actor_id == "u_cust_sunrise" for e in events)


def test_dev_auth_disabled_in_prod() -> None:
    prod_app = create_app(
        Settings(accord_env="prod", storage_backend="memory", seed_on_startup=False),
        mockbiz=FakeMockbizClient(),
    )
    with TestClient(prod_app) as client:
        assert client.get("/api/v1/auth/dev-users").status_code == 404
        assert (
            client.post("/api/v1/auth/dev-login", json={"user_id": "u_worker_ravi"}).status_code
            == 404
        )


def test_sign_in_by_work_email_gives_the_roles_on_record(api_client: TestClient) -> None:
    resp = api_client.post("/api/v1/auth/dev-login", json={"email": "  Ibrahim@GMAIL.com "})
    assert resp.status_code == 200
    user = resp.json()["data"]["user"]
    assert user["user_id"] == "u_appr_meera"
    assert user["roles"] == ["approver", "specialist"]

    unknown = api_client.post("/api/v1/auth/dev-login", json={"email": "nobody.accord@gmail.com"})
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "ACCOUNT_NOT_FOUND"
    assert unknown.json()["error"]["message"] == "We couldn't find an account with that email."

    both = api_client.post(
        "/api/v1/auth/dev-login", json={"email": "yogesh@gmail.com", "user_id": "u_admin"}
    )
    assert both.status_code == 422
    assert api_client.post("/api/v1/auth/dev-login", json={}).status_code == 422


def test_cross_tenant_isolation_returns_404(api_client: TestClient) -> None:
    glx_headers = login_headers(api_client, "u_glx_worker")
    assert api_client.get("/api/v1/agreements/AGR-001", headers=glx_headers).status_code == 404
    assert api_client.get("/api/v1/jobs/WO-1001", headers=glx_headers).status_code == 404


def test_no_authenticated_request_model_accepts_identity_fields(api_app: FastAPI) -> None:
    forbidden = {"tenant_id", "user_id", "role", "roles"}
    for route in api_app.routes:
        if not isinstance(route, APIRoute):
            continue
        if route.path.startswith("/api/v1/auth/"):
            continue
        body_field = route.dependant.body_params[0] if route.dependant.body_params else None
        if body_field is None:
            continue
        model_type = body_field.field_info.annotation
        fields = getattr(model_type, "model_fields", None)
        if fields:
            overlap = forbidden.intersection(fields.keys())
            assert not overlap, f"Route {route.path} exposes forbidden identity fields: {overlap}"
