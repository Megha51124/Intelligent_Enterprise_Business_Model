"""Business rules for projects. Owner: Liza."""

from uuid import UUID

from app.core.errors import AppError, NotFoundError
from app.projects.repository import ProjectRepository
from app.projects.schemas import ProjectCreate, ProjectStatus, ProjectUpdate


class ProjectService:
    def __init__(self, repository: ProjectRepository) -> None:
        self.repository = repository

    def create(self, organization_id: UUID, payload: ProjectCreate) -> dict:
        data = payload.model_dump(mode="json")
        data["organization_id"] = str(organization_id)
        return self.repository.create(data)

    def list_all(
        self,
        organization_id: UUID,
        status: ProjectStatus | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[dict]:
        return self.repository.list_all(organization_id, status, limit, offset)

    def get(self, organization_id: UUID, project_id: UUID) -> dict:
        project = self.repository.get(organization_id, project_id)
        if project is None:
            raise NotFoundError("Project not found")
        return project

    def update(self, organization_id: UUID, project_id: UUID, payload: ProjectUpdate) -> dict:
        current = self.get(organization_id, project_id)
        changes = payload.model_dump(mode="json", exclude_unset=True)

        # A PATCH may send one date only, so compare with the stored one.
        start = changes.get("start_date", current["start_date"])
        deadline = changes.get("deadline", current["deadline"])
        if deadline < start:  # YYYY-MM-DD text sorts in date order
            raise AppError("deadline cannot be before start_date")

        updated = self.repository.update(organization_id, project_id, changes)
        if updated is None:
            raise NotFoundError("Project not found")
        return updated

    def delete(self, organization_id: UUID, project_id: UUID) -> None:
        if not self.repository.delete(organization_id, project_id):
            raise NotFoundError("Project not found")