"""Document indexing lifecycle for the student assistant."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..core.settings import Settings
from ..ingestion import chunk_document, load_document
from ..rag.embeddings import EmbeddingService
from ..rag.vector_store import ChromaKnowledgeStore
from .config import AssistantConfig
from .errors import IndexingError
from .models import DocumentRecord
from .repository import AssistantRepository


@dataclass(frozen=True, slots=True)
class IndexResult:
    document_id: str
    chunk_count: int
    reused: bool
    collection_name: str
    content_sha256: str


class DocumentIndexer:
    """Create and validate a document-scoped Chroma index.

    A valid manifest plus a collection with the expected chunk count lets the
    service skip embedding calls. Legacy generated lessons keep their existing
    ``lesson_deep_learning_guide`` collection; only missing citation metadata is
    enriched, never re-embedded.
    """

    def __init__(
        self,
        settings: Settings,
        config: AssistantConfig,
        repository: AssistantRepository,
        embeddings: EmbeddingService,
    ) -> None:
        self._settings = settings
        self._config = config
        self._repository = repository
        self._embeddings = embeddings

    def index_document(
        self,
        document: DocumentRecord,
        *,
        force: bool = False,
    ) -> IndexResult:
        path = Path(document.stored_path)
        if not path.is_file():
            path = (self._settings.project_root / document.stored_path).resolve()
        if not path.is_file():
            raise IndexingError(
                f"Source file for document '{document.document_id}' is missing."
            )
        try:
            parsed = load_document(path, document_id=document.document_id)
            chunks = chunk_document(parsed)
            if not chunks:
                raise IndexingError("Document produced no indexable chunks.")
            if len(chunks) > self._config.max_chunks:
                raise IndexingError(
                    f"Document produced {len(chunks)} chunks; the limit is "
                    f"{self._config.max_chunks}. Split the document and try again."
                )
            store = ChromaKnowledgeStore(
                self._config.chroma_dir, document_id=document.document_id
            )
            if not force and self._index_is_valid(
                document=document,
                chunk_count=len(chunks),
                store=store,
            ):
                store.enrich_metadata(
                    source_filename=document.source_filename,
                    content_sha256=document.content_sha256,
                )
                self._repository.update_document_status(
                    document.document_id,
                    status="ready",
                    index_status="ready",
                    chunk_count=len(chunks),
                )
                return IndexResult(
                    document_id=document.document_id,
                    chunk_count=len(chunks),
                    reused=True,
                    collection_name=store.collection_name,
                    content_sha256=document.content_sha256,
                )
            vectors = self._embeddings.embed_texts([chunk.text for chunk in chunks])
            store.reset()
            store.add_chunks(
                chunks,
                vectors,
                content_sha256=document.content_sha256,
            )
            self._write_manifest(
                document=document,
                chunk_count=len(chunks),
                collection_name=store.collection_name,
            )
            self._repository.update_document_status(
                document.document_id,
                status="ready",
                index_status="ready",
                chunk_count=len(chunks),
            )
            return IndexResult(
                document_id=document.document_id,
                chunk_count=len(chunks),
                reused=False,
                collection_name=store.collection_name,
                content_sha256=document.content_sha256,
            )
        except IndexingError:
            self._repository.update_document_status(
                document.document_id,
                status="failed",
                index_status="failed",
            )
            raise
        except Exception as exc:
            self._repository.update_document_status(
                document.document_id,
                status="failed",
                index_status="failed",
            )
            raise IndexingError(
                f"Indexing failed for document '{document.document_id}': {exc}"
            ) from exc

    def bootstrap_legacy(self, document: DocumentRecord) -> IndexResult:
        """Adopt an existing Chroma collection without re-embedding it."""
        store = ChromaKnowledgeStore(
            self._config.chroma_dir, document_id=document.document_id
        )
        count = store.count()
        if count <= 0:
            self._repository.update_document_status(
                document.document_id,
                status="ready",
                index_status="not_indexed",
                chunk_count=0,
            )
            return IndexResult(
                document_id=document.document_id,
                chunk_count=0,
                reused=True,
                collection_name=store.collection_name,
                content_sha256=document.content_sha256,
            )
        store.enrich_metadata(
            source_filename=document.source_filename,
            content_sha256=document.content_sha256,
        )
        self._write_manifest(
            document=document,
            chunk_count=count,
            collection_name=store.collection_name,
        )
        self._repository.update_document_status(
            document.document_id,
            status="ready",
            index_status="ready",
            chunk_count=count,
        )
        return IndexResult(
            document_id=document.document_id,
            chunk_count=count,
            reused=True,
            collection_name=store.collection_name,
            content_sha256=document.content_sha256,
        )

    def _index_is_valid(
        self,
        *,
        document: DocumentRecord,
        chunk_count: int,
        store: ChromaKnowledgeStore,
    ) -> bool:
        manifest = self._read_manifest(document.document_id)
        if not manifest:
            return False
        return (
            manifest.get("content_sha256") == document.content_sha256
            and int(manifest.get("chunk_count") or 0) == chunk_count
            and store.count() == chunk_count
        )

    def _manifest_path(self, document_id: str) -> Path:
        safe = "".join(
            char if char.isalnum() or char in {"-", "_"} else "_"
            for char in document_id
        )
        return self._config.index_dir / f"{safe or 'document'}.json"

    def _read_manifest(self, document_id: str) -> dict[str, Any] | None:
        path = self._manifest_path(document_id)
        if not path.is_file():
            return None
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        return value if isinstance(value, dict) else None

    def _write_manifest(
        self,
        *,
        document: DocumentRecord,
        chunk_count: int,
        collection_name: str,
    ) -> None:
        path = self._manifest_path(document.document_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "document_id": document.document_id,
            "content_sha256": document.content_sha256,
            "source_filename": document.source_filename,
            "chunk_count": chunk_count,
            "collection_name": collection_name,
            "embedding_model": self._settings.opencode_go_embedding_model,
            "indexed_at": datetime.now(timezone.utc).isoformat(),
        }
        temporary = path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        temporary.replace(path)


__all__ = ["DocumentIndexer", "IndexResult"]
