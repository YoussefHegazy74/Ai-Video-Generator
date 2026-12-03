"""Embedding service backed by OpenCode Go."""

from __future__ import annotations

from typing import Sequence

from ..integrations.llm_provider import OpenCodeGoClient


class EmbeddingService:
    def __init__(self, client: OpenCodeGoClient, *, batch_size: int = 64) -> None:
        self._client = client
        self._batch_size = batch_size

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        cleaned = [" ".join(text.split()) for text in texts]
        return self._client.embed(cleaned, batch_size=self._batch_size)

    def embed_query(self, text: str) -> list[float]:
        vectors = self.embed_texts([text])
        if not vectors:
            raise RuntimeError("Embedding provider returned no vector for the query")
        return vectors[0]


__all__ = ["EmbeddingService"]
