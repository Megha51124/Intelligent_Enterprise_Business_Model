"""Integrated ML and RAG project insights. Owner: Liza."""

from collections.abc import Callable
from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from supabase import Client

from app.ai import service as rag_service
from app.ai.schemas import AskRequest, AskResponse

from app.core.auth import CurrentUser
from app.core.config import Settings
from app.core.errors import (
    ForbiddenError,
    ServiceUnavailableError,
)

from app.ml.risk_service import RiskProfileService
from app.ml.schemas import (
    PredictionRequest,
    PredictionResponse,
)

from app.projects.statistics import (
    ProjectStatisticsService,
    ProjectStatisticsResponse,
)


class ProjectInsightsResponse(BaseModel):

    project_id: UUID

    prediction: PredictionResponse

    statistics: ProjectStatisticsResponse

    document_status: Literal[
        "answered",
        "insufficient_evidence",
        "unavailable",
    ]

    document_answer: AskResponse | None = None

    document_scope: Literal[
        "organization",
        "selected_document",
    ]

    recommended_actions: list[str]

    limitations: list[str]


def build_recommendations(
    prediction: PredictionResponse,
    statistics: ProjectStatisticsResponse,
) -> list[str]:

    actions = []

    if statistics.overdue_tasks > 0:

        actions.append(
            "Review overdue tasks with their assigned employees."
        )

    if statistics.blocked_tasks > 0:

        actions.append(
            "Investigate blocked tasks and resolve dependencies."
        )

    if statistics.unassigned_tasks > 0:

        actions.append(
            "Review unassigned tasks and allocate appropriate owners."
        )

    if statistics.total_tasks == 0:

        actions.append(
            "Define project tasks and milestones before tracking progress."
        )

    else:

        if statistics.completion_percentage < 50:

            actions.append(
                "Review the remaining scope against the planned deadline."
            )

    if prediction.prediction == "delayed":

        actions.append(
            "Review the model's estimated delay risk and contributing factors."
        )

    if not actions:

        actions.append(
            "Continue monitoring project progress and upcoming deadlines."
        )

    return actions


def build_project_insights(
    db: Client,
    user: CurrentUser,
    settings: Settings,
    project_id: UUID,
    payload: AskRequest,
    risk_service: RiskProfileService,
    statistics_service: ProjectStatisticsService,
    predict: Callable[[PredictionRequest], dict],
) -> ProjectInsightsResponse:

    if user.role not in ("admin", "manager"):

        raise ForbiddenError(
            "Only admins and managers can access project insights"
        )

    # Verify project access and retrieve saved ML inputs.
    features = risk_service.get_prediction_features(
        user,
        project_id,
    )

    # Calculate the actual ML prediction.
    prediction = PredictionResponse.model_validate(
        predict(features)
    )

    # Retrieve deterministic project statistics.
    statistics = statistics_service.get_statistics(
        user.organization_id,
        project_id,
    )

    # Reuse Megha's existing RAG pipeline.
    # Preserve its existing retrieval and evidence safeguards.
    try:

        document_answer = rag_service.ask(
            db,
            user,
            settings,
            payload,
        )

        document_status = document_answer.status

    except ServiceUnavailableError:

        # Preserve the ML result when the RAG provider is unavailable.
        document_answer = None
        document_status = "unavailable"

    # Generate recommendations using deterministic business rules.
    recommendations = build_recommendations(
        prediction,
        statistics,
    )

    return ProjectInsightsResponse(
        project_id=project_id,
        prediction=prediction,
        statistics=statistics,
        document_status=document_status,
        document_answer=document_answer,
        document_scope=(
            "selected_document"
            if payload.document_id is not None
            else "organization"
        ),
        recommended_actions=recommendations,
        limitations=[
            prediction.limitation,
            "Model contributions do not establish causation.",
            "Document evidence is separate from the ML prediction.",
            "Retrieved documents may not be specific to this project.",
            "Recommendations are rule-based and require human review.",
        ],
    )