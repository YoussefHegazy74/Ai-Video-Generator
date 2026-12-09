"""Record-to-API serializers for the student assistant."""

from __future__ import annotations

from typing import Any

from ..assistant.models import (
    ConversationRecord,
    DocumentRecord,
    GenerationJobRecord,
    StoredMessage,
    VideoRecord,
)
from .schemas.assistant import (
    ChatMessage,
    ChatResponse,
    Citation,
    ConversationSummary,
    DocumentDetail,
    DocumentSummary,
    VideoMetadata,
)
from .schemas.generation import GenerationJob


def _versioned_media_url(video: VideoRecord) -> str:
    """Keep the stable media path while changing the cache key with the file."""
    if not video.media_url:
        return video.media_url
    version = (video.sha256 or str(video.size_bytes))[:12]
    separator = "&" if "?" in video.media_url else "?"
    return f"{video.media_url}{separator}v={version}"


def video_metadata(video: VideoRecord) -> VideoMetadata:
    return VideoMetadata(
        video_id=video.video_id,
        document_id=video.document_id,
        lesson_id=video.lesson_id,
        title=video.title,
        language=video.language,
        generation_mode=video.generation_mode,
        source_filename=video.source_filename,
        media_url=_versioned_media_url(video),
        size_bytes=video.size_bytes,
        duration_seconds=round(video.duration_seconds, 3),
        width=video.width,
        height=video.height,
        fps=round(video.fps, 3),
        video_codec=video.video_codec,
        audio_codec=video.audio_codec,
        sha256=video.sha256,
        available=video.available,
        created_at=video.created_at,
    )


def document_summary(
    document: DocumentRecord, videos: list[VideoRecord]
) -> DocumentSummary:
    languages = sorted({video.language for video in videos if video.language})
    return DocumentSummary(
        document_id=document.document_id,
        title=document.title,
        source_filename=document.source_filename,
        page_count=document.page_count,
        char_count=document.char_count,
        status=document.status,
        index_status=document.index_status,
        chunk_count=document.chunk_count,
        content_sha256=document.content_sha256,
        created_at=document.created_at,
        updated_at=document.updated_at,
        video_count=len(videos),
        video_languages=languages,
    )


def document_detail(
    document: DocumentRecord, videos: list[VideoRecord]
) -> DocumentDetail:
    summary = document_summary(document, videos)
    return DocumentDetail(
        **summary.model_dump(),
        metadata=document.metadata,
        videos=[video_metadata(video) for video in videos],
        chat_ready=document.index_status == "ready",
    )


def generation_job(
    job: GenerationJobRecord, video: VideoRecord | None = None
) -> GenerationJob:
    return GenerationJob(
        job_id=job.job_id,
        document_id=job.document_id,
        language=job.language,  # type: ignore[arg-type]
        audience_level=job.audience_level,  # type: ignore[arg-type]
        teaching_style=job.teaching_style,
        custom_guidance=job.custom_guidance,
        status=job.status,  # type: ignore[arg-type]
        stage=job.stage,
        stage_message=job.stage_message,
        error=job.error,
        video_id=job.video_id,
        video=video_metadata(video) if video is not None else None,
        created_at=job.created_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
        updated_at=job.updated_at,
    )


def conversation_summary(
    conversation: ConversationRecord,
) -> ConversationSummary:
    return ConversationSummary(
        conversation_id=conversation.conversation_id,
        document_id=conversation.document_id,
        title=conversation.title,
        language=conversation.language,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        message_count=conversation.message_count,
    )


def chat_message(message: StoredMessage) -> ChatMessage:
    return ChatMessage(
        message_id=message.message_id,
        conversation_id=message.conversation_id,
        role=message.role,  # type: ignore[arg-type]
        content=message.content,
        language=message.language,
        citations=[Citation(**citation) for citation in message.citations],
        retrieval_metadata=message.retrieval_metadata,
        created_at=message.created_at,
    )


def chat_response(payload: dict[str, Any]) -> ChatResponse:
    message = ChatMessage(**payload["message"])
    return ChatResponse(
        conversation_id=payload["conversation_id"],
        document_id=payload["document_id"],
        message=message,
        citations=[Citation(**citation) for citation in payload["citations"]],
        retrieval_metadata=payload["retrieval_metadata"],
        grounding_status=payload["grounding_status"],
        additional_information=payload.get("additional_information"),
    )


__all__ = [
    "chat_message",
    "chat_response",
    "conversation_summary",
    "document_detail",
    "document_summary",
    "generation_job",
    "video_metadata",
]
