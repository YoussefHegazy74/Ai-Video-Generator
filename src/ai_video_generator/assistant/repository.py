"""SQLite persistence for the Student AI Assistant.

The existing project has no application database. This module adds a small
local SQLite repository for document, video, conversation, and message metadata.
It does not store API keys or provider credentials.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .models import (
    ConversationRecord,
    DocumentRecord,
    GenerationJobRecord,
    StoredMessage,
    VideoRecord,
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _loads(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default


class AssistantRepository:
    """Document-scoped and conversation-scoped local persistence."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def db_path(self) -> Path:
        return self._db_path

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(
            self._db_path, timeout=30.0, check_same_thread=False
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    document_id TEXT PRIMARY KEY,
                    content_sha256 TEXT NOT NULL UNIQUE,
                    source_filename TEXT NOT NULL,
                    stored_path TEXT NOT NULL,
                    title TEXT NOT NULL,
                    page_count INTEGER NOT NULL DEFAULT 0,
                    char_count INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'ready',
                    index_status TEXT NOT NULL DEFAULT 'not_indexed',
                    chunk_count INTEGER NOT NULL DEFAULT 0,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS videos (
                    video_id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL REFERENCES documents(document_id)
                        ON DELETE CASCADE,
                    lesson_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    language TEXT NOT NULL,
                    generation_mode TEXT NOT NULL,
                    source_filename TEXT NOT NULL,
                    stored_path TEXT NOT NULL,
                    media_url TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL DEFAULT 0,
                    duration_seconds REAL NOT NULL DEFAULT 0,
                    width INTEGER NOT NULL DEFAULT 0,
                    height INTEGER NOT NULL DEFAULT 0,
                    fps REAL NOT NULL DEFAULT 0,
                    video_codec TEXT NOT NULL DEFAULT '',
                    audio_codec TEXT NOT NULL DEFAULT '',
                    sha256 TEXT NOT NULL DEFAULT '',
                    available INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    UNIQUE(document_id, stored_path)
                );
                CREATE INDEX IF NOT EXISTS idx_videos_document
                    ON videos(document_id);

                CREATE TABLE IF NOT EXISTS conversations (
                    conversation_id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL REFERENCES documents(document_id)
                        ON DELETE CASCADE,
                    owner_id TEXT NOT NULL DEFAULT 'local',
                    title TEXT NOT NULL,
                    language TEXT NOT NULL DEFAULT 'en',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_conversations_document
                    ON conversations(document_id, owner_id, updated_at DESC);

                CREATE TABLE IF NOT EXISTS messages (
                    message_id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL REFERENCES conversations(conversation_id)
                        ON DELETE CASCADE,
                    role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    language TEXT NOT NULL,
                    citations_json TEXT NOT NULL DEFAULT '[]',
                    retrieval_metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_messages_conversation
                    ON messages(conversation_id, created_at);

                CREATE TABLE IF NOT EXISTS generation_jobs (
                    job_id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL REFERENCES documents(document_id)
                        ON DELETE CASCADE,
                    language TEXT NOT NULL CHECK(language IN ('en', 'ar')),
                    audience_level TEXT NOT NULL DEFAULT 'intermediate',
                    teaching_style TEXT NOT NULL DEFAULT 'none',
                    custom_guidance TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL CHECK(status IN (
                        'queued', 'processing', 'completed', 'failed'
                    )),
                    stage TEXT NOT NULL,
                    stage_message TEXT NOT NULL,
                    error_message TEXT,
                    video_id TEXT,
                    lesson_id TEXT NOT NULL,
                    output_filename TEXT NOT NULL,
                    log_path TEXT NOT NULL,
                    worker_pid INTEGER,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    started_at TEXT,
                    completed_at TEXT,
                    heartbeat_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_generation_jobs_document
                    ON generation_jobs(document_id, created_at DESC);

                -- At most one active generation per document. This prevents
                -- simultaneous English/Arabic jobs and double-submit races.
                CREATE UNIQUE INDEX IF NOT EXISTS idx_generation_jobs_active
                    ON generation_jobs(document_id)
                    WHERE status IN ('queued', 'processing');
                """
            )
            self._ensure_generation_job_columns(connection)

    @staticmethod
    def _ensure_generation_job_columns(connection: sqlite3.Connection) -> None:
        """Add personalization columns to databases created by older versions."""
        existing = {
            str(row["name"])
            for row in connection.execute("PRAGMA table_info(generation_jobs)")
        }
        additions = {
            "audience_level": "TEXT NOT NULL DEFAULT 'intermediate'",
            "teaching_style": "TEXT NOT NULL DEFAULT 'none'",
            "custom_guidance": "TEXT NOT NULL DEFAULT ''",
        }
        for column, definition in additions.items():
            if column in existing:
                continue
            try:
                connection.execute(
                    f"ALTER TABLE generation_jobs ADD COLUMN {column} {definition}"
                )
            except sqlite3.OperationalError as exc:
                # A concurrent API/worker startup may have added it first.
                if "duplicate column name" not in str(exc).lower():
                    raise

    # ------------------------------------------------------------------
    # Documents
    # ------------------------------------------------------------------
    def upsert_document(self, document: DocumentRecord) -> DocumentRecord:
        now = utc_now()
        created = document.created_at or now
        with self._connect() as connection:
            existing = connection.execute(
                "SELECT created_at FROM documents WHERE document_id = ?",
                (document.document_id,),
            ).fetchone()
            if existing:
                created = existing["created_at"]
            connection.execute(
                """
                INSERT INTO documents (
                    document_id, content_sha256, source_filename, stored_path,
                    title, page_count, char_count, status, index_status,
                    chunk_count, metadata_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(document_id) DO UPDATE SET
                    content_sha256 = excluded.content_sha256,
                    source_filename = excluded.source_filename,
                    stored_path = excluded.stored_path,
                    title = excluded.title,
                    page_count = excluded.page_count,
                    char_count = excluded.char_count,
                    status = excluded.status,
                    index_status = excluded.index_status,
                    chunk_count = excluded.chunk_count,
                    metadata_json = excluded.metadata_json,
                    updated_at = excluded.updated_at
                """,
                (
                    document.document_id,
                    document.content_sha256,
                    document.source_filename,
                    document.stored_path,
                    document.title,
                    document.page_count,
                    document.char_count,
                    document.status,
                    document.index_status,
                    document.chunk_count,
                    _json(document.metadata),
                    created,
                    now,
                ),
            )
        return self.get_document(document.document_id)  # type: ignore[return-value]

    def get_document(self, document_id: str) -> DocumentRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM documents WHERE document_id = ?", (document_id,)
            ).fetchone()
        return self._document_from_row(row) if row else None

    def get_document_by_hash(self, content_sha256: str) -> DocumentRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM documents WHERE content_sha256 = ?",
                (content_sha256,),
            ).fetchone()
        return self._document_from_row(row) if row else None

    def list_documents(self) -> list[DocumentRecord]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM documents ORDER BY created_at DESC, document_id"
            ).fetchall()
        return [self._document_from_row(row) for row in rows]

    def update_document_status(
        self,
        document_id: str,
        *,
        status: str | None = None,
        index_status: str | None = None,
        chunk_count: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> DocumentRecord | None:
        fields: list[str] = []
        values: list[Any] = []
        if status is not None:
            fields.append("status = ?")
            values.append(status)
        if index_status is not None:
            fields.append("index_status = ?")
            values.append(index_status)
        if chunk_count is not None:
            fields.append("chunk_count = ?")
            values.append(chunk_count)
        if metadata is not None:
            fields.append("metadata_json = ?")
            values.append(_json(metadata))
        fields.append("updated_at = ?")
        values.append(utc_now())
        values.append(document_id)
        with self._connect() as connection:
            connection.execute(
                f"UPDATE documents SET {', '.join(fields)} WHERE document_id = ?",
                values,
            )
        return self.get_document(document_id)

    @staticmethod
    def _document_from_row(row: sqlite3.Row) -> DocumentRecord:
        return DocumentRecord(
            document_id=str(row["document_id"]),
            content_sha256=str(row["content_sha256"]),
            source_filename=str(row["source_filename"]),
            stored_path=str(row["stored_path"]),
            title=str(row["title"]),
            page_count=int(row["page_count"]),
            char_count=int(row["char_count"]),
            status=str(row["status"]),
            index_status=str(row["index_status"]),
            chunk_count=int(row["chunk_count"]),
            metadata=_loads(row["metadata_json"], {}),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    # ------------------------------------------------------------------
    # Videos
    # ------------------------------------------------------------------
    def upsert_video(self, video: VideoRecord) -> VideoRecord:
        with self._connect() as connection:
            existing = connection.execute(
                "SELECT created_at FROM videos WHERE video_id = ?",
                (video.video_id,),
            ).fetchone()
            created = existing["created_at"] if existing else (video.created_at or utc_now())
            connection.execute(
                """
                INSERT INTO videos (
                    video_id, document_id, lesson_id, title, language,
                    generation_mode, source_filename, stored_path, media_url,
                    size_bytes, duration_seconds, width, height, fps,
                    video_codec, audio_codec, sha256, available, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(video_id) DO UPDATE SET
                    document_id = excluded.document_id,
                    lesson_id = excluded.lesson_id,
                    title = excluded.title,
                    language = excluded.language,
                    generation_mode = excluded.generation_mode,
                    source_filename = excluded.source_filename,
                    stored_path = excluded.stored_path,
                    media_url = excluded.media_url,
                    size_bytes = excluded.size_bytes,
                    duration_seconds = excluded.duration_seconds,
                    width = excluded.width,
                    height = excluded.height,
                    fps = excluded.fps,
                    video_codec = excluded.video_codec,
                    audio_codec = excluded.audio_codec,
                    sha256 = excluded.sha256,
                    available = excluded.available
                """,
                (
                    video.video_id,
                    video.document_id,
                    video.lesson_id,
                    video.title,
                    video.language,
                    video.generation_mode,
                    video.source_filename,
                    video.stored_path,
                    video.media_url,
                    video.size_bytes,
                    video.duration_seconds,
                    video.width,
                    video.height,
                    video.fps,
                    video.video_codec,
                    video.audio_codec,
                    video.sha256,
                    1 if video.available else 0,
                    created,
                ),
            )
        return self.get_video(video.video_id)  # type: ignore[return-value]

    def get_video(self, video_id: str) -> VideoRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM videos WHERE video_id = ?", (video_id,)
            ).fetchone()
        return self._video_from_row(row) if row else None

    def list_videos(self, document_id: str) -> list[VideoRecord]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM videos WHERE document_id = ?
                ORDER BY created_at DESC, video_id
                """,
                (document_id,),
            ).fetchall()
        return [self._video_from_row(row) for row in rows]

    @staticmethod
    def _video_from_row(row: sqlite3.Row) -> VideoRecord:
        return VideoRecord(
            video_id=str(row["video_id"]),
            document_id=str(row["document_id"]),
            lesson_id=str(row["lesson_id"]),
            title=str(row["title"]),
            language=str(row["language"]),
            generation_mode=str(row["generation_mode"]),
            source_filename=str(row["source_filename"]),
            stored_path=str(row["stored_path"]),
            media_url=str(row["media_url"]),
            size_bytes=int(row["size_bytes"]),
            duration_seconds=float(row["duration_seconds"]),
            width=int(row["width"]),
            height=int(row["height"]),
            fps=float(row["fps"]),
            video_codec=str(row["video_codec"]),
            audio_codec=str(row["audio_codec"]),
            sha256=str(row["sha256"]),
            available=bool(row["available"]),
            created_at=str(row["created_at"]),
        )

    # ------------------------------------------------------------------
    # Conversations and messages
    # ------------------------------------------------------------------
    def create_conversation(
        self,
        *,
        document_id: str,
        owner_id: str,
        title: str,
        language: str,
    ) -> ConversationRecord:
        conversation_id = f"conv-{uuid.uuid4().hex}"
        now = utc_now()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO conversations (
                    conversation_id, document_id, owner_id, title, language,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (conversation_id, document_id, owner_id, title, language, now, now),
            )
        return self.get_conversation(conversation_id, owner_id=owner_id)  # type: ignore[return-value]

    def get_conversation(
        self, conversation_id: str, *, owner_id: str
    ) -> ConversationRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT c.*,
                    (SELECT COUNT(*) FROM messages m
                     WHERE m.conversation_id = c.conversation_id) AS message_count
                FROM conversations c
                WHERE c.conversation_id = ? AND c.owner_id = ?
                """,
                (conversation_id, owner_id),
            ).fetchone()
        return self._conversation_from_row(row) if row else None

    def list_conversations(
        self, document_id: str, *, owner_id: str
    ) -> list[ConversationRecord]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT c.*,
                    (SELECT COUNT(*) FROM messages m
                     WHERE m.conversation_id = c.conversation_id) AS message_count
                FROM conversations c
                WHERE c.document_id = ? AND c.owner_id = ?
                ORDER BY c.updated_at DESC, c.created_at DESC
                """,
                (document_id, owner_id),
            ).fetchall()
        return [self._conversation_from_row(row) for row in rows]

    def add_message(
        self,
        *,
        conversation_id: str,
        role: str,
        content: str,
        language: str,
        citations: list[dict[str, Any]] | None = None,
        retrieval_metadata: dict[str, Any] | None = None,
    ) -> StoredMessage:
        if role not in {"user", "assistant"}:
            raise ValueError("message role must be user or assistant")
        message_id = f"msg-{uuid.uuid4().hex}"
        now = utc_now()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO messages (
                    message_id, conversation_id, role, content, language,
                    citations_json, retrieval_metadata_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    message_id,
                    conversation_id,
                    role,
                    content,
                    language,
                    _json(citations or []),
                    _json(retrieval_metadata or {}),
                    now,
                ),
            )
            connection.execute(
                "UPDATE conversations SET updated_at = ?, language = ? WHERE conversation_id = ?",
                (now, language, conversation_id),
            )
        return self.get_message(message_id)  # type: ignore[return-value]

    def get_message(self, message_id: str) -> StoredMessage | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM messages WHERE message_id = ?", (message_id,)
            ).fetchone()
        return self._message_from_row(row) if row else None

    def list_messages(
        self,
        conversation_id: str,
        *,
        limit: int | None = None,
        newest_first: bool = False,
    ) -> list[StoredMessage]:
        query = "SELECT * FROM messages WHERE conversation_id = ? ORDER BY rowid"
        if newest_first:
            query = (
                "SELECT * FROM messages WHERE conversation_id = ? "
                "ORDER BY rowid DESC"
            )
        params: list[Any] = [conversation_id]
        if limit is not None:
            query += " LIMIT ?"
            params.append(limit)
        with self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        messages = [self._message_from_row(row) for row in rows]
        if newest_first:
            messages.reverse()
        return messages

    def count_messages(self, conversation_id: str) -> int:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS n FROM messages WHERE conversation_id = ?",
                (conversation_id,),
            ).fetchone()
        return int(row["n"]) if row else 0

    # ------------------------------------------------------------------
    # Generation jobs
    # ------------------------------------------------------------------
    def create_generation_job(
        self,
        *,
        document_id: str,
        language: str,
        lesson_id: str,
        output_filename: str,
        log_path: str,
        job_id: str | None = None,
        audience_level: str = "intermediate",
        teaching_style: str = "none",
        custom_guidance: str = "",
    ) -> GenerationJobRecord:
        job_id = job_id or f"gen-{uuid.uuid4().hex}"
        now = utc_now()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO generation_jobs (
                    job_id, document_id, language, audience_level,
                    teaching_style, custom_guidance, status, stage,
                    stage_message, error_message, video_id, lesson_id,
                    output_filename, log_path, worker_pid, created_at,
                    updated_at, started_at, completed_at, heartbeat_at
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, 'queued', 'queued',
                    'Waiting to start', NULL, NULL, ?, ?, ?, NULL, ?, ?,
                    NULL, NULL, NULL
                )
                """,
                (
                    job_id,
                    document_id,
                    language,
                    audience_level,
                    teaching_style,
                    custom_guidance,
                    lesson_id,
                    output_filename,
                    log_path,
                    now,
                    now,
                ),
            )
        created = self.get_generation_job(job_id)
        assert created is not None
        return created

    def get_generation_job(self, job_id: str) -> GenerationJobRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM generation_jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
        return self._generation_job_from_row(row) if row else None

    def get_active_generation_job(
        self, document_id: str
    ) -> GenerationJobRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT * FROM generation_jobs
                WHERE document_id = ? AND status IN ('queued', 'processing')
                ORDER BY created_at DESC, job_id DESC
                LIMIT 1
                """,
                (document_id,),
            ).fetchone()
        return self._generation_job_from_row(row) if row else None

    def list_generation_jobs(
        self, document_id: str, *, limit: int = 20
    ) -> list[GenerationJobRecord]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM generation_jobs
                WHERE document_id = ?
                ORDER BY created_at DESC, job_id DESC
                LIMIT ?
                """,
                (document_id, max(1, min(limit, 50))),
            ).fetchall()
        return [self._generation_job_from_row(row) for row in rows]

    def list_active_generation_jobs(self) -> list[GenerationJobRecord]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM generation_jobs
                WHERE status IN ('queued', 'processing')
                ORDER BY created_at ASC, job_id ASC
                """
            ).fetchall()
        return [self._generation_job_from_row(row) for row in rows]

    def claim_generation_job(self, job_id: str, worker_pid: int) -> bool:
        now = utc_now()
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE generation_jobs
                SET status = 'processing',
                    stage = 'starting',
                    stage_message = 'Starting the generation worker',
                    worker_pid = ?,
                    started_at = COALESCE(started_at, ?),
                    heartbeat_at = ?,
                    updated_at = ?
                WHERE job_id = ? AND status = 'queued'
                """,
                (worker_pid, now, now, now, job_id),
            )
        return cursor.rowcount == 1

    def update_generation_job_progress(
        self,
        job_id: str,
        *,
        stage: str,
        stage_message: str,
        heartbeat: bool = True,
    ) -> bool:
        now = utc_now()
        fields = ["stage = ?", "stage_message = ?", "updated_at = ?"]
        values: list[Any] = [stage, stage_message, now]
        if heartbeat:
            fields.append("heartbeat_at = ?")
            values.append(now)
        values.append(job_id)
        with self._connect() as connection:
            cursor = connection.execute(
                f"""
                UPDATE generation_jobs
                SET {", ".join(fields)}
                WHERE job_id = ? AND status = 'processing'
                """,
                values,
            )
        return cursor.rowcount == 1

    def touch_generation_job(self, job_id: str) -> bool:
        now = utc_now()
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE generation_jobs
                SET heartbeat_at = ?, updated_at = ?
                WHERE job_id = ? AND status = 'processing'
                """,
                (now, now, job_id),
            )
        return cursor.rowcount == 1

    def complete_generation_job(
        self, job_id: str, video_id: str
    ) -> bool:
        now = utc_now()
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE generation_jobs
                SET status = 'completed',
                    stage = 'completed',
                    stage_message = 'Your lesson is ready',
                    error_message = NULL,
                    video_id = ?,
                    completed_at = ?,
                    heartbeat_at = ?,
                    updated_at = ?
                WHERE job_id = ? AND status = 'processing'
                """,
                (video_id, now, now, now, job_id),
            )
        return cursor.rowcount == 1

    def fail_generation_job(self, job_id: str, message: str) -> bool:
        now = utc_now()
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE generation_jobs
                SET status = 'failed',
                    stage = 'failed',
                    stage_message = 'Generation failed',
                    error_message = ?,
                    completed_at = ?,
                    heartbeat_at = ?,
                    updated_at = ?
                WHERE job_id = ? AND status IN ('queued', 'processing')
                """,
                (message, now, now, now, job_id),
            )
        return cursor.rowcount == 1

    def fail_queued_generation_jobs(self, message: str) -> int:
        now = utc_now()
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE generation_jobs
                SET status = 'failed',
                    stage = 'failed',
                    stage_message = 'Generation failed',
                    error_message = ?,
                    completed_at = ?,
                    updated_at = ?
                WHERE status = 'queued'
                """,
                (message, now, now),
            )
        return cursor.rowcount

    @staticmethod
    def _generation_job_from_row(row: sqlite3.Row) -> GenerationJobRecord:
        columns = set(row.keys())
        return GenerationJobRecord(
            job_id=str(row["job_id"]),
            document_id=str(row["document_id"]),
            language=str(row["language"]),
            audience_level=(
                str(row["audience_level"])
                if "audience_level" in columns
                else "intermediate"
            ),
            teaching_style=(
                str(row["teaching_style"])
                if "teaching_style" in columns
                else "none"
            ),
            custom_guidance=(
                str(row["custom_guidance"])
                if "custom_guidance" in columns
                else ""
            ),
            status=str(row["status"]),
            stage=str(row["stage"]),
            stage_message=str(row["stage_message"]),
            error=str(row["error_message"]) if row["error_message"] else None,
            video_id=str(row["video_id"]) if row["video_id"] else None,
            lesson_id=str(row["lesson_id"]),
            output_filename=str(row["output_filename"]),
            log_path=str(row["log_path"]),
            worker_pid=int(row["worker_pid"]) if row["worker_pid"] else None,
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
            started_at=str(row["started_at"]) if row["started_at"] else None,
            completed_at=str(row["completed_at"]) if row["completed_at"] else None,
            heartbeat_at=str(row["heartbeat_at"]) if row["heartbeat_at"] else None,
        )

    def ping(self) -> bool:
        with self._connect() as connection:
            connection.execute("SELECT 1").fetchone()
        return True

    @staticmethod
    def _conversation_from_row(row: sqlite3.Row) -> ConversationRecord:
        return ConversationRecord(
            conversation_id=str(row["conversation_id"]),
            document_id=str(row["document_id"]),
            owner_id=str(row["owner_id"]),
            title=str(row["title"]),
            language=str(row["language"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
            message_count=int(row["message_count"]) if "message_count" in row.keys() else 0,
        )

    @staticmethod
    def _message_from_row(row: sqlite3.Row) -> StoredMessage:
        return StoredMessage(
            message_id=str(row["message_id"]),
            conversation_id=str(row["conversation_id"]),
            role=str(row["role"]),
            content=str(row["content"]),
            language=str(row["language"]),
            citations=tuple(_loads(row["citations_json"], [])),
            retrieval_metadata=_loads(row["retrieval_metadata_json"], {}),
            created_at=str(row["created_at"]),
        )


__all__ = ["AssistantRepository", "utc_now"]
