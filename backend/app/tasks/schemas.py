
"""Request and response schemas for tasks. Owner: Liza."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


TaskStatus = Literal["todo", "in_progress", "blocked", "completed"]
TaskPriority = Literal["low", "medium", "high", "urgent"]


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    project_id: UUID
    title: str = Field(min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    assigned_to: UUID | None = None
    priority: TaskPriority = "medium"
    status: TaskStatus = "todo"
    deadline: date


class TaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    assigned_to: UUID | None = None
    priority: TaskPriority | None = None
    status: TaskStatus | None = None
    deadline: date | None = None

    @model_validator(mode="after")
    def check_update(self):
        if not self.model_fields_set:
            raise ValueError("send at least one field to update")

        nullable = {"description", "assigned_to"}

        for field in self.model_fields_set - nullable:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")

        return self


class TaskResponse(BaseModel):
    id: UUID
    organization_id: UUID
    project_id: UUID
    title: str
    description: str | None
    assigned_to: UUID | None
    priority: TaskPriority
    status: TaskStatus
    deadline: date
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    is_overdue: bool
