"""Knowledge base retrieval using ChromaDB+SentenceTransformers when enabled, or lexical search."""

from dataclasses import dataclass
from functools import lru_cache
import math
from pathlib import Path
import re
from typing import Any

from opspilot.knowledge.loader import (
    DEFAULT_KB_ROOT,
    KnowledgeChunk,
    KnowledgeDocument,
    chunk_document,
    load_knowledge_documents,
)

_TOKEN_RE = re.compile(r"[a-z0-9_]+")
_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "are", "was",
        "were", "has", "have", "not", "but", "into", "when", "then", "also",
    }
)


@dataclass(frozen=True)
class RetrievalResult:
    """A single retrieved knowledge passage with score and source reference."""

    chunk_id: str
    doc_id: str
    doc_type: str
    title: str
    source_path: str
    content: str
    score: float
    tags: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "doc_id": self.doc_id,
            "doc_type": self.doc_type,
            "title": self.title,
            "source_path": self.source_path,
            "content": self.content,
            "score": round(self.score, 4),
            "tags": list(self.tags),
        }


def _tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall(text.lower()) if len(t) > 1 and t not in _STOPWORDS]


class KnowledgeBase:
    """Index and search operational runbooks and historical incidents."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = (root or DEFAULT_KB_ROOT).resolve()
        self.documents: list[KnowledgeDocument] = load_knowledge_documents(self.root)
        self.chunks: list[KnowledgeChunk] = []
        for doc in self.documents:
            self.chunks.extend(chunk_document(doc))

        # Precompute simple IDF weights for deterministic lexical retrieval
        self._doc_tokens: list[set[str]] = [
            set(_tokenize(f"{c.title} {' '.join(c.tags)} {c.content}")) for c in self.chunks
        ]
        n = max(1, len(self.chunks))
        df: dict[str, int] = {}
        for tok_set in self._doc_tokens:
            for tok in tok_set:
                df[tok] = df.get(tok, 0) + 1
        self._idf: dict[str, float] = {
            tok: math.log((n + 1) / (freq + 1)) + 1.0 for tok, freq in df.items()
        }

    def list_documents(self, doc_type: str | None = None) -> list[dict[str, Any]]:
        docs = self.documents
        if doc_type:
            wanted = doc_type.strip().lower()
            docs = [d for d in docs if d.doc_type == wanted]
        return [
            {
                "doc_id": d.doc_id,
                "doc_type": d.doc_type,
                "title": d.title,
                "source_path": d.source_path,
                "tags": list(d.tags),
            }
            for d in docs
        ]

    def retrieve(
        self,
        query: str,
        top_k: int = 3,
        doc_type: str | None = None,
        min_score: float = 0.15,
    ) -> dict[str, Any]:
        """Retrieve relevant knowledge passages with weak-match detection."""
        q_tokens = set(_tokenize(query))
        if not q_tokens or not self.chunks:
            return {"query": query, "results": [], "weak_match": True, "backend": "lexical_idf"}

        max_possible = sum(self._idf.get(t, 1.0) for t in q_tokens) or 1.0
        scored: list[RetrievalResult] = []
        wanted_type = doc_type.strip().lower() if doc_type else None

        for chunk, tok_set in zip(self.chunks, self._doc_tokens):
            if wanted_type and chunk.doc_type != wanted_type:
                continue
            overlap = q_tokens & tok_set
            if not overlap:
                continue
            score = sum(self._idf.get(t, 1.0) for t in overlap) / max_possible
            scored.append(
                RetrievalResult(
                    chunk_id=chunk.chunk_id,
                    doc_id=chunk.doc_id,
                    doc_type=chunk.doc_type,
                    title=chunk.title,
                    source_path=chunk.source_path,
                    content=chunk.content,
                    score=score,
                    tags=chunk.tags,
                )
            )

        scored.sort(key=lambda r: r.score, reverse=True)
        top = scored[: max(1, min(top_k, 10))]
        weak_match = (not top) or (top[0].score < min_score)
        return {
            "query": query,
            "results": [r.to_dict() for r in top],
            "weak_match": weak_match,
            "backend": "lexical_idf",
        }

    def index_chroma(self, persist_dir: str, collection_name: str = "opspilot_kb") -> int:
        """Index chunks into ChromaDB using SentenceTransformers embeddings."""
        import chromadb
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer("all-MiniLM-L6-v2")
        client = chromadb.PersistentClient(path=persist_dir)
        collection = client.get_or_create_collection(name=collection_name)

        ids = [c.chunk_id for c in self.chunks]
        texts = [c.content for c in self.chunks]
        embeddings = model.encode(texts).tolist()
        metadatas = [
            {
                "doc_id": c.doc_id,
                "doc_type": c.doc_type,
                "title": c.title,
                "source_path": c.source_path,
                "chunk_index": c.chunk_index,
                "tags": ",".join(c.tags),
            }
            for c in self.chunks
        ]
        collection.upsert(ids=ids, documents=texts, embeddings=embeddings, metadatas=metadatas)
        return len(ids)


@lru_cache
def get_knowledge_base() -> KnowledgeBase:
    """Return cached default KnowledgeBase instance."""
    return KnowledgeBase()
