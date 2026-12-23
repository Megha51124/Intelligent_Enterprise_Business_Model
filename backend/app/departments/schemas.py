
"""Request and response schemas for departments."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DepartmentCreate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    name: str = Field(min_length=2, max_length=80)


class DepartmentUpdate(DepartmentCreate):
    """Department updates currently support renaming."""

    pass


class DepartmentResponse(BaseModel):

    id: UUID
    organization_id: UUID
    name: str
    created_at: datetime
