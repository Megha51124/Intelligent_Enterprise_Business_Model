
"""Request and response schemas for organisation membership."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool


# Roles that administrators can assign through membership APIs.
AssignableRole = Literal["manager", "employee"]

# All roles that can exist in an organisation.
MemberRole = Literal["admin", "manager", "employee"]


class MemberCreate(BaseModel):
    """Request body for adding a registered user."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    user_id: UUID
    full_name: str = Field(min_length=2, max_length=120)
    role: AssignableRole


class MemberRoleUpdate(BaseModel):
    """Request body for changing an existing member's role."""

    model_config = ConfigDict(extra="forbid")

    role: AssignableRole


class MemberStatusUpdate(BaseModel):
    """Request body for activating or deactivating a member."""

    model_config = ConfigDict(extra="forbid")

    is_active: StrictBool


class MemberResponse(BaseModel):
    """Information returned when listing organisation members."""

    user_id: UUID
    organization_id: UUID
    employee_id: UUID
    full_name: str
    role: MemberRole
    is_active: bool
    department_id: UUID | None = None


class MemberCreated(BaseModel):
    """Response after successfully adding a member."""

    user_id: UUID
    employee_id: UUID
    role: AssignableRole


class MemberRoleUpdated(BaseModel):
    """Response after successfully updating a role."""

    user_id: UUID
    role: AssignableRole


class MemberStatusUpdated(BaseModel):
    """Response after successfully updating activation status."""

    employee_id: UUID
    is_active: bool
