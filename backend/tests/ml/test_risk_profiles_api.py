"""Risk profile integration tests. Owner: Liza."""

from uuid import uuid4

import pytest

from app.core.errors import ConflictError
from app.ml import router as ml_router
from app.ml.router import get_risk_profile_service
from app.ml.risk_service import RiskProfileService


URL = "/api/v1/ml/projects"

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


class FakeProjectRepository:

    def __init__(self):
        self.rows = {}

    def get(self, organization_id, project_id):

        row = self.rows.get(str(project_id))

        if row and row["organization_id"] == str(
            organization_id
        ):
            return row

        return None


class FakeRiskProfileRepository:

    def __init__(self):
        self.rows = {}

    def create(self, data):

        project_id = data["project_id"]

        if project_id in self.rows:

            raise ConflictError(
                "Project risk profile already exists"
            )

        row = {
            **data,
            "created_at": "2026-12-24T00:00:00Z",
            "updated_at": "2026-12-24T00:00:00Z",
        }

        self.rows[project_id] = row

        return row

    def get(self, organization_id, project_id):

        row = self.rows.get(str(project_id))

        if row and row["organization_id"] == str(
            organization_id
        ):
            return row

        return None

    def update(self, organization_id, project_id, data):

        row = self.get(
            organization_id,
            project_id,
        )

        if row is None:
            return None

        row.update(data)

        return row


@pytest.fixture
def repositories(app):

    projects = FakeProjectRepository()
    profiles = FakeRiskProfileRepository()

    app.dependency_overrides[get_risk_profile_service] = (
        lambda: RiskProfileService(profiles, projects)
    )

    return projects, profiles


def create_project(projects, user):

    project_id = str(uuid4())

    projects.rows[project_id] = {
        "id": project_id,
        "organization_id": str(user.organization_id),
    }

    return project_id


def save_profile(client, project_id):

    response = client.post(
        f"{URL}/{project_id}/profile",
        json=BODY,
    )

    assert response.status_code == 201

    return response.json()


def test_create_profile(
    client, login_as, repositories
):

    projects, profiles = repositories

    user = login_as("manager")

    project_id = create_project(projects, user)

    result = save_profile(client, project_id)

    assert result["project_id"] == project_id
    assert result["organization_id"] == str(
        user.organization_id
    )
    assert result["Team_Size"] == 12

    # Database uses snake_case names.
    assert profiles.rows[project_id]["team_size"] == 12


def test_get_profile(
    client, login_as, repositories
):

    projects, profiles = repositories

    user = login_as("manager")

    project_id = create_project(projects, user)

    save_profile(client, project_id)

    response = client.get(
        f"{URL}/{project_id}/profile"
    )

    assert response.status_code == 200
    assert response.json()["Project_Type"] == "IT"


def test_update_profile(
    client, login_as, repositories
):

    projects, profiles = repositories

    user = login_as("manager")

    project_id = create_project(projects, user)

    save_profile(client, project_id)

    response = client.put(
        f"{URL}/{project_id}/profile",
        json={**BODY, "Team_Size": 20},
    )

    assert response.status_code == 200
    assert response.json()["Team_Size"] == 20


def test_duplicate_profile_rejected(
    client, login_as, repositories
):

    projects, profiles = repositories

    user = login_as("manager")

    project_id = create_project(projects, user)

    save_profile(client, project_id)

    response = client.post(
        f"{URL}/{project_id}/profile",
        json=BODY,
    )

    assert response.status_code == 409


def test_unknown_project_rejected(
    client, login_as, repositories
):

    login_as("manager")

    response = client.post(
        f"{URL}/{uuid4()}/profile",
        json=BODY,
    )

    assert response.status_code == 404


def test_missing_profile_rejected(
    client, login_as, repositories
):

    projects, profiles = repositories

    user = login_as("manager")

    project_id = create_project(projects, user)

    response = client.get(
        f"{URL}/{project_id}/predict"
    )

    assert response.status_code == 404


def test_employee_cannot_access_profile(
    client, login_as, repositories
):

    projects, profiles = repositories

    manager = login_as("manager")

    project_id = create_project(projects, manager)

    save_profile(client, project_id)

    login_as(
        "employee",
        organization_id=manager.organization_id,
    )

    assert client.get(
        f"{URL}/{project_id}/profile"
    ).status_code == 403

    assert client.get(
        f"{URL}/{project_id}/predict"
    ).status_code == 403


def test_cross_organization_profile_access(
    client, login_as, repositories
):

    projects, profiles = repositories

    manager = login_as("manager")

    project_id = create_project(projects, manager)

    save_profile(client, project_id)

    login_as("admin")

    assert client.get(
        f"{URL}/{project_id}/profile"
    ).status_code == 404

    assert client.put(
        f"{URL}/{project_id}/profile",
        json=BODY,
    ).status_code == 404

    assert client.get(
        f"{URL}/{project_id}/predict"
    ).status_code == 404


def test_prediction_uses_saved_features(
    client, login_as, repositories, monkeypatch
):

    projects, profiles = repositories

    user = login_as("manager")

    project_id = create_project(projects, user)

    save_profile(client, project_id)

    def fake_prediction(payload):

        # Verify exact train-serving feature consistency.
        assert payload.model_dump() == BODY

        return {
            "prediction": "delayed",
            "delay_probability": 0.7481,
            "delay_risk_percentage": 74.81,
            "model_name": "LogisticRegression",
            "model_version": "1.0.0",
            "risk_factors": [],
            "limitation": "Synthetic training data.",
        }

    monkeypatch.setattr(
        ml_router,
        "run_prediction",
        fake_prediction,
    )

    response = client.get(
        f"{URL}/{project_id}/predict"
    )

    assert response.status_code == 200

    assert response.json()["project_id"] == project_id

    assert response.json()["delay_risk_percentage"] == 74.81


def test_real_model_with_saved_profile(
    client, login_as, repositories
):

    pytest.importorskip("pandas")
    pytest.importorskip("joblib")
    pytest.importorskip("sklearn")

    projects, profiles = repositories

    user = login_as("admin")

    project_id = create_project(projects, user)

    save_profile(client, project_id)

    response = client.get(
        f"{URL}/{project_id}/predict"
    )

    assert response.status_code == 200

    assert response.json()["delay_probability"] == pytest.approx(
        0.7481,
        abs=0.001,
    )


def test_invalid_profile_rejected(
    client, login_as, repositories
):

    projects, profiles = repositories

    user = login_as("manager")

    project_id = create_project(projects, user)

    response = client.post(
        f"{URL}/{project_id}/profile",
        json={**BODY, "Team_Size": -5},
    )

    assert response.status_code == 422