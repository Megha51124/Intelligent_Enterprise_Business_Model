"""Login and "who am I". Owner: Megha."""

from typing import Annotated

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, SecretStr
from supabase import AuthError

from app.core.auth import CurrentUser, get_app_settings, get_current_user, unauthorized
from app.core.config import Settings
from app.core.errors import ServiceUnavailableError
from app.core.supabase import make_client

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: SecretStr = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest, settings: Annotated[Settings, Depends(get_app_settings)]
) -> TokenResponse:
    """Supabase checks the password; this API never stores it."""
    client = make_client(settings)
    try:
        result = client.auth.sign_in_with_password(
            {"email": payload.email, "password": payload.password.get_secret_value()}
        )
    except AuthError:
        # One message for every failure, so attackers cannot discover emails.
        raise unauthorized("Incorrect email or password") from None
    except httpx.HTTPError:
        raise ServiceUnavailableError("Cannot reach the authentication service") from None

    if result.session is None:
        raise unauthorized("Incorrect email or password")
    return TokenResponse(
        access_token=result.session.access_token, expires_in=result.session.expires_in
    )


@router.get("/me", response_model=CurrentUser)
def me(user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
    return user
