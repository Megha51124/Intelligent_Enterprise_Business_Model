"""Shared database dependency. Owner: Megha.

Repositories receive the client from get_db and never create their own.
"""

from typing import Annotated

from fastapi import Depends
from supabase import Client

from app.core.auth import CurrentUser, Identity, get_app_settings, get_current_user, get_identity
from app.core.config import Settings
from app.core.supabase import make_client


def get_db(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    identity: Annotated[Identity, Depends(get_identity)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> Client:
    """A client acting as the logged-in user, so Row Level Security applies."""
    return make_client(settings, identity.token)
