"""Unit tests for Phase 8 Knowledge Base and RAG retrieval."""

from fastapi.testclient import TestClient

from opspilot.agents.nodes import knowledge_retrieval_node
from opspilot.knowledge.loader import DEFAULT_KB_ROOT, chunk_document, load_knowledge_documents
from opspilot.knowledge.store import KnowledgeBase
from opspilot.main import app


def test_loads_runbooks_and_historical_incidents_without_ground_truth():
    docs = load_knowledge_documents()
    runbooks = [d for d in docs if d.doc_type == "runbook"]
    historical = [d for d in docs if d.doc_type == "historical_incident"]
    assert len(runbooks) >= 10
    assert len(historical) >= 10

    # Ground-truth isolation check
    assert not any("ground_truth" in d.source_path.lower() for d in docs)
    assert not (DEFAULT_KB_ROOT / "ground_truth").exists()


def test_chunking_preserves_metadata():
    docs = load_knowledge_documents()
    sample = docs[0]
    chunks = chunk_document(sample, chunk_size=120, overlap=20)
    assert len(chunks) >= 1
    assert all(c.doc_id == sample.doc_id for c in chunks)
    assert all(c.source_path == sample.source_path for c in chunks)
    assert all(c.doc_type == sample.doc_type for c in chunks)


def test_retrieval_relevance_and_weak_match():
    kb = KnowledgeBase()
    res = kb.retrieve("payment service 503 database connection pool exhaustion", top_k=3)
    assert res["weak_match"] is False
    assert len(res["results"]) >= 1
    top_paths = [r["source_path"] for r in res["results"]]
    assert any("db_pool_exhaustion" in p or "pool_exhaustion" in p for p in top_paths)

    weak = kb.retrieve("quantum banana telescope nebula", top_k=3)
    assert weak["weak_match"] is True
    assert weak["results"] == []


def test_knowledge_retrieval_node_returns_sources():
    out = knowledge_retrieval_node(
        {
            "title": "Payment 503 pool timeout",
            "description": "QueuePool limit reached in postgres",
            "step_count": 0,
            "audit_events": [],
        }
    )
    findings = out["knowledge_findings"]
    assert findings["status"] == "ok"
    assert findings["weak_match"] is False
    assert len(findings["sources"]) >= 1
    assert out["step_count"] == 1


def test_knowledge_api_endpoints():
    with TestClient(app) as client:
        listed = client.get("/knowledge")
        assert listed.status_code == 200
        assert listed.json()["count"] >= 20

        only_rb = client.get("/knowledge", params={"doc_type": "runbook"})
        assert only_rb.status_code == 200
        assert only_rb.json()["count"] >= 10
        assert all(d["doc_type"] == "runbook" for d in only_rb.json()["documents"])

        searched = client.get("/knowledge/search", params={"q": "database pool exhaustion", "top_k": 2})
        assert searched.status_code == 200
        assert searched.json()["weak_match"] is False
        assert len(searched.json()["results"]) == 2
