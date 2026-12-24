"""Read-only, authenticated RAG question answering."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from supabase import Client

from app.ai import service
from app.ai.schemas import AskRequest, AskResponse
from app.core.auth import CurrentUser, get_app_settings, get_current_user
from app.core.config import Settings
from app.core.database import get_db

router = APIRouter(prefix="/ai", tags=["ai"])
AuthenticatedUser = Annotated[CurrentUser, Depends(get_current_user)]
Database = Annotated[Client, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]


@router.post("/ask", response_model=AskResponse)
def ask_question(
    payload: AskRequest,
    response: Response,
    user: AuthenticatedUser,
    db: Database,
    settings: AppSettings,
) -> AskResponse:
    """Answer only from matching authorized indexed company documents."""
    response.headers["Cache-Control"] = "no-store"
    return service.ask(db, user, settings, payload)
