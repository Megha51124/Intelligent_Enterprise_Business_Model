"""API tests for projects, using an in-memory repository. Owner: Liza."""

from uuid import uuid4

import pytest

from app.projects.router import get_project_service
from app.projects.service import ProjectService

URL = "/api/v1/projects"
BODY = {"name": "Website", "start_date": "2026-12-23", "deadline": "2027-01-10"}


class FakeProjectRepository:
    def __init__(self):
        self.rows = {}

    def create(self, data):
        now = "2026-12-23T10:00:00Z"
        row = {**data, "id": str(uuid4()), "completed_at": None,
               "created_at": now, "updated_at": now}
        self.rows[row["id"]] = row
        return row

    def list_all(self, organization_id, status, limit, offset):
        rows = [r for r in self.rows.values()
                if r["organization_id"] == str(organization_id)
                and (status is None or r["status"] == status)]
        return rows[offset:offset + limit]

    def get(self, organization_id, project_id):
        row = self.rows.get(str(project_id))
        if row and row["organization_id"] == str(organization_id):
            return row
        return None

    def update(self, organization_id, project_id, data):
        row = self.get(organization_id, project_id)
        if row:
            row.update(data)
        return row

    def delete(self, organization_id, project_id):
        if self.get(organization_id, project_id) is None:
            return False
        del self.rows[str(project_id)]
        return True


@pytest.fixture(autouse=True)
def fake_service(app):
    repository = FakeProjectRepository()
    app.dependency_overrides[get_project_service] = lambda: ProjectService(repository)


def create(client):
    response = client.post(URL, json=BODY)
    assert response.status_code == 201
    return f"{URL}/{response.json()['id']}"


def test_manager_creates_project_in_own_organisation(client, login_as):
    user = login_as("manager")
    response = client.post(URL, json=BODY)
    assert response.status_code == 201
    assert response.json()["organization_id"] == str(user.organization_id)


def test_organization_id_in_body_is_rejected(client, login_as):
    login_as("manager")
    response = client.post(URL, json={**BODY, "organization_id": str(uuid4())})
    assert response.status_code == 422


def test_deadline_before_start_is_rejected(client, login_as):
    login_as("manager")
    response = client.post(URL, json={**BODY, "deadline": "2026-12-01"})
    assert response.status_code == 422


def test_list_and_get(client, login_as):
    login_as("manager")
    url = create(client)
    assert client.get(url).status_code == 200
    assert len(client.get(URL).json()) == 1
    assert client.get(URL, params={"status": "completed"}).json() == []


def test_update_changes_only_sent_fields(client, login_as):
    login_as("manager")
    url = create(client)
    response = client.patch(url, json={"status": "active"})
    assert response.status_code == 200
    assert response.json()["status"] == "active"
    assert response.json()["name"] == "Website"


def test_update_checks_stored_start_date(client, login_as):
    login_as("manager")
    url = create(client)
    assert client.patch(url, json={"deadline": "2026-12-01"}).status_code == 400


def test_admin_deletes_project(client, login_as):
    login_as("admin")
    url = create(client)
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404


def test_manager_cannot_delete(client, login_as):
    login_as("manager")
    url = create(client)
    assert client.delete(url).status_code == 403


def test_employee_can_view_but_not_create(client, login_as):
    login_as("employee")
    assert client.get(URL).status_code == 200
    assert client.post(URL, json=BODY).status_code == 403


def test_other_organisation_cannot_see_project(client, login_as):
    login_as("manager")
    url = create(client)
    login_as("admin")  # a different, random organisation
    assert client.get(url).status_code == 404
    assert client.delete(url).status_code == 404


def test_login_is_required(client):
    assert client.get(URL).status_code == 401