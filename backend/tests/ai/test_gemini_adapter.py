"""Actual SDK serialization/response handling over mocked HTTP transport.

Skipped if google-genai isn't installed, so the ML-only environment stays usable.
No real key or network calls.
"""

import json
import logging

import pytest

from app.ai import gemini
from app.ai.prompts import SYSTEM_INSTRUCTION
from app.core.config import Settings


@pytest.fixture
def mock_transport(monkeypatch):
    pytest.importorskip("google.genai")
    import httpx
    import httpx2

    calls = []
    state = {"status": 200, "finish": "STOP", "response_text": '{"status":"insufficient_evidence","claims":[]}'}

    def make_send(module):
        def send(self, request, *args, **kwargs):
            calls.append(request)
            if state["status"] != 200:
                return module.Response(
                    state["status"], request=request,
                    json={"error": {"code": state["status"], "message": "PRIVATE PROVIDER DETAILS"}},
                )
            return module.Response(
                200, request=request,
                json={
                    "candidates": [{
                        "content": {"role": "model", "parts": [{"text": state["response_text"]}]},
                        "finishReason": state["finish"], "index": 0,
                    }],
                    "modelVersion": "gemini-test-served",
                },
            )
        return send

    # The pinned SDK supports both clients. Never allow either to hit network.
    monkeypatch.setattr(httpx.Client, "send", make_send(httpx))
    monkeypatch.setattr(httpx2.Client, "send", make_send(httpx2))
    return calls, state


@pytest.fixture
def settings():
    return Settings(
        _env_file=None, environment="test", gemini_api_key="synthetic-key",
        gemini_allow_document_context=True, gemini_model="gemini-3.8-flash",
    )


def test_sdk_has_separate_system_instruction_and_json_data(settings, mock_transport):
    calls, _ = mock_transport
    data = json.dumps({"question": "Leave policy?", "sources": [{"source_id": "S1", "text": "20 days"}]})
    result = gemini.generate(settings, data)
    assert result.raw_json == '{"status":"insufficient_evidence","claims":[]}'
    assert result.served_model == "gemini-test-served"
    assert len(calls) == 1
    request = calls[0]
    assert "gemini-3.8-flash:generateContent" in str(request.url)
    assert request.headers["x-goog-api-key"] == "synthetic-key"
    body = json.loads(request.content)
    system_text = body["systemInstruction"]["parts"][0]["text"]
    assert system_text == SYSTEM_INSTRUCTION
    assert json.loads(body["contents"][0]["parts"][0]["text"]) == json.loads(data)
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    assert "responseJsonSchema" in body["generationConfig"]
    assert body["generationConfig"]["maxOutputTokens"] == 4096
    assert not body.get("tools")
    assert "synthetic-key" not in json.dumps(body)


@pytest.mark.parametrize("code,expected", [
    (429, gemini.AIQuotaError), (401, gemini.AIConfigurationError),
    (403, gemini.AIConfigurationError), (404, gemini.AIConfigurationError),
    (500, gemini.AIProviderError),
])
def test_provider_errors_have_no_private_details(settings, mock_transport, code, expected, caplog):
    calls, state = mock_transport
    state["status"] = code
    with caplog.at_level(logging.WARNING), pytest.raises(expected) as error:
        gemini.generate(settings, '{"question":"x","sources":[]}')
    assert len(calls) == 1  # no automatic retries, including 429/500
    assert "PRIVATE PROVIDER DETAILS" not in str(error.value)
    assert "synthetic-key" not in caplog.text
    assert "PRIVATE PROVIDER DETAILS" not in caplog.text


@pytest.mark.parametrize("finish", ["MAX_TOKENS", "SAFETY"])
def test_truncated_or_blocked_generation_is_not_used(settings, mock_transport, finish):
    _, state = mock_transport
    state["finish"] = finish
    assert gemini.generate(settings, "{}").raw_json is None
