"""Shared login contract. Owner: Megha.

Everyone depends on get_current_user / require_roles. Real Supabase JWT
validation is NOT built yet, so every request is rejected. Tests substitute a
user with app.dependency_overrides.
"""

from collections.abc import Callable
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict

from app.core.errors import ForbiddenError

Role = Literal["admin", "manager", "employee"]


class CurrentUser(BaseModel):
    model_config = ConfigDict(frozen=True)

    user_id: UUID
    organization_id: UUID
    employee_id: UUID | None = None
    role: Role


bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> CurrentUser:
    # Fails closed until JWT validation replaces this body in Module 2.
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication is not available yet",
        headers={"WWW-Authenticate": "Bearer"},
    )


def require_roles(*allowed: Role) -> Callable[..., CurrentUser]:
    """Usage: user: Annotated[CurrentUser, Depends(require_roles("admin"))]"""

    def check(user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
        if user.role not in allowed:
            raise ForbiddenError("You do not have permission to do this")
        return user

    return check
