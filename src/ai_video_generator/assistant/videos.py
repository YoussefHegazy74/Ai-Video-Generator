"""Safe video metadata and media resolution for the assistant API."""

from __future__ import annotations

from pathlib import Path

from .config import AssistantConfig
from .errors import DocumentNotFoundError, VideoNotFoundError
from .models import VideoRecord
from .repository import AssistantRepository


class VideoService:
    def __init__(
        self,
        repository: AssistantRepository,
        config: AssistantConfig,
    ) -> None:
        self._repository = repository
        self._config = config

    def list_for_document(self, document_id: str) -> list[VideoRecord]:
        if self._repository.get_document(document_id) is None:
            raise DocumentNotFoundError("Document not found.")
        return self._repository.list_videos(document_id)

    def get(self, video_id: str) -> VideoRecord:
        video = self._repository.get_video(video_id)
        if video is None:
            raise VideoNotFoundError("Video not found.")
        return video

    def resolve_media_path(self, video: VideoRecord) -> Path:
        generated = self._config.generated_dir.resolve()
        candidate = (generated / video.stored_path).resolve()
        if not candidate.is_relative_to(generated) or not candidate.is_file():
            raise VideoNotFoundError("Video media is unavailable.")
        return candidate


__all__ = ["VideoService"]
