"""Database queries for projects. Owner: Liza."""

from uuid import UUID

import httpx
from postgrest.exceptions import APIError
from supabase import Client

from app.core.errors import AppError, ConflictError, ForbiddenError, ServiceUnavailableError


class ProjectRepository:
    def __init__(self, db: Client) -> None:
        self.db = db

    def create(self, data: dict) -> dict:
        return self._run(self.db.table("projects").insert(data))[0]

    def list_all(
        self, organization_id: UUID, status: str | None, limit: int, offset: int
    ) -> list[dict]:
        query = self.db.table("projects").select("*").eq("organization_id", str(organization_id))
        if status:
            query = query.eq("status", status)
        query = query.order("created_at", desc=True).range(offset, offset + limit - 1)
        return self._run(query)

    def get(self, organization_id: UUID, project_id: UUID) -> dict | None:
        query = (
            self.db.table("projects")
            .select("*")
            .eq("organization_id", str(organization_id))
            .eq("id", str(project_id))
        )
        rows = self._run(query)
        return rows[0] if rows else None

    def update(self, organization_id: UUID, project_id: UUID, data: dict) -> dict | None:
        query = (
            self.db.table("projects")
            .update(data)
            .eq("organization_id", str(organization_id))
            .eq("id", str(project_id))
        )
        rows = self._run(query)
        return rows[0] if rows else None

    def delete(self, organization_id: UUID, project_id: UUID) -> bool:
        query = (
            self.db.table("projects")
            .delete()
            .eq("organization_id", str(organization_id))
            .eq("id", str(project_id))
        )
        return bool(self._run(query))

    def _run(self, query) -> list[dict]:
        """Execute a query and translate database errors into app errors."""
        try:
            return query.execute().data
        except APIError as exc:
            if exc.code == "23505":  # unique violation
                raise ConflictError("A project with this name already exists") from None
            if exc.code == "23514":  # check constraint violation
                raise AppError("The project data breaks a database rule") from None
            if exc.code == "42501":  # blocked by grants or RLS
                raise ForbiddenError("You do not have permission to do this") from None
            raise
        except httpx.HTTPError:
            raise ServiceUnavailableError("Cannot reach the database") from None