"""Retrieval facade over the local Chroma store."""

from __future__ import annotations

from typing import Sequence

from ..ingestion.chunking import Chunk
from .embeddings import EmbeddingService
from .vector_store import ChromaKnowledgeStore, RetrievedChunk


class KnowledgeRetriever:
    def __init__(
        self,
        store: ChromaKnowledgeStore,
        embeddings: EmbeddingService,
    ) -> None:
        self._store = store
        self._embeddings = embeddings

    def retrieve(
        self,
        query: str,
        *,
        top_k: int = 12,
        document_id: str | None = None,
    ) -> list[RetrievedChunk]:
        embedding = self._embeddings.embed_query(query)
        return self._store.query(
            embedding, top_k=top_k, document_id=document_id
        )

    def retrieve_many(
        self,
        queries: Sequence[str],
        *,
        top_k: int = 12,
        document_id: str | None = None,
    ) -> list[list[RetrievedChunk]]:
        """Batch query embeddings once, then run one scoped store query each."""
        texts = [" ".join(query.split()) for query in queries if query.strip()]
        if not texts:
            return []
        embeddings = self._embeddings.embed_texts(texts)
        if len(embeddings) != len(texts):
            raise RuntimeError(
                "Embedding provider returned a different number of query vectors"
            )
        return [
            self._store.query(
                embedding, top_k=top_k, document_id=document_id
            )
            for embedding in embeddings
        ]

    def retrieve_for_scene(self, chunk: Chunk, *, top_k: int = 4) -> list[RetrievedChunk]:
        query = f"{chunk.section_title}. {chunk.text[:800]}"
        return self.retrieve(query, top_k=top_k)


__all__ = ["KnowledgeRetriever"]
