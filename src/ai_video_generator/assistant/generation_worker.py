"""Detached worker for one persisted video-generation job.

The worker claims exactly one queued job, invokes the existing
``scripts/generate_video.py`` CLI once with the job's single language, streams
the CLI output into a log, persists stage/heartbeat changes, and registers the
resulting video through the existing LegacyCatalog. It never calls the provider
itself and never launches a second language.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable

from ..core.settings import Settings
from .config import AssistantConfig
from .documents import LegacyCatalog
from .generation import resolve_generation_source
from .indexer import DocumentIndexer
from .models import GenerationJobRecord, VideoRecord
from .repository import AssistantRepository

CommandRunner = Callable[
    [list[str], Path, dict[str, str], Callable[[str], None]], int
]
CatalogFactory = Callable[[], tuple[LegacyCatalog, Callable[[], None] | None]]

_STAGE_LINE = re.compile(r"\[4/6\] Scene\s+(\d+)/(\d+)", re.IGNORECASE)
_SECRET_PATTERN = re.compile(
    r"(?i)\b(api[_-]?key|authorization|bearer|token)\b\s*[:=]\s*\S+"
)
_WINDOWS_PATH_PATTERN = re.compile(r"[A-Za-z]:\\[^\s\"']+")


_RESUME_SCENE_LINE = re.compile(
    r"\[(\d+)/(\d+)\]\s+Generating\s+(scene-\d+)", re.IGNORECASE
)


def _stage_for_line(line: str) -> tuple[str, str] | None:
    resume_scene = _RESUME_SCENE_LINE.search(line)
    if resume_scene:
        return (
            "generating_scenes",
            f"Generating scene {resume_scene.group(1)} of {resume_scene.group(2)}",
        )
    scene = _STAGE_LINE.search(line)
    if scene:
        return (
            "generating_scenes",
            f"Generating scene {scene.group(1)} of {scene.group(2)}",
        )
    if "[resume] Reusing checkpoint" in line:
        return (
            "restoring_checkpoints",
            "Restoring completed scene checkpoints",
        )
    if "[1/6]" in line:
        return ("ingesting", "Reading and embedding the source document")
    if "[2/6]" in line:
        return ("personalizing", "Personalizing the lesson")
    if "[3/6]" in line:
        return ("planning", "Planning the lesson")
    if "[5/6]" in line:
        return ("narration", "Creating synchronized narration")
    if "[6/6]" in line:
        return ("rendering", "Rendering the video")
    if "[render]" in line:
        return ("rendering", "Rendering the video")
    if "Checking final MP4" in line or "[validate]" in line:
        return ("validating", "Validating the generated MP4")
    if "visual quality review" in line or "[qa]" in line:
        return ("visual_qa", "Reviewing the rendered frames")
    if line.strip() == "SUCCESS":
        return ("finalizing", "Registering the generated video")
    return None


def _safe_error(value: str) -> str:
    text = _SECRET_PATTERN.sub(r"\1=<redacted>", value)
    text = _WINDOWS_PATH_PATTERN.sub("<path>", text)
    text = " ".join(text.replace("\x00", " ").split())
    if not text:
        text = "Video generation failed. Check the server log for details."
    return text[:700]


def _same_generation_language(left: str, right: str) -> bool:
    left_language = left.lower().split("-", 1)[0]
    right_language = right.lower().split("-", 1)[0]
    return left_language == right_language


class GenerationWorker:
    def __init__(
        self,
        settings: Settings,
        config: AssistantConfig,
        repository: AssistantRepository,
        *,
        command_runner: CommandRunner | None = None,
        catalog_factory: CatalogFactory | None = None,
    ) -> None:
        self._settings = settings
        self._config = config
        self._repository = repository
        self._uses_default_runner = command_runner is None
        self._command_runner = command_runner or self._run_command
        self._catalog_factory = catalog_factory

    # ------------------------------------------------------------------
    # Entry point
    # ------------------------------------------------------------------
    def run(self, job_id: str) -> int:
        job = self._repository.get_generation_job(job_id)
        if job is None:
            print(f"Generation job not found: {job_id}", file=sys.stderr, flush=True)
            return 2
        if job.status != "queued":
            print(
                f"Generation job {job_id} is already {job.status}; nothing to do.",
                file=sys.stderr,
                flush=True,
            )
            return 0
        if not self._repository.claim_generation_job(job_id, os.getpid()):
            print(
                f"Generation job {job_id} was claimed by another worker.",
                file=sys.stderr,
                flush=True,
            )
            return 0

        log_path = Path(job.log_path)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log = log_path.open("a", encoding="utf-8")
        tail: list[str] = []
        last_stage: tuple[str, str] | None = None
        stop_heartbeat = threading.Event()

        def heartbeat() -> None:
            while not stop_heartbeat.wait(3.0):
                try:
                    self._repository.touch_generation_job(job_id)
                except Exception:  # noqa: BLE001 - heartbeat must not kill the job
                    continue

        def log_line(line: str) -> None:
            nonlocal last_stage
            text = line.rstrip("\r\n")
            if not text:
                return
            log.write(text + "\n")
            log.flush()
            tail.append(text)
            if len(tail) > 80:
                tail.pop(0)
            update = _stage_for_line(text)
            if update is None or update == last_stage:
                return
            last_stage = update
            try:
                self._repository.update_generation_job_progress(
                    job_id,
                    stage=update[0],
                    stage_message=update[1],
                )
            except Exception:  # noqa: BLE001 - log/heartbeat remain authoritative
                pass

        heartbeat_thread = threading.Thread(
            target=heartbeat, name=f"generation-heartbeat-{job_id}", daemon=True
        )
        heartbeat_thread.start()
        log_line(
            f"[worker] Claimed {job_id} for document {job.document_id} "
            f"in language {job.language}; pid={os.getpid()}"
        )
        log_line(
            "[worker] Personalization: "
            f"audience={job.audience_level}, style={job.teaching_style}, "
            f"custom_guidance={'provided' if job.custom_guidance else 'none'}"
        )

        try:
            document = self._repository.get_document(job.document_id)
            if document is None:
                raise RuntimeError("The source document no longer exists.")
            source = resolve_generation_source(self._settings, document)
            lesson_dir = (self._settings.generated_dir / job.lesson_id).resolve()
            if job.output_filename != f"{job.lesson_id}.mp4":
                raise RuntimeError("The persisted output name is inconsistent.")
            generated_root = self._settings.generated_dir.resolve()
            video_path = (generated_root / job.output_filename).resolve()
            if (
                not lesson_dir.is_relative_to(generated_root)
                or not video_path.is_relative_to(generated_root)
            ):
                raise RuntimeError("The generated output path is invalid.")
            resume_existing = lesson_dir.is_dir()
            if video_path.exists():
                raise RuntimeError(
                    "The final video already exists; refusing to overwrite it."
                )
            if resume_existing and not (lesson_dir / "lesson_plan.json").is_file():
                raise RuntimeError(
                    "An existing lesson directory has no reusable lesson plan."
                )

            generation_script = self._settings.project_root / "scripts" / "generate_video.py"
            resume_script = self._settings.project_root / "scripts" / "resume_generation.py"
            if resume_existing:
                if self._uses_default_runner and not resume_script.is_file():
                    raise RuntimeError("The resume generation entry point is missing.")
                command = [
                    sys.executable,
                    str(resume_script),
                    "--input",
                    str(source),
                    "--lesson-dir",
                    str(lesson_dir),
                    "--filename",
                    job.output_filename,
                    "--language",
                    job.language,
                    "--width",
                    str(self._settings.video_width),
                    "--height",
                    str(self._settings.video_height),
                    "--fps",
                    str(self._settings.video_fps),
                    "--expected-source-sha256",
                    document.content_sha256,
                    "--generation-job-id",
                    job.job_id,
                ]
                log_line(
                    "[worker] Resuming the existing checkpoint directory with "
                    "the hardened resume CLI."
                )
            else:
                # Internal test hook: production leaves this unset and uses the
                # real pipeline CLI. It is never accepted from an HTTP request.
                cli_script = Path(
                    os.environ.get(
                        "GENERATION_CLI_SCRIPT",
                        str(generation_script),
                    )
                ).resolve()
                if self._uses_default_runner and not cli_script.is_file():
                    raise RuntimeError("The generation CLI entry point is missing.")
                command = [
                    sys.executable,
                    str(cli_script),
                    "--input",
                    str(source),
                    "--output-dir",
                    str(generated_root),
                    "--lesson-id",
                    job.lesson_id,
                    "--filename",
                    job.output_filename,
                    "--mode",
                    "full",
                    "--language",
                    job.language,
                    "--audience",
                    job.audience_level,
                    "--style",
                    job.teaching_style,
                    "--custom-guidance",
                    job.custom_guidance,
                ]
            display_command = list(command)
            if "--custom-guidance" in display_command:
                guidance_index = display_command.index("--custom-guidance") + 1
                if guidance_index < len(display_command):
                    display_command[guidance_index] = (
                        "<provided>" if display_command[guidance_index] else "<none>"
                    )
            log_line(
                "[worker] Existing generation CLI: " + " ".join(display_command)
            )
            environment = os.environ.copy()
            source_root = str(self._settings.project_root / "src")
            existing = environment.get("PYTHONPATH", "")
            environment["PYTHONPATH"] = (
                source_root
                if not existing
                else f"{source_root}{os.pathsep}{existing}"
            )
            # The pipeline prints Arabic scene titles and errors. Force UTF-8
            # for the child even when the parent console is not UTF-8.
            environment["PYTHONIOENCODING"] = "utf-8"
            environment["PYTHONUTF8"] = "1"
            self._repository.update_generation_job_progress(
                job_id,
                stage="starting",
                stage_message="Starting the video generator",
            )
            returncode = self._command_runner(
                command, self._settings.project_root, environment, log_line
            )
            if returncode != 0:
                raise RuntimeError(self._failure_detail(lesson_dir, tail))

            media_path, video = self._validate_and_register(
                job=job,
                document_id=document.document_id,
                content_sha256=document.content_sha256,
                lesson_dir=lesson_dir,
                video_path=video_path,
                log_line=log_line,
            )
            if not self._repository.complete_generation_job(
                job_id, video.video_id
            ):
                raise RuntimeError(
                    "The job stopped being active before it could be completed."
                )
            log_line(
                f"[worker] SUCCESS video_id={video.video_id} media={media_path.name}"
            )
            return 0
        except Exception as exc:  # noqa: BLE001 - persist every failure safely
            message = _safe_error(str(exc))
            self._repository.fail_generation_job(job_id, message)
            log_line(f"[worker] FAILED {message}")
            return 1
        finally:
            stop_heartbeat.set()
            heartbeat_thread.join(timeout=3)
            log.close()

    # ------------------------------------------------------------------
    # Output verification and registration
    # ------------------------------------------------------------------
    def _validate_and_register(
        self,
        *,
        job: GenerationJobRecord,
        document_id: str,
        content_sha256: str,
        lesson_dir: Path,
        video_path: Path,
        log_line: Callable[[str], None],
    ) -> tuple[Path, VideoRecord]:
        metadata_path = lesson_dir / "run_metadata.json"
        if not metadata_path.is_file():
            raise RuntimeError("The generator did not write run_metadata.json.")
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError("The generator metadata could not be read.") from exc
        if metadata.get("status") != "success":
            raise RuntimeError("The generator did not report a successful run.")
        input_metadata = metadata.get("input") or {}
        if content_sha256 and input_metadata.get("sha256") != content_sha256:
            raise RuntimeError(
                "The generated lesson does not match the uploaded document."
            )
        lesson_metadata = metadata.get("lesson") or {}
        output_language = str(
            metadata.get("language")
            or lesson_metadata.get("language")
            or ""
        )
        if not _same_generation_language(output_language, job.language):
            raise RuntimeError(
                "The generated lesson language does not match the selected language."
            )
        validation = metadata.get("validation") or {}
        if validation.get("valid") is False:
            raise RuntimeError("The generated MP4 failed technical validation.")
        recorded_path = (metadata.get("video") or {}).get("path")
        if recorded_path and Path(str(recorded_path)).resolve() != video_path:
            raise RuntimeError("The generated video path does not match the job.")
        if not video_path.is_file() or video_path.stat().st_size <= 0:
            raise RuntimeError("The generated MP4 file is missing or empty.")

        log_line("[worker] Registering generated video metadata")
        catalog, close_catalog = self._build_catalog()
        try:
            catalog.register_lesson(metadata_path)
        finally:
            if close_catalog is not None:
                close_catalog()
        videos = self._repository.list_videos(document_id)
        video = next(
            (
                candidate
                for candidate in videos
                if candidate.stored_path == job.output_filename
            ),
            None,
        )
        if video is None:
            raise RuntimeError(
                "The generated video could not be registered for this document."
            )
        if not _same_generation_language(video.language, job.language):
            raise RuntimeError(
                "The registered video language does not match the selected language."
            )
        generated_root = self._settings.generated_dir.resolve()
        media_path = (generated_root / video.stored_path).resolve()
        if (
            not media_path.is_relative_to(generated_root)
            or not media_path.is_file()
            or media_path != video_path
        ):
            raise RuntimeError("The registered video media is not available.")
        if not video.available:
            raise RuntimeError("The registered video is marked unavailable.")
        return media_path, video

    def _build_catalog(self) -> tuple[LegacyCatalog, Callable[[], None] | None]:
        if self._catalog_factory is not None:
            return self._catalog_factory()
        from ..integrations.llm_provider import OpenCodeGoClient
        from ..rag.embeddings import EmbeddingService

        client = OpenCodeGoClient(self._settings)
        try:
            indexer = DocumentIndexer(
                self._settings,
                self._config,
                self._repository,
                EmbeddingService(client),
            )
            catalog = LegacyCatalog(self._settings, self._repository, indexer)
        except Exception:
            client.close()
            raise
        return catalog, client.close

    # ------------------------------------------------------------------
    # Failure details and subprocess execution
    # ------------------------------------------------------------------
    @staticmethod
    def _failure_detail(lesson_dir: Path, tail: list[str]) -> str:
        error_path = lesson_dir / "error.json"
        if error_path.is_file():
            try:
                payload = json.loads(error_path.read_text(encoding="utf-8"))
                message = str(payload.get("message") or "").strip()
                error_type = str(payload.get("type") or "").strip()
                if message:
                    return f"{error_type}: {message}" if error_type else message
            except (OSError, json.JSONDecodeError):
                pass
        if tail:
            return "\n".join(tail[-15:])
        return "The generation process failed without an error message."

    @staticmethod
    def _run_command(
        command: list[str],
        cwd: Path,
        environment: dict[str, str],
        on_line: Callable[[str], None],
    ) -> int:
        process = subprocess.Popen(
            command,
            cwd=str(cwd),
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        try:
            assert process.stdout is not None
            for line in process.stdout:
                on_line(line)
            return process.wait()
        except Exception:
            process.kill()
            process.wait(timeout=30)
            raise


__all__ = ["GenerationWorker"]
