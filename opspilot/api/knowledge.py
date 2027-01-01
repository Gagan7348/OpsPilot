"""Knowledge base browsing and search API (Phase 8)."""

from fastapi import APIRouter, Query

from opspilot.knowledge.store import get_knowledge_base

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


@router.get("")
def list_knowledge_docs(
    doc_type: str | None = Query(default=None, pattern="^(runbook|historical_incident)$"),
) -> dict:
    docs = get_knowledge_base().list_documents(doc_type=doc_type)
    return {"count": len(docs), "documents": docs}


@router.get("/search")
def search_knowledge(
    q: str = Query(min_length=2, max_length=300),
    top_k: int = Query(default=3, ge=1, le=10),
    doc_type: str | None = Query(default=None, pattern="^(runbook|historical_incident)$"),
) -> dict:
    return get_knowledge_base().retrieve(query=q, top_k=top_k, doc_type=doc_type)
