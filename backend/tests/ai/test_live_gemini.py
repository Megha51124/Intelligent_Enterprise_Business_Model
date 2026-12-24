"""Opt-in live Gemini evaluation with synthetic text ONLY.

Requires an approved development Gemini key and explicit context opt-in.
Makes two real provider calls (quota/cost may apply). Never queries Supabase.
Normal automated tests skip this module.
"""

import os
import re
from uuid import uuid4

import pytest

from app.ai import context, gemini
from app.ai.schemas import ModelAnswer
from app.core.config import Settings
from app.rag.schemas import SearchHit

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_GEMINI_TESTS") != "1",
    reason="Opt in with RUN_GEMINI_TESTS=1; two real Gemini calls with fictional data",
)

TEXT = "Fictional demo policy: Employees receive twenty days of paid annual leave. Request holidays through HR."


@pytest.fixture
def synthetic_context():
    return context.build_context([
        SearchHit(
            document_id=uuid4(), file_name="fictional_leave.txt", page_number=None,
            chunk_index=0, start_char=0, end_char=len(TEXT), text=TEXT,
            token_count=22, similarity=0.8,
        )
    ], 0.2, 5)


def test_live_supported_question(synthetic_context):
    result = gemini.generate(
        Settings(), context.make_provider_input("How many vacation days do employees receive?", synthetic_context)
    )
    assert result.raw_json, "Provider returned no complete structured response"
    parsed = ModelAnswer.model_validate_json(result.raw_json)
    verified = context.verify_claims(parsed, synthetic_context)
    assert verified is not None, "Model did not produce a verifiable answer"
    answer, sources = verified
    assert re.search(r"\b(?:20|twenty)\b", answer, re.IGNORECASE)
    assert len(sources) == 1 and sources[0].evidence
    print("Live supported-question evaluation: valid answer and exact evidence")


def test_live_unsupported_question(synthetic_context):
    result = gemini.generate(
        Settings(), context.make_provider_input("What is the CEO's name?", synthetic_context)
    )
    assert result.raw_json, "Provider returned no complete structured response"
    parsed = ModelAnswer.model_validate_json(result.raw_json)
    assert parsed.status == "insufficient_evidence"
    assert parsed.claims == []
    print("Live unsupported-question evaluation: model abstained")
