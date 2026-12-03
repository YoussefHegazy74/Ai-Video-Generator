"""Document-scoped retrieval and context selection for student chat."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from ..rag.embeddings import EmbeddingService
from ..rag.vector_store import ChromaKnowledgeStore, RetrievedChunk
from .config import AssistantConfig
from .errors import RetrievalError

_TOKEN_RE = re.compile(r"[A-Za-z0-9\u0600-\u06FF]+")
_PAGE_RE = re.compile(r"(?:page|صفحة|الصفحة)\s*(\d{1,4})", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class EvidenceChunk:
    chunk: RetrievedChunk
    score: float
    lexical_overlap: float


@dataclass(frozen=True, slots=True)
class RetrievalResult:
    document_id: str
    query: str
    evidence: tuple[EvidenceChunk, ...]
    candidate_count: int
    context_chars: int
    top_similarity: float
    page_filter: int | None = None

    @property
    def citations(self) -> tuple[RetrievedChunk, ...]:
        return tuple(item.chunk for item in self.evidence)

    def metadata(self) -> dict[str, Any]:
        return {
            "document_id": self.document_id,
            "retrieved_chunks": len(self.evidence),
            "candidate_chunks": self.candidate_count,
            "top_similarity": round(self.top_similarity, 4),
            "context_chars": self.context_chars,
            "retrieval_mode": "vector+lexical_rerank",
            "page_filter": self.page_filter,
        }


class StudentRetriever:
    """Retrieve and select non-duplicated, document-scoped evidence."""

    def __init__(
        self,
        store: ChromaKnowledgeStore,
        embeddings: EmbeddingService,
        config: AssistantConfig,
    ) -> None:
        self._store = store
        self._embeddings = embeddings
        self._config = config

    def retrieve(self, document_id: str, query: str) -> RetrievalResult:
        if not document_id:
            raise RetrievalError("document_id is required for retrieval.")
        if not query.strip():
            raise RetrievalError("query is required for retrieval.")
        page_match = _PAGE_RE.search(query)
        page_filter = int(page_match.group(1)) if page_match else None
        where = None
        if page_filter is not None:
            where = {
                "$and": [
                    {"document_id": document_id},
                    {"page_number": page_filter},
                ]
            }
        try:
            embedding = self._embeddings.embed_query(query)
            candidates = self._store.query(
                embedding,
                top_k=max(self._config.top_k, self._config.candidate_k),
                document_id=document_id if where is None else None,
                where=where,
            )
        except Exception as exc:
            raise RetrievalError("Retrieval provider failed.") from exc

        query_terms = _terms(query)
        filtered: list[EvidenceChunk] = []
        seen_text: set[str] = set()
        for candidate in candidates:
            if candidate.document_id and candidate.document_id != document_id:
                continue
            if candidate.similarity < self._config.min_similarity:
                continue
            canonical = _canonical_text(candidate.text)
            if not canonical or canonical in seen_text:
                continue
            seen_text.add(canonical)
            candidate_terms = _terms(candidate.text)
            overlap = (
                len(query_terms & candidate_terms) / max(1, len(query_terms))
                if query_terms
                else 0.0
            )
            score = candidate.similarity + 0.10 * overlap
            filtered.append(
                EvidenceChunk(
                    chunk=candidate,
                    score=score,
                    lexical_overlap=overlap,
                )
            )
        filtered.sort(
            key=lambda item: (
                item.score,
                item.chunk.similarity,
                -item.chunk.ordinal,
            ),
            reverse=True,
        )
        selected: list[EvidenceChunk] = []
        context_chars = 0
        for item in filtered:
            length = len(item.chunk.text)
            if selected and context_chars + length > self._config.context_chars:
                continue
            selected.append(item)
            context_chars += length
            if len(selected) >= self._config.top_k:
                break
        top_similarity = max(
            (item.chunk.similarity for item in filtered), default=0.0
        )
        return RetrievalResult(
            document_id=document_id,
            query=query,
            evidence=tuple(selected),
            candidate_count=len(candidates),
            context_chars=context_chars,
            top_similarity=top_similarity,
            page_filter=page_filter,
        )


def _terms(text: str) -> set[str]:
    return {
        token.lower()
        for token in _TOKEN_RE.findall(text)
        if len(token) > 2
        and token.lower()
        not in {
            "the",
            "and",
            "for",
            "with",
            "from",
            "this",
            "that",
            "what",
            "why",
            "how",
            "في",
            "من",
            "على",
            "عن",
            "إلى",
            "الى",
            "هو",
            "هي",
            "ده",
            "دي",
            "إيه",
            "ايه",
            "إزاي",
            "ازاي",
            "ليه",
            "عشان",
        }
    }


def _canonical_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


__all__ = ["EvidenceChunk", "RetrievalResult", "StudentRetriever"]
