"""Persistence records for documents, videos, conversations, and messages."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class DocumentRecord:
    document_id: str
    content_sha256: str
    source_filename: str
    stored_path: str
    title: str
    page_count: int
    char_count: int
    status: str
    index_status: str
    chunk_count: int
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "document_id": self.document_id,
            "content_sha256": self.content_sha256,
            "source_filename": self.source_filename,
            "stored_path": self.stored_path,
            "title": self.title,
            "page_count": self.page_count,
            "char_count": self.char_count,
            "status": self.status,
            "index_status": self.index_status,
            "chunk_count": self.chunk_count,
            "metadata": self.metadata,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True, slots=True)
class VideoRecord:
    video_id: str
    document_id: str
    lesson_id: str
    title: str
    language: str
    generation_mode: str
    source_filename: str
    stored_path: str
    media_url: str
    size_bytes: int
    duration_seconds: float
    width: int
    height: int
    fps: float
    video_codec: str
    audio_codec: str
    sha256: str
    available: bool
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "video_id": self.video_id,
            "document_id": self.document_id,
            "lesson_id": self.lesson_id,
            "title": self.title,
            "language": self.language,
            "generation_mode": self.generation_mode,
            "source_filename": self.source_filename,
            "stored_path": self.stored_path,
            "media_url": self.media_url,
            "size_bytes": self.size_bytes,
            "duration_seconds": self.duration_seconds,
            "width": self.width,
            "height": self.height,
            "fps": self.fps,
            "video_codec": self.video_codec,
            "audio_codec": self.audio_codec,
            "sha256": self.sha256,
            "available": self.available,
            "created_at": self.created_at,
        }


@dataclass(frozen=True, slots=True)
class GenerationJobRecord:
    """Persisted generation job.

    ``teaching_style`` keeps its historical field name but stores the selected
    analogy style ("none", "football", "cooking", or "gaming").
    """

    job_id: str
    document_id: str
    language: str
    status: str
    stage: str
    stage_message: str
    error: str | None
    video_id: str | None
    lesson_id: str
    output_filename: str
    log_path: str
    worker_pid: int | None
    created_at: str
    updated_at: str
    started_at: str | None = None
    completed_at: str | None = None
    heartbeat_at: str | None = None
    audience_level: str = "intermediate"
    teaching_style: str = "none"
    custom_guidance: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "document_id": self.document_id,
            "language": self.language,
            "audience_level": self.audience_level,
            "teaching_style": self.teaching_style,
            "custom_guidance": self.custom_guidance,
            "status": self.status,
            "stage": self.stage,
            "stage_message": self.stage_message,
            "error": self.error,
            "video_id": self.video_id,
            "lesson_id": self.lesson_id,
            "output_filename": self.output_filename,
            "log_path": self.log_path,
            "worker_pid": self.worker_pid,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "heartbeat_at": self.heartbeat_at,
        }


@dataclass(frozen=True, slots=True)
class ConversationRecord:
    conversation_id: str
    document_id: str
    owner_id: str
    title: str
    language: str
    created_at: str
    updated_at: str
    message_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "conversation_id": self.conversation_id,
            "document_id": self.document_id,
            "owner_id": self.owner_id,
            "title": self.title,
            "language": self.language,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "message_count": self.message_count,
        }


@dataclass(frozen=True, slots=True)
class StoredMessage:
    message_id: str
    conversation_id: str
    role: str
    content: str
    language: str
    citations: tuple[dict[str, Any], ...]
    retrieval_metadata: dict[str, Any]
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "message_id": self.message_id,
            "conversation_id": self.conversation_id,
            "role": self.role,
            "content": self.content,
            "language": self.language,
            "citations": list(self.citations),
            "retrieval_metadata": self.retrieval_metadata,
            "created_at": self.created_at,
        }


__all__ = [
    "ConversationRecord",
    "DocumentRecord",
    "GenerationJobRecord",
    "StoredMessage",
    "VideoRecord",
]
