"""External LLM boundary. Model-generated text is never trusted here."""

import logging
from dataclasses import dataclass
from threading import BoundedSemaphore

from app.ai.prompts import RESPONSE_JSON_SCHEMA, SYSTEM_INSTRUCTION
from app.core.config import Settings
from app.core.errors import AppError, ServiceUnavailableError

logger = logging.getLogger(__name__)
TIMEOUT_MS = 45_000
MAX_OUTPUT_TOKENS = 4096
# Small per-process concurrency cap, not a distributed/user quota limiter.
_slots = BoundedSemaphore(2)


class AIProviderError(AppError):
    status_code = 503
    code = "ai_provider_unavailable"


class AIConfigurationError(AppError):
    status_code = 503
    code = "ai_configuration_error"


class AIQuotaError(AppError):
    status_code = 503
    code = "ai_quota_exceeded"


@dataclass(frozen=True)
class Generation:
    raw_json: str | None
    served_model: str | None = None


def _require_config(settings: Settings) -> str:
    if not settings.gemini_allow_document_context:
        raise AIConfigurationError(
            "Gemini document context is disabled; enable it only for approved non-sensitive data"
        )
    if settings.gemini_api_key is None or not settings.gemini_api_key.get_secret_value().strip():
        raise AIConfigurationError("GEMINI_API_KEY is not configured")
    return settings.gemini_api_key.get_secret_value().strip()


def generate(settings: Settings, contents: str) -> Generation:
    """Call Gemini Developer API with no tools, bounded output and no retries."""
    key = _require_config(settings)
    if not _slots.acquire(blocking=False):
        raise ServiceUnavailableError("AI generation is busy; try again shortly")
    try:
        # Optional dependency: Liza's base/ML install still starts without it.
        try:
            from google import genai
            from google.genai import types
        except ImportError:
            raise AIConfigurationError("Install google-genai from requirements-rag.txt") from None

        try:
            config = types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                response_mime_type="application/json",
                response_json_schema=RESPONSE_JSON_SCHEMA,
                candidate_count=1,
                max_output_tokens=MAX_OUTPUT_TOKENS,
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            )
            if settings.gemini_model.startswith("gemini-3.8-flash"):
                config.thinking_config = types.ThinkingConfig(thinking_level="LOW")

            with genai.Client(
                enterprise=False,
                api_key=key,
                http_options=types.HttpOptions(
                    api_version="v1beta",
                    timeout=TIMEOUT_MS,
                    retry_options=types.HttpRetryOptions(attempts=1),
                ),
            ) as client:
                response = client.models.generate_content(
                    model=settings.gemini_model,
                    contents=contents,
                    config=config,
                )

            # A blocked/truncated/empty output is not an answer. Do not expose
            # the raw provider message, prompt, provider errors or credentials.
            candidates = response.candidates or []
            version = response.model_version
            if (
                len(candidates) != 1
                or candidates[0].finish_reason != types.FinishReason.STOP
            ):
                return Generation(None, version)
            return Generation(response.text, version)
        except Exception as exc:
            code = getattr(exc, "code", None)
            if not isinstance(code, int):
                code = getattr(exc, "status_code", None)
            logger.warning(
                "Gemini request failed (%s, status=%s)",
                type(exc).__name__, code if isinstance(code, int) else "unknown",
            )
            if code == 429:
                raise AIQuotaError("Gemini quota or rate limit exceeded; try again later") from None
            if code in (401, 403, 404):
                raise AIConfigurationError("Check the Gemini API key and configured model") from None
            raise AIProviderError("Gemini could not complete the request") from None
    finally:
        _slots.release()
