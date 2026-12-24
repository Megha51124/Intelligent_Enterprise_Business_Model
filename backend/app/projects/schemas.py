"""Request and response shapes for projects. Owner: Liza."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

ProjectStatus = Literal["planned", "active", "on_hold", "completed", "cancelled"]


class ProjectCreate(BaseModel):
    # forbid: unknown fields such as organization_id are rejected
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    status: ProjectStatus = "planned"
    start_date: date = Field(default_factory=date.today)
    deadline: date

    @model_validator(mode="after")
    def check_dates(self):
        if self.deadline < self.start_date:
            raise ValueError("deadline cannot be before start_date")
        return self


class ProjectUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    status: ProjectStatus | None = None
    start_date: date | None = None
    deadline: date | None = None

    @model_validator(mode="after")
    def check_update(self):
        if not self.model_fields_set:
            raise ValueError("send at least one field to update")
        # Only description may be cleared with null.
        for field in self.model_fields_set - {"description"}:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        if self.start_date and self.deadline and self.deadline < self.start_date:
            raise ValueError("deadline cannot be before start_date")
        return self


class ProjectResponse(BaseModel):
    id: UUID
    organization_id: UUID
    name: str
    description: str | None
    status: ProjectStatus
    start_date: date
    deadline: date
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime