"""Routes for documents. Owner: Megha."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, UploadFile, status
from supabase import Client

from app.core.auth import CurrentUser, get_current_user, require_roles
from app.core.database import get_db
from app.documents import service
from app.documents.schemas import DocumentChunksResponse, DocumentResponse, DownloadResponse

router = APIRouter(prefix="/documents", tags=["documents"])

AuthenticatedUser = Annotated[CurrentUser, Depends(get_current_user)]
ManagerUser = Annotated[CurrentUser, Depends(require_roles("admin", "manager"))]
Database = Annotated[Client, Depends(get_db)]


@router.post("", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
def upload_document(file: UploadFile, user: ManagerUser, db: Database) -> DocumentResponse:
    """Upload a PDF or UTF-8 text file (10 MB maximum)."""
    # Read one byte past the limit: enough to detect an oversized file.
    content = file.file.read(service.MAX_FILE_BYTES + 1)
    return service.upload_document(db, user, file.filename, content)


@router.get("", response_model=list[DocumentResponse])
def list_documents(
    user: AuthenticatedUser,
    db: Database,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[DocumentResponse]:
    return service.list_documents(db, user, limit, offset)


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(document_id: UUID, user: AuthenticatedUser, db: Database) -> DocumentResponse:
    """Includes the indexing status."""
    return service.get_document(db, user, document_id)


@router.get("/{document_id}/download", response_model=DownloadResponse)
def download_document(document_id: UUID, user: AuthenticatedUser, db: Database) -> DownloadResponse:
    """A signed link that works for 60 seconds."""
    return service.get_download_url(db, user, document_id)


@router.delete(
    "/{document_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response
)
def delete_document(document_id: UUID, user: ManagerUser, db: Database) -> Response:
    service.delete_document(db, user, document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/{document_id}/chunks", response_model=DocumentChunksResponse)
def preview_chunks(
    document_id: UUID,
    response: Response,
    user: AuthenticatedUser,
    db: Database,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DocumentChunksResponse:
    """Preview normalized, overlapping chunks of a ready document (read-only)."""
    response.headers["Cache-Control"] = "no-store"
    return service.preview_chunks(db, user, document_id, limit, offset)
