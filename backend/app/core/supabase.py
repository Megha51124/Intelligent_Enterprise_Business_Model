"""Builds Supabase clients. Owner: Megha."""

from supabase import Client, ClientOptions, create_client

from app.core.config import Settings
from app.core.errors import ServiceUnavailableError


def make_client(settings: Settings, access_token: str | None = None) -> Client:
    """A new client per request, so one user's token never serves another.

    With access_token, every request (database, RPC and Storage) runs as that
    user, so Row Level Security applies.
    """
    if not settings.supabase_url or not settings.supabase_publishable_key:
        raise ServiceUnavailableError("Supabase is not configured")

    options = None
    if access_token:
        # Set at construction time: the SDK builds its database and Storage
        # clients from these headers. postgrest.auth() would miss Storage.
        options = ClientOptions(headers={"Authorization": f"Bearer {access_token}"})

    return create_client(
        settings.supabase_url, settings.supabase_publishable_key, options
    )