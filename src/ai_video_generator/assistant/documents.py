"""Document catalog bootstrap and upload lifecycle."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..core.settings import Settings
from ..ingestion import load_document
from ..rag.vector_store import ChromaKnowledgeStore
from .config import AssistantConfig
from .errors import (
    DocumentProcessingError,
    UnsupportedDocumentError,
    UploadTooLargeError,
)
from .indexer import DocumentIndexer, IndexResult
from .models import DocumentRecord
from .repository import AssistantRepository


def _slug(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", value.strip()).strip("-").lower()
    return slug or "document"


def _safe_filename(value: str) -> str:
    name = Path(value or "").name.strip()
    name = re.sub(r"[^A-Za-z0-9._ -]+", "_", name).strip(" .")
    return name or "document"


def _relative_to_root(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class UploadResult:
    document: DocumentRecord
    duplicate: bool
    index: IndexResult


class DocumentService:
    """Validate uploads, persist source files, and own indexing status."""

    def __init__(
        self,
        settings: Settings,
        config: AssistantConfig,
        repository: AssistantRepository,
        indexer: DocumentIndexer,
    ) -> None:
        self._settings = settings
        self._config = config
        self._repository = repository
        self._indexer = indexer

    def create_from_bytes(
        self,
        *,
        filename: str,
        content: bytes,
    ) -> UploadResult:
        safe_name = _safe_filename(filename)
        suffix = Path(safe_name).suffix.lower()
        if suffix not in {".pdf", ".docx"}:
            raise UnsupportedDocumentError(
                "Only PDF and DOCX educational documents are supported."
            )
        if not content:
            raise DocumentProcessingError("Uploaded document is empty.")
        if len(content) > self._config.max_upload_bytes:
            raise UploadTooLargeError(
                f"Upload exceeds the {self._config.max_upload_bytes} byte limit."
            )
        digest = hashlib.sha256(content).hexdigest()
        existing = self._repository.get_document_by_hash(digest)
        if existing:
            index = IndexResult(
                document_id=existing.document_id,
                chunk_count=existing.chunk_count,
                reused=True,
                collection_name="",
                content_sha256=existing.content_sha256,
            )
            if existing.index_status != "ready":
                index = self._indexer.index_document(existing)
                existing = self._repository.get_document(existing.document_id) or existing
            return UploadResult(document=existing, duplicate=True, index=index)

        slug = _slug(Path(safe_name).stem)
        document_id = f"{slug}-{digest[:10]}"
        target = self._config.uploads_dir / f"{document_id}__{safe_name}"
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(target.suffix + ".tmp")
        temporary.write_bytes(content)
        temporary.replace(target)
        try:
            parsed = load_document(target, document_id=document_id)
        except Exception as exc:
            target.unlink(missing_ok=True)
            raise DocumentProcessingError(
                f"Could not extract text from '{safe_name}'."
            ) from exc

        record = DocumentRecord(
            document_id=document_id,
            content_sha256=digest,
            source_filename=safe_name,
            stored_path=_relative_to_root(target, self._settings.project_root),
            title=parsed.title,
            page_count=parsed.page_count,
            char_count=parsed.total_chars,
            status="processing",
            index_status="indexing",
            chunk_count=0,
            metadata={
                "sections": [
                    {
                        "title": section.title,
                        "start_page": section.start_page,
                        "end_page": section.end_page,
                    }
                    for section in parsed.sections
                ]
            },
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        record = self._repository.upsert_document(record)
        index = self._indexer.index_document(record)
        refreshed = self._repository.get_document(document_id)
        assert refreshed is not None
        return UploadResult(document=refreshed, duplicate=False, index=index)

    def list_documents(self) -> list[DocumentRecord]:
        return self._repository.list_documents()

    def get_document(self, document_id: str) -> DocumentRecord | None:
        return self._repository.get_document(document_id)


class LegacyCatalog:
    """Associate existing generated lessons with their source documents.

    Existing work is adopted, not migrated destructively. Chroma collections,
    MP4 files, and lesson artifacts are left in place.
    """

    def __init__(
        self,
        settings: Settings,
        repository: AssistantRepository,
        indexer: DocumentIndexer,
    ) -> None:
        self._settings = settings
        self._repository = repository
        self._indexer = indexer

    def bootstrap(self) -> None:
        for metadata_path in sorted(
            self._settings.generated_dir.glob("*/run_metadata.json")
        ):
            self.register_lesson(metadata_path)

    def register_lesson(self, metadata_path: Path) -> bool:
        """Register one completed lesson without scanning every document.

        The generation worker uses this scoped entry point so an unrelated
        failed index elsewhere in the library cannot trigger provider calls.
        """
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False
        if metadata.get("status") != "success":
            return False
        document = self._document_from_metadata(metadata_path.parent, metadata)
        if document is None:
            return False
        existing = self._repository.get_document_by_hash(document.content_sha256)
        if existing:
            document = existing
        else:
            document = self._repository.upsert_document(document)
        if document.index_status != "ready":
            try:
                store = ChromaKnowledgeStore(
                    self._settings.chroma_dir,
                    document_id=document.document_id,
                )
                if store.count() > 0:
                    self._indexer.bootstrap_legacy(document)
                else:
                    self._indexer.index_document(document)
            except Exception:
                # Video association should still be recorded if indexing
                # fails; the status endpoint exposes the failed index.
                pass
        video = self._video_from_metadata(
            lesson_dir=metadata_path.parent,
            metadata=metadata,
            document=document,
        )
        if video is None:
            return False
        self._repository.upsert_video(video)
        return True

    def _document_from_metadata(
        self,
        lesson_dir: Path,
        metadata: dict[str, Any],
    ) -> DocumentRecord | None:
        source = Path(str((metadata.get("input") or {}).get("path") or ""))
        digest = str((metadata.get("input") or {}).get("sha256") or "")
        source_name = source.name or "document.pdf"
        if source.is_file() and not digest:
            digest = _sha256(source)
        if not digest:
            return None
        doc_json = lesson_dir / "document.json"
        document_data: dict[str, Any] = {}
        if doc_json.is_file():
            try:
                document_data = json.loads(doc_json.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                document_data = {}
        document_id = str(document_data.get("document_id") or "")
        if not document_id:
            existing = self._repository.get_document_by_hash(digest)
            if existing:
                document_id = existing.document_id
            else:
                document_id = f"{_slug(Path(source_name).stem)}-{digest[:10]}"
        else:
            existing_by_id = self._repository.get_document(document_id)
            if (
                existing_by_id is not None
                and existing_by_id.content_sha256 != digest
            ):
                # Content-addressed versioning: preserve the old index and
                # associate the changed source with its own document record.
                document_id = f"{document_id}-{digest[:10]}"
        title = str(
            document_data.get("title")
            or (metadata.get("lesson") or {}).get("title")
            or source_name
        )
        sections = document_data.get("sections") or []
        return DocumentRecord(
            document_id=document_id,
            content_sha256=digest,
            source_filename=source_name,
            stored_path=(
                str(source.resolve())
                if source.is_file()
                else str((metadata.get("input") or {}).get("path") or "")
            ),
            title=title,
            page_count=int(document_data.get("page_count") or 0),
            char_count=int(document_data.get("total_chars") or 0),
            status="ready",
            index_status="not_indexed",
            chunk_count=0,
            metadata={"sections": sections},
            created_at=str(metadata.get("finished_at") or ""),
        )

    def _video_from_metadata(
        self,
        *,
        lesson_dir: Path,
        metadata: dict[str, Any],
        document: DocumentRecord,
    ):
        from .models import VideoRecord

        video_data = metadata.get("video") or {}
        video_path_value = str(video_data.get("path") or "")
        if not video_path_value:
            return None
        video_path = Path(video_path_value)
        if not video_path.is_file():
            candidate = self._settings.generated_dir / f"{lesson_dir.name}.mp4"
            if candidate.is_file():
                video_path = candidate
        if not video_path.is_file():
            return None
        if video_path.parent.resolve() != self._settings.generated_dir.resolve():
            return None
        lesson = metadata.get("lesson") or {}
        validation = metadata.get("validation") or {}
        language = str(
            metadata.get("language")
            or lesson.get("language")
            or "en"
        )
        mode = str(metadata.get("mode") or lesson.get("duration_mode") or "full")
        if mode == "automatic":
            mode = "full"
        video_id = f"video-{_slug(lesson_dir.name)}"
        return VideoRecord(
            video_id=video_id,
            document_id=document.document_id,
            lesson_id=str(lesson.get("lesson_id") or lesson_dir.name),
            title=str(lesson.get("title") or lesson_dir.name),
            language=language,
            generation_mode=mode,
            source_filename=document.source_filename,
            stored_path=video_path.name,
            media_url=f"/api/v1/media/{video_id}",
            size_bytes=video_path.stat().st_size,
            duration_seconds=float(
                validation.get("duration_seconds")
                or lesson.get("actual_video_duration_seconds")
                or 0.0
            ),
            width=int(video_data.get("width") or validation.get("width") or 0),
            height=int(video_data.get("height") or validation.get("height") or 0),
            fps=float(video_data.get("fps") or validation.get("fps") or 0.0),
            video_codec=str(
                video_data.get("video_codec") or validation.get("video_codec") or ""
            ),
            audio_codec=str(
                video_data.get("audio_codec") or validation.get("audio_codec") or ""
            ),
            sha256=str(video_data.get("sha256") or ""),
            available=True,
            created_at=str(metadata.get("finished_at") or ""),
        )


__all__ = ["DocumentService", "LegacyCatalog", "UploadResult"]
