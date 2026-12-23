"""Tests for ML prediction APIs. Owner: Liza."""

from uuid import uuid4

import pytest

from app.core.errors import NotFoundError
from app.ml import router as ml_router
from app.projects.router import get_project_service


URL = "/api/v1/ml"

BODY = {
    "Project_Type": "IT",
    "Team_Size": 12,
    "Estimated_Timeline_Months": 17,
    "Complexity_Score": 7.54,
    "Methodology_Used": "Scrum",
    "Team_Experience_Level": "Mixed",
    "External_Dependencies_Count": 5,
    "Requirement_Stability": "Moderate",
    "Priority_Level": "Critical",
    "Project_Budget_USD": 1427830.63,
}


FAKE_PREDICTION = {
    "prediction": "delayed",
    "delay_probability": 0.7481,
    "delay_risk_percentage": 74.81,
    "model_name": "LogisticRegression",
    "model_version": "1.0.0",
    "risk_factors": [],
    "limitation": "Trained using synthetic data.",
}


@pytest.fixture
def fake_prediction(monkeypatch):

    monkeypatch.setattr(
        ml_router,
        "run_prediction",
        lambda payload: FAKE_PREDICTION.copy(),
    )


def test_manager_can_predict(
    client, login_as, fake_prediction
):

    login_as("manager")

    response = client.post(
        f"{URL}/predict",
        json=BODY,
    )

    assert response.status_code == 200

    assert response.json()["prediction"] == "delayed"

    assert response.json()["delay_probability"] == 0.7481


def test_admin_can_predict(
    client, login_as, fake_prediction
):

    login_as("admin")

    response = client.post(
        f"{URL}/predict",
        json=BODY,
    )

    assert response.status_code == 200


def test_employee_cannot_predict(
    client, login_as, fake_prediction
):

    login_as("employee")

    assert client.post(
        f"{URL}/predict",
        json=BODY,
    ).status_code == 403


def test_authentication_required(client):

    assert client.post(
        f"{URL}/predict",
        json=BODY,
    ).status_code == 401


def test_invalid_team_size(
    client, login_as, fake_prediction
):

    login_as("manager")

    response = client.post(
        f"{URL}/predict",
        json={**BODY, "Team_Size": -5},
    )

    assert response.status_code == 422


def test_invalid_project_type(
    client, login_as, fake_prediction
):

    login_as("manager")

    response = client.post(
        f"{URL}/predict",
        json={**BODY, "Project_Type": "Unknown"},
    )

    assert response.status_code == 422


def test_missing_feature(
    client, login_as, fake_prediction
):

    login_as("manager")

    payload = BODY.copy()
    del payload["Complexity_Score"]

    assert client.post(
        f"{URL}/predict",
        json=payload,
    ).status_code == 422


def test_unexpected_feature_rejected(
    client, login_as, fake_prediction
):

    login_as("manager")

    response = client.post(
        f"{URL}/predict",
        json={**BODY, "Actual_Duration_Months": 24},
    )

    assert response.status_code == 422


def test_existing_project_prediction(
    app, client, login_as, fake_prediction
):

    user = login_as("manager")

    project_id = uuid4()

    class FakeProjectService:

        def get(self, organization_id, requested_id):

            assert organization_id == user.organization_id
            assert requested_id == project_id

            return {"id": str(project_id)}

    app.dependency_overrides[get_project_service] = (
        lambda: FakeProjectService()
    )

    response = client.post(
        f"{URL}/projects/{project_id}/predict",
        json=BODY,
    )

    assert response.status_code == 200

    assert response.json()["project_id"] == str(project_id)


def test_other_organization_project_rejected(
    app, client, login_as, monkeypatch
):

    login_as("manager")

    class FakeProjectService:

        def get(self, organization_id, project_id):

            raise NotFoundError("Project not found")

    app.dependency_overrides[get_project_service] = (
        lambda: FakeProjectService()
    )

    def unexpected_prediction(payload):

        pytest.fail(
            "Model must not run for unauthorized projects"
        )

    monkeypatch.setattr(
        ml_router,
        "run_prediction",
        unexpected_prediction,
    )

    response = client.post(
        f"{URL}/projects/{uuid4()}/predict",
        json=BODY,
    )

    assert response.status_code == 404


def test_real_model_prediction(client, login_as):

    pytest.importorskip("pandas")
    pytest.importorskip("joblib")
    pytest.importorskip("sklearn")

    login_as("manager")

    response = client.post(
        f"{URL}/predict",
        json=BODY,
    )

    assert response.status_code == 200

    result = response.json()

    assert result["prediction"] == "delayed"

    assert 0 <= result["delay_probability"] <= 1

    assert result["model_name"] == "LogisticRegression"

    assert result["delay_probability"] == pytest.approx(
        0.7481,
        abs=0.001,
    )


def test_model_metrics(client, login_as):

    pytest.importorskip("pandas")
    pytest.importorskip("joblib")
    pytest.importorskip("sklearn")

    login_as("manager")

    response = client.get(f"{URL}/metrics")

    assert response.status_code == 200

    assert response.json()["test_metrics"]["roc_auc"] > 0.5