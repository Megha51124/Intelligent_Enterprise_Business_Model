"""Integration tests for ML and RAG project insights. Owner: Liza."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from app.ai.schemas import AskResponse
from app.core.database import get_db
from app.core.errors import ServiceUnavailableError
from app.ml import router as ml_router
from app.ml import insights
from app.ml.risk_service import RiskProfileService
from app.projects.router import get_statistics_service
from app.projects.statistics import ProjectStatisticsResponse


@pytest.fixture
def setup_insights(app, monkeypatch):

    organization_id = uuid4()
    project_id = uuid4()

    prediction = {
        "prediction": "delayed",
        "delay_probability": 0.75,
        "delay_risk_percentage": 75.0,
        "model_name": "LogisticRegression",
        "model_version": "1.0.0",
        "risk_factors": [
            {
                "feature": "Complexity_Score",
                "contribution": 0.8,
                "direction": "increases_delay_score",
            }
        ],
        "limitation": "Trained on simulated data.",
    }

    features = {
        "Project_Type": "IT",
        "Team_Size": 12,
        "Estimated_Timeline_Months": 12,
        "Complexity_Score": 8.0,
        "Methodology_Used": "Scrum",
        "Team_Experience_Level": "Mixed",
        "External_Dependencies_Count": 4,
        "Requirement_Stability": "Moderate",
        "Priority_Level": "High",
        "Project_Budget_USD": 500000,
    }

    # Fake database repositories with organisation isolation.
    projects = Mock()
    repository = Mock()

    projects.get.side_effect = lambda org, pid: (
        {"id": str(pid)}
        if org == organization_id and pid == project_id
        else None
    )

    now = datetime.now(timezone.utc)

    repository.get.return_value = {
        **{k.lower(): v for k, v in features.items()},
        "project_id": project_id,
        "organization_id": organization_id,
        "created_at": now,
        "updated_at": now,
    }

    risk_service = RiskProfileService(
        repository=repository,
        projects=projects,
    )

    statistics = Mock()

    statistics.get_statistics.return_value = (
        ProjectStatisticsResponse(
            project_id=project_id,
            total_tasks=10,
            completed_tasks=3,
            pending_tasks=3,
            in_progress_tasks=2,
            blocked_tasks=2,
            overdue_tasks=4,
            unassigned_tasks=1,
            completion_percentage=30.0,
            employee_workloads=[],
        )
    )

    rag_answer = AskResponse(
        question="How can we reduce delays?",
        status="answered",
        answer="Review dependencies.",
        embedding_model="test-model",
        embedding_revision="test-revision",
        retrieved_count=1,
        context_source_count=1,
        sources=[],
    )

    fake_prediction = Mock(return_value=prediction)
    fake_rag = Mock(return_value=rag_answer)
    fake_db = Mock()

    monkeypatch.setattr(
        ml_router,
        "run_prediction",
        fake_prediction,
    )

    monkeypatch.setattr(
        insights.rag_service,
        "ask",
        fake_rag,
    )

    app.dependency_overrides[
        ml_router.get_risk_profile_service
    ] = lambda: risk_service

    app.dependency_overrides[
        get_statistics_service
    ] = lambda: statistics

    app.dependency_overrides[
        get_db
    ] = lambda: fake_db

    return SimpleNamespace(
        organization_id=organization_id,
        project_id=project_id,
        repository=repository,
        statistics=statistics,
        prediction=fake_prediction,
        rag=fake_rag,
        url=str(
            app.url_path_for(
                "get_project_insights",
                project_id=str(project_id),
            )
        ),
        payload={
            "question": "How can we reduce delays?"
        },
    )


@pytest.mark.parametrize("role", ["manager", "admin"])
def test_authorized_project_insights(
    client, login_as, setup_insights, role
):
    s = setup_insights
    login_as(role, organization_id=s.organization_id)

    response = client.post(s.url, json=s.payload)

    assert response.status_code == 200

    data = response.json()

    assert data["project_id"] == str(s.project_id)
    assert data["prediction"]["delay_probability"] == 0.75
    assert data["statistics"]["total_tasks"] == 10
    assert data["statistics"]["overdue_tasks"] == 4
    assert data["document_status"] == "answered"
    assert data["document_scope"] == "organization"
    assert data["recommended_actions"]
    assert data["limitations"]

    assert response.headers["Cache-Control"] == "no-store"

    s.prediction.assert_called_once()
    s.rag.assert_called_once()
    s.statistics.get_statistics.assert_called_once_with(
        s.organization_id,
        s.project_id,
    )


def test_employee_cannot_access_insights(
    client, login_as, setup_insights
):
    s = setup_insights
    login_as("employee", organization_id=s.organization_id)

    response = client.post(s.url, json=s.payload)

    assert response.status_code == 403
    s.prediction.assert_not_called()
    s.rag.assert_not_called()


def test_authentication_required(
    client, setup_insights
):
    s = setup_insights

    response = client.post(s.url, json=s.payload)

    assert response.status_code == 401
    s.prediction.assert_not_called()
    s.rag.assert_not_called()


def test_cross_organization_access_denied(
    client, login_as, setup_insights
):
    s = setup_insights
    login_as("manager", organization_id=uuid4())

    response = client.post(s.url, json=s.payload)

    assert response.status_code == 404
    s.repository.get.assert_not_called()
    s.prediction.assert_not_called()
    s.rag.assert_not_called()


def test_missing_risk_profile(
    client, login_as, setup_insights
):
    s = setup_insights
    login_as("manager", organization_id=s.organization_id)

    s.repository.get.return_value = None

    response = client.post(s.url, json=s.payload)

    assert response.status_code == 404
    s.prediction.assert_not_called()
    s.rag.assert_not_called()


def test_rag_failure_preserves_ml_prediction(
    client, login_as, setup_insights
):
    s = setup_insights
    login_as("manager", organization_id=s.organization_id)

    s.rag.side_effect = ServiceUnavailableError(
        "Gemini unavailable"
    )

    response = client.post(s.url, json=s.payload)

    assert response.status_code == 200

    data = response.json()

    assert data["document_status"] == "unavailable"
    assert data["document_answer"] is None
    assert data["prediction"]["delay_probability"] == 0.75
    assert data["statistics"]["total_tasks"] == 10
    assert data["recommended_actions"]


def test_insufficient_document_evidence(
    client, login_as, setup_insights
):
    s = setup_insights
    login_as("manager", organization_id=s.organization_id)

    s.rag.return_value = AskResponse(
        question=s.payload["question"],
        status="insufficient_evidence",
        answer="Insufficient evidence.",
        reason="no_relevant_context",
        embedding_model="test-model",
        embedding_revision="test-revision",
        retrieved_count=0,
        context_source_count=0,
        sources=[],
    )

    response = client.post(s.url, json=s.payload)

    assert response.status_code == 200
    assert (
        response.json()["document_status"]
        == "insufficient_evidence"
    )
    assert response.json()["prediction"]["prediction"] == "delayed"


def test_selected_document_scope(
    client, login_as, setup_insights
):
    s = setup_insights
    login_as("manager", organization_id=s.organization_id)

    document_id = uuid4()

    response = client.post(
        s.url,
        json={
            **s.payload,
            "document_id": str(document_id),
        },
    )

    assert response.status_code == 200
    assert response.json()["document_scope"] == "selected_document"

    forwarded_payload = s.rag.call_args.args[3]
    assert forwarded_payload.document_id == document_id


def test_client_cannot_supply_organization_id(
    client, login_as, setup_insights
):
    s = setup_insights
    login_as("manager", organization_id=s.organization_id)

    response = client.post(
        s.url,
        json={
            **s.payload,
            "organization_id": str(uuid4()),
        },
    )

    assert response.status_code == 422
    s.prediction.assert_not_called()
    s.rag.assert_not_called()