"""Persistent local Chroma vector store."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import chromadb
from chromadb.config import Settings as ChromaSettings

from ..ingestion.chunking import Chunk


def _collection_name(document_id: str) -> str:
    name = re.sub(r"[^A-Za-z0-9_]+", "_", document_id).strip("_").lower()
    name = f"lesson_{name}"[:60]
    if len(name) < 3:
        name = "lesson_docs"
    return name


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    chunk_id: str
    text: str
    page_number: int
    section_title: str
    distance: float
    document_id: str = ""
    source_filename: str = ""
    chunk_index: int = 0
    ordinal: int = 0

    @property
    def similarity(self) -> float:
        return max(0.0, 1.0 - self.distance)


class ChromaKnowledgeStore:
    def __init__(self, path: Path, *, document_id: str) -> None:
        self._path = path
        self._path.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(
            path=str(path),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self.collection_name = _collection_name(document_id)
        self._collection = None

    def reset(self) -> None:
        try:
            self._client.delete_collection(self.collection_name)
        except Exception:
            pass
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    @property
    def collection(self):
        if self._collection is None:
            self._collection = self._client.get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collection

    def add_chunks(
        self,
        chunks: list[Chunk],
        embeddings: list[list[float]],
        *,
        content_sha256: str = "",
    ) -> None:
        if len(chunks) != len(embeddings):
            raise ValueError("chunks and embeddings must have the same length")
        if not chunks:
            return
        self.collection.add(
            ids=[chunk.chunk_id for chunk in chunks],
            documents=[chunk.text for chunk in chunks],
            metadatas=[
                {
                    "chunk_id": chunk.chunk_id,
                    "document_id": chunk.document_id,
                    "chunk_index": int(
                        chunk.metadata.get("chunk_index", chunk.ordinal - 1)
                    ),
                    "source_filename": str(
                        chunk.metadata.get("source_filename") or ""
                    ),
                    "content_sha256": content_sha256,
                    "page_number": chunk.page_number,
                    "section_title": chunk.section_title,
                    "ordinal": chunk.ordinal,
                }
                for chunk in chunks
            ],
            embeddings=embeddings,
        )

    def query(
        self,
        embedding: list[float],
        *,
        top_k: int = 12,
        document_id: str | None = None,
        where: dict | None = None,
    ) -> list[RetrievedChunk]:
        query_filter = where
        if query_filter is None and document_id:
            query_filter = {"document_id": document_id}
        kwargs = {
            "query_embeddings": [embedding],
            "n_results": max(1, top_k),
            "include": ["documents", "metadatas", "distances"],
        }
        if query_filter is not None:
            kwargs["where"] = query_filter
        result = self.collection.query(**kwargs)
        ids = (result.get("ids") or [[]])[0]
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        retrieved: list[RetrievedChunk] = []
        for index, chunk_id in enumerate(ids):
            metadata = metadatas[index] or {}
            retrieved.append(
                RetrievedChunk(
                    chunk_id=chunk_id,
                    text=documents[index] or "",
                    page_number=int(metadata.get("page_number") or 0),
                    section_title=str(metadata.get("section_title") or ""),
                    distance=float(distances[index] or 0.0),
                    document_id=str(metadata.get("document_id") or ""),
                    source_filename=str(metadata.get("source_filename") or ""),
                    chunk_index=int(metadata.get("chunk_index") or 0),
                    ordinal=int(metadata.get("ordinal") or 0),
                )
            )
        return retrieved

    def enrich_metadata(
        self,
        *,
        source_filename: str,
        content_sha256: str,
    ) -> int:
        """Add missing citation metadata without changing stored embeddings."""
        try:
            result = self.collection.get(include=["metadatas"])
        except Exception:
            return 0
        ids = result.get("ids") or []
        metadatas = result.get("metadatas") or []
        updated_ids: list[str] = []
        updated_metadata: list[dict] = []
        for index, chunk_id in enumerate(ids):
            metadata = dict(metadatas[index] or {})
            ordinal = int(metadata.get("ordinal") or index + 1)
            metadata.setdefault("chunk_id", chunk_id)
            metadata.setdefault("chunk_index", max(0, ordinal - 1))
            metadata.setdefault("source_filename", source_filename)
            metadata.setdefault("content_sha256", content_sha256)
            updated_ids.append(chunk_id)
            updated_metadata.append(metadata)
        if updated_ids:
            self.collection.update(ids=updated_ids, metadatas=updated_metadata)
        return len(updated_ids)

    def count(self) -> int:
        return int(self.collection.count())


__all__ = ["ChromaKnowledgeStore", "RetrievedChunk"]
