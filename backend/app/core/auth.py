"""Authentication and roles. Owner: Megha.

1. get_identity:     is this a genuine, unexpired Supabase token?
2. get_current_user: which organisation and role does that user have?
3. require_roles:    is that role allowed to do this?
"""

from collections.abc import Callable
from functools import lru_cache
from typing import Annotated, Literal
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict

from app.core.config import Settings
from app.core.errors import ForbiddenError, ServiceUnavailableError
from app.core.supabase import make_client

Role = Literal["admin", "manager", "employee"]

# Only public-key algorithms. Never take the algorithm from the token itself.
ALGORITHMS = ["ES256", "RS256"]


class Identity(BaseModel):
    """A verified login. Says nothing about organisation or role."""

    model_config = ConfigDict(frozen=True)

    user_id: UUID
    token: str

    def __repr__(self) -> str:  # keep the token out of logs
        return f"Identity(user_id={self.user_id})"

    __str__ = __repr__


class CurrentUser(BaseModel):
    model_config = ConfigDict(frozen=True)

    user_id: UUID
    organization_id: UUID
    employee_id: UUID | None = None
    role: Role


bearer = HTTPBearer(auto_error=False)


def unauthorized(message: str = "Invalid or expired token") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=message,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


@lru_cache
def get_jwks_client(supabase_url: str) -> jwt.PyJWKClient:
    """Fetches and caches Supabase's public signing keys."""
    return jwt.PyJWKClient(f"{supabase_url}/auth/v1/.well-known/jwks.json", timeout=10)


def decode_token(token: str, key, supabase_url: str) -> dict:
    """Check signature, expiry, issuer and audience. Raises jwt.PyJWTError."""
    return jwt.decode(
        token,
        key,
        algorithms=ALGORITHMS,
        audience="authenticated",
        issuer=f"{supabase_url}/auth/v1",
        options={"require": ["exp", "sub", "aud", "iss"]},
    )


def get_identity(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> Identity:
    if credentials is None:
        raise unauthorized("Not authenticated")
    if not settings.supabase_url:
        raise ServiceUnavailableError("Supabase is not configured")

    url = settings.supabase_url.rstrip("/")
    token = credentials.credentials
    try:
        signing_key = get_jwks_client(url).get_signing_key_from_jwt(token)
        claims = decode_token(token, signing_key.key, url)
        user_id = UUID(claims["sub"])
    except jwt.PyJWKClientConnectionError:
        raise ServiceUnavailableError("Cannot reach the authentication service") from None
    except (jwt.PyJWTError, ValueError):
        raise unauthorized() from None

    if claims.get("is_anonymous"):
        raise unauthorized()
    return Identity(user_id=user_id, token=token)



def load_current_user(client, user_id: UUID) -> CurrentUser:
    """Load and validate the user's organisation membership."""

    membership = (
        client.table("memberships")
        .select("organization_id, role")
        .eq("user_id", str(user_id))
        .execute()
        .data
    )

    if not membership:
        raise ForbiddenError(
            "You do not belong to an organisation yet"
        )

    organization_id = membership[0]["organization_id"]

    employee = (
        client.table("employees")
        .select("id, is_active")
        .eq("user_id", str(user_id))
        .eq("organization_id", str(organization_id))
        .execute()
        .data
    )

    if not employee:
        raise ForbiddenError(
            "No employee profile found for this account"
        )

    if not employee[0]["is_active"]:
        raise ForbiddenError(
            "This account has been deactivated"
        )

    return CurrentUser(
        user_id=user_id,
        organization_id=organization_id,
        role=membership[0]["role"],
        employee_id=employee[0]["id"],
    )

def get_current_user(
    identity: Annotated[Identity, Depends(get_identity)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> CurrentUser:
    return load_current_user(make_client(settings, identity.token), identity.user_id)


def require_roles(*allowed: Role) -> Callable[..., CurrentUser]:
    """Usage: user: Annotated[CurrentUser, Depends(require_roles("admin"))]"""

    def check(user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
        if user.role not in allowed:
            raise ForbiddenError("You do not have permission to do this")
        return user


    return check
