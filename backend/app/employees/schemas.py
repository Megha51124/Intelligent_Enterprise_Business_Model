
"""Request and response schemas for employee profiles."""

from datetime import datetime
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


class EmployeeUpdate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    full_name: str | None = Field(
        default=None,
        min_length=2,
        max_length=120,
    )

    department_id: UUID | None = None

    @model_validator(mode="after")
    def validate_update(self):

        if not self.model_fields_set:
            raise ValueError(
                "At least one field must be provided"
            )

        if (
            "full_name" in self.model_fields_set
            and self.full_name is None
        ):
            raise ValueError(
                "Employee name cannot be null"
            )

        return self


class EmployeeResponse(BaseModel):

    id: UUID
    organization_id: UUID

    user_id: UUID | None = None
    department_id: UUID | None = None

    full_name: str
    is_active: bool
    created_at: datetime
