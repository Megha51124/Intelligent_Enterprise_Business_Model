"""Fast Module 7 tests: real chunking/service/API logic, fake encoder and RPC."""

import re
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest

from app.core.database import get_db
from app.core.errors import ServiceUnavailableError
from app.documents import repository as doc_repo
from app.documents.processing import ExtractedPage, NoExtractableTextError, ProcessingLimitError
from app.rag import chunking, embeddings, repository


INDEX = "/api/v1/rag/documents/{}/index"
SEARCH = "/api/v1/rag/search"


def unit_vector(axis=0):
    return [float(i == axis) for i in range(embeddings.DIMENSION)]


class FakeEncoder:
    """Deterministic word offsets and unit vectors; not a trained model."""

    def token_offsets(self, text):
        return [(m.start(), m.end()) for m in re.finditer(r"\S+", text)]

    def token_count(self, text):
        return len(self.token_offsets(text))

    def embed(self, texts):
        return [
            unit_vector(1 if "salary" in text.lower() else 0)
            for text in texts
        ]


# Token windows and model-output validation -----------------------------------


def test_token_overlap_offsets():
    text = "one two three four five six seven eight"
    chunks = chunking.chunk_for_index([ExtractedPage(1, text)], FakeEncoder(), 4, 2)
    assert [c.text for c in chunks] == [
        "one two three four", "three four five six", "five six seven eight"
    ]
    assert [c.chunk_index for c in chunks] == [0, 1, 2]
    assert [c.token_count for c in chunks] == [4, 4, 4]
    assert all(c.page_number == 1 and text[c.start_char:c.end_char] == c.text for c in chunks)


def test_page_local_chunks_keep_physical_page_numbers():
    chunks = chunking.chunk_for_index([
        ExtractedPage(1, "First page"), ExtractedPage(2, ""), ExtractedPage(3, "Third page")
    ], FakeEncoder(), 3, 1)
    assert [(c.chunk_index, c.page_number, c.text) for c in chunks] == [
        (0, 1, "First page"), (1, 3, "Third page")
    ]


def test_txt_default_window_and_overlap():
    text = " ".join(f"word{i}" for i in range(250))
    chunks = chunking.chunk_for_index([ExtractedPage(None, text)], FakeEncoder())
    assert [c.token_count for c in chunks] == [200, 90]
    assert chunks[0].text.split()[-40:] == chunks[1].text.split()[:40]
    assert all(c.page_number is None for c in chunks)


@pytest.mark.parametrize("size,overlap", [(0, 0), (4, -1), (4, 4), (255, 1)])
def test_invalid_token_settings(size, overlap):
    with pytest.raises(ValueError):
        chunking.chunk_for_index([ExtractedPage(None, "words")], FakeEncoder(), size, overlap)


def test_empty_tokenized_document():
    with pytest.raises(NoExtractableTextError):
        chunking.chunk_for_index([ExtractedPage(None, " ")], FakeEncoder())


def test_chunk_count_cap(monkeypatch):
    monkeypatch.setattr(chunking, "MAX_INDEX_CHUNKS", 2)
    with pytest.raises(ProcessingLimitError):
        chunking.chunk_for_index([ExtractedPage(None, "a b c")], FakeEncoder(), 1, 0)


def test_long_single_token_cap(monkeypatch):
    monkeypatch.setattr(chunking, "MAX_CHUNK_CHARACTERS", 5)
    with pytest.raises(ProcessingLimitError):
        chunking.chunk_for_index([ExtractedPage(None, "abcdefgh")], FakeEncoder())


def test_retokenization_budget_and_forward_progress():
    class Retokenizer(FakeEncoder):
        def token_count(self, text):
            # A sliced subword can become multiple pieces in isolation.
            return super().token_count(text) + 1
    text = "a b c d e f"
    chunks = chunking.chunk_for_index([ExtractedPage(None, text)], Retokenizer(), 3, 2)
    assert chunks[-1].end_char == len(text)
    assert all(c.token_count <= 3 for c in chunks)
    assert all(a.start_char < b.start_char for a, b in zip(chunks, chunks[1:]))


def test_embedding_shape_and_norm():
    assert embeddings.embed_texts(FakeEncoder(), ["leave", "salary"]) == [
        unit_vector(), unit_vector(1)
    ]


@pytest.mark.parametrize("bad", [
    [], [[0.1]], [[0.0] * 384], [[float("nan")] * 384], [[float("inf")] * 384], [[1.0] * 384]
])
def test_bad_model_output_is_controlled(bad):
    encoder = FakeEncoder()
    encoder.embed = lambda texts: bad
    with pytest.raises(ServiceUnavailableError):
        embeddings.embed_texts(encoder, ["leave"])


# API tests with a fake database. SQL/RLS itself has separate integration checks.


@pytest.fixture
def rag_backend(app, monkeypatch):
    org = uuid4()
    doc_id = uuid4()
    content = b"Leave policy: employees receive 20 days of paid holiday."
    state = SimpleNamespace(
        org=org, doc_id=doc_id, content=content, calls=[], rows=[], run=None,
        claim=True, finish_error=False, search_error=False,
        row={
            "organization_id": str(org), "status": "ready", "index_status": "pending",
            "storage_path": f"{org}/{doc_id}.txt", "mime_type": "text/plain",
            "size_bytes": len(content), "file_name": "policy.txt",
        },
    )

    def find(_db, org_id, document_id):
        state.calls.append("find")
        return state.row if (org_id, document_id) == (org, doc_id) else None

    def claim(_db, document_id, run_id):
        state.calls.append("claim")
        if not state.claim:
            return False
        assert document_id == doc_id
        state.run = run_id
        state.row["index_status"] = "processing"
        return True

    def download(_db, path):
        assert path == state.row["storage_path"]
        state.calls.append("download")
        return state.content

    def finish(_db, document_id, run_id, chunks):
        state.calls.append("finish")
        assert (document_id, run_id) == (doc_id, state.run)
        assert state.row["index_status"] == "processing"
        if state.finish_error:
            raise httpx.ConnectError("private error")
        state.rows = chunks
        state.row["index_status"] = "indexed"
        return len(chunks)

    def fail(_db, document_id, run_id):
        state.calls.append("fail")
        assert (document_id, run_id) == (doc_id, state.run)
        state.row["index_status"] = "failed"
        return True

    def match(_db, vector, top_k, min_similarity, document_id):
        state.calls.append("match")
        if state.search_error:
            raise httpx.ConnectError("private error")
        if document_id and document_id != doc_id:
            return []
        if state.row["index_status"] != "indexed":
            return []
        matches = []
        for chunk in state.rows:
            similarity = sum(a*b for a, b in zip(vector, chunk["embedding"]))
            if similarity >= min_similarity:
                matches.append({
                    **{k: v for k, v in chunk.items() if k != "embedding"},
                    "file_name": state.row["file_name"], "document_id": str(doc_id),
                    "similarity": similarity,
                })
        return sorted(matches, key=lambda x: -x["similarity"])[:top_k]

    monkeypatch.setattr(doc_repo, "get_document", find)
    monkeypatch.setattr(doc_repo, "download_file", download)
    monkeypatch.setattr(repository, "claim_index", claim)
    monkeypatch.setattr(repository, "finish_index", finish)
    monkeypatch.setattr(repository, "fail_index", fail)
    monkeypatch.setattr(repository, "match_chunks", match)
    monkeypatch.setattr(embeddings, "get_encoder", lambda: FakeEncoder())
    app.dependency_overrides[get_db] = lambda: object()
    return state


@pytest.mark.parametrize("role", ["admin", "manager"])
def test_index_and_reindex(client, login_as, rag_backend, role):
    s = rag_backend
    login_as(role, organization_id=s.org)
    for _ in range(2):
        response = client.post(INDEX.format(s.doc_id))
        assert response.status_code == 200
        data = response.json()
        assert data["embedding_dimensions"] == 384
        assert data["embedding_revision"] == embeddings.MODEL_REVISION
        assert data["index_status"] == "indexed" and data["chunk_count"] == 1
        assert len(s.rows) == 1 and len(s.rows[0]["embedding"]) == 384
    assert s.calls == ["find", "claim", "download", "finish"] * 2


def test_employee_cannot_index(client, login_as, rag_backend):
    login_as("employee", organization_id=rag_backend.org)
    assert client.post(INDEX.format(rag_backend.doc_id)).status_code == 403
    assert rag_backend.calls == []


def test_index_requires_login(client, rag_backend):
    assert client.post(INDEX.format(rag_backend.doc_id)).status_code == 401


def test_cross_org_index_is_hidden_before_claim(client, login_as, rag_backend):
    login_as("manager")
    assert client.post(INDEX.format(rag_backend.doc_id)).status_code == 404
    assert rag_backend.calls == ["find"]


def test_nonready_index_is_rejected(client, login_as, rag_backend):
    s = rag_backend
    login_as("manager", organization_id=s.org)
    s.row["status"] = "deleting"
    assert client.post(INDEX.format(s.doc_id)).status_code == 409
    assert s.calls == ["find"]


def test_concurrent_index_conflict(client, login_as, rag_backend):
    s = rag_backend
    login_as("manager", organization_id=s.org)
    s.claim = False
    assert client.post(INDEX.format(s.doc_id)).status_code == 409
    assert s.calls == ["find", "claim"]


def test_blank_document_marks_failed(client, login_as, rag_backend):
    s = rag_backend
    login_as("manager", organization_id=s.org)
    s.content = b"  "
    s.row["size_bytes"] = 2
    assert client.post(INDEX.format(s.doc_id)).status_code == 422
    assert s.row["index_status"] == "failed"
    assert s.calls == ["find", "claim", "download", "fail"]


def test_download_size_mismatch_marks_failed(client, login_as, rag_backend):
    s = rag_backend
    login_as("manager", organization_id=s.org)
    s.content = b"truncated"
    assert client.post(INDEX.format(s.doc_id)).status_code == 503
    assert s.row["index_status"] == "failed"
    assert s.calls[-1] == "fail"


def test_model_unavailable_marks_failed(client, login_as, rag_backend, monkeypatch):
    s = rag_backend
    login_as("manager", organization_id=s.org)
    def unavailable():
        raise ServiceUnavailableError("model unavailable")
    monkeypatch.setattr(embeddings, "get_encoder", unavailable)
    assert client.post(INDEX.format(s.doc_id)).status_code == 503
    assert s.row["index_status"] == "failed"


def test_finish_failure_marks_failed(client, login_as, rag_backend):
    s = rag_backend
    login_as("manager", organization_id=s.org)
    s.finish_error = True
    response = client.post(INDEX.format(s.doc_id))
    assert response.status_code == 503
    assert "private error" not in response.text
    assert s.row["index_status"] == "failed" and s.rows == []
    assert s.calls[-2:] == ["finish", "fail"]


@pytest.mark.parametrize("role", ["admin", "manager", "employee"])
def test_semantic_search_response(client, login_as, rag_backend, role):
    s = rag_backend
    login_as("admin", organization_id=s.org)
    assert client.post(INDEX.format(s.doc_id)).status_code == 200
    login_as(role, organization_id=s.org)
    response = client.post(SEARCH, json={"query": "How much holiday?", "top_k": 3})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert data["total_matches"] == 1
    hit = data["matches"][0]
    assert hit["text"].startswith("Leave policy") and hit["similarity"] == 1.0
    assert hit["document_id"] == str(s.doc_id) and hit["page_number"] is None
    assert "embedding" not in hit and "organization_id" not in hit


def test_insufficient_similarity_and_filter(client, login_as, rag_backend):
    s = rag_backend
    login_as("admin", organization_id=s.org)
    assert client.post(INDEX.format(s.doc_id)).status_code == 200
    assert client.post(SEARCH, json={"query": "salary", "min_similarity": 0.5}).json()["matches"] == []
    assert client.post(SEARCH, json={"query": "leave", "document_id": str(uuid4())}).json()["matches"] == []


def test_search_empty_index(client, login_as, rag_backend):
    login_as("employee", organization_id=rag_backend.org)
    response = client.post(SEARCH, json={"query": "leave"})
    assert response.status_code == 200 and response.json()["matches"] == []


def test_search_needs_login(client, rag_backend):
    assert client.post(SEARCH, json={"query": "leave"}).status_code == 401


@pytest.mark.parametrize("body", [
    {"query": ""}, {"query": "   "}, {"query": "a", "top_k": 0},
    {"query": "a", "top_k": 21}, {"query": "a", "min_similarity": 1.1},
    {"query": "a", "min_similarity": -1.1}, {"query": "a", "organization_id": str(uuid4())},
])
def test_search_validation(client, login_as, rag_backend, body):
    login_as("employee", organization_id=rag_backend.org)
    assert client.post(SEARCH, json=body).status_code == 422
    assert rag_backend.calls == []


def test_overlong_query_not_truncated(client, login_as, rag_backend):
    login_as("employee", organization_id=rag_backend.org)
    response = client.post(SEARCH, json={"query": " ".join(["word"] * 255)})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "query_too_long"
    assert rag_backend.calls == []


def test_vector_database_failure(client, login_as, rag_backend):
    login_as("employee", organization_id=rag_backend.org)
    rag_backend.search_error = True
    response = client.post(SEARCH, json={"query": "leave"})
    assert response.status_code == 503
    assert "private error" not in response.text


def test_rpc_payload_uses_no_caller_organization():
    calls = []
    class FakeDb:
        def rpc(self, name, args):
            calls.append((name, args))
            return SimpleNamespace(execute=lambda: SimpleNamespace(data=[]))
    db = FakeDb()
    repository.match_chunks(db, unit_vector(), 3, 0.3, None)
    name, args = calls[0]
    assert name == "match_document_chunks"
    assert "organization_id" not in args
    assert args["p_match_count"] == 3
    assert args["p_query_embedding"].startswith("[1.0,")


def test_real_sdk_rpc_serialization_and_jwt_forwarding(monkeypatch):
    """Exercise Supabase's genuine request serialization with mocked transport."""
    import json
    from app.core.config import Settings
    from app.core.supabase import make_client

    requests = []
    replies = iter([True, 1, False, []])

    def fake_send(self, request, *args, **kwargs):
        requests.append(request)
        return httpx.Response(200, json=next(replies), request=request)

    monkeypatch.setattr(httpx.Client, "send", fake_send)
    settings = Settings(
        _env_file=None, environment="test",
        supabase_url="https://test.supabase.co",
        supabase_publishable_key="sb_publishable_test",
    )
    db = make_client(settings, "user-token")
    doc, run = uuid4(), uuid4()
    assert repository.claim_index(db, doc, run) is True
    assert repository.finish_index(db, doc, run, [{"embedding": unit_vector()}]) == 1
    assert repository.fail_index(db, doc, run) is False
    assert repository.match_chunks(db, unit_vector(), 5, 0.3, None) == []
    assert len(requests) == 4
    assert all(r.headers["authorization"] == "Bearer user-token" for r in requests)
    assert all(r.headers["apikey"] == "sb_publishable_test" for r in requests)
    assert json.loads(requests[0].content) == {"p_document_id": str(doc), "p_run_id": str(run)}
    search = json.loads(requests[-1].content)
    assert json.loads(search["p_query_embedding"]) == unit_vector()
    assert search["p_document_id"] is None
