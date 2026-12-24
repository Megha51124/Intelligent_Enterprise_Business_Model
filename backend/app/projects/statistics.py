"""Project statistics and workload calculations. Owner: Liza."""

from datetime import date, datetime, timezone
from uuid import UUID

from pydantic import BaseModel

from app.core.errors import NotFoundError
from app.projects.repository import ProjectRepository
from app.tasks.repository import TaskRepository


class EmployeeWorkload(BaseModel):

    employee_id: UUID
    assigned_tasks: int
    completed_tasks: int
    remaining_tasks: int
    blocked_tasks: int
    overdue_tasks: int


class ProjectStatisticsResponse(BaseModel):

    project_id: UUID
    total_tasks: int
    completed_tasks: int
    pending_tasks: int
    in_progress_tasks: int
    blocked_tasks: int
    overdue_tasks: int
    unassigned_tasks: int
    completion_percentage: float
    employee_workloads: list[EmployeeWorkload]


class ProjectStatisticsService:

    def __init__(
        self,
        projects: ProjectRepository,
        tasks: TaskRepository,
    ):

        self.projects = projects
        self.tasks = tasks

    def get_statistics(
        self,
        organization_id: UUID,
        project_id: UUID,
    ) -> ProjectStatisticsResponse:

        project = self.projects.get(
            organization_id,
            project_id,
        )

        if project is None:
            raise NotFoundError("Project not found")

        # Retrieve every task, not just the first API page.
        tasks = []

        page_size = 500
        offset = 0

        while True:

            page = self.tasks.list_all(
                organization_id=organization_id,
                project_id=project_id,
                limit=page_size,
                offset=offset,
            )

            tasks.extend(page)

            if len(page) < page_size:
                break

            offset += page_size

        today = datetime.now(timezone.utc).date()

        counts = {
            "todo": 0,
            "in_progress": 0,
            "blocked": 0,
            "completed": 0,
        }

        workloads = {}

        overdue_tasks = 0
        unassigned_tasks = 0

        for task in tasks:

            status = task["status"]

            counts[status] += 1

            deadline = task["deadline"]

            if isinstance(deadline, str):
                deadline = date.fromisoformat(deadline)

            is_overdue = (
                status != "completed"
                and deadline < today
            )

            if is_overdue:
                overdue_tasks += 1

            employee_id = task["assigned_to"]

            if employee_id is None:

                unassigned_tasks += 1

                continue

            employee_id = str(employee_id)

            if employee_id not in workloads:

                workloads[employee_id] = {
                    "employee_id": employee_id,
                    "assigned_tasks": 0,
                    "completed_tasks": 0,
                    "remaining_tasks": 0,
                    "blocked_tasks": 0,
                    "overdue_tasks": 0,
                }

            workload = workloads[employee_id]

            workload["assigned_tasks"] += 1

            if status == "completed":

                workload["completed_tasks"] += 1

            else:

                workload["remaining_tasks"] += 1

            if status == "blocked":

                workload["blocked_tasks"] += 1

            if is_overdue:

                workload["overdue_tasks"] += 1

        total_tasks = len(tasks)

        completed = counts["completed"]

        completion_percentage = (
            round(completed / total_tasks * 100, 2)
            if total_tasks > 0
            else 0.0
        )

        return ProjectStatisticsResponse(
            project_id=project_id,
            total_tasks=total_tasks,
            completed_tasks=completed,
            pending_tasks=counts["todo"],
            in_progress_tasks=counts["in_progress"],
            blocked_tasks=counts["blocked"],
            overdue_tasks=overdue_tasks,
            unassigned_tasks=unassigned_tasks,
            completion_percentage=completion_percentage,
            employee_workloads=[
                EmployeeWorkload(**workload)
                for workload in sorted(
                    workloads.values(),
                    key=lambda item: (
                        -item["remaining_tasks"],
                        item["employee_id"],
                    ),
                )
            ],
        )