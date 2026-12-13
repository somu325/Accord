from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, model_validator

from ...auth import issue_token
from ...container import DIRECTORY_TENANT, Container
from ...domain.models import Tenant, User
from ...errors import NotFoundError
from ...off_loop import off_loop
from ...seed import data as seed_data
from ...seed import normalize_email
from ...services.org_service import NewOrganization, OrgService
from .responses import ApiResponse, ok

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class DevLoginRequest(BaseModel):
    """Sign in by work email (the app) or by user id (tests and scripts): exactly one."""

    model_config = ConfigDict(extra="forbid")

    user_id: str | None = None
    email: str | None = None

    @model_validator(mode="after")
    def _one_identifier(self) -> "DevLoginRequest":
        if (self.user_id is None) == (self.email is None):
            raise ValueError("Give either user_id or email")
        return self


class DevLoginPayload(BaseModel):
    token: str
    user: User


class OrganizationCreated(BaseModel):
    token: str
    user: User
    organization: Tenant


class DevTenantUsers(BaseModel):
    tenant: Tenant
    users: list[User]


class DevUsersPayload(BaseModel):
    tenants: list[DevTenantUsers]


def _known_tenant_ids() -> tuple[str, ...]:
    return tuple(tenant.tenant_id for tenant in seed_data.tenants())


@router.get(
    "/dev-users",
    operation_id="list_dev_users",
    response_model=ApiResponse[DevUsersPayload],
)
def list_dev_users(request: Request) -> JSONResponse:
    settings = request.app.state.settings
    if not settings.dev_login_enabled:
        raise NotFoundError("Dev login disabled in production")

    container = request.app.state.container
    groups: list[DevTenantUsers] = []
    for tenant_id in _known_tenant_ids():
        tenant = container.tenant_profiles.get(tenant_id, tenant_id)
        if tenant is None or not tenant.active:
            continue
        users = sorted(
            (u for u in container.users.list(tenant_id) if u.active),
            key=lambda u: u.user_id,
        )
        groups.append(DevTenantUsers(tenant=tenant, users=users))
    return ok(DevUsersPayload(tenants=groups))


@router.post(
    "/dev-login",
    operation_id="dev_login",
    response_model=ApiResponse[DevLoginPayload],
)
def dev_login(payload: DevLoginRequest, request: Request) -> JSONResponse:
    settings = request.app.state.settings
    if not settings.dev_login_enabled:
        raise NotFoundError("Dev login disabled in production")

    container: Container = request.app.state.container
    clock = request.app.state.clock
    matched: User | None = None
    if payload.email is not None:
        matched = _user_by_email(container, normalize_email(payload.email))
    else:
        for tenant_id in _known_tenant_ids():
            candidate = container.users.get(tenant_id, payload.user_id or "")
            if candidate is not None and candidate.active:
                matched = candidate
                break
    if matched is None:
        if payload.email is not None:
            raise NotFoundError(
                "No account uses that email",
                code="ACCOUNT_NOT_FOUND",
                user_message="We couldn't find an account with that email.",
                next_action="Check the spelling, or ask your administrator to add you.",
            )
        raise NotFoundError(f"Unknown dev user {payload.user_id}")

    token = issue_token(matched, settings.jwt_secret.get_secret_value(), clock)
    return ok(DevLoginPayload(token=token, user=matched))


def _user_by_email(container: Container, email: str) -> User | None:
    """The active person who signs in with this email, in whichever organization."""
    if not email or "/" in email:
        return None
    ref = container.accounts.get(DIRECTORY_TENANT, email)
    if ref is not None:
        user = container.users.get(ref.organization_id, ref.user_id)
        return user if user is not None and user.active else None
    # Demo data written before the directory existed.
    for tenant_id in _known_tenant_ids():
        for candidate in container.users.list(tenant_id):
            if candidate.active and candidate.email and normalize_email(candidate.email) == email:
                return candidate
    return None


@router.post(
    "/organizations",
    operation_id="create_organization",
    response_model=ApiResponse[OrganizationCreated],
)
async def create_organization(payload: NewOrganization, request: Request) -> JSONResponse:
    """Anyone can start an organization and becomes its admin (same gate as email sign-in)."""
    settings = request.app.state.settings
    if not settings.dev_login_enabled:
        raise NotFoundError("Sign-up disabled in production")
    service: OrgService = request.app.state.org_service
    admin = await off_loop(service.create_organization(payload))
    organization = request.app.state.container.tenant_profiles.get(admin.tenant_id, admin.tenant_id)
    token = issue_token(admin, settings.jwt_secret.get_secret_value(), request.app.state.clock)
    return ok(OrganizationCreated(token=token, user=admin, organization=organization), status=201)
