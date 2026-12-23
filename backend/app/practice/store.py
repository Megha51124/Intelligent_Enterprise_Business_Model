from threading import Lock

from app.core.errors import ConflictError, NotFoundError
from app.practice.schemas import DepartmentRead


class DepartmentStore:
    """In-memory stand-in for a database table. Data is lost on restart."""

    def __init__(self) -> None:
        self._rows: dict[int, DepartmentRead] = {}
        self._next_id = 1
        self._lock = Lock()

    def create(self, name: str) -> DepartmentRead:
        # The lock makes "check for duplicate, then insert" one indivisible step.
        with self._lock:
            if any(d.name.casefold() == name.casefold() for d in self._rows.values()):
                raise ConflictError("A department with this name already exists")
            department = DepartmentRead(id=self._next_id, name=name)
            self._rows[department.id] = department
            self._next_id += 1
            return department

    def get(self, department_id: int) -> DepartmentRead:
        department = self._rows.get(department_id)
        if department is None:
            raise NotFoundError("Department not found")
        return department

    def list(self, limit: int) -> list[DepartmentRead]:
        with self._lock:
            return list(self._rows.values())[:limit]
