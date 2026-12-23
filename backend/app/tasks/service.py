"""Business rules for tasks. Owner: Liza."""

from datetime import date, datetime, timezone
from uuid import UUID

from app.core.auth import CurrentUser
from app.core.errors import AppError, ForbiddenError, NotFoundError
from app.tasks.repository import TaskRepository
from app.tasks.schemas import (
    TaskCreate,
    TaskUpdate,
    TaskStatus,
    TaskPriority,
)


class TaskService:

    def __init__(self, repository: TaskRepository) -> None:
        self.repository = repository

    @staticmethod
    def _with_overdue(task: dict) -> dict:

        deadline = task["deadline"]

        if isinstance(deadline, str):
            deadline = date.fromisoformat(deadline)

        today = datetime.now(timezone.utc).date()

        return {
            **task,
            "is_overdue": (
                task["status"] != "completed"
                and deadline < today
            ),
        }

    def _validate_employee(
        self,
        organization_id: UUID,
        employee_id: UUID,
    ) -> None:

        employee = self.repository.get_employee(
            organization_id,
            employee_id,
        )

        if employee is None:
            raise AppError("Assigned employee not found")

        if not employee["is_active"]:
            raise AppError("Cannot assign tasks to inactive employees")

    def create(
        self,
        user: CurrentUser,
        payload: TaskCreate,
    ) -> dict:

        if user.role not in ("admin", "manager"):
            raise ForbiddenError("You cannot create tasks")

        project = self.repository.get_project(
            user.organization_id,
            payload.project_id,
        )

        if project is None:
            raise NotFoundError("Project not found")

        if payload.assigned_to is not None:
            self._validate_employee(
                user.organization_id,
                payload.assigned_to,
            )

        data = payload.model_dump(mode="json")
        data["organization_id"] = str(user.organization_id)

        task = self.repository.create(data)

        return self._with_overdue(task)

    def list_all(
        self,
        user: CurrentUser,
        project_id: UUID | None = None,
        assigned_to: UUID | None = None,
        status: TaskStatus | None = None,
        priority: TaskPriority | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[dict]:

        tasks = self.repository.list_all(
            organization_id=user.organization_id,
            project_id=project_id,
            assigned_to=assigned_to,
            status=status,
            priority=priority,
            limit=limit,
            offset=offset,
        )

        return [
            self._with_overdue(task)
            for task in tasks
        ]

    def get(
        self,
        user: CurrentUser,
        task_id: UUID,
    ) -> dict:

        task = self.repository.get(
            user.organization_id,
            task_id,
        )

        if task is None:
            raise NotFoundError("Task not found")

        return self._with_overdue(task)

    def update(
        self,
        user: CurrentUser,
        task_id: UUID,
        payload: TaskUpdate,
    ) -> dict:

        current = self.get(user, task_id)

        changes = payload.model_dump(
            mode="json",
            exclude_unset=True,
        )

        if user.role == "employee":

            if (
                user.employee_id is None
                or current["assigned_to"] != str(user.employee_id)
            ):
                raise ForbiddenError(
                    "You can only update your own assigned tasks"
                )

            if set(changes) != {"status"}:
                raise ForbiddenError(
                    "Employees can only update task status"
                )

        elif user.role not in ("admin", "manager"):
            raise ForbiddenError("You cannot update tasks")

        if (
            "assigned_to" in changes
            and payload.assigned_to is not None
        ):
            self._validate_employee(
                user.organization_id,
                payload.assigned_to,
            )

        updated = self.repository.update(
            user.organization_id,
            task_id,
            changes,
        )

        if updated is None:
            raise NotFoundError("Task not found")

        return self._with_overdue(updated)

    def delete(
        self,
        user: CurrentUser,
        task_id: UUID,
    ) -> None:

        if user.role != "admin":
            raise ForbiddenError("Only admins can delete tasks")

        if not self.repository.delete(
            user.organization_id,
            task_id,
        ):
            raise NotFoundError("Task not found")
