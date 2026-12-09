"""Single-language video generation job orchestration.

The API only creates one persisted job for one selected language and launches
one detached worker. The worker, in turn, invokes the existing
``scripts/generate_video.py`` pipeline exactly once. No generation logic is
duplicated here.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sqlite3
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from ..core.settings import Settings
from ..models.lesson_plan import (
    AudienceLevel,
    LessonPlan,
    MAX_CUSTOM_GUIDANCE_CHARS,
)
from ..video.checkpoints import load_resume_checkpoints
from .config import AssistantConfig
from .documents import _slug
from .errors import (
    DocumentNotFoundError,
    DocumentNotIndexedError,
    GenerationConflictError,
    GenerationJobNotFoundError,
    GenerationSourceError,
    GenerationStartError,
)
from .models import DocumentRecord, GenerationJobRecord
from .repository import AssistantRepository

LOGGER = logging.getLogger(__name__)


SUPPORTED_GENERATION_LANGUAGES = ("en", "ar")
ACTIVE_JOB_STATUSES = ("queued", "processing")
DEFAULT_AUDIENCE_LEVEL = AudienceLevel.INTERMEDIATE.value
DEFAULT_TEACHING_STYLE = "none"
DEFAULT_STALE_AFTER_SECONDS = 90
DEFAULT_QUEUED_TIMEOUT_SECONDS = 120
WorkerLauncher = Callable[[str], None]

_SOURCE_HASH_BLOCK = 1024 * 1024


def _normalize_teaching_style(value: str) -> str:
    return " ".join(str(value).split())


def _canonical_teaching_style(value: str) -> str:
    """Return the analogy-style key, mapping legacy whiteboard to none."""
    normalized = _normalize_teaching_style(value).casefold()
    return "none" if normalized == "whiteboard" else normalized


def normalize_generation_configuration(
    *,
    audience_level: str,
    teaching_style: str,
    custom_guidance: str,
) -> tuple[str, str, str]:
    """Validate optional UI configuration and preserve existing defaults."""
    try:
        audience = AudienceLevel(str(audience_level).strip().lower()).value
    except ValueError as exc:
        raise ValueError(
            "Unsupported audience level. Use beginner, intermediate, or advanced."
        ) from exc

    style = _normalize_teaching_style(teaching_style)
    if not style:
        raise ValueError("teaching_style must not be empty")
    if len(style) > 120:
        raise ValueError("teaching_style must be 120 characters or fewer")
    if _canonical_teaching_style(style) == "none":
        style = "none"

    guidance = str(custom_guidance or "").strip()
    if len(guidance) > MAX_CUSTOM_GUIDANCE_CHARS:
        raise ValueError(
            "custom_guidance must be "
            f"{MAX_CUSTOM_GUIDANCE_CHARS} characters or fewer"
        )
    return audience, style, guidance


def _same_generation_configuration(
    job: GenerationJobRecord,
    *,
    audience_level: str,
    teaching_style: str,
    custom_guidance: str,
) -> bool:
    return (
        str(job.audience_level).strip().lower() == audience_level
        and _canonical_teaching_style(job.teaching_style)
        == _canonical_teaching_style(teaching_style)
        and str(job.custom_guidance or "").strip() == custom_guidance
    )


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(_SOURCE_HASH_BLOCK), b""):
            digest.update(block)
    return digest.hexdigest()


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def resolve_generation_source(
    settings: Settings, document: DocumentRecord
) -> Path:
    """Resolve the stored source and prove it is the indexed document.

    Only files under the configured uploads directory are accepted. The hash
    check prevents a catalog row from being pointed at different content.
    """
    candidate = Path(document.stored_path)
    if not candidate.is_absolute():
        candidate = (settings.project_root / candidate).resolve()
    else:
        candidate = candidate.resolve()
    uploads_root = settings.uploads_dir.resolve()
    if not candidate.is_file() or not candidate.is_relative_to(uploads_root):
        raise GenerationSourceError(
            "The uploaded source document is unavailable. Re-upload it and try again."
        )
    if document.content_sha256:
        actual = _sha256_file(candidate)
        if actual != document.content_sha256:
            raise GenerationSourceError(
                "The uploaded source document failed its integrity check. Re-upload it."
            )
    return candidate


def build_generation_outputs(
    document_id: str, language: str, job_id: str
) -> tuple[str, str]:
    safe_document = _slug(document_id)[:40] or "document"
    suffix = job_id.removeprefix("gen-")[:10] or uuid.uuid4().hex[:10]
    lesson_id = f"lesson_{safe_document}_{language}_{suffix}"
    return lesson_id, f"{lesson_id}.mp4"


class GenerationService:
    """Create, track, and launch one generation job per user action."""

    def __init__(
        self,
        settings: Settings,
        config: AssistantConfig,
        repository: AssistantRepository,
        *,
        spawn_worker: WorkerLauncher | None = None,
        now: Callable[[], datetime] | None = None,
        stale_after_seconds: int = DEFAULT_STALE_AFTER_SECONDS,
        queued_timeout_seconds: int = DEFAULT_QUEUED_TIMEOUT_SECONDS,
    ) -> None:
        self._settings = settings
        self._config = config
        self._repository = repository
        self._spawn_worker = spawn_worker or self._default_spawn_worker
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._stale_after_seconds = max(10, stale_after_seconds)
        self._queued_timeout_seconds = max(10, queued_timeout_seconds)

    # ------------------------------------------------------------------
    # Startup and stale-job recovery
    # ------------------------------------------------------------------
    def recover_orphaned_jobs(self) -> int:
        """Fail jobs that were queued by a previous API process.

        Processing jobs are left alone while their worker heartbeat is fresh;
        the normal stale reaper owns those after a crash.
        """
        failed = self._repository.fail_queued_generation_jobs(
            "The API restarted before generation started. Start a new generation."
        )
        self.reap_stale_jobs()
        return failed

    def reap_stale_jobs(self) -> int:
        """Fail jobs whose worker vanished or never started.

        The worker writes a heartbeat at least every few seconds. A processing
        job without a fresh heartbeat is therefore safe to fail instead of
        remaining "processing" forever.
        """
        now = self._now()
        failed = 0
        for job in self._repository.list_active_generation_jobs():
            last_seen = _parse_timestamp(
                job.heartbeat_at or job.started_at or job.updated_at or job.created_at
            )
            if last_seen is None:
                continue
            age = (now - last_seen).total_seconds()
            threshold = (
                self._queued_timeout_seconds
                if job.status == "queued"
                else self._stale_after_seconds
            )
            if age <= threshold:
                continue
            message = (
                "The generation worker did not start. Start a new generation."
                if job.status == "queued"
                else "The generation worker stopped responding. Start a new generation."
            )
            if self._repository.fail_generation_job(job.job_id, message):
                failed += 1
        return failed

    # ------------------------------------------------------------------
    # Public job operations
    # ------------------------------------------------------------------
    def start_generation(
        self,
        *,
        document_id: str,
        language: str,
        audience_level: str = DEFAULT_AUDIENCE_LEVEL,
        teaching_style: str = DEFAULT_TEACHING_STYLE,
        custom_guidance: str = "",
    ) -> GenerationJobRecord:
        if language not in SUPPORTED_GENERATION_LANGUAGES:
            raise ValueError(
                "Unsupported generation language. Choose English (en) or Arabic (ar)."
            )
        audience_level, teaching_style, custom_guidance = (
            normalize_generation_configuration(
                audience_level=audience_level,
                teaching_style=teaching_style,
                custom_guidance=custom_guidance,
            )
        )
        document = self._repository.get_document(document_id)
        if document is None:
            raise DocumentNotFoundError("Document not found.")
        if document.index_status != "ready":
            raise DocumentNotIndexedError(
                "The document must finish indexing before a lesson can be generated."
            )
        source_path = resolve_generation_source(self._settings, document)

        self.reap_stale_jobs()
        active = self._repository.get_active_generation_job(document_id)
        if active is not None:
            if active.language == language and _same_generation_configuration(
                active,
                audience_level=audience_level,
                teaching_style=teaching_style,
                custom_guidance=custom_guidance,
            ):
                return active
            raise GenerationConflictError(
                "Another lesson is already being generated for this document "
                "with a different configuration. Wait for it to finish, then "
                "start the new configuration."
            )

        job_id = f"gen-{uuid.uuid4().hex}"
        resume_source = self._find_resume_source(
            document=document,
            language=language,
            source_path=source_path,
            audience_level=audience_level,
            teaching_style=teaching_style,
            custom_guidance=custom_guidance,
        )
        if resume_source is not None:
            lesson_id = resume_source.lesson_id
            output_filename = resume_source.output_filename
            LOGGER.info(
                "Generation job %s will reuse checkpoints from failed job %s "
                "(%s, %s).",
                job_id,
                resume_source.job_id,
                document.document_id,
                language,
            )
        else:
            lesson_id, output_filename = build_generation_outputs(
                document_id, language, job_id
            )
        log_dir = self._config.data_dir / "generation_logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = (log_dir / f"{job_id}.log").resolve()
        try:
            job = self._repository.create_generation_job(
                document_id=document_id,
                language=language,
                lesson_id=lesson_id,
                output_filename=output_filename,
                log_path=str(log_path),
                job_id=job_id,
                audience_level=audience_level,
                teaching_style=teaching_style,
                custom_guidance=custom_guidance,
            )
        except sqlite3.IntegrityError:
            # Concurrent duplicate request: reuse a matching active job or
            # report that a different language is already running.
            active = self._repository.get_active_generation_job(document_id)
            if (
                active is not None
                and active.language == language
                and _same_generation_configuration(
                    active,
                    audience_level=audience_level,
                    teaching_style=teaching_style,
                    custom_guidance=custom_guidance,
                )
            ):
                return active
            raise GenerationConflictError(
                "Another lesson is already being generated for this document."
            )

        try:
            self._spawn_worker(job.job_id)
        except Exception as exc:  # noqa: BLE001 - persisted state is the contract
            self._repository.fail_generation_job(
                job.job_id,
                "The generation worker could not be started. Check the server log and retry.",
            )
            write_generation_log(
                log_path,
                f"Worker launch failed: {type(exc).__name__}: {exc}\n",
            )
            raise GenerationStartError(
                "The generation worker could not be started. Check the server log and retry."
            ) from exc
        return job

    def get_job(self, job_id: str) -> GenerationJobRecord:
        self.reap_stale_jobs()
        job = self._repository.get_generation_job(job_id)
        if job is None:
            raise GenerationJobNotFoundError("Generation job not found.")
        return job

    def _find_resume_source(
        self,
        *,
        document: DocumentRecord,
        language: str,
        source_path: Path,
        audience_level: str,
        teaching_style: str,
        custom_guidance: str,
    ) -> GenerationJobRecord | None:
        """Find the most complete compatible failed attempt for this source.

        Validation is delegated to the same checkpoint module used by the
        resume worker, so language/source/config mismatches are rejected before
        a new job is created.
        """
        generated_root = self._settings.generated_dir.resolve()
        candidates: list[tuple[int, str, GenerationJobRecord]] = []
        for previous in self._repository.list_generation_jobs(
            document.document_id, limit=50
        ):
            if previous.status != "failed" or previous.language != language:
                continue
            if not _same_generation_configuration(
                previous,
                audience_level=audience_level,
                teaching_style=teaching_style,
                custom_guidance=custom_guidance,
            ):
                continue
            lesson_dir = (generated_root / previous.lesson_id).resolve()
            video_path = (generated_root / previous.output_filename).resolve()
            if (
                not lesson_dir.is_relative_to(generated_root)
                or not lesson_dir.is_dir()
                or not video_path.is_relative_to(generated_root)
                or video_path.exists()
            ):
                continue
            plan_path = lesson_dir / "lesson_plan.json"
            if not plan_path.is_file():
                continue
            try:
                plan_payload = json.loads(
                    plan_path.read_text(encoding="utf-8")
                )
                plan = LessonPlan.from_dict(plan_payload)
                if plan.preferences.audience_level.value != audience_level:
                    continue
                if (
                    _canonical_teaching_style(plan.preferences.teaching_style)
                    != _canonical_teaching_style(teaching_style)
                ):
                    continue
                selection = load_resume_checkpoints(
                    lesson_dir=lesson_dir,
                    lesson_plan=plan,
                    lesson_plan_path=plan_path,
                    settings=self._settings,
                    expected_source_sha256=document.content_sha256,
                    expected_language=language,
                    source_path=source_path,
                    generation_job_id=previous.job_id,
                )
            except Exception as exc:  # noqa: BLE001 - skip an incompatible candidate
                LOGGER.debug(
                    "Skipping incompatible checkpoint candidate %s: %s",
                    previous.job_id,
                    exc,
                )
                continue
            if not selection.artifacts:
                continue
            candidates.append(
                (len(selection.artifacts), previous.created_at, previous)
            )
        if not candidates:
            return None
        candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return candidates[0][2]

    def list_jobs(
        self, *, document_id: str, limit: int = 20
    ) -> list[GenerationJobRecord]:
        if self._repository.get_document(document_id) is None:
            raise DocumentNotFoundError("Document not found.")
        self.reap_stale_jobs()
        return self._repository.list_generation_jobs(document_id, limit=limit)

    # ------------------------------------------------------------------
    # Default detached worker launcher
    # ------------------------------------------------------------------
    def _default_spawn_worker(self, job_id: str) -> None:
        worker = self._settings.project_root / "scripts" / "run_generation_job.py"
        if not worker.is_file():
            raise FileNotFoundError(f"Generation worker script is missing: {worker}")
        job = self._repository.get_generation_job(job_id)
        if job is None:
            raise GenerationJobNotFoundError("Generation job not found before launch.")
        log_path = Path(job.log_path)
        write_generation_log(
            log_path,
            f"Launching generation worker for {job_id} ({job.language}).\n",
        )
        environment = os.environ.copy()
        source_root = str(self._settings.project_root / "src")
        existing = environment.get("PYTHONPATH", "")
        environment["PYTHONPATH"] = (
            source_root if not existing else f"{source_root}{os.pathsep}{existing}"
        )
        environment["PYTHONIOENCODING"] = "utf-8"
        environment["PYTHONUTF8"] = "1"
        creationflags = 0
        start_new_session = False
        if os.name == "nt":
            creationflags = (
                subprocess.CREATE_NEW_PROCESS_GROUP
                | subprocess.DETACHED_PROCESS
            )
        else:
            start_new_session = True
        subprocess.Popen(
            [sys.executable, str(worker), "--job-id", job_id],
            cwd=str(self._settings.project_root),
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            creationflags=creationflags,
            start_new_session=start_new_session,
        )


def write_generation_log(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(text)
        handle.flush()


__all__ = [
    "ACTIVE_JOB_STATUSES",
    "DEFAULT_AUDIENCE_LEVEL",
    "DEFAULT_QUEUED_TIMEOUT_SECONDS",
    "DEFAULT_STALE_AFTER_SECONDS",
    "DEFAULT_TEACHING_STYLE",
    "GenerationService",
    "SUPPORTED_GENERATION_LANGUAGES",
    "build_generation_outputs",
    "normalize_generation_configuration",
    "resolve_generation_source",
    "write_generation_log",
]
