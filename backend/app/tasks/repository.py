"""Database queries for tasks. Owner: Liza."""

from uuid import UUID

import httpx
from postgrest.exceptions import APIError
from supabase import Client

from app.core.errors import (
    AppError,
    ConflictError,
    ForbiddenError,
    ServiceUnavailableError,
)


class TaskRepository:

    def __init__(self, db: Client) -> None:
        self.db = db

    def create(self, data: dict) -> dict:
        return self._run(
            self.db.table("tasks").insert(data)
        )[0]

    def list_all(
        self,
        organization_id: UUID,
        project_id: UUID | None = None,
        assigned_to: UUID | None = None,
        status: str | None = None,
        priority: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[dict]:

        query = (
            self.db.table("tasks")
            .select("*")
            .eq("organization_id", str(organization_id))
        )

        if project_id is not None:
            query = query.eq("project_id", str(project_id))

        if assigned_to is not None:
            query = query.eq("assigned_to", str(assigned_to))

        if status is not None:
            query = query.eq("status", status)

        if priority is not None:
            query = query.eq("priority", priority)

        query = (
            query.order("created_at", desc=True)
            .order("id")
            .range(offset, offset + limit - 1)
        )

        return self._run(query)

    def get(
        self,
        organization_id: UUID,
        task_id: UUID,
    ) -> dict | None:

        query = (
            self.db.table("tasks")
            .select("*")
            .eq("organization_id", str(organization_id))
            .eq("id", str(task_id))
        )

        rows = self._run(query)

        return rows[0] if rows else None

    def update(
        self,
        organization_id: UUID,
        task_id: UUID,
        data: dict,
    ) -> dict | None:

        query = (
            self.db.table("tasks")
            .update(data)
            .eq("organization_id", str(organization_id))
            .eq("id", str(task_id))
        )

        rows = self._run(query)

        return rows[0] if rows else None

    def delete(
        self,
        organization_id: UUID,
        task_id: UUID,
    ) -> bool:

        query = (
            self.db.table("tasks")
            .delete()
            .eq("organization_id", str(organization_id))
            .eq("id", str(task_id))
        )

        return bool(self._run(query))

    def get_project(
        self,
        organization_id: UUID,
        project_id: UUID,
    ) -> dict | None:

        query = (
            self.db.table("projects")
            .select("*")
            .eq("organization_id", str(organization_id))
            .eq("id", str(project_id))
        )

        rows = self._run(query)

        return rows[0] if rows else None

    def get_employee(
        self,
        organization_id: UUID,
        employee_id: UUID,
    ) -> dict | None:

        query = (
            self.db.table("employees")
            .select("id, organization_id, is_active")
            .eq("organization_id", str(organization_id))
            .eq("id", str(employee_id))
        )

        rows = self._run(query)

        return rows[0] if rows else None

    def _run(self, query) -> list[dict]:

        try:
            return query.execute().data

        except APIError as exc:

            if exc.code == "23505":
                raise ConflictError(
                    "Task conflicts with an existing record"
                ) from None

            if exc.code == "23503":
                raise AppError(
                    "Invalid project or employee reference"
                ) from None

            if exc.code == "23514":
                raise AppError(
                    "Task data breaks a database rule"
                ) from None

            if exc.code == "42501":
                raise ForbiddenError(
                    "You do not have permission to do this"
                ) from None

            raise

        except httpx.HTTPError:
            raise ServiceUnavailableError(
                "Cannot reach the database"
            ) from None
