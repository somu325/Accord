from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request

from ..domain.models import Role, User
from ..errors import PermissionDeniedError
from ..services.audit_service import AuditActor, AuditService
from .jwt import TokenError, verify_token
from .permissions import Permission, has_permission


@dataclass(frozen=True)
class CurrentUser:
    user: User

    @property
    def user_id(self) -> str:
        return self.user.user_id

    @property
    def tenant_id(self) -> str:
        return self.user.tenant_id

    @property
    def roles(self) -> tuple[Role, ...]:
        return tuple(self.user.roles)

    @property
    def primary_role(self) -> Role:
        return self.user.roles[0]

    def has_role(self, role: Role) -> bool:
        return role in self.user.roles

    def audit_actor(self) -> AuditActor:
        return AuditActor(
            tenant_id=self.user.tenant_id,
            actor_id=self.user.user_id,
            role=self.primary_role,
        )


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="Authentication required",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(request: Request) -> CurrentUser:
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        raise _unauthorized()
    scheme, _, token = auth_header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise _unauthorized()

    settings = request.app.state.settings
    container = request.app.state.container
    clock = request.app.state.clock
    try:
        claims = verify_token(token.strip(), settings.jwt_secret.get_secret_value(), clock)
    except TokenError as exc:
        raise _unauthorized() from exc

    user = container.users.get(claims.tenant_id, claims.sub)
    if user is None or not user.active or not user.roles:
        raise _unauthorized()
    if user.tenant_id != claims.tenant_id:
        raise _unauthorized()
    return CurrentUser(user=user)


def require(permission: Permission) -> Callable[..., CurrentUser]:
    def dependency(
        request: Request,
        current_user: CurrentUser = Depends(get_current_user),  # noqa: B008
    ) -> CurrentUser:
        if not has_permission(current_user.roles, permission):
            audit: AuditService = request.app.state.audit
            audit.record(
                current_user.audit_actor(),
                "access.denied",
                details={
                    "permission": permission.value,
                    "method": request.method,
                    "path": request.url.path,
                },
            )
            raise PermissionDeniedError(
                f"Missing permission {permission.value}",
                code="PERMISSION_DENIED",
                user_message="You do not have permission to perform this action.",
                next_action="Sign in with an authorized role.",
            )
        return current_user

    return dependency
