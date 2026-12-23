"""Database operations for project risk profiles. Owner: Liza."""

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


class RiskProfileRepository:

    def __init__(self, db: Client):

        self.db = db

    def create(self, data: dict) -> dict:

        rows = self._run(
            self.db.table("project_risk_profiles")
            .insert(data)
        )

        return rows[0]

    def get(
        self,
        organization_id: UUID,
        project_id: UUID,
    ) -> dict | None:

        query = (
            self.db.table("project_risk_profiles")
            .select("*")
            .eq("organization_id", str(organization_id))
            .eq("project_id", str(project_id))
        )

        rows = self._run(query)

        return rows[0] if rows else None

    def update(
        self,
        organization_id: UUID,
        project_id: UUID,
        data: dict,
    ) -> dict | None:

        query = (
            self.db.table("project_risk_profiles")
            .update(data)
            .eq("organization_id", str(organization_id))
            .eq("project_id", str(project_id))
        )

        rows = self._run(query)

        return rows[0] if rows else None

    def _run(self, query):

        try:

            return query.execute().data

        except APIError as exc:

            if exc.code == "23505":
                raise ConflictError(
                    "Project risk profile already exists"
                ) from None

            if exc.code == "23503":
                raise AppError(
                    "Invalid project reference"
                ) from None

            if exc.code == "23514":
                raise AppError(
                    "Invalid risk profile values"
                ) from None

            if exc.code == "42501":
                raise ForbiddenError(
                    "You cannot access this risk profile"
                ) from None

            raise

        except httpx.HTTPError:

            raise ServiceUnavailableError(
                "Cannot reach the database"
            ) from None