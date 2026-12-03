"""Configuration for the local Student AI Assistant."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from ..core.settings import Settings


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    return int(raw) if raw else default


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    return float(raw) if raw else default


@dataclass(frozen=True, slots=True)
class AssistantConfig:
    """Runtime limits and local paths for document chat.

    The database and index manifests stay inside the project workspace. No
    external database or authentication service is introduced.
    """

    data_dir: Path
    db_path: Path
    index_dir: Path
    uploads_dir: Path
    generated_dir: Path
    chroma_dir: Path
    max_upload_bytes: int
    max_message_chars: int
    top_k: int
    candidate_k: int
    min_similarity: float
    context_chars: int
    max_history_messages: int
    max_citations: int
    max_chunks: int = 2_000

    @classmethod
    def from_settings(cls, settings: Settings) -> "AssistantConfig":
        root = settings.data_dir / "student_assistant"

        def configured_path(name: str, default: Path) -> Path:
            value = Path(os.environ.get(name, str(default)))
            return (
                value
                if value.is_absolute()
                else (settings.project_root / value).resolve()
            )

        return cls(
            data_dir=root,
            db_path=configured_path(
                "ASSISTANT_DB_PATH", root / "assistant.sqlite3"
            ),
            index_dir=configured_path(
                "ASSISTANT_INDEX_DIR", root / "indexes"
            ),
            uploads_dir=settings.uploads_dir,
            generated_dir=settings.generated_dir,
            chroma_dir=settings.chroma_dir,
            max_upload_bytes=_env_int(
                "ASSISTANT_MAX_UPLOAD_BYTES", 50 * 1024 * 1024
            ),
            max_message_chars=_env_int("ASSISTANT_MAX_MESSAGE_CHARS", 4_000),
            top_k=_env_int("ASSISTANT_TOP_K", 8),
            candidate_k=_env_int("ASSISTANT_CANDIDATE_K", 24),
            min_similarity=_env_float("ASSISTANT_MIN_SIMILARITY", 0.12),
            context_chars=_env_int("ASSISTANT_CONTEXT_CHARS", 6_000),
            max_history_messages=_env_int("ASSISTANT_MAX_HISTORY_MESSAGES", 8),
            max_citations=_env_int("ASSISTANT_MAX_CITATIONS", 6),
            max_chunks=_env_int("ASSISTANT_MAX_CHUNKS", 2_000),
        )

    def ensure_directories(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)


__all__ = ["AssistantConfig"]
