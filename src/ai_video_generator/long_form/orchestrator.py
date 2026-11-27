"""Resumable long-form chapter orchestration around the existing PDF workflow.

Each chapter is a bounded short-form ``PDFWorkflow`` run. Completed chapters are
persisted with source/plan fingerprints and reused on resume. The final lesson
is the ordered concatenation of the chapter MP4s.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Protocol

from ..agents.scene_planning.errors import LLMProviderError
from ..agents.scene_planning.llm import LLMClient
from ..core.settings import AppSettings
from ..ingestion.page_extractor import PageRange
from ..services.pdf_workflow import (
    PDFWorkflow,
    PDFWorkflowRequest,
    PDFWorkflowResult,
)
from ..services.pipeline_factory import build_llm_client
from ..integrations.pronunciation import glossary_summary
from ..video.media_probe import FFmpegTools
from .models import LongFormChapter, LongFormLessonPlan

LONG_FORM_STATE_NAME = "long_form_state.json"
LONG_FORM_PLAN_NAME = "long_form_plan.json"
LONG_FORM_MANIFEST_NAME = "long_form_manifest.json"
LONG_FORM_QUALITY_NAME = "quality_report.json"
LONG_FORM_PROVENANCE_NAME = "provenance.json"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _chapter_job_id(job_id: str, chapter_id: str) -> str:
    candidate = f"{job_id}-{chapter_id}"
    return candidate[:64]


def _error_text(exc: BaseException) -> str:
    parts = [str(exc)]
    current: BaseException | None = exc
    while current is not None:
        parts.extend(str(item) for item in getattr(current, "details", ()) or ())
        current = current.__cause__ or current.__context__
    return " ".join(parts)


def _is_quota_error(exc: BaseException) -> bool:
    return bool(
        re.search(
            r"quota|allowance|credit|billing|402", _error_text(exc), re.I
        )
    )


class LongFormError(RuntimeError):
    """Base error for long-form orchestration."""


class LongFormQuotaExhausted(LongFormError):
    """Provider quota exhausted; no further chapter requests are allowed."""


@dataclass(frozen=True, slots=True)
class ChapterRunResult:
    status: str
    final_video: Path | None
    warnings: tuple[str, ...] = ()
    scenes: tuple[Mapping[str, Any], ...] = ()
    provenance: Mapping[str, Any] | None = None
    reused_lesson_plan: bool = False
    reused_planning: bool = False


class ChapterRunner(Protocol):
    def __call__(
        self,
        plan: LongFormLessonPlan,
        chapter: LongFormChapter,
        *,
        output_dir: Path,
        job_id: str,
        cancellation_check: Callable[[], bool],
    ) -> ChapterRunResult:
        ...


class ManagedPDFChapterRunner:
    """Default chapter runner using the existing PDF workflow and LLM client."""

    def __init__(
        self,
        settings: AppSettings,
        pdf_path: Path | str,
        *,
        llm_client: LLMClient | None = None,
        width: int | None = None,
        height: int | None = None,
        fps: int | None = None,
    ) -> None:
        self.settings = settings
        self.pdf_path = Path(pdf_path).expanduser().resolve()
        self.llm_client = llm_client or build_llm_client(settings)
        whiteboard = settings.provider.whiteboard
        assembly = settings.assembly
        whiteboard_updates: dict[str, Any] = {}
        assembly_updates: dict[str, Any] = {
            "include_intro": False,
            "include_outro": False,
        }
        if width is not None:
            whiteboard_updates["width"] = width
            assembly_updates["width"] = width
        if height is not None:
            whiteboard_updates["height"] = height
            assembly_updates["height"] = height
        if fps is not None:
            whiteboard_updates["fps"] = fps
            assembly_updates["fps"] = fps
        if whiteboard_updates or assembly_updates:
            self.settings = settings.model_copy(
                update={
                    "provider": settings.provider.model_copy(
                        update={
                            "whiteboard": whiteboard.model_copy(
                                update=whiteboard_updates
                            )
                        }
                    ),
                    "assembly": assembly.model_copy(update=assembly_updates),
                }
            )

    def __call__(
        self,
        plan: LongFormLessonPlan,
        chapter: LongFormChapter,
        *,
        output_dir: Path,
        job_id: str,
        cancellation_check: Callable[[], bool],
    ) -> ChapterRunResult:
        max_scenes = chapter.expected_scene_count
        last_error: Exception | None = None
        for attempt in range(4):
            request = PDFWorkflowRequest(
                pdf_path=self.pdf_path,
                page_ranges=(PageRange(chapter.page_start, chapter.page_end),),
                document_id=plan.document_id,
                document_title=plan.title,
                lesson_id=f"{plan.lesson_id}-{chapter.chapter_id}",
                lesson_title=chapter.title,
                language=plan.language,
                style_guidance=(
                    "Preserve these established English technical terms on "
                    "screen and in narration where appropriate; explain them "
                    "briefly in Egyptian Arabic: "
                    + ", ".join(plan.terminology)
                    if plan.language == "ar-EG" and plan.terminology
                    else ""
                ),
                requested_duration_seconds=chapter.target_duration_seconds,
                # Let the chapter planner derive scene-specific objectives from
                # the section. Reusing the long-form chapter objective verbatim
                # makes every scene objective identical and fails validation.
                learning_objectives=(),
                max_scenes=max(2, min(8, max_scenes)),
                # Short scenes keep absolute duration-prediction error small
                # and produce a more readable long-form board.
                min_scene_duration_seconds=5.0,
                max_scene_duration_seconds=35.0,
                measure_narration_durations=True,
            )
            chapter_settings = self.settings
            if plan.language == "ar-EG":
                # The board already carries the scene title. A duplicated RTL
                # footer is often wider than the safe area and clips Arabic
                # words, so chapter videos omit the overlay labels.
                chapter_settings = self.settings.model_copy(
                    update={
                        "assembly": self.settings.assembly.model_copy(
                            update={
                                "show_scene_titles": False,
                                "show_progress": False,
                            }
                        )
                    }
                )
            workflow = PDFWorkflow(
                request,
                chapter_settings,
                output_dir,
                llm_client=self.llm_client,
                cancellation_check=cancellation_check,
            )
            try:
                result: PDFWorkflowResult = workflow.run(job_id=job_id)
                break
            except Exception as exc:
                last_error = exc
                text = _error_text(exc)
                if attempt >= 3:
                    raise
                if "duplicate_scene_objective" in text and max_scenes > 2:
                    max_scenes -= 1
                    continue
                if (
                    "insufficient scene space" in text
                    or "must contain at most" in text
                ) and max_scenes < 8:
                    max_scenes += 1
                    continue
                raise
        else:  # pragma: no cover - the loop always returns or raises
            raise last_error or LongFormError("chapter planner failed")
        return ChapterRunResult(
            status=result.status,
            final_video=result.final_video,
            warnings=result.warnings,
            scenes=result.scenes,
            provenance=result.provenance,
            reused_lesson_plan=result.reused_lesson_plan,
            reused_planning=result.reused_planning,
        )


@dataclass
class LongFormState:
    schema_version: str
    job_id: str
    status: str
    requested_duration_seconds: float
    plan_digest: str
    source_sha256: str
    provider: str
    model: str
    chapters: dict[str, dict[str, Any]] = field(default_factory=dict)
    final_video: str | None = None
    measured_duration_seconds: float | None = None
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "job_id": self.job_id,
            "status": self.status,
            "requested_duration_seconds": self.requested_duration_seconds,
            "plan_digest": self.plan_digest,
            "source_sha256": self.source_sha256,
            "provider": self.provider,
            "model": self.model,
            "chapters": self.chapters,
            "final_video": self.final_video,
            "measured_duration_seconds": self.measured_duration_seconds,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "error": self.error,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "LongFormState":
        return cls(
            schema_version=str(payload.get("schema_version") or "1.0"),
            job_id=str(payload["job_id"]),
            status=str(payload.get("status") or "pending"),
            requested_duration_seconds=float(
                payload.get("requested_duration_seconds") or 0
            ),
            plan_digest=str(payload.get("plan_digest") or ""),
            source_sha256=str(payload.get("source_sha256") or ""),
            provider=str(payload.get("provider") or ""),
            model=str(payload.get("model") or ""),
            chapters={
                str(key): dict(value)
                for key, value in (payload.get("chapters") or {}).items()
                if isinstance(value, Mapping)
            },
            final_video=payload.get("final_video"),
            measured_duration_seconds=payload.get("measured_duration_seconds"),
            created_at=str(payload.get("created_at") or _utc_now()),
            updated_at=str(payload.get("updated_at") or _utc_now()),
            error=payload.get("error"),
        )


class LongFormOrchestrator:
    """Generate, persist, resume, and assemble a chapter-based lesson."""

    def __init__(
        self,
        plan: LongFormLessonPlan,
        settings: AppSettings,
        output_dir: Path | str,
        *,
        job_id: str,
        pdf_path: Path | str | None = None,
        chapter_runner: ChapterRunner | None = None,
        llm_client: LLMClient | None = None,
        progress_callback: Callable[[str, Mapping[str, Any]], None] | None = None,
        cancellation_check: Callable[[], bool] | None = None,
        force_rebuild: bool = False,
        ffmpeg_tools: FFmpegTools | None = None,
        width: int | None = None,
        height: int | None = None,
        fps: int | None = None,
        loudness_normalization: bool = True,
    ) -> None:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", job_id):
            raise LongFormError("job_id must be a safe identifier of at most 64 chars")
        self.plan = plan
        self.settings = settings
        self.output_dir = Path(output_dir).expanduser().resolve()
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.job_id = job_id
        self.pdf_path = Path(pdf_path).expanduser().resolve() if pdf_path else None
        self.plan_digest = plan.digest()
        self.progress_callback = progress_callback
        self.cancellation_check = cancellation_check or (lambda: False)
        self.force_rebuild = force_rebuild
        self.loudness_normalization = bool(loudness_normalization)
        self.ffmpeg = ffmpeg_tools or FFmpegTools(
            settings.media.ffmpeg_path,
            settings.media.ffprobe_path,
            timeout_seconds=settings.media.probe_timeout_seconds,
        )
        self.llm_client = llm_client
        if chapter_runner is None:
            if self.llm_client is None:
                self.llm_client = build_llm_client(settings)
            if self.pdf_path is None:
                raise LongFormError(
                    "pdf_path is required when no chapter_runner is supplied"
                )
            chapter_runner = ManagedPDFChapterRunner(
                settings,
                self.pdf_path,
                llm_client=self.llm_client,
                width=width,
                height=height,
                fps=fps,
            )
        self.chapter_runner = chapter_runner
        self.state_path = self.output_dir / LONG_FORM_STATE_NAME
        self.plan_path = self.output_dir / LONG_FORM_PLAN_NAME
        self.media_job_dir = settings.storage_root / "jobs" / job_id
        self.final_video_path = self.media_job_dir / "final" / "final.mp4"
        self.state = self._load_or_create_state()

    # ------------------------------------------------------------------ state
    def _load_or_create_state(self) -> LongFormState:
        provider = self.settings.llm.provider
        model = self.settings.llm.selected_model
        existing: LongFormState | None = None
        if self.state_path.is_file():
            try:
                existing = LongFormState.from_dict(
                    json.loads(self.state_path.read_text(encoding="utf-8"))
                )
            except Exception:
                existing = None
        if existing is not None and not self.force_rebuild:
            if (
                existing.plan_digest == self.plan_digest
                and existing.source_sha256 == self.plan.source_sha256
                and existing.provider == provider
                and existing.model == model
                and abs(
                    existing.requested_duration_seconds
                    - self.plan.requested_duration_seconds
                )
                < 0.01
            ):
                return existing
            # Any upstream planning/provider change invalidates derived chapters.
            for chapter in self.plan.chapters:
                existing.chapters.pop(chapter.chapter_id, None)
            existing.provider = provider
            existing.model = model
            existing.plan_digest = self.plan_digest
            existing.source_sha256 = self.plan.source_sha256
            existing.status = "pending"
            existing.final_video = None
            existing.measured_duration_seconds = None
            existing.error = None
            existing.updated_at = _utc_now()
            return existing
        chapters = {
            chapter.chapter_id: {
                "chapter_id": chapter.chapter_id,
                "status": "pending",
                "target_duration_seconds": chapter.target_duration_seconds,
                "job_id": _chapter_job_id(self.job_id, chapter.chapter_id),
            }
            for chapter in self.plan.chapters
        }
        return LongFormState(
            schema_version="1.0",
            job_id=self.job_id,
            status="pending",
            requested_duration_seconds=self.plan.requested_duration_seconds,
            plan_digest=self.plan_digest,
            source_sha256=self.plan.source_sha256,
            provider=provider,
            model=model,
            chapters=chapters,
        )

    def _persist(self) -> None:
        self.state.updated_at = _utc_now()
        _write_json(self.state_path, self.state.to_dict())
        _write_json(self.plan_path, self.plan.to_dict())

    def _progress(self, message: str, **extra: Any) -> None:
        if self.progress_callback is not None:
            self.progress_callback(message, extra)

    def _chapter_valid(self, chapter: LongFormChapter) -> bool:
        record = self.state.chapters.get(chapter.chapter_id) or {}
        if record.get("status") != "completed":
            return False
        if abs(
            float(record.get("target_duration_seconds") or 0)
            - chapter.target_duration_seconds
        ) > 0.01:
            return False
        if record.get("plan_digest") != self.plan_digest:
            return False
        path_value = record.get("final_video")
        if not path_value:
            return False
        path = Path(str(path_value))
        if not path.is_file() or path.stat().st_size <= 0:
            return False
        try:
            info = self.ffmpeg.probe(path)
        except Exception:
            return False
        return info.video is not None and info.duration_seconds > 0

    # -------------------------------------------------------------------- run
    def _write_pronunciation_glossary(self) -> None:
        """Persist the plan-level glossary once; resume must reuse it."""
        path = self.output_dir / "pronunciation_glossary.json"
        if path.is_file():
            return
        terms = glossary_summary(
            [*self.plan.terminology, *(chapter.title for chapter in self.plan.chapters)]
        )
        _write_json(
            path,
            {
                "schema_version": "1.0",
                "lesson_id": self.plan.lesson_id,
                "language": self.plan.language,
                "created_at": _utc_now(),
                **terms,
            },
        )

    def _runtime_chapter_target(self, chapter: LongFormChapter) -> float:
        """Rebalance the next chapter against actually completed media.

        Script generation is content-driven and can undershoot or overshoot a
        per-chapter word budget. The requested total is the product contract,
        so remaining chapters share the remaining measured time instead of
        repeating the original static allocation.
        """
        total = float(self.plan.requested_duration_seconds)
        completed = sum(
            float(record.get("duration_seconds") or 0)
            for record in self.state.chapters.values()
            if record.get("status") == "completed"
        )
        remaining = [
            item
            for item in self.plan.chapters
            if (self.state.chapters.get(item.chapter_id) or {}).get("status")
            != "completed"
        ]
        if not remaining:
            return chapter.target_duration_seconds
        remaining_plan_sum = sum(
            item.target_duration_seconds for item in remaining
        )
        scale = (
            max(0.0, total - completed) / remaining_plan_sum
            if remaining_plan_sum > 0
            else 1.0
        )
        base = chapter.target_duration_seconds
        return round(min(max(base * scale, base * 0.75), base * 1.35), 3)

    def run(self, *, resume: bool = True) -> dict[str, Any]:
        self._write_pronunciation_glossary()
        if not resume:
            self.force_rebuild = True
            for chapter in self.plan.chapters:
                self.state.chapters[chapter.chapter_id] = {
                    "chapter_id": chapter.chapter_id,
                    "status": "pending",
                    "target_duration_seconds": chapter.target_duration_seconds,
                    "job_id": _chapter_job_id(self.job_id, chapter.chapter_id),
                }
        self.state.status = "running"
        self.state.error = None
        self._persist()
        completed_before = 0
        for chapter in self.plan.chapters:
            if self.cancellation_check():
                self.state.status = "cancelled"
                self._persist()
                return self.state.to_dict()
            record = self.state.chapters.setdefault(
                chapter.chapter_id, {"chapter_id": chapter.chapter_id}
            )
            if self._chapter_valid(chapter):
                completed_before += 1
                self._progress(
                    f"Chapter {chapter.sequence} already complete",
                    chapter_id=chapter.chapter_id,
                    status="completed",
                )
                continue
            record.update(
                status="running",
                started_at=_utc_now(),
                target_duration_seconds=chapter.target_duration_seconds,
                job_id=_chapter_job_id(self.job_id, chapter.chapter_id),
                plan_digest=self.plan_digest,
            )
            runtime_target = self._runtime_chapter_target(chapter)
            record["runtime_target_seconds"] = runtime_target
            chapter_for_run = (
                chapter.model_copy(
                    update={"target_duration_seconds": runtime_target}
                )
                if abs(runtime_target - chapter.target_duration_seconds) > 0.001
                else chapter
            )
            record.pop("error", None)
            self._persist()
            self._progress(
                f"Generating chapter {chapter.sequence}: {chapter.title}",
                chapter_id=chapter.chapter_id,
                status="running",
            )
            chapter_dir = self.output_dir / "chapters" / chapter.chapter_id
            usage_history = getattr(self.llm_client, "usage_history", None)
            usage_start = len(usage_history) if usage_history is not None else 0
            try:
                result = self.chapter_runner(
                    self.plan,
                    chapter_for_run,
                    output_dir=chapter_dir,
                    job_id=_chapter_job_id(self.job_id, chapter.chapter_id),
                    cancellation_check=self.cancellation_check,
                )
            except Exception as exc:
                record.update(
                    status="failed",
                    finished_at=_utc_now(),
                    error=str(exc)[:2_000],
                    error_type=type(exc).__name__,
                )
                self.state.status = "failed"
                self.state.error = f"{chapter.chapter_id}: {exc}"[:2_000]
                self._persist()
                if _is_quota_error(exc):
                    raise LongFormQuotaExhausted(
                        f"Provider quota exhausted while generating "
                        f"{chapter.chapter_id}; completed chapters were preserved."
                    ) from exc
                raise LongFormError(
                    f"Chapter {chapter.chapter_id} failed: {exc}"
                ) from exc
            if result.status not in {
                "completed",
                "passed",
                "warning",
            } or result.final_video is None:
                record.update(
                    status="failed",
                    finished_at=_utc_now(),
                    error=f"chapter workflow returned status {result.status!r}",
                )
                self.state.status = "failed"
                self.state.error = (
                    f"{chapter.chapter_id}: workflow status {result.status!r}"
                )
                self._persist()
                raise LongFormError(
                    f"Chapter {chapter.chapter_id} did not produce a final video."
                )
            if self.cancellation_check():
                record.update(
                    status="cancelled",
                    finished_at=_utc_now(),
                    final_video=str(result.final_video),
                )
                self.state.status = "cancelled"
                self._persist()
                return self.state.to_dict()
            stored_video = chapter_dir / "chapter.mp4"
            stored_video.parent.mkdir(parents=True, exist_ok=True)
            if Path(result.final_video).resolve() != stored_video.resolve():
                shutil.copy2(result.final_video, stored_video)
            info = self.ffmpeg.probe(stored_video)
            record.update(
                status="completed",
                finished_at=_utc_now(),
                final_video=str(stored_video),
                duration_seconds=info.duration_seconds,
                sha256=_sha256(stored_video),
                size_bytes=stored_video.stat().st_size,
                warnings=list(result.warnings),
                scenes=list(result.scenes),
                reused_lesson_plan=result.reused_lesson_plan,
                reused_planning=result.reused_planning,
            )
            if usage_history is not None:
                record["llm_usage"] = list(usage_history[usage_start:])
            self.state.status = "running"
            self._persist()
            self._progress(
                f"Chapter {chapter.sequence} complete",
                chapter_id=chapter.chapter_id,
                status="completed",
                duration_seconds=info.duration_seconds,
            )

        videos = [
            Path(str(self.state.chapters[chapter.chapter_id]["final_video"]))
            for chapter in self.plan.chapters
        ]
        if len(videos) != len(self.plan.chapters):
            raise LongFormError("not all chapters have a completed video")
        self._progress("Assembling final lesson", status="assembling")
        assembly = self.assemble_chapters(videos, self.final_video_path)
        self.state.status = "completed"
        self.state.final_video = str(self.final_video_path)
        self.state.measured_duration_seconds = assembly["duration_seconds"]
        self._persist()
        quality = self._write_quality(assembly)
        self._write_manifest(assembly, quality)
        self._write_usage()
        self._progress(
            "Long-form lesson complete",
            status="completed",
            duration_seconds=assembly["duration_seconds"],
        )
        return self.state.to_dict()

    # --------------------------------------------------------------- assembly
    def assemble_chapters(
        self,
        videos: Iterable[Path],
        output_path: Path,
    ) -> dict[str, Any]:
        paths = [Path(path).resolve() for path in videos]
        if not paths:
            raise LongFormError("no chapter videos to assemble")
        for path in paths:
            if not path.is_file() or path.stat().st_size <= 0:
                raise LongFormError(f"chapter video is missing: {path}")
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        list_path = self.output_dir / "chapters" / "concat.txt"
        list_path.parent.mkdir(parents=True, exist_ok=True)
        list_path.write_text(
            "".join(f"file '{path.as_posix()}'\n" for path in paths),
            encoding="utf-8",
        )
        common = [
            self.ffmpeg.ffmpeg_path,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_path),
        ]
        render_timeout = float(self.settings.media.render_timeout_seconds)
        copied = self.ffmpeg.run(
            [*common, "-c", "copy", "-movflags", "+faststart", str(output_path)],
            check=False,
            timeout_seconds=render_timeout,
        )
        if copied.returncode != 0 or not output_path.is_file():
            self.ffmpeg.run(
                [
                    *common,
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "20",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-ar",
                    "48000",
                    "-ac",
                    "2",
                    "-movflags",
                    "+faststart",
                    str(output_path),
                ],
                timeout_seconds=render_timeout,
            )
        if self.loudness_normalization:
            normalized = output_path.with_name(output_path.stem + "-loudnorm.mp4")
            self.ffmpeg.run(
                [
                    self.ffmpeg.ffmpeg_path,
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-i",
                    str(output_path),
                    "-map",
                    "0:v:0",
                    "-map",
                    "0:a:0",
                    "-c:v",
                    "copy",
                    "-af",
                    "loudnorm=I=-16:TP=-1.5:LRA=11",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "160k",
                    "-ar",
                    "48000",
                    "-ac",
                    "2",
                    "-movflags",
                    "+faststart",
                    str(normalized),
                ],
                timeout_seconds=render_timeout,
            )
            os.replace(normalized, output_path)
        info = self.ffmpeg.probe(output_path)
        level = None
        try:
            measured = self.ffmpeg.measure_audio_level(
                output_path, timeout_seconds=render_timeout
            )
            level = {"mean_db": measured.mean_db, "max_db": measured.max_db}
        except Exception:
            level = None
        decode = self.ffmpeg.run(
            [
                self.ffmpeg.ffmpeg_path,
                "-v",
                "error",
                "-i",
                str(output_path),
                "-f",
                "null",
                "-",
            ],
            check=False,
            timeout_seconds=render_timeout,
        )
        if decode.returncode != 0 or (decode.stderr or "").strip():
            raise LongFormError(
                "Final long-form MP4 failed full decode validation: "
                + (decode.stderr or "").strip()[:500]
            )
        expected = sum(
            float(info.duration_seconds)
            for info in (self.ffmpeg.probe(path) for path in paths)
        )
        return {
            "path": output_path,
            "duration_seconds": info.duration_seconds,
            "expected_sum_seconds": expected,
            "size_bytes": output_path.stat().st_size,
            "sha256": _sha256(output_path),
            "video": info.video.__dict__ if info.video else None,
            "audio": info.audio.__dict__ if info.audio else None,
            "audio_level": level,
            "loudness_normalized": self.loudness_normalization,
            "decode_ok": True,
        }

    # ---------------------------------------------------------------- reports
    def _write_quality(self, assembly: Mapping[str, Any]) -> dict[str, Any]:
        target = float(self.plan.requested_duration_seconds)
        measured = float(assembly["duration_seconds"])
        delta = measured - target
        # Long-form aggregate tolerance is intentionally looser than the 3 s
        # per-scene contract because content-driven chapters vary in length.
        # It is explicit and never applied to short-form scene validation.
        warning_tolerance = max(10.0, target * 0.02)
        failure_tolerance = max(30.0, target * 0.05)
        checks: list[dict[str, Any]] = []
        chapter_rows = []
        for chapter in self.plan.chapters:
            record = self.state.chapters.get(chapter.chapter_id) or {}
            duration = float(record.get("duration_seconds") or 0)
            chapter_delta = duration - chapter.target_duration_seconds
            chapter_rows.append(
                {
                    "chapter_id": chapter.chapter_id,
                    "title": chapter.title,
                    "status": record.get("status"),
                    "target_duration_seconds": chapter.target_duration_seconds,
                    "runtime_target_seconds": record.get(
                        "runtime_target_seconds"
                    ),
                    "measured_duration_seconds": duration,
                    "delta_seconds": round(chapter_delta, 3),
                    "video": record.get("final_video"),
                    "sha256": record.get("sha256"),
                }
            )
            checks.append(
                {
                    "check_id": f"chapter.{chapter.chapter_id}.video",
                    "status": "pass" if record.get("status") == "completed" else "fail",
                    "message": (
                        "Chapter video is complete."
                        if record.get("status") == "completed"
                        else "Chapter video is missing."
                    ),
                }
            )
        if abs(delta) > failure_tolerance:
            total_status = "fail"
        elif abs(delta) > warning_tolerance:
            total_status = "warning"
        else:
            total_status = "pass"
        checks.append(
            {
                "check_id": "duration.total",
                "status": total_status,
                "message": (
                    f"Measured {measured:.3f}s vs requested {target:.3f}s "
                    f"(delta {delta:+.3f}s; warning {warning_tolerance:.1f}s, "
                    f"failure {failure_tolerance:.1f}s)."
                ),
                "target_duration_seconds": target,
                "measured_duration_seconds": measured,
                "delta_seconds": round(delta, 3),
            }
        )
        provenance = self._provenance_summary().get("summary") or {}
        unsupported = int(provenance.get("unsupported") or 0)
        checks.append(
            {
                "check_id": "provenance.unsupported",
                "status": "warning" if unsupported else "pass",
                "message": (
                    f"{unsupported} narration/diagram record(s) are unsupported "
                    "and require human review."
                    if unsupported
                    else "No unsupported provenance records were reported."
                ),
            }
        )
        checks.append(
            {
                "check_id": "media.decode",
                "status": "pass" if assembly.get("decode_ok") else "fail",
                "message": "Full FFmpeg decode completed with no errors.",
            }
        )
        stream_ok = bool(assembly.get("video")) and bool(assembly.get("audio"))
        checks.append(
            {
                "check_id": "media.streams",
                "status": "pass" if stream_ok else "fail",
                "message": (
                    "Video and audio streams are present."
                    if stream_ok
                    else "A required stream is missing."
                ),
            }
        )
        level = assembly.get("audio_level") or {}
        mean_db = level.get("mean_db")
        max_db = level.get("max_db")
        if mean_db is None or max_db is None:
            checks.append(
                {
                    "check_id": "audio.levels",
                    "status": "warning",
                    "message": "Audio levels could not be measured.",
                }
            )
        elif mean_db <= -50:
            checks.append(
                {
                    "check_id": "audio.levels",
                    "status": "fail",
                    "message": f"Audio is effectively silent (mean {mean_db:.1f} dB).",
                }
            )
        elif max_db >= -0.1:
            checks.append(
                {
                    "check_id": "audio.levels",
                    "status": "warning",
                    "message": f"Audio peak is close to clipping ({max_db:.1f} dB).",
                }
            )
        else:
            checks.append(
                {
                    "check_id": "audio.levels",
                    "status": "pass",
                    "message": (
                        f"Audio levels measured (mean {mean_db:.1f} dB, "
                        f"peak {max_db:.1f} dB)."
                    ),
                }
            )
        status = "failed" if any(c["status"] == "fail" for c in checks) else (
            "warning" if any(c["status"] == "warning" for c in checks) else "passed"
        )
        audio_metadata = assembly.get("audio") or {}
        scene_measured = [
            float(scene.get("measured_duration_seconds") or 0)
            for chapter in self.plan.chapters
            for scene in (
                (self.state.chapters.get(chapter.chapter_id) or {}).get("scenes")
                or []
            )
        ]
        chapter_sum = sum(
            float(row.get("measured_duration_seconds") or 0)
            for row in chapter_rows
        )
        report = {
            "schema_version": "1.1",
            "status": status,
            "job_id": self.job_id,
            "lesson_id": self.plan.lesson_id,
            "language": self.plan.language,
            "requested_duration_seconds": target,
            "measured_duration_seconds": measured,
            "actual_audio_duration_seconds": audio_metadata.get(
                "duration_seconds"
            ),
            "narration_duration_seconds": (
                round(sum(scene_measured), 3) if scene_measured else None
            ),
            "delta_seconds": round(delta, 3),
            "warning_tolerance_seconds": warning_tolerance,
            "failure_tolerance_seconds": failure_tolerance,
            "duration_pass": total_status == "pass",
            "scene_count": len(scene_measured) or None,
            "chapter_count": len(self.plan.chapters),
            "transition_seconds": (
                round(max(0.0, measured - chapter_sum), 3)
                if chapter_sum
                else None
            ),
            "chapters": chapter_rows,
            "checks": checks,
            "final_video": str(assembly["path"]),
            "metadata": {
                key: assembly.get(key)
                for key in (
                    "size_bytes",
                    "sha256",
                    "video",
                    "audio",
                    "audio_level",
                    "loudness_normalized",
                )
            },
        }
        _write_json(self.output_dir / LONG_FORM_QUALITY_NAME, report)
        return report

    def _write_manifest(
        self, assembly: Mapping[str, Any], quality: Mapping[str, Any]
    ) -> None:
        manifest = {
            "schema_version": "1.0",
            "kind": "long_form",
            "job_id": self.job_id,
            "lesson_id": self.plan.lesson_id,
            "title": self.plan.title,
            "language": self.plan.language,
            "requested_duration_seconds": self.plan.requested_duration_seconds,
            "measured_duration_seconds": assembly["duration_seconds"],
            "status": self.state.status,
            "quality_status": quality.get("status"),
            "final_video": str(self.final_video_path),
            "chapters": [
                {
                    "chapter_id": chapter.chapter_id,
                    "sequence": chapter.sequence,
                    "title": chapter.title,
                    "page_start": chapter.page_start,
                    "page_end": chapter.page_end,
                    "target_duration_seconds": chapter.target_duration_seconds,
                    **(self.state.chapters.get(chapter.chapter_id) or {}),
                }
                for chapter in self.plan.chapters
            ],
            "provenance": self._provenance_summary(),
            "narration": self._narration_summary(),
            "pronunciation_glossary": str(
                self.output_dir / "pronunciation_glossary.json"
            ),
            "created_at": self.state.created_at,
            "updated_at": self.state.updated_at,
        }
        _write_json(self.output_dir / LONG_FORM_MANIFEST_NAME, manifest)
        # Keep a media-job manifest so the existing web job decorator can show
        # chapter progress and expose the final MP4.
        _write_json(
            self.media_job_dir / "long_form_manifest.json",
            manifest,
        )
        _write_json(
            self.media_job_dir / "job.json",
            {
                "schema_version": "1.0",
                "job_id": self.job_id,
                "status": "completed",
                "stage": "completed",
                "progress_percent": 100,
                "completed_scenes": len(self.plan.chapters),
                "validated_scenes": len(self.plan.chapters),
                "total_scenes": len(self.plan.chapters),
                "scene_ids": [chapter.chapter_id for chapter in self.plan.chapters],
                "failures": [],
                "metadata": {"kind": "long_form"},
            },
        )

    def _narration_summary(self) -> dict[str, Any]:
        characters = 0
        scene_count = 0
        audio_seconds = 0.0
        narrations: list[str] = []
        for chapter in self.plan.chapters:
            job_id = _chapter_job_id(self.job_id, chapter.chapter_id)
            path = self.settings.storage_root / "jobs" / job_id / "scene_set.json"
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            for scene in payload.get("scenes") or []:
                if not isinstance(scene, Mapping):
                    continue
                scene_count += 1
                narration = str(scene.get("narration") or "")
                characters += len(narration)
                if narration:
                    narrations.append(narration)
                video = ((scene.get("media") or {}).get("video") or {})
                try:
                    audio_seconds += float(video.get("duration_seconds") or 0)
                except (TypeError, ValueError):
                    pass
        whiteboard = self.settings.provider.whiteboard
        if self.plan.language == "ar-EG":
            provider_name = whiteboard.narrator
            if provider_name == "auto":
                provider_name = "edge_tts"
            voice = (
                whiteboard.azure_tts_voice_ar
                if provider_name == "azure_speech"
                else whiteboard.edge_tts_voice_ar
            )
            pronunciation = glossary_summary(narrations)
        else:
            provider_name = whiteboard.narrator
            voice = (
                whiteboard.azure_tts_voice_en
                if provider_name == "azure_speech"
                else whiteboard.kokoro_voice
            )
            pronunciation = {"version": "english_only", "terms": []}
        return {
            "provider": provider_name,
            "voice": voice,
            "voice_en": (
                whiteboard.azure_tts_voice_en
                if provider_name == "azure_speech"
                else whiteboard.edge_tts_voice_en
            ),
            "pronunciation_strategy": whiteboard.pronunciation_strategy,
            "pronunciation": pronunciation,
            "piper_model": Path(whiteboard.piper_model_path).name,
            "characters": characters,
            "scenes": scene_count,
            "measured_seconds": round(audio_seconds, 3),
            "estimated_cost_usd": 0.0,
            "note": "Provider usage/cost is recorded per chapter; no hidden charge.",
        }

    def _provenance_summary(self) -> dict[str, Any]:
        totals = {
            "source_supported": 0,
            "derived_explanation": 0,
            "illustrative_example": 0,
            "unsupported": 0,
            "source_id_errors": 0,
        }
        chapters: list[dict[str, Any]] = []
        for chapter in self.plan.chapters:
            record = self.state.chapters.get(chapter.chapter_id) or {}
            path = (
                self.output_dir
                / "chapters"
                / chapter.chapter_id
                / "planning"
                / "provenance.json"
            )
            payload: Mapping[str, Any] = {}
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                payload = {}
            summary = payload.get("summary") or {}
            for key in totals:
                try:
                    totals[key] += int(summary.get(key) or 0)
                except (TypeError, ValueError):
                    pass
            chapters.append(
                {
                    "chapter_id": chapter.chapter_id,
                    "source_excerpt_ids": chapter.source_excerpt_ids,
                    "summary": dict(summary),
                }
            )
        return {"summary": totals, "chapters": chapters}

    def _write_usage(self) -> None:
        history: list[dict[str, Any]] = []
        for chapter in self.plan.chapters:
            record = self.state.chapters.get(chapter.chapter_id) or {}
            for item in record.get("llm_usage") or []:
                if isinstance(item, Mapping):
                    history.append(dict(item))
        if not history:
            history = list(getattr(self.llm_client, "usage_history", []) or [])
        cost = 0.0
        for item in history:
            usage = item.get("usage") or {}
            opencode = usage.get("opencode") or {}
            raw = opencode.get("list_cost") or usage.get("cost") or 0
            if isinstance(raw, (int, float)):
                cost += float(raw)
        _write_json(
            self.output_dir / "llm_usage.json",
            {
                "provider": self.settings.llm.provider,
                "model": self.settings.llm.selected_model,
                "list_cost_usd": round(cost, 8),
                "requests": history,
            },
        )


__all__ = [
    "ChapterRunResult",
    "LongFormError",
    "LongFormOrchestrator",
    "LongFormQuotaExhausted",
    "LongFormState",
    "ManagedPDFChapterRunner",
]
