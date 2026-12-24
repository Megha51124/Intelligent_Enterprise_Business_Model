"""API tests for task management. Owner: Liza."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.tasks.router import get_task_service
from app.tasks.service import TaskService


URL = "/api/v1/tasks"


class FakeTaskRepository:

    def __init__(self):
        self.rows = {}
        self.projects = {}
        self.employees = {}

    def create(self, data):

        now = datetime.now(timezone.utc).isoformat()

        row = {
            **data,
            "id": str(uuid4()),
            "created_at": now,
            "updated_at": now,
            "completed_at": (
                now if data["status"] == "completed" else None
            ),
        }

        self.rows[row["id"]] = row
        return row

    def list_all(
        self,
        organization_id,
        project_id=None,
        assigned_to=None,
        status=None,
        priority=None,
        limit=20,
        offset=0,
    ):

        rows = [
            row for row in self.rows.values()
            if row["organization_id"] == str(organization_id)
        ]

        if project_id is not None:
            rows = [
                r for r in rows
                if r["project_id"] == str(project_id)
            ]

        if assigned_to is not None:
            rows = [
                r for r in rows
                if r["assigned_to"] == str(assigned_to)
            ]

        if status is not None:
            rows = [
                r for r in rows
                if r["status"] == status
            ]

        if priority is not None:
            rows = [
                r for r in rows
                if r["priority"] == priority
            ]

        return rows[offset:offset + limit]

    def get(self, organization_id, task_id):

        row = self.rows.get(str(task_id))

        if row and row["organization_id"] == str(organization_id):
            return row

        return None

    def update(self, organization_id, task_id, data):

        row = self.get(organization_id, task_id)

        if row is None:
            return None

        previous_status = row["status"]
        row.update(data)

        now = datetime.now(timezone.utc).isoformat()

        row["updated_at"] = now

        if row["status"] != "completed":
            row["completed_at"] = None

        elif previous_status != "completed":
            row["completed_at"] = now

        return row

    def delete(self, organization_id, task_id):

        if self.get(organization_id, task_id) is None:
            return False

        del self.rows[str(task_id)]
        return True

    def get_project(self, organization_id, project_id):

        project = self.projects.get(str(project_id))

        if project and project["organization_id"] == str(organization_id):
            return project

        return None

    def get_employee(self, organization_id, employee_id):

        employee = self.employees.get(str(employee_id))

        if employee and employee["organization_id"] == str(organization_id):
            return employee

        return None


@pytest.fixture
def repository(app):

    repo = FakeTaskRepository()

    app.dependency_overrides[get_task_service] = (
        lambda: TaskService(repo)
    )

    return repo


def prepare_task(repository, user):

    project_id = str(uuid4())
    employee_id = str(uuid4())

    repository.projects[project_id] = {
        "id": project_id,
        "organization_id": str(user.organization_id),
    }

    repository.employees[employee_id] = {
        "id": employee_id,
        "organization_id": str(user.organization_id),
        "is_active": True,
    }

    today = datetime.now(timezone.utc).date()

    return {
        "project_id": project_id,
        "title": "Develop login API",
        "description": "Implement authentication",
        "assigned_to": employee_id,
        "priority": "high",
        "status": "todo",
        "deadline": (today + timedelta(days=7)).isoformat(),
    }


def create_task(client, repository, user):

    body = prepare_task(repository, user)

    response = client.post(URL, json=body)

    assert response.status_code == 201

    return response.json()


# Creation tests

def test_manager_creates_task(client, login_as, repository):

    user = login_as("manager")

    task = create_task(client, repository, user)

    assert task["title"] == "Develop login API"
    assert task["organization_id"] == str(user.organization_id)


def test_employee_cannot_create_task(client, login_as, repository):

    user = login_as("employee")

    body = prepare_task(repository, user)

    response = client.post(URL, json=body)

    assert response.status_code == 403


def test_invalid_project_rejected(client, login_as, repository):

    user = login_as("manager")

    body = prepare_task(repository, user)
    body["project_id"] = str(uuid4())

    assert client.post(URL, json=body).status_code == 404


def test_invalid_employee_rejected(client, login_as, repository):

    user = login_as("manager")

    body = prepare_task(repository, user)
    body["assigned_to"] = str(uuid4())

    assert client.post(URL, json=body).status_code == 400


def test_inactive_employee_rejected(client, login_as, repository):

    user = login_as("manager")

    body = prepare_task(repository, user)

    repository.employees[body["assigned_to"]]["is_active"] = False

    assert client.post(URL, json=body).status_code == 400


def test_invalid_priority_rejected(client, login_as, repository):

    user = login_as("manager")

    body = prepare_task(repository, user)
    body["priority"] = "invalid"

    assert client.post(URL, json=body).status_code == 422


def test_organization_id_in_body_rejected(
    client, login_as, repository
):

    user = login_as("manager")

    body = prepare_task(repository, user)
    body["organization_id"] = str(uuid4())

    assert client.post(URL, json=body).status_code == 422


# Retrieval and filtering tests

def test_list_and_get_tasks(client, login_as, repository):

    user = login_as("manager")

    task = create_task(client, repository, user)

    assert client.get(URL).status_code == 200

    assert len(client.get(URL).json()) == 1

    assert client.get(
        f"{URL}/{task['id']}"
    ).status_code == 200


def test_filter_tasks_by_status(client, login_as, repository):

    user = login_as("manager")

    create_task(client, repository, user)

    response = client.get(
        URL,
        params={"status": "completed"},
    )

    assert response.status_code == 200
    assert response.json() == []


def test_filter_tasks_by_priority(client, login_as, repository):

    user = login_as("manager")

    create_task(client, repository, user)

    response = client.get(
        URL,
        params={"priority": "high"},
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


# Task update tests

def test_manager_updates_task(client, login_as, repository):

    user = login_as("manager")
    task = create_task(client, repository, user)

    response = client.patch(
        f"{URL}/{task['id']}",
        json={"priority": "urgent"},
    )

    assert response.status_code == 200
    assert response.json()["priority"] == "urgent"


def test_employee_updates_own_task_status(
    client, login_as, repository
):

    manager = login_as("manager")

    task = create_task(client, repository, manager)

    login_as(
        "employee",
        organization_id=manager.organization_id,
        employee_id=task["assigned_to"],
    )

    response = client.patch(
        f"{URL}/{task['id']}",
        json={"status": "in_progress"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "in_progress"


def test_employee_cannot_update_own_task_priority(
    client, login_as, repository
):

    manager = login_as("manager")

    task = create_task(client, repository, manager)

    login_as(
        "employee",
        organization_id=manager.organization_id,
        employee_id=task["assigned_to"],
    )

    response = client.patch(
        f"{URL}/{task['id']}",
        json={"priority": "urgent"},
    )

    assert response.status_code == 403


def test_employee_cannot_update_another_task(
    client, login_as, repository
):

    manager = login_as("manager")

    task = create_task(client, repository, manager)

    login_as(
        "employee",
        organization_id=manager.organization_id,
    )

    response = client.patch(
        f"{URL}/{task['id']}",
        json={"status": "completed"},
    )

    assert response.status_code == 403


def test_empty_update_rejected(client, login_as, repository):

    user = login_as("manager")

    task = create_task(client, repository, user)

    assert client.patch(
        f"{URL}/{task['id']}",
        json={},
    ).status_code == 422


# Overdue detection

def test_overdue_task(client, login_as, repository):

    user = login_as("manager")

    body = prepare_task(repository, user)

    today = datetime.now(timezone.utc).date()

    body["deadline"] = (
        today - timedelta(days=2)
    ).isoformat()

    response = client.post(URL, json=body)

    assert response.status_code == 201
    assert response.json()["is_overdue"] is True


def test_completed_task_not_overdue(
    client, login_as, repository
):

    user = login_as("manager")

    body = prepare_task(repository, user)

    today = datetime.now(timezone.utc).date()

    body["deadline"] = (
        today - timedelta(days=2)
    ).isoformat()

    body["status"] = "completed"

    response = client.post(URL, json=body)

    assert response.status_code == 201
    assert response.json()["is_overdue"] is False
    assert response.json()["completed_at"] is not None


# Organisation isolation

def test_other_organization_cannot_access_task(
    client, login_as, repository
):

    manager = login_as("manager")

    task = create_task(client, repository, manager)

    login_as("admin")

    assert client.get(
        f"{URL}/{task['id']}"
    ).status_code == 404

    assert client.patch(
        f"{URL}/{task['id']}",
        json={"status": "completed"},
    ).status_code == 404

    assert client.delete(
        f"{URL}/{task['id']}"
    ).status_code == 404


# Task deletion

def test_admin_can_delete_task(client, login_as, repository):

    user = login_as("admin")

    task = create_task(client, repository, user)

    assert client.delete(
        f"{URL}/{task['id']}"
    ).status_code == 204

    assert client.get(
        f"{URL}/{task['id']}"
    ).status_code == 404


def test_manager_cannot_delete_task(
    client, login_as, repository
):

    user = login_as("manager")

    task = create_task(client, repository, user)

    assert client.delete(
        f"{URL}/{task['id']}"
    ).status_code == 403


def test_authentication_required(client, repository):

    assert client.get(URL).status_code == 401