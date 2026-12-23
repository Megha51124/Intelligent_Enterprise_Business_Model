"""Routes for organizations. Owner: Megha."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field
from supabase import PostgrestAPIError

from app.core.auth import Identity, get_app_settings, get_identity
from app.core.config import Settings
from app.core.errors import ConflictError
from app.core.supabase import make_client

from supabase import Client

from app.core.auth import CurrentUser, require_roles
from app.core.database import get_db

from app.organizations import service

from app.organizations.schemas import (
    MemberCreate,
    MemberCreated,
    MemberResponse,
    MemberRoleUpdate,
    MemberRoleUpdated,
    MemberStatusUpdate,
    MemberStatusUpdated,
)

router = APIRouter(prefix="/organizations", tags=["organizations"])


class OrganizationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=100)
    admin_full_name: str = Field(min_length=2, max_length=120)


class OrganizationCreated(BaseModel):
    organization_id: UUID


@router.post("", response_model=OrganizationCreated, status_code=status.HTTP_201_CREATED)
def create_organization(
    payload: OrganizationCreate,
    # get_identity, not get_current_user: the caller has no organisation yet.
    identity: Annotated[Identity, Depends(get_identity)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> OrganizationCreated:
    client = make_client(settings, identity.token)
    try:
        result = client.rpc(
            "create_organization",
            {"org_name": payload.name, "admin_full_name": payload.admin_full_name},
        ).execute()
    except PostgrestAPIError as error:
        if error.code == "23505":  # PostgreSQL unique violation
            raise ConflictError("You already belong to an organisation") from None
        raise
    return OrganizationCreated(organization_id=result.data)



# Shared dependencies for administrator-only membership APIs.

AdminUser = Annotated[
    CurrentUser,
    Depends(require_roles("admin"))
]

Database = Annotated[
    Client,
    Depends(get_db)
]


@router.get(
    "/members",
    response_model=list[MemberResponse]
)
def list_members(
    user: AdminUser,
    db: Database
) -> list[MemberResponse]:

    """List all members of the administrator's organisation."""

    return service.get_members(
        db=db,
        user=user
    )


@router.post(
    "/members",
    response_model=MemberCreated,
    status_code=status.HTTP_201_CREATED
)
def add_member(
    payload: MemberCreate,
    user: AdminUser,
    db: Database
) -> MemberCreated:

    """Add an existing registered user to the organisation."""

    return service.create_member(
        db=db,
        user=user,
        payload=payload
    )


@router.patch(
    "/members/{user_id}/role",
    response_model=MemberRoleUpdated
)
def update_member_role(
    user_id: UUID,
    payload: MemberRoleUpdate,
    user: AdminUser,
    db: Database
) -> MemberRoleUpdated:

    """Change the role of an organisation member."""

    return service.change_member_role(
        db=db,
        user=user,
        user_id=user_id,
        payload=payload
    )


@router.patch(
    "/members/{user_id}/status",
    response_model=MemberStatusUpdated
)
def update_member_status(
    user_id: UUID,
    payload: MemberStatusUpdate,
    user: AdminUser,
    db: Database
) -> MemberStatusUpdated:

    """Activate or deactivate an organisation member."""

    return service.change_member_status(
        db=db,
        user=user,
        user_id=user_id,
        payload=payload
    )
