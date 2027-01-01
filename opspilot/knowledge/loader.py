"""Document loading and chunking for OpsPilot runbooks and historical incidents."""

from dataclasses import dataclass, field
from pathlib import Path
import re

DEFAULT_KB_ROOT = Path(__file__).resolve().parents[2] / "knowledge_base"


@dataclass(frozen=True)
class KnowledgeDocument:
    """A single operational knowledge document (runbook or historical incident)."""

    doc_id: str
    doc_type: str  # "runbook" | "historical_incident"
    title: str
    content: str
    source_path: str
    tags: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class KnowledgeChunk:
    """A chunk of a knowledge document with preserved provenance metadata."""

    chunk_id: str
    doc_id: str
    doc_type: str
    title: str
    content: str
    source_path: str
    chunk_index: int
    tags: tuple[str, ...] = field(default_factory=tuple)


def _extract_title(text: str, fallback: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return fallback


def _extract_tags(text: str) -> tuple[str, ...]:
    match = re.search(r"^Tags:\s*(.+)$", text, flags=re.IGNORECASE | re.MULTILINE)
    if not match:
        return ()
    return tuple(t.strip().lower() for t in match.group(1).split(",") if t.strip())


def load_knowledge_documents(root: Path | None = None) -> list[KnowledgeDocument]:
    """Load runbooks and historical incidents from disk, strictly excluding ground-truth data."""
    kb_root = (root or DEFAULT_KB_ROOT).resolve()
    docs: list[KnowledgeDocument] = []
    subdirs = (
        ("runbooks", "runbook"),
        ("historical_incidents", "historical_incident"),
    )
    for folder, doc_type in subdirs:
        target = kb_root / folder
        if not target.exists():
            continue
        for path in sorted(target.glob("*.md")):
            # Defense-in-depth: never index evaluation ground-truth files
            if "ground_truth" in path.name.lower() or "evaluation" in path.name.lower():
                continue
            text = path.read_text(encoding="utf-8").strip()
            if not text:
                continue
            doc_id = f"{doc_type}:{path.stem}"
            title = _extract_title(text, path.stem.replace("_", " ").title())
            tags = _extract_tags(text)
            try:
                rel_path = str(path.relative_to(kb_root)).replace("\\", "/")
            except ValueError:
                rel_path = path.name
            docs.append(
                KnowledgeDocument(
                    doc_id=doc_id,
                    doc_type=doc_type,
                    title=title,
                    content=text,
                    source_path=rel_path,
                    tags=tags,
                )
            )
    return docs


def chunk_document(
    doc: KnowledgeDocument,
    chunk_size: int = 600,
    overlap: int = 80,
) -> list[KnowledgeChunk]:
    """Split a document into overlapping character-bounded chunks preserving metadata."""
    text = doc.content.strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [
            KnowledgeChunk(
                chunk_id=f"{doc.doc_id}#0",
                doc_id=doc.doc_id,
                doc_type=doc.doc_type,
                title=doc.title,
                content=text,
                source_path=doc.source_path,
                chunk_index=0,
                tags=doc.tags,
            )
        ]

    chunks: list[KnowledgeChunk] = []
    step = max(1, chunk_size - overlap)
    start = 0
    idx = 0
    while start < len(text):
        piece = text[start : start + chunk_size].strip()
        if piece:
            chunks.append(
                KnowledgeChunk(
                    chunk_id=f"{doc.doc_id}#{idx}",
                    doc_id=doc.doc_id,
                    doc_type=doc.doc_type,
                    title=doc.title,
                    content=piece,
                    source_path=doc.source_path,
                    chunk_index=idx,
                    tags=doc.tags,
                )
            )
            idx += 1
        start += step
    return chunks
