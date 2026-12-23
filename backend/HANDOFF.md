# Project handoff

Intelligent Enterprise Management System. Backend only (FastAPI, Supabase),
48-hour deadline starting about 10:30 IST on 23 December 2026.
Keep this file up to date when something is built or an agreement changes.

## Built
- App factory, settings, common error format, `GET /api/v1/health`
- Empty routers for every feature, already registered in `app/main.py`
- Login contract (`app/core/auth.py`) and database dependency (`app/core/database.py`)
- Shared test fixtures, including `login_as`
- `app/practice/`: learning-only in-memory API, disabled in production

- Core migration: organizations, memberships, departments, employees, RLS
- Real authentication (`app/core/auth.py`): Supabase JWT verification, role
  read from `memberships`
- `get_db`: Supabase client that runs as the logged-in user
- `POST /auth/login`, `GET /auth/me`, `POST /organizations`

## NOT built
- Adding other users to an organisation; employee and department APIs
- No project, task, statistics, ML, document or RAG code

In tests, override `get_current_user` (use `login_as`) and `get_db`.

## Ownership
| Person | Folders |
|---|---|
| Megha | `app/core`, `app/main.py`, `organizations`, `employees`, `departments`, `documents`, `rag`, `tests/conftest.py`, `requirements.txt`, `requirements-rag.txt` |
| Liza | `app/projects` (includes statistics and dashboard), `app/tasks`, `app/ml`, `ml/`, `requirements-ml.txt` |

Tell the owner before changing their files.

## Code conventions
- Python 3.12
- In each feature: `router.py` (HTTP), `schemas.py` (validation), `service.py`
  (business rules), `repository.py` (database queries only)
- All routes sit under `/api/v1`. The tasks router has no prefix, so it can
  hold both `/tasks/{id}` and `/projects/{id}/tasks`
- Raise the errors in `app/core/errors.py`
- Tests go in `tests/<feature>/test_<feature>_*.py`
- Feature engineering lives in `app/ml/` and training scripts import it, so
  training and prediction share one definition

## Login contract
`CurrentUser(user_id, organization_id, employee_id, role)`, role is
`admin`, `manager` or `employee`. One organisation per user.

- Use `Depends(get_current_user)` or `Depends(require_roles(...))`
- Take `organization_id` from `CurrentUser`, never from the request
- Take the database client from `Depends(get_db)`
- In tests use `login_as`, and override `get_db` or the repository with a fake

## Permissions (proposed)
| Action | admin | manager | employee |
|---|---|---|---|
| Create and edit projects and tasks | yes | yes | no |
| Delete projects and tasks | yes | no | no |
| View | yes | yes | yes |
| Change status of own assigned task | yes | yes | yes |

## Database
See `supabase/migrations/20261223120000_core_schema.sql` (applied). RLS helpers:
`current_org_id()`, `current_role_name()`, `current_employee_id()`.

For Liza's tables:
- Every table has `organization_id` and RLS enabled, with her own policies
- Assignees are `employees.id`, not the auth user ID
- `foreign key (assignee_id, organization_id) references
  employees (id, organization_id)`; do the same from tasks to projects
- The Supabase SDK cannot wrap several calls in one transaction; use a
  database function when writes must succeed together

## Git
Branch from `main` (`megha/...`, `liza/...`), merge small pull requests often,
pull `main` after each merge. Never commit `.env` or secret keys.

## Setup (Windows PowerShell)
Repository: https://github.com/Megha51124/Intelligent_Enterprise_Business_Model

    git clone https://github.com/Megha51124/Intelligent_Enterprise_Business_Model.git
    cd Intelligent_Enterprise_Business_Model\backend
    py -3.12 -m venv .venv      # install: winget install -e --id Python.Python.3.12
    .\.venv\Scripts\Activate.ps1
    pip install -r requirements-ml.txt     # Megha: requirements-rag.txt
    Copy-Item .env.example .env
    pytest -q                              # expected: 19 passed, 1 warning
    uvicorn app.main:app --reload          # http://127.0.0.1:8000/docs

On macOS/Linux use `python3.12 -m venv .venv`, `source .venv/bin/activate`
and `cp`.

## Status on 23 December, 11:30 IST
Skeleton pushed to `main`. Verified on Windows with Python 3.12.10: 19 tests
passed. Module 2 (migration and authentication) was added after this.


## Module 3 — Organisation Membership and RBAC

Implemented:

- GET /api/v1/organizations/members
- POST /api/v1/organizations/members
- PATCH /api/v1/organizations/members/{user_id}/role
- PATCH /api/v1/organizations/members/{user_id}/status
- Request and response schemas for membership management
- Separate router, service and repository layers
- Database error handling
- Employee activation and deactivation
- Strengthened authentication checks

Database migration:

`supabase/migrations/20261223160000_membership_management.sql`

Applied to the shared development database.

Updated current_org_id() and current_role_name() to require an active employee profile. Inactive employees are denied protected company access.

Membership management is restricted to administrators. Administrators can add manager and employee roles. The original administrator cannot be demoted or deactivated through these membership APIs.

The CurrentUser and get_db interfaces remain unchanged.

Live membership creation, role updates, deactivation, reactivation and targeted cross-organisation access tests were completed. Automated membership tests were added and the test suite passed.

Limitations: one organisation per user, no email invitation workflow, and no membership pagination yet. Comprehensive system-wide security testing remains pending.

## Module 4 — Employee and Department Management

Implemented department APIs:

- POST /api/v1/departments
- GET /api/v1/departments
- PATCH /api/v1/departments/{department_id}
- DELETE /api/v1/departments/{department_id}

Implemented employee APIs:

- GET /api/v1/employees
- GET /api/v1/employees/{employee_id}
- PATCH /api/v1/employees/{employee_id}

Both modules follow the schemas, repository, service and router architecture.

Active organisation members can view employee profiles and departments. Only administrators can modify these records.

Employee role and activation changes remain in the organisation membership module.

Department assignments use the existing composite foreign key to enforce organisation consistency.

Duplicate department names and deletion of referenced departments are handled through database constraints.

Manual CRUD, employee assignment, partial update and permission tests were completed. Automated employee and department tests were added.

No additional database migration was required for Module 4.

CurrentUser, get_db and the existing authentication interfaces remain unchanged.

Known limitation: employee and department lists are currently unpaginated.

## Liza — Project Management, Task Management and ML

### Implemented

- Project CRUD APIs with organisation isolation.
- Task CRUD APIs with employee assignment, priorities and deadlines.
- Employee permission to update their own assigned task status.
- Automatic overdue detection.
- ML dataset preparation, EDA and feature engineering.
- Logistic Regression, Random Forest and gradient boosting experiments.
- Cross-validation, hyperparameter optimisation and model evaluation.
- Model explainability.
- ML prediction APIs and evaluation metrics endpoint.
- Project-specific prediction with organisation access validation.

### Database migrations

- 20261223170000_projects.sql
- 20261223180000_tasks.sql

Both migration files are committed to Git.
Application to the shared Supabase database has not yet
been confirmed. Coordinate with Megha before applying.

### Selected ML prototype

Model: Logistic Regression
Features: 10
Dataset: 4,000 simulated projects

Test accuracy: 65.00%
Test ROC-AUC: 65.38%
Test recall: 84.90%

An experimental dynamic model achieved 91.85% ROC-AUC,
but an audit identified cumulative-value errors and
potential simulation-related data leakage. It is not
selected for deployment.

### Testing

106 automated tests passed after merging origin/main
into liza/projects-tasks.

Live project/task database security testing is pending.

### Remaining integration

- Project statistics and employee workloads.
- Persistent project ML feature profiles.
- Database-backed project delay prediction.
- RAG and ML integration with Megha.
- End-to-end demonstration and security verification.