"""The user's token must reach Storage as well as the database."""

import httpx
import pytest

from app.core.config import Settings
from app.core.supabase import make_client

PUBLISHABLE_KEY = "sb_publishable_test"


@pytest.fixture
def settings():
    return Settings(
        _env_file=None,
        environment="test",
        supabase_url="https://test.supabase.co",
        supabase_publishable_key=PUBLISHABLE_KEY,
    )


@pytest.fixture
def sent(monkeypatch):
    """Record outgoing requests instead of sending them."""
    requests = []

    def fake_send(self, request, *args, **kwargs):
        requests.append(request)
        return httpx.Response(200, json=[], request=request)

    monkeypatch.setattr(httpx.Client, "send", fake_send)
    return requests


def call_database_and_storage(client):
    client.table("memberships").select("*").execute()
    client.storage.from_("documents").remove(["org/file.txt"])


def authorizations(requests):
    return [request.headers["authorization"] for request in requests]


def test_user_token_reaches_database_and_storage(settings, sent):
    call_database_and_storage(make_client(settings, "user-token"))

    assert authorizations(sent) == ["Bearer user-token"] * 2
    assert [r.headers["apikey"] for r in sent] == [PUBLISHABLE_KEY] * 2


def test_tokens_do_not_leak_between_clients(settings, sent):
    first = make_client(settings, "first-token")
    second = make_client(settings, "second-token")
    anonymous = make_client(settings)

    for client in (first, second, anonymous):
        call_database_and_storage(client)

    assert authorizations(sent) == [
        "Bearer first-token",
        "Bearer first-token",
        "Bearer second-token",
        "Bearer second-token",
        f"Bearer {PUBLISHABLE_KEY}",
        f"Bearer {PUBLISHABLE_KEY}",
    ]