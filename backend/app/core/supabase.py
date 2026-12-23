"""Builds Supabase clients. Owner: Megha."""

from supabase import Client, create_client

from app.core.config import Settings
from app.core.errors import ServiceUnavailableError


def make_client(settings: Settings, access_token: str | None = None) -> Client:
    """A new client per request, so one user's token never serves another.

    With access_token, queries run as that user and Row Level Security applies.
    """
    if not settings.supabase_url or not settings.supabase_publishable_key:
        raise ServiceUnavailableError("Supabase is not configured")

    client = create_client(settings.supabase_url, settings.supabase_publishable_key)
    if access_token:
        client.postgrest.auth(access_token)
    return client
