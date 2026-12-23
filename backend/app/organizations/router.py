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
