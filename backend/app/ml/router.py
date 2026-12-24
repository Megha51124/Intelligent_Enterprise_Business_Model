"""Machine learning API routes. Owner: Liza."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.auth import CurrentUser, require_roles
from app.core.errors import ServiceUnavailableError

from app.ml.schemas import (
    PredictionRequest,
    PredictionResponse,
    ProjectPredictionResponse,
)

from app.projects.router import get_project_service
from app.projects.service import ProjectService

from supabase import Client

from app.core.database import get_db
from app.projects.repository import ProjectRepository

from app.ml.risk_repository import RiskProfileRepository
from app.ml.risk_service import RiskProfileService
from app.ml.schemas import RiskProfileResponse

from fastapi import Response

from app.ai.schemas import AskRequest

from app.core.auth import get_app_settings
from app.core.config import Settings

from app.ml.insights import (
    ProjectInsightsResponse,
    build_project_insights,
)

from app.projects.router import StatisticsService


router = APIRouter(
    prefix="/ml",
    tags=["ml"],
)


Manager = Annotated[
    CurrentUser,
    Depends(require_roles("admin", "manager")),
]


Projects = Annotated[
    ProjectService,
    Depends(get_project_service),
]


def run_prediction(payload: PredictionRequest):

    try:

        from app.ml.predict import predict_delay

        return predict_delay(
            payload.model_dump()
        )

    except FileNotFoundError:

        raise ServiceUnavailableError(
            "Trained model is unavailable"
        ) from None

    except ImportError:

        raise ServiceUnavailableError(
            "ML dependencies are unavailable"
        ) from None


@router.post(
    "/predict",
    response_model=PredictionResponse,
)
def predict_project_delay(
    payload: PredictionRequest,
    user: Manager,
):

    return run_prediction(payload)


@router.post(
    "/projects/{project_id}/predict",
    response_model=ProjectPredictionResponse,
)
def predict_existing_project(
    project_id: UUID,
    payload: PredictionRequest,
    user: Manager,
    projects: Projects,
):

    # Verify that the project belongs to the
    # authenticated user's organisation.
    projects.get(
        user.organization_id,
        project_id,
    )

    result = run_prediction(payload)

    return {
        **result,
        "project_id": project_id,
    }


@router.get("/metrics")
def get_model_metrics(user: Manager):

    try:

        from app.ml.predict import load_metrics

        return load_metrics()

    except FileNotFoundError:

        raise ServiceUnavailableError(
            "Model evaluation metrics are unavailable"
        ) from None

    except ImportError:

        raise ServiceUnavailableError(
            "ML dependencies are unavailable"
        ) from None

def get_risk_profile_service(
    db: Annotated[Client, Depends(get_db)],
) -> RiskProfileService:

    return RiskProfileService(
        repository=RiskProfileRepository(db),
        projects=ProjectRepository(db),
    )


RiskService = Annotated[
    RiskProfileService,
    Depends(get_risk_profile_service),
]


@router.post(
    "/projects/{project_id}/profile",
    response_model=RiskProfileResponse,
    status_code=201,
)
def create_risk_profile(
    project_id: UUID,
    payload: PredictionRequest,
    user: Manager,
    service: RiskService,
):

    return service.create(
        user,
        project_id,
        payload,
    )


@router.get(
    "/projects/{project_id}/profile",
    response_model=RiskProfileResponse,
)
def get_risk_profile(
    project_id: UUID,
    user: Manager,
    service: RiskService,
):

    return service.get(
        user,
        project_id,
    )


@router.put(
    "/projects/{project_id}/profile",
    response_model=RiskProfileResponse,
)
def update_risk_profile(
    project_id: UUID,
    payload: PredictionRequest,
    user: Manager,
    service: RiskService,
):

    return service.update(
        user,
        project_id,
        payload,
    )


@router.get(
    "/projects/{project_id}/predict",
    response_model=ProjectPredictionResponse,
)
def predict_from_saved_profile(
    project_id: UUID,
    user: Manager,
    service: RiskService,
):

    features = service.get_prediction_features(
        user,
        project_id,
    )

    result = run_prediction(features)

    return {
        **result,
        "project_id": project_id,
    }

@router.post(
    "/projects/{project_id}/insights",
    response_model=ProjectInsightsResponse,
)
def get_project_insights(
    project_id: UUID,
    payload: AskRequest,
    response: Response,
    user: Manager,
    service: RiskService,
    statistics: StatisticsService,
    db: Annotated[Client, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
):

    response.headers["Cache-Control"] = "no-store"

    return build_project_insights(
        db=db,
        user=user,
        settings=settings,
        project_id=project_id,
        payload=payload,
        risk_service=service,
        statistics_service=statistics,
        predict=run_prediction,
    )