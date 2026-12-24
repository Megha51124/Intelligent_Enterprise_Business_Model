"""Business logic for saved ML risk profiles. Owner: Liza."""

from uuid import UUID

from app.core.auth import CurrentUser

from app.core.errors import (
    ForbiddenError,
    NotFoundError,
)

from app.ml.risk_repository import RiskProfileRepository

from app.ml.schemas import (
    PredictionRequest,
    RiskProfileResponse,
)

from app.projects.repository import ProjectRepository


class RiskProfileService:

    def __init__(
        self,
        repository: RiskProfileRepository,
        projects: ProjectRepository,
    ):

        self.repository = repository
        self.projects = projects

    def _check_permissions(self, user: CurrentUser):

        if user.role not in ("admin", "manager"):

            raise ForbiddenError(
                "Only admins and managers can access risk profiles"
            )

    def _check_project(
        self,
        user: CurrentUser,
        project_id: UUID,
    ):

        project = self.projects.get(
            user.organization_id,
            project_id,
        )

        if project is None:

            raise NotFoundError("Project not found")

    @staticmethod
    def _to_database(payload: PredictionRequest):

        return {
            key.lower(): value
            for key, value in payload.model_dump(
                mode="json"
            ).items()
        }

    @staticmethod
    def _to_response(row: dict):

        features = {
            feature: row[feature.lower()]
            for feature in PredictionRequest.model_fields
        }

        return RiskProfileResponse(
            **features,
            project_id=row["project_id"],
            organization_id=row["organization_id"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def create(
        self,
        user: CurrentUser,
        project_id: UUID,
        payload: PredictionRequest,
    ) -> RiskProfileResponse:

        self._check_permissions(user)

        self._check_project(user, project_id)

        data = self._to_database(payload)

        data["project_id"] = str(project_id)

        data["organization_id"] = str(
            user.organization_id
        )

        row = self.repository.create(data)

        return self._to_response(row)

    def get(
        self,
        user: CurrentUser,
        project_id: UUID,
    ) -> RiskProfileResponse:

        self._check_permissions(user)

        self._check_project(user, project_id)

        row = self.repository.get(
            user.organization_id,
            project_id,
        )

        if row is None:

            raise NotFoundError(
                "Project risk profile not found"
            )

        return self._to_response(row)

    def update(
        self,
        user: CurrentUser,
        project_id: UUID,
        payload: PredictionRequest,
    ) -> RiskProfileResponse:

        self._check_permissions(user)

        self._check_project(user, project_id)

        data = self._to_database(payload)

        row = self.repository.update(
            user.organization_id,
            project_id,
            data,
        )

        if row is None:

            raise NotFoundError(
                "Project risk profile not found"
            )

        return self._to_response(row)

    def get_prediction_features(
        self,
        user: CurrentUser,
        project_id: UUID,
    ) -> PredictionRequest:

        profile = self.get(user, project_id)

        features = profile.model_dump(
            include=set(PredictionRequest.model_fields)
        )

        return PredictionRequest.model_validate(features)