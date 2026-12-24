"""Module 7 routes for indexing and semantic search. Owner: Megha."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from supabase import Client

from app.core.auth import CurrentUser, get_current_user, require_roles
from app.core.database import get_db
from app.rag import service
from app.rag.schemas import IndexResponse, SearchRequest, SearchResponse

router = APIRouter(prefix="/rag", tags=["rag"])

AuthenticatedUser = Annotated[CurrentUser, Depends(get_current_user)]
ManagerUser = Annotated[CurrentUser, Depends(require_roles("admin", "manager"))]
Database = Annotated[Client, Depends(get_db)]


@router.post("/documents/{document_id}/index", response_model=IndexResponse)
def index_document(document_id: UUID, user: ManagerUser, db: Database) -> IndexResponse:
    """Generate embeddings for a ready document; safely replace previous chunks."""
    return service.index_document(db, user, document_id)


@router.post("/search", response_model=SearchResponse)
def search_documents(
    payload: SearchRequest,
    response: Response,
    user: AuthenticatedUser,
    db: Database,
) -> SearchResponse:
    """Search indexed, ready documents within the logged-in organization."""
    response.headers["Cache-Control"] = "no-store"
    return service.search_documents(db, user, payload)
