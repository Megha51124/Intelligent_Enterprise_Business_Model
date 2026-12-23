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