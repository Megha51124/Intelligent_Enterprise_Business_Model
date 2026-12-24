from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration, read from environment variables or .env."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Intelligent Enterprise Management System"
    # Safe default: if nobody configures it, behave like production.
    environment: Literal["development", "test", "production"] = "production"
    api_v1_prefix: str = "/api/v1"
    # Needed from Module 2 onwards.
    supabase_url: str | None = None
    supabase_publishable_key: str | None = None

    # Module 8: external generation is explicitly disabled by default.
    # SecretStr keeps the key masked in repr()/logs.
    gemini_api_key: SecretStr | None = None
    gemini_model: str = Field(default="gemini-3.5-flash-lite", min_length=1, max_length=100)
    gemini_allow_document_context: bool = False

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    """Build Settings once and reuse it."""
    return Settings()
