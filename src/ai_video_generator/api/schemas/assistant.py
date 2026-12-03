"""Pydantic transport schemas for the Student AI Assistant API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Citation(BaseModel):
    document_id: str
    source_filename: str
    page_number: int
    chunk_id: str
    chunk_index: int = 0
    section_title: str = ""
    relevant_excerpt: str
    similarity: float = 0.0


class VideoMetadata(BaseModel):
    video_id: str
    document_id: str
    lesson_id: str
    title: str
    language: str
    generation_mode: str
    source_filename: str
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
    created_at: str


class DocumentSummary(BaseModel):
    document_id: str
    title: str
    source_filename: str
    page_count: int
    char_count: int
    status: str
    index_status: str
    chunk_count: int
    content_sha256: str
    created_at: str
    updated_at: str
    video_count: int = 0
    video_languages: list[str] = Field(default_factory=list)


class DocumentDetail(DocumentSummary):
    metadata: dict[str, Any] = Field(default_factory=dict)
    videos: list[VideoMetadata] = Field(default_factory=list)
    chat_ready: bool = False


class DocumentStatus(BaseModel):
    document_id: str
    status: str
    index_status: str
    chunk_count: int
    chat_ready: bool
    message: str


class UploadResponse(BaseModel):
    document: DocumentSummary
    duplicate: bool
    indexed_chunks: int
    index_reused: bool


class ConversationCreateRequest(StrictModel):
    language: str | None = Field(default=None, max_length=32)
    title: str | None = Field(default=None, max_length=200)


class ConversationSummary(BaseModel):
    conversation_id: str
    document_id: str
    title: str
    language: str
    created_at: str
    updated_at: str
    message_count: int


class MessageRequest(StrictModel):
    content: str = Field(min_length=1, max_length=4_000)
    language: str | None = Field(default=None, max_length=32)


class ChatMessage(BaseModel):
    message_id: str
    conversation_id: str
    role: Literal["user", "assistant"]
    content: str
    language: str
    citations: list[Citation] = Field(default_factory=list)
    retrieval_metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class ChatResponse(BaseModel):
    conversation_id: str
    document_id: str
    message: ChatMessage
    citations: list[Citation] = Field(default_factory=list)
    retrieval_metadata: dict[str, Any] = Field(default_factory=dict)
    grounding_status: str
    additional_information: str | None = None


class ConversationHistory(BaseModel):
    conversation: ConversationSummary
    messages: list[ChatMessage]


class ErrorResponse(BaseModel):
    code: str
    detail: str


class HealthResponse(BaseModel):
    status: str
    database: str
    version: str


__all__ = [
    "ChatMessage",
    "ChatResponse",
    "Citation",
    "ConversationCreateRequest",
    "ConversationHistory",
    "ConversationSummary",
    "DocumentDetail",
    "DocumentStatus",
    "DocumentSummary",
    "ErrorResponse",
    "HealthResponse",
    "MessageRequest",
    "UploadResponse",
    "VideoMetadata",
]
