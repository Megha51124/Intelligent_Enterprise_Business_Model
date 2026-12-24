"""Opt-in real MiniLM smoke test and tiny retrieval evaluation.

PowerShell: $env:RUN_MODEL_TESTS = "1"; python -m pytest tests/rag/test_retrieval_model.py -q -s
Default offline suite skips it, so model downloads are never implicit in tests.
"""

import math
import os

import pytest

from app.documents.processing import ExtractedPage
from app.rag import chunking, embeddings

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_MODEL_TESTS") != "1",
    reason="Opt in with RUN_MODEL_TESTS=1 after installing requirements-rag.txt",
)


def test_real_minilm_retrieval_quality():
    encoder = embeddings.get_encoder()
    passages = [
        "Employees receive twenty days of paid annual leave. Request holidays through HR.",
        "Monthly salaries are transferred to employee bank accounts on the last business day.",
        "All employees must change their passwords and enable multi-factor authentication.",
    ]
    cases = [
        ("How many vacation days do I get?", 0),
        ("When will my pay be deposited?", 1),
        ("How can staff secure their login accounts?", 2),
    ]
    chunks = chunking.chunk_for_index([
        ExtractedPage(i+1, text) for i, text in enumerate(passages)
    ], encoder)
    vectors = embeddings.embed_texts(encoder, [c.text for c in chunks])
    query_vectors = embeddings.embed_texts(encoder, [q for q, _ in cases])
    ranks = []
    for (query, expected), vector in zip(cases, query_vectors):
        scores = [sum(a*b for a, b in zip(vector, v)) for v in vectors]
        ranked = sorted(range(len(scores)), key=lambda i: -scores[i])
        rank = ranked.index(expected) + 1
        ranks.append(rank)
        print(f"{query}: expected={expected}, rank={rank}, top_score={scores[ranked[0]]:.3f}")
    recall_at_1 = sum(rank == 1 for rank in ranks) / len(ranks)
    mrr = sum(1.0 / rank for rank in ranks) / len(ranks)
    print(f"Recall@1={recall_at_1:.3f}, MRR={mrr:.3f} (3 synthetic labeled queries)")
    assert all(len(v) == 384 and math.isclose(sum(x*x for x in v), 1, rel_tol=0.01) for v in vectors)
    assert recall_at_1 >= 2/3
    assert mrr >= 0.75


def test_real_tokenizer_never_exceeds_budget():
    encoder = embeddings.get_encoder()
    text = ("Tokenization: employees submit travel reimbursement receipts and international "
            "expense claims (₹500). " * 80).strip()
    chunks = chunking.chunk_for_index([ExtractedPage(1, text)], encoder)
    assert len(chunks) > 1
    assert all(c.token_count <= 200 for c in chunks)
    assert all(c.text == text[c.start_char:c.end_char] for c in chunks)
    assert chunks[-1].end_char == len(text)
    assert len(embeddings.embed_texts(encoder, [c.text for c in chunks])) == len(chunks)
