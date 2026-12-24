"""Project statistics API tests. Owner: Liza."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.projects.router import get_statistics_service
from app.projects.statistics import ProjectStatisticsService


URL = "/api/v1/projects"


class FakeProjectRepository:

    def __init__(self):
        self.projects = {}

    def get(self, organization_id, project_id):

        project = self.projects.get(str(project_id))

        if project and project["organization_id"] == str(
            organization_id
        ):
            return project

        return None


class FakeTaskRepository:

    def __init__(self):
        self.tasks = []

    def list_all(
        self,
        organization_id,
        project_id=None,
        limit=500,
        offset=0,
        **kwargs,
    ):

        rows = [
            task for task in self.tasks
            if task["organization_id"] == str(organization_id)
            and task["project_id"] == str(project_id)
        ]

        return rows[offset:offset + limit]


@pytest.fixture
def repositories(app):

    projects = FakeProjectRepository()
    tasks = FakeTaskRepository()

    app.dependency_overrides[get_statistics_service] = (
        lambda: ProjectStatisticsService(projects, tasks)
    )

    return projects, tasks


def create_project(projects, user):

    project_id = str(uuid4())

    projects.projects[project_id] = {
        "id": project_id,
        "organization_id": str(user.organization_id),
    }

    return project_id


def add_task(
    tasks,
    user,
    project_id,
    status="todo",
    assigned_to=None,
    overdue=False,
):

    today = datetime.now(timezone.utc).date()

    deadline = (
        today - timedelta(days=2)
        if overdue
        else today + timedelta(days=5)
    )

    tasks.tasks.append({
        "id": str(uuid4()),
        "project_id": str(project_id),
        "organization_id": str(user.organization_id),
        "status": status,
        "assigned_to": assigned_to,
        "deadline": deadline.isoformat(),
    })


def test_empty_project_statistics(
    client, login_as, repositories
):

    projects, tasks = repositories

    user = login_as("manager")

    project_id = create_project(projects, user)

    response = client.get(
        f"{URL}/{project_id}/statistics"
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_tasks"] == 0
    assert result["completion_percentage"] == 0
    assert result["employee_workloads"] == []


def test_project_completion(
    client, login_as, repositories
):

    projects, tasks = repositories

    user = login_as("manager")

    project_id = create_project(projects, user)

    add_task(tasks, user, project_id, "completed")
    add_task(tasks, user, project_id, "completed")
    add_task(tasks, user, project_id, "todo")
    add_task(tasks, user, project_id, "in_progress")
    add_task(tasks, user, project_id, "blocked")

    result = client.get(
        f"{URL}/{project_id}/statistics"
    ).json()

    assert result["total_tasks"] == 5
    assert result["completed_tasks"] == 2
    assert result["pending_tasks"] == 1
    assert result["in_progress_tasks"] == 1
    assert result["blocked_tasks"] == 1
    assert result["completion_percentage"] == 40.0


def test_overdue_calculation(
    client, login_as, repositories
):

    projects, tasks = repositories

    user = login_as("manager")

    project_id = create_project(projects, user)

    add_task(
        tasks, user, project_id,
        "todo", overdue=True,
    )

    add_task(
        tasks, user, project_id,
        "blocked", overdue=True,
    )

    add_task(
        tasks, user, project_id,
        "completed", overdue=True,
    )

    result = client.get(
        f"{URL}/{project_id}/statistics"
    ).json()

    assert result["overdue_tasks"] == 2


def test_employee_workload(
    client, login_as, repositories
):

    projects, tasks = repositories

    user = login_as("manager")

    project_id = create_project(projects, user)

    employee_id = str(uuid4())

    add_task(
        tasks, user, project_id,
        "completed", employee_id,
    )

    add_task(
        tasks, user, project_id,
        "blocked", employee_id,
        overdue=True,
    )

    add_task(
        tasks, user, project_id,
        "todo", employee_id,
    )

    add_task(
        tasks, user, project_id,
        "todo",
    )

    result = client.get(
        f"{URL}/{project_id}/statistics"
    ).json()

    assert result["unassigned_tasks"] == 1

    workload = result["employee_workloads"][0]

    assert workload["employee_id"] == employee_id
    assert workload["assigned_tasks"] == 3
    assert workload["completed_tasks"] == 1
    assert workload["remaining_tasks"] == 2
    assert workload["blocked_tasks"] == 1
    assert workload["overdue_tasks"] == 1


def test_statistics_pagination(
    client, login_as, repositories
):

    projects, tasks = repositories

    user = login_as("manager")

    project_id = create_project(projects, user)

    for _ in range(501):

        add_task(
            tasks, user, project_id, "completed"
        )

    result = client.get(
        f"{URL}/{project_id}/statistics"
    ).json()

    assert result["total_tasks"] == 501
    assert result["completion_percentage"] == 100.0


def test_other_organization_cannot_view_statistics(
    client, login_as, repositories
):

    projects, tasks = repositories

    manager = login_as("manager")

    project_id = create_project(projects, manager)

    login_as("admin")

    response = client.get(
        f"{URL}/{project_id}/statistics"
    )

    assert response.status_code == 404


def test_other_project_tasks_not_counted(
    client, login_as, repositories
):

    projects, tasks = repositories

    user = login_as("manager")

    project_one = create_project(projects, user)
    project_two = create_project(projects, user)

    add_task(tasks, user, project_one, "completed")
    add_task(tasks, user, project_two, "todo")

    result = client.get(
        f"{URL}/{project_one}/statistics"
    ).json()

    assert result["total_tasks"] == 1
    assert result["completion_percentage"] == 100.0


def test_statistics_requires_authentication(client):

    response = client.get(
        f"{URL}/{uuid4()}/statistics"
    )

    assert response.status_code == 401