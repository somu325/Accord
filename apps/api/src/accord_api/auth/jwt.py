from dataclasses import dataclass
from datetime import timedelta

import jwt

from ..domain.clock import Clock
from ..domain.models import Role, User

JWT_ISSUER = "accord-dev"
JWT_ALGORITHM = "HS256"
TOKEN_TTL_HOURS = 8


class TokenError(ValueError):
    """Raised when a bearer token is missing, malformed, forged, or expired."""


@dataclass(frozen=True)
class TokenClaims:
    sub: str
    tenant_id: str
    roles: tuple[Role, ...]
    exp: int
    iat: int
    iss: str


def issue_token(user: User, secret: str, clock: Clock) -> str:
    now = clock.now()
    payload = {
        "sub": user.user_id,
        "tenant_id": user.tenant_id,
        "roles": [role.value for role in user.roles],
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=TOKEN_TTL_HOURS)).timestamp()),
        "iss": JWT_ISSUER,
    }
    return str(jwt.encode(payload, secret, algorithm=JWT_ALGORITHM))


def verify_token(token: str, secret: str, clock: Clock) -> TokenClaims:
    try:
        decoded = jwt.decode(
            token,
            secret,
            algorithms=[JWT_ALGORITHM],
            issuer=JWT_ISSUER,
            options={
                "require": ["sub", "tenant_id", "roles", "exp", "iat", "iss"],
                "verify_exp": False,
                "verify_iat": False,
            },
        )
    except jwt.PyJWTError as exc:
        raise TokenError("Invalid token") from exc

    sub = decoded.get("sub")
    tenant_id = decoded.get("tenant_id")
    raw_roles = decoded.get("roles")
    exp = decoded.get("exp")
    iat = decoded.get("iat")
    iss = decoded.get("iss")
    if (
        not isinstance(sub, str)
        or not isinstance(tenant_id, str)
        or not isinstance(raw_roles, list)
        or not isinstance(exp, int)
        or not isinstance(iat, int)
        or not isinstance(iss, str)
    ):
        raise TokenError("Malformed token claims")

    if int(clock.now().timestamp()) >= exp:
        raise TokenError("Token expired")

    try:
        roles = tuple(Role(item) for item in raw_roles)
    except ValueError as exc:
        raise TokenError("Invalid role claim") from exc

    return TokenClaims(
        sub=sub,
        tenant_id=tenant_id,
        roles=roles,
        exp=exp,
        iat=iat,
        iss=iss,
    )
