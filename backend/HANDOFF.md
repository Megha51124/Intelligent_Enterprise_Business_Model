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
## Module 5 — Private Document Management

Implemented:

- POST /api/v1/documents
- GET /api/v1/documents
- GET /api/v1/documents/{document_id}
- GET /api/v1/documents/{document_id}/download
- DELETE /api/v1/documents/{document_id}

Features:

- Private Supabase Storage bucket
- PDF and UTF-8 TXT support
- 10 MB file size limit
- File validation and unique storage paths
- Organisation-level access isolation
- Admin and manager upload/delete permissions
- Signed download URLs with 60-second expiration
- Pagination
- Document upload and indexing statuses
- Partial failure handling and cleanup
- Authenticated Storage access through the updated make_client()

Migration applied:

`supabase/migrations/20261223230000_documents_storage.sql`

Automated document tests cover file validation, role restrictions, upload and deletion failure handling, and mocked organisation isolation.

Live document upload, metadata retrieval, download and targeted permission tests were completed.

Pending: document text extraction, chunking, embedding generation, vector indexing, semantic search and RAG.

Known limitations: document visibility is organisation-wide, scanned PDF OCR is unsupported, and additional production security hardening is required.

## Module 6 — Document Text Extraction and Chunking

Implemented a read-only preview endpoint:

- GET /api/v1/documents/{document_id}/chunks?limit=20&offset=0

Architecture:

- `app/documents/processing.py`: pure PDF/TXT extraction, normalization
  and overlapping character chunks, reusable independently of Storage/HTTP.
- Existing `repository.py` downloads private bytes with the JWT-scoped client.
- Existing `service.py` checks organization, document readiness and byte size,
  calls the processor, and paginates the result.
- Existing `router.py` and `schemas.py` expose typed chunk metadata.
- `requirements.txt` includes `pypdf==6.21.4` so both feature installs
  can load the existing document router. No changes to Liza's modules.

Processing rules:

- PDF: extract the text layer per physical page; preserve 1-based page numbers,
  report pages with no extractable text. No OCR or encrypted PDF support.
- TXT: UTF-8 (including UTF-8 BOM); page number and page count are null.
- Unicode NFC and whitespace/control-character normalization; preserve case,
  punctuation and non-English characters.
- 800-character windows with a 120-character overlap, scoped to each page.
  Global chunk indexes start at 0. Offsets are normalized-page character
  offsets (start inclusive, end exclusive), not PDF byte positions.
- Processing caps: the existing 10 MB file limit, 200 PDF pages, and
  1,000,000 extracted characters (also checked before normalization).
  Preview response pagination defaults to 20, with a maximum of 100 chunks.
- Invalid/corrupt/encrypted/blank files and processing limits return a
  structured 422; Storage/network issues use existing error handling.

Security and state:

- Same active-organization visibility as ready-document downloads:
  admin, manager and employee may preview; no user-supplied organization
  or storage path. JWT is forwarded to Storage and RLS still applies.
- Other organizations' documents or hidden records return 404.
- Managers/admins receive 409 for their non-ready documents.
- Preview is read-only and never changes status/index_status; it does not
  persist chunk rows, embeddings, or an index.
- **No database migration required.** Do not rerun existing migrations.
  Coordinate the new vector/chunk schema with Liza for Module 7.

Validation on Python 3.12.16 (24 December 2026):

- Module 6: 43 tests passed, 4 dependency warnings.
- Full suite: 129 passed, 20 dependency warnings.
- Tests use real generated PDF files and mock Supabase database/Storage I/O.
  An HTTP transport test checks the JWT header on the new private download.
- Initial unchanged suite: 84 passed, 2 environment-only failures caused by
  missing SOCKS proxy support. Installing the optional `httpx[socks]`
  extra in the test environment resolved this; no existing pins changed.
- Live shared Supabase/Swagger testing is still pending.

Known limitations: fixed-character chunking may cut a word and is not
model-token-aware; Module 7 will introduce tokenizer-aware windows.
Previews re-download and parse the document per request; there is no cache,
job queue, rate limiter or isolated parser process. The caps do not guarantee
bounded parser resources for adversarial compressed PDFs. Document visibility
remains organization-wide. Blank/scanned pages are reported but not OCRed.


## Module 7 — Embeddings, document indexing and semantic retrieval

Implemented routes using the existing JWT, organization membership and
database dependencies:

- POST /api/v1/rag/documents/{document_id}/index (admin/manager; ready only)
- POST /api/v1/rag/search (all active organization roles)

Files: app/rag/embeddings.py (lazy local encoder), chunking.py (token offsets
and overlap), schemas.py, repository.py (RPCs), service.py, router.py.
Module 6 processing functions and document routes remain unchanged; Module 6
preview still uses character windows, whereas persisted index chunks are token
windows. No Liza-owned files changed.

Model and indexing defaults:

- sentence-transformers/all-MiniLM-L6-v2, pinned checkpoint
  1110a243fdf4706b3f48f1d95db1a4f5529b4d41, 384 dimensions.
- Normalized embeddings, CPU, batches of 16, tokenizer windows of 200 content
  tokens with 40-token overlap. Up to 254 content tokens are allowed in a
  query; model's 256 total includes two special tokens. Actual slices are
  re-tokenized before encoding so no silent truncation.
- 256 chunks per document, 4096 characters per chunk; Module 6 caps remain.
  Document page numbers and normalized character offsets are persisted.
- Same pinned model and revision encode documents and queries. Exact cosine
  search: top_k default 5 (1–20), min_similarity default 0.30 (-1 to 1),
  optional document_id filter. Similarity is not confidence or probability.
- Local embeddings only; no LLM or external inference API used yet. First
  run downloads model weights (internet needed once). RAG dependencies
  installed separately from Liza's requirements, with lazy import so the
  base app can still start and run mocked tests without the model.

New migration: supabase/migrations/20261224122000_document_vectors.sql.
Requires pgvector in the extensions schema (vector_norm supported). Discuss
with Liza before applying and check for concurrent migration filenames. Run
once through the shared team's existing migration workflow; no migrations
from Module 1–6 should be reapplied. Shared Supabase application is pending.

- document_chunks has RLS and composite FK (document_id, organization_id)
  referencing documents, ON DELETE CASCADE. Search is SECURITY INVOKER and
  derives the organization from the JWT through current_org_id(). Only
  ready/indexed documents are searchable. Direct table writes are revoked.
- Checked manager/admin SECURITY DEFINER RPCs begin_document_index,
  finish_document_index and fail_document_index use an empty search_path and
  server-derived organization. Revoke direct UPDATE on documents.index_status;
  normal lifecycle status updates are unchanged.
- Index claim creates a 15-minute processing lease. Finish locks the document
  and publishes all chunks + indexed status atomically; failed writes roll
  back. Old chunks are hidden during processing/failed status. A stale worker
  cannot publish or fail a newer run. An interrupted run can be retried once
  the lease expires. Deleting a document hides vectors and cascades rows.
- Directly invoking a checked indexing RPC is possible for a trusted manager
  in their own organization; the database validates shape, tenant and state
  but cannot attest that the supplied text/vector actually came from MiniLM.
  A production worker-only write path would require a separate trusted
  service identity or server-side authorization.

Verification on Python 3.12.16, 24 December 2026:

- 46 fast Module 7 tests passed, 2 opt-in model tests skipped by default.
- Full suite: 175 passed, 2 skipped by design (22 dependency warnings).
- With RUN_MODEL_TESTS=1, both real MiniLM tests passed. On three tiny,
  synthetic labeled English questions, Recall@1=1.0 and MRR=1.0 (not a
  production quality benchmark). Actual model download and inference ran.
- 12 database integration checks passed using embedded PostgreSQL/pgvector
  and minimal Auth/Storage schema stubs, executing all four actual project
  migrations. Verified real SQL ordering, threshold/filter, tenant RLS,
  manager/employee restrictions, atomic rollback, stale run, deletion,
  inactive users and anon denial. Transport test verifies SDK RPC JWT.
- Live shared Supabase/Swagger tests remain pending. No changes to remote DB
  or GitHub were made by this implementation.

Limitations/next: CPU synchronous indexing, no background queue or parser
isolation; lease expiration requires explicit retry; exact search intentionally
uses no HNSW yet (small corpus; compare ANN recall when growing). Model is
English-oriented; multilingual retrieval needs a different model/evaluation.
0.30 threshold is an initial demo setting, not calibrated confidence. For
Module 8, call search_documents to build context, enforce source grounding,
handle empty/low-evidence matches and treat retrieved text as untrusted.


## Module 8 — Grounded question answering (Gemini RAG)

- Adds POST /api/v1/ai/ask for authenticated active organization members.
  Reuses Module 7 search_documents with the caller's JWT and organization
  isolation; optional document_id constrains retrieval. No new migration.
- Request: question, top_k (1–10, default 5), min_similarity (0.10–1.0,
  default 0.20), optional document_id. The Module 7 tokenizer still limits
  the question to 254 content tokens. At most five distinct passages and
  12,000 context characters are submitted. The similarity threshold is
  a demo setting, not a confidence probability.
- app/ai/context.py bounds and deduplicates retrieval, blocks obvious
  instruction overrides, builds JSON with question + ephemeral S1/S2
  labels + passage text, and validates claim evidence against those
  exact passages. The model receives no separate tenant/UUID/filename,
  JWT, path, embedding or similarity metadata. Text itself can contain
  confidential data; this is NOT anonymization.
- app/ai/prompts.py sets the grounding and untrusted-content instructions
  and the JSON response schema. app/ai/gemini.py calls Google Gen AI
  SDK 3.12.0 with Gemini Developer API (default gemini-3.8-flash);
  bounded output, 45-second SDK timeout, no retries, no model tools,
  max two concurrent calls per process, and sanitized provider errors.
- app/ai/service.py orchestrates retrieval, generation, and validation.
  It returns an explicit abstention when retrieval is empty, the model
  abstains, or any claim has invalid source/quote, obvious override,
  or an unsupported numeric mention. Server constructs citations using
  real database metadata and normalized text character offsets.
  Response includes status, reason, answer, sources, model metadata,
  retrieved_count and context_source_count. No response caching.
- Install google-genai==3.12.0 from requirements-rag.txt. Base and Liza's
  ML installs can still import the app without this optional dependency.
  Add GEMINI_API_KEY (secret), GEMINI_MODEL, and
  GEMINI_ALLOW_DOCUMENT_CONTEXT to local backend/.env. Default opt-in
  is false. Only enable for an approved environment with fictional,
  non-sensitive demo content; never submit real HR or confidential company
  material to an unpaid Google AI Studio/Gemini API project. Confirm
  provider terms, enterprise approval and data-retention policy before
  any production deployment. Global opt-in is not a DLP or tenant policy.
  Keep .env ignored by Git. Tests use fake keys except the opt-in live
  tests. Provider errors return HTTP 503 without raw provider errors.
- Verification on Python 3.12, 24 December 2026: full suite 230 passed,
  4 skipped (21 dependency warnings). Fifty-five Module 8 tests passed
  including mocked real Google SDK HTTP transport and Module 7 retrieval
  integration; two live Gemini tests skipped. The other two skips are
  opt-in real MiniLM tests. pip check: no broken requirements found.
  No actual Gemini request, shared database change, or GitHub action
  performed here. Live Swagger and real-key model verification pending.
  RUN_GEMINI_TESTS=1 opts into two live requests with synthetic content;
  quota/cost may apply. Normal tests make no Gemini calls.
- Limitations: exact quote and numeric checks establish provenance and
  limited consistency, not semantic entailment. Prompt-injection
  detection is heuristic, not exhaustive. The system may abstain on
  legitimate inputs or produce unsupported paraphrases despite checks.
  No distributed quota/rate limiter, chat history or background worker.
  Keep this demo restricted to fictional content; production needs
  per-tenant policy, DLP/privacy controls, stronger evaluation,
  monitoring, access policy review and hardened abuse prevention.

## Module: Integrated Project Intelligence

Owner: Liza

### Implemented functionality

- Database-backed project delay prediction.
- Persistent project risk profiles.
- Project progress and employee workload statistics.
- Integration with Gemini-based RAG.
- Rule-based project recommendations.
- Role-based access control for project insights.
- Graceful fallback when the RAG service is unavailable.

### API endpoint

POST /api/v1/ml/projects/{project_id}/insights

Access: Admin and Manager.

Returns:
- ML delay prediction and risk factors.
- Project statistics and employee workloads.
- Document-grounded RAG answers and source references.
- Recommended actions.
- Model and retrieval limitations.

### Testing

- Project intelligence integration: 10 passed.
- Combined regression suite: 303 passed, 2 skipped.
- Live Gemini tests excluded.
- Dependency check: no broken requirements.

### Database

- No new database migration required for this integration.
- Shared database migration application must still be verified.

### Limitations

- ML model trained on simulated project data.
- Real-world predictive accuracy is not established.
- RAG evidence may not be specific to the selected project.
- Recommendations are rule-based and require human review.
- Live Gemini integration testing remains pending.

## Final ML Experiments — Software Project Delay Prediction

Owner: Liza

### Dataset

- 4,000 simulated project records.
- 1,381 IT project records.
- 25 software-relevant candidate features.
- Timing-sensitive features excluded from the latest experiments.

### Techniques implemented

- Exploratory data analysis.
- Feature selection and leakage auditing.
- Feature engineering.
- Numerical and categorical preprocessing.
- Stratified five-fold cross-validation.
- IT-only and cross-domain training comparison.
- Logistic Regression.
- Random Forest.
- HistGradientBoosting.
- XGBoost.
- CatBoost.
- LightGBM.
- Explainable prediction factors.
- ML and RAG integration.

### Latest experiment results

Best development experiment:
- Strategy: Cross-domain training.
- Model: Logistic Regression.
- Accuracy: 69.97%.
- ROC-AUC: 66.95%.
- F1 score: 80.06%.

### Earlier dynamic model

- Accuracy: 81.88%.
- ROC-AUC: 91.85%.
- Not deployed due to potential simulation-related data leakage.

### Reproduce experiments

Install requirements-ml-experiments.txt, obtain the original
datasets and run:

python -m app.ml.audit_features
python -m app.ml.train_software_v3

### Final decision

Retain the existing deployed prediction model.
New experiments are preserved for research and learning.

Real-world predictive accuracy has not been established.

### Database verification

Projects, tasks and project risk profiles migrations were
manually applied to the shared Supabase database.

All nine application tables were verified to have RLS enabled.
All eleven expected project-related policies were present.

### Testing

- Previous automated regression suite: 303 passed, 2 skipped,
  with live Gemini tests excluded.
- Live server health verified.
- Live admin authentication verified.
- Live project creation verified.
- Full authenticated end-to-end verification not independently
  completed by Liza.

### Frontend

A separate frontend prototype exists on liza/frontend.
Authentication is connected to the backend.
Dashboard and project management still use demo data.