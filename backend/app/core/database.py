"""Shared database dependency. Owner: Megha.

Repositories receive the client from get_db and never create their own. The
real version (Module 2) returns a client carrying the caller's JWT, so that Row
Level Security applies. Until then it refuses to work.
"""

from typing import Annotated

from fastapi import Depends
from supabase import Client

from app.core.auth import CurrentUser, get_current_user
from app.core.errors import ServiceUnavailableError


def get_db(user: Annotated[CurrentUser, Depends(get_current_user)]) -> Client:
    raise ServiceUnavailableError("The database is not configured yet")
