"""Persistent web-job orchestration around the existing pipeline CLIs.

Responsibility: create, launch, watch, list, and resume real generation jobs for
the HTTP API without duplicating engine logic.
Workflow: API -> persisted web-job manifest -> subprocess CLI -> existing job
artifacts -> API status responses.
Inputs: uploaded PDF path or cached demo configuration, generation options.
Outputs: safe web-job manifests plus subprocess logs.
Interacts with: FastAPI app, run_pdf_to_video.py, run_lesson_pipeline.py,
resume_job.py, job.json, scene_set.json, and quality reports.

The subprocess boundary keeps long-running work out of request handlers while
reusing the fully tested CLI paths. No browser-provided filenames or paths are
executed directly.
"""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Protocol

from ..agents.planning.content_duration import (
    decide_duration,
    estimate_content_duration,
)
from ..core.languages import UnsupportedLanguageError, normalize_language
from ..core.settings import AppSettings
from ..ingestion.page_extractor import parse_page_ranges
from ..ingestion.pdf_parser import PdfParseError
from ..ingestion.document_loader import load_pdf_document
from ..ingestion.ocr import detect_ocr_backend
from ..ingestion.figure_usage import (
    FIGURE_LAYOUT_VALUES,
    FIGURE_USAGE_VALUES,
    FigureDecisionError,
    FigureUsageDecision,
)

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


class WebJobError(ValueError):
    pass


class WebJobNotFound(WebJobError):
    """Resource is missing or belongs to another user; never leak which."""


class ProcessLike(Protocol):
    pid: int
    returncode: int | None

    def wait(self, timeout: float | None = None) -> int:
        ...


Launcher = Callable[[list[str], Path], ProcessLike]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class WebJobManager:
    def __init__(
        self,
        settings: AppSettings,
        *,
        repo_root: Path | None = None,
        launcher: Launcher | None = None,
        demo_available: bool | None = None,
        max_concurrent_jobs: int = 1,
    ) -> None:
        self.settings = settings
        self.repo_root = (repo_root or _REPO_ROOT).resolve()
        self.root = (settings.storage_root / "web").resolve()
        self.jobs_dir = self.root / "jobs"
        self.logs_dir = self.root / "logs"
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self._launcher = launcher or self._default_launcher
        self._processes: dict[str, ProcessLike] = {}
        self._max_concurrent_jobs = max(1, int(max_concurrent_jobs))
        self._lock = threading.RLock()
        self.demo_available = (
            (self.repo_root / "examples" / "demo_lesson" / "lesson_plan.json").is_file()
            and (self.repo_root / "examples" / "demo_lesson" / "planning").is_dir()
            if demo_available is None
            else demo_available
        )
        self._recover_interrupted()
        self._dispatch()

    # ------------------------------------------------------------------ public

    def config(self) -> dict[str, Any]:
        ocr = detect_ocr_backend()
        return {
            "demo_available": self.demo_available,
            "max_upload_bytes": 25 * 1024 * 1024,
            "max_scenes": 8,
            "default_duration_seconds": None,
            "default_duration_mode": "auto",
            "duration_options": [30, 60, 300, 600, 1800],
            "long_form_threshold_seconds": 300,
            "languages": ["en", "ar-EG"],
            "levels": ["beginner", "intermediate", "advanced"],
            "ocr_available": ocr.available,
            "ocr_languages": list(ocr.languages),
            "ocr_reason": ocr.reason,
            "max_concurrent_jobs": self._max_concurrent_jobs,
            "provider": self.settings.provider.id,
            "llm_provider": self.settings.llm.provider,
            "llm_model": self.settings.llm.selected_model,
        }

    @staticmethod
    def _record_owner(record: dict[str, Any]) -> str:
        return str(record.get("owner_id") or "local")

    def list_jobs(self, owner_id: str | None = None) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        for path in sorted(
            self.jobs_dir.glob("*.json"),
            key=lambda item: item.stat().st_mtime,
            reverse=True,
        ):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if owner_id is not None and self._record_owner(record) != owner_id:
                continue
            records.append(self._decorate(record))
        return records

    def _owned_record(self, web_job_id: str, owner_id: str | None) -> dict[str, Any]:
        self._safe_id(web_job_id, "web_job_id")
        record = self._read_record(web_job_id)
        if owner_id is not None and self._record_owner(record) != owner_id:
            raise WebJobNotFound("job not found")
        return record

    def get_job(self, web_job_id: str, owner_id: str | None = None) -> dict[str, Any]:
        record = self._owned_record(web_job_id, owner_id)
        return self._decorate(record)

    def get_log(self, web_job_id: str, *, tail: int = 200, owner_id: str | None = None) -> str:
        self.get_job(web_job_id, owner_id=owner_id)
        path = self.logs_dir / f"{web_job_id}.log"
        if not path.is_file():
            return ""
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return ""
        return self.public_text("\n".join(lines[-max(1, min(tail, 1000)):]))

    def cancel_job(self, web_job_id: str, owner_id: str | None = None) -> dict[str, Any]:
        self._safe_id(web_job_id, "web_job_id")
        with self._lock:
            record = self._owned_record(web_job_id, owner_id)
            status = record.get("status")
            if status in {"completed", "failed", "cancelled", "interrupted"}:
                raise WebJobError("job is not actively cancellable")
            if status == "queued":
                record.update(
                    status="cancelled",
                    stage="cancelled",
                    error=None,
                    cancel_requested=True,
                    updated_at=_utc_now(),
                )
                record.pop("command", None)
                self._write_record(record)
                return self._decorate(record)
            process = self._processes.get(web_job_id)
            if process is None:
                raise WebJobError("active process is not owned by this server")
            record.update(
                status="running",
                stage="cancelling",
                cancel_requested=True,
                updated_at=_utc_now(),
            )
            self._write_record(record)
            try:
                pid = int(process.pid)
                if Path(f"/proc/{pid}").is_dir() and hasattr(os, "killpg"):
                    os.killpg(os.getpgid(pid), signal.SIGTERM)
                elif hasattr(process, "terminate"):
                    process.terminate()  # type: ignore[attr-defined]
            except (OSError, ProcessLookupError) as exc:
                raise WebJobError(f"cancellation signal failed: {exc}") from exc
            return self._decorate(record)

    def create_pdf_job(
        self,
        *,
        upload_id: str,
        pdf_path: Path,
        page_ranges: str,
        title: str | None,
        duration: float | None,
        max_scenes: int,
        language: str,
        level: str,
        ocr_language: str | None = None,
        rebuild: bool = False,
        owner_id: str = "local",
        figure_decisions_path: Path | None = None,
    ) -> dict[str, Any]:
        self._safe_id(upload_id, "upload_id")
        self.upload_path(upload_id, owner_id=owner_id)
        if not pdf_path.is_file():
            raise WebJobError("uploaded PDF is no longer available")
        ranges = parse_page_ranges(page_ranges)
        if not ranges:
            raise WebJobError("select at least one page")
        try:
            document = load_pdf_document(pdf_path)
        except PdfParseError as exc:
            raise WebJobError(f"PDF could not be read: {exc}") from exc
        for page_range in ranges:
            if page_range.end_page > document.page_count:
                raise WebJobError(
                    f"page range {page_range.label} exceeds the PDF page count "
                    f"{document.page_count}"
                )
        selected_text = "\n".join(
            document.page_by_number(page_number).text
            for page_range in ranges
            for page_number in range(
                page_range.start_page, page_range.end_page + 1
            )
        )
        try:
            duration_estimate = estimate_content_duration(
                selected_text,
                page_count=len(
                    {
                        page_number
                        for page_range in ranges
                        for page_number in range(
                            page_range.start_page, page_range.end_page + 1
                        )
                    }
                ),
                language=language,
                level=level,
            )
        except ValueError as exc:
            raise WebJobError(str(exc)) from exc
        duration_decision = decide_duration(duration_estimate, duration)
        target_duration = float(duration_decision.target_seconds)
        if not 5 <= target_duration <= 14400:
            raise WebJobError(
                "estimated duration must be between 5 and 14400 seconds"
            )
        if not 1 <= int(max_scenes) <= 8:
            raise WebJobError("max_scenes must be between 1 and 8")
        if level not in {"beginner", "intermediate", "advanced"}:
            raise WebJobError("invalid audience level")
        try:
            language = normalize_language(language)
        except UnsupportedLanguageError as exc:
            raise WebJobError(str(exc)) from exc
        fingerprint = self._fingerprint(
            {
                "kind": "pdf",
                "upload_id": upload_id,
                "pages": page_ranges,
                "title": (title or "").strip(),
                "duration": target_duration,
                "duration_mode": duration_decision.mode,
                "duration_preference_seconds": duration_decision.preference_seconds,
                "estimated_duration_seconds": duration_estimate.estimated_duration_seconds,
                "max_scenes": int(max_scenes),
                "language": language,
                "level": level,
                "ocr_language": ocr_language,
            }
        )
        with self._lock:
            for record in self.list_jobs(owner_id=owner_id):
                if (
                    record.get("status") in {"queued", "running"}
                    and record.get("fingerprint") == fingerprint
                ):
                    return record
            web_job_id = self._new_web_job_id(title or "pdf-lesson")
            media_job_id = f"web-{web_job_id}"[:64]
            workflow_dir = self.settings.storage_root / "pdf_runs" / web_job_id
            long_form = target_duration >= 300
            if long_form:
                command = [
                    sys.executable,
                    str(self.repo_root / "scripts" / "run_long_form_video.py"),
                    "--pdf",
                    str(pdf_path),
                    "--pages",
                    page_ranges,
                    "--duration",
                    str(target_duration),
                    "--language",
                    language,
                    "--job-id",
                    media_job_id,
                    "--output-dir",
                    str(workflow_dir),
                    "--width",
                    "640",
                    "--height",
                    "360",
                    "--fps",
                    "12",
                    "--plain-logs",
                ]
                if title and title.strip():
                    command.extend(["--title", title.strip()[:500]])
                if rebuild:
                    command.append("--force-rebuild")
            else:
                command = [
                    sys.executable,
                    str(self.repo_root / "scripts" / "run_pdf_to_video.py"),
                    "--pdf",
                    str(pdf_path),
                    "--pages",
                    page_ranges,
                    "--duration",
                    str(target_duration),
                    "--max-scenes",
                    str(int(max_scenes)),
                    "--language",
                    language,
                    "--level",
                    level,
                    "--job-id",
                    media_job_id,
                    "--output-dir",
                    str(workflow_dir),
                    "--width",
                    "640",
                    "--height",
                    "360",
                    "--fps",
                    "12",
                    "--plain-logs",
                    "--owner-id",
                    owner_id,
                ]
                if title and title.strip():
                    command.extend(["--title", title.strip()[:500]])
                if ocr_language:
                    command.extend(["--ocr-language", ocr_language])
                if rebuild:
                    command.append("--force-rebuild")
            if figure_decisions_path is not None and figure_decisions_path.is_file():
                target = workflow_dir / "figures" / "figure_decisions.json"
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(figure_decisions_path.read_bytes())
                command.extend(["--figure-decisions", str(target)])
            record = {
                "schema_version": "1.0",
                "web_job_id": web_job_id,
                "kind": "long_form" if long_form else "pdf",
                "owner_id": owner_id,
                "title": (title or pdf_path.stem).strip()[:500] or "PDF lesson",
                "status": "queued",
                "stage": "queued",
                "progress_percent": 0,
                "created_at": _utc_now(),
                "updated_at": _utc_now(),
                "fingerprint": fingerprint,
                "config": {
                    "upload_id": upload_id,
                    "pages": page_ranges,
                    "duration": target_duration,
                    "duration_mode": duration_decision.mode,
                    "duration_preference_seconds": duration_decision.preference_seconds,
                    "estimated_duration_seconds": duration_estimate.estimated_duration_seconds,
                    "duration_estimate": duration_estimate.to_dict(),
                    "duration_explanation": duration_decision.reason,
                    "max_scenes": int(max_scenes),
                    "language": language,
                    "level": level,
                    "title": (title or "").strip(),
                    "ocr_language": ocr_language,
                    "long_form": long_form,
                },
                "source": {"filename": pdf_path.name, "page_ranges": page_ranges},
                "media_job_id": media_job_id,
                "workflow_dir": str(workflow_dir),
                "log_file": str(self.logs_dir / f"{web_job_id}.log"),
                "exit_code": None,
                "error": None,
            }
            record["command"] = command
            self._write_record(record)
            self._dispatch()
            return self.get_job(web_job_id)

    def create_demo_job(self, owner_id: str = "local") -> dict[str, Any]:
        if not self.demo_available:
            raise WebJobError("cached demo lesson is not available")
        web_job_id = self._new_web_job_id("demo-fractions")
        media_job_id = f"web-{web_job_id}"[:64]
        command = [
            sys.executable,
            str(self.repo_root / "scripts" / "run_lesson_pipeline.py"),
            "--lesson-plan",
            str(self.repo_root / "examples" / "demo_lesson" / "lesson_plan.json"),
            "--planning-dir",
            str(self.repo_root / "examples" / "demo_lesson" / "planning"),
            "--job-id",
            media_job_id,
            "--width",
            "640",
            "--height",
            "360",
            "--fps",
            "12",
            "--plain-logs",
            "--owner-id",
            owner_id,
        ]
        record = {
            "schema_version": "1.0",
            "web_job_id": web_job_id,
            "kind": "demo",
            "owner_id": owner_id,
            "title": "Fractions: A Cached Demo Lesson",
            "status": "queued",
            "stage": "queued",
            "progress_percent": 0,
            "created_at": _utc_now(),
            "updated_at": _utc_now(),
            "fingerprint": "demo-fractions",
            "config": {
                "demo": True,
                "duration": 30,
                "max_scenes": 2,
                "language": "en",
                "level": "beginner",
            },
            "source": {"filename": "Built-in cached demonstration", "page_ranges": "1-2"},
            "media_job_id": media_job_id,
            "workflow_dir": None,
            "log_file": str(self.logs_dir / f"{web_job_id}.log"),
            "exit_code": None,
            "error": None,
        }
        record["command"] = command
        self._write_record(record)
        self._dispatch()
        return self.get_job(web_job_id)

    def resume_job(self, web_job_id: str, owner_id: str | None = None) -> dict[str, Any]:
        record = self._owned_record(web_job_id, owner_id)
        if record.get("status") == "completed":
            return self._decorate(record)
        media_job_id = record.get("media_job_id")
        if not media_job_id:
            raise WebJobError("job has no media job id")
        media_dir = self.settings.storage_root / "jobs" / media_job_id
        if (media_dir / "job.json").is_file():
            command = [
                sys.executable,
                str(self.repo_root / "scripts" / "resume_job.py"),
                "--job-id",
                media_job_id,
                "--plain-logs",
            ]
        elif record.get("kind") in {"pdf", "long_form"}:
            command = self._pdf_command(
                record,
                rebuild=False,
                reuse_planning=bool(record.get("workflow_dir")),
            )
        else:
            raise WebJobError("job cannot be resumed because artifacts are missing")
        record.update(
            status="queued",
            stage="queued",
            error=None,
            cancel_requested=False,
            command=command,
            updated_at=_utc_now(),
        )
        self._write_record(record)
        self._dispatch()
        return self._decorate(record)

    def rebuild_job(self, web_job_id: str, owner_id: str | None = None) -> dict[str, Any]:
        record = self._owned_record(web_job_id, owner_id)
        if record.get("kind") == "demo":
            return self.create_demo_job(owner_id=self._record_owner(record))
        config = record.get("config") or {}
        source = record.get("source") or {}
        upload_id = config.get("upload_id")
        filename = source.get("filename")
        if not upload_id or not filename:
            raise WebJobError("original upload metadata is unavailable")
        pdf_path = self.settings.storage_root / "uploads" / "web" / f"{upload_id}.pdf"
        decisions_path = self.figure_decisions_path(
            web_job_id, owner_id=self._record_owner(record)
        )
        return self.create_pdf_job(
            upload_id=upload_id,
            pdf_path=pdf_path,
            page_ranges=str(config.get("pages") or "1"),
            title=str(config.get("title") or record.get("title") or ""),
            duration=(
                float(config["duration_preference_seconds"])
                if config.get("duration_preference_seconds") is not None
                else None
            ),
            max_scenes=int(config.get("max_scenes") or 2),
            language=str(config.get("language") or "en"),
            level=str(config.get("level") or "beginner"),
            ocr_language=config.get("ocr_language"),
            rebuild=True,
            owner_id=self._record_owner(record),
            figure_decisions_path=decisions_path,
        )

    # ------------------------------------------------------------------ uploads

    def save_upload(self, filename: str, data: bytes, owner_id: str = "local") -> dict[str, Any]:
        if len(data) <= 0:
            raise WebJobError("uploaded file is empty")
        if len(data) > 25 * 1024 * 1024:
            raise WebJobError("PDF exceeds the 25 MB upload limit")
        if not data.startswith(b"%PDF-"):
            raise WebJobError("uploaded file is not a PDF")
        upload_id = uuid.uuid4().hex
        directory = self.settings.storage_root / "uploads" / "web"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{upload_id}.pdf"
        temporary = directory / f".{upload_id}.tmp"
        temporary.write_bytes(data)
        os.replace(temporary, path)
        sidecar = directory / f"{upload_id}.json"
        sidecar.write_text(
            json.dumps(
                {
                    "schema_version": "1.0",
                    "upload_id": upload_id,
                    "owner_id": owner_id,
                    "filename": Path(filename or "document.pdf").name,
                    "created_at": _utc_now(),
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
        try:
            document = load_pdf_document(path)
        except PdfParseError as exc:
            path.unlink(missing_ok=True)
            raise WebJobError(f"PDF could not be read: {exc}") from exc
        return {
            "upload_id": upload_id,
            "filename": Path(filename or "document.pdf").name,
            "page_count": document.page_count,
            "warnings": list(document.warnings),
            "pages": [
                {
                    "page_number": page.page_number,
                    "char_count": page.char_count,
                    "empty": page.is_empty,
                    "preview": " ".join(page.text.split())[:180],
                }
                for page in document.pages
            ],
        }

    def upload_path(self, upload_id: str, owner_id: str | None = None) -> Path:
        self._safe_id(upload_id, "upload_id")
        directory = self.settings.storage_root / "uploads" / "web"
        sidecar = directory / f"{upload_id}.json"
        if owner_id is not None:
            try:
                metadata = json.loads(sidecar.read_text(encoding="utf-8"))
            except Exception:
                metadata = {"owner_id": "local"}
            if str(metadata.get("owner_id") or "local") != owner_id:
                raise WebJobNotFound("upload not found")
        path = (directory / f"{upload_id}.pdf").resolve()
        self._safe_under(path, self.settings.storage_root / "uploads" / "web")
        if not path.is_file():
            raise WebJobError("uploaded PDF was not found")
        return path

    # ------------------------------------------------------------------ video

    def figure_path(self, web_job_id: str, figure_id: str, owner_id: str | None = None) -> Path:
        self._safe_id(web_job_id, "web_job_id")
        if not re.fullmatch(r"fig-p[0-9]+-[0-9]+", figure_id):
            raise WebJobError("invalid figure id")
        record = self._owned_record(web_job_id, owner_id)
        workflow_dir = record.get("workflow_dir")
        if not workflow_dir:
            raise WebJobError("job has no figure artifacts")
        root = (Path(workflow_dir) / "figures").resolve()
        manifest_path = root / "figures.json"
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise WebJobError("figure manifest is unavailable") from exc
        for entry in manifest.get("figures") or []:
            if entry.get("figure_id") == figure_id:
                candidate = (root / str(entry.get("path") or "")).resolve()
                self._safe_under(candidate, root)
                if candidate.is_file():
                    return candidate
        raise WebJobError("figure not found")

    def _figures(self, record: dict[str, Any], web_job_id: str) -> list[dict[str, Any]]:
        workflow_dir = record.get("workflow_dir")
        if not workflow_dir:
            return []
        root = (Path(workflow_dir) / "figures").resolve()
        try:
            manifest = json.loads((root / "figures.json").read_text(encoding="utf-8"))
        except Exception:
            return []
        associations: dict[str, dict[str, Any]] = {}
        try:
            payload = json.loads(
                (root / "figure_associations.json").read_text(encoding="utf-8")
            )
            associations = {
                str(item.get("figure_id")): item
                for item in payload.get("associations") or []
            }
        except Exception:
            pass
        decisions: dict[str, dict[str, Any]] = {}
        try:
            payload = json.loads(
                (root / "figure_decisions.json").read_text(encoding="utf-8")
            )
            decisions = {
                str(item.get("figure_id")): item
                for item in payload.get("decisions") or []
                if isinstance(item, dict)
            }
        except Exception:
            pass
        figures = []
        for entry in manifest.get("figures") or []:
            figure_id = str(entry.get("figure_id") or "")
            metadata = associations.get(figure_id, {})
            decision = decisions.get(figure_id) or metadata.get("decision") or {}
            figures.append(
                {
                    "figure_id": figure_id,
                    "page_number": entry.get("page_number"),
                    "width": entry.get("width"),
                    "height": entry.get("height"),
                    "sha256": entry.get("sha256"),
                    "status": metadata.get("status", "unmapped"),
                    "caption": metadata.get("caption"),
                    "section_title": metadata.get("section_title"),
                    "scene_ids": metadata.get("scene_ids") or [],
                    "evidence": metadata.get("evidence") or [],
                    "source_excerpt": metadata.get("source_excerpt"),
                    "recommended_use": metadata.get("recommended_use", "ignore"),
                    "usage": decision.get("usage"),
                    "layout": decision.get("layout"),
                    "reviewed": bool(decision.get("reviewed")),
                    "decision_reason": decision.get("reason"),
                    "decision_scene_id": decision.get("scene_id"),
                    "highlight_box": decision.get("highlight_box"),
                    "image_url": f"/api/jobs/{web_job_id}/figures/{figure_id}",
                }
            )
        return figures

    def figure_decisions_path(self, web_job_id: str, owner_id: str | None = None) -> Path | None:
        record = self._owned_record(web_job_id, owner_id)
        workflow_dir = record.get("workflow_dir")
        if not workflow_dir:
            return None
        path = Path(workflow_dir) / "figures" / "figure_decisions.json"
        return path if path.is_file() else None

    def update_figure_decision(
        self,
        web_job_id: str,
        figure_id: str,
        *,
        usage: str,
        layout: str = "auto",
        reviewed: bool = False,
        reason: str = "",
        scene_id: str | None = None,
        highlight_box: tuple[float, float, float, float] | list[float] | None = None,
        owner_id: str | None = None,
    ) -> dict[str, Any]:
        """Persist one review decision for a future rebuild.

        Active jobs are rejected so a decision cannot race with a render that
        already read the decision file.
        """
        with self._lock:
            record = self._owned_record(web_job_id, owner_id)
            if record.get("status") in {"queued", "starting", "running", "cancelling"}:
                raise WebJobError(
                    "figure decisions can be changed after the active job stops"
                )
            workflow_dir = record.get("workflow_dir")
            if not workflow_dir:
                raise WebJobError("job has no PDF figure review artifacts")
            figures_dir = (Path(workflow_dir) / "figures").resolve()
            associations_path = figures_dir / "figure_associations.json"
            decisions_path = figures_dir / "figure_decisions.json"
            try:
                associations_payload = json.loads(
                    associations_path.read_text(encoding="utf-8")
                )
            except Exception as exc:
                raise WebJobError("figure associations are unavailable") from exc
            associations = {
                str(item.get("figure_id")): item
                for item in associations_payload.get("associations") or []
                if isinstance(item, dict)
            }
            association = associations.get(figure_id)
            if association is None:
                raise WebJobNotFound("figure not found")
            try:
                existing_payload = json.loads(
                    decisions_path.read_text(encoding="utf-8")
                )
            except Exception:
                existing_payload = {}
            existing = {
                str(item.get("figure_id")): item
                for item in existing_payload.get("decisions") or []
                if isinstance(item, dict)
            }
            if usage not in FIGURE_USAGE_VALUES:
                raise WebJobError("invalid figure usage decision")
            if layout not in FIGURE_LAYOUT_VALUES:
                raise WebJobError("invalid figure layout")
            if scene_id is not None and scene_id not in set(
                association.get("scene_ids") or []
            ):
                raise WebJobError(
                    "scene_id is not one of the figure's grounded lesson scenes"
                )
            renders_source = usage in {
                "display_source_figure",
                "source_with_explanation",
            }
            if renders_source and association.get("status") != "confirmed" and not reviewed:
                raise WebJobError(
                    "uncertain figure associations require explicit review"
                )
            if layout == "highlight" and not highlight_box:
                raise WebJobError(
                    "highlight layout requires reliable highlight coordinates"
                )
            try:
                decision = FigureUsageDecision(
                    figure_id=figure_id,
                    usage=usage,
                    layout=layout,
                    reviewed=bool(reviewed),
                    reason=(reason or "").strip()[:600]
                    or "User review decision.",
                    scene_id=scene_id,
                    highlight_box=tuple(highlight_box) if highlight_box else None,
                )
            except FigureDecisionError as exc:
                raise WebJobError(str(exc)) from exc
            existing[figure_id] = decision.to_dict()
            payload = {
                "schema_version": "1.0",
                "lesson_id": associations_payload.get("lesson_id"),
                "source_pdf_sha256": associations_payload.get("source_pdf_sha256"),
                "decisions": [
                    existing[key] for key in sorted(existing)
                ],
            }
            temporary = decisions_path.with_suffix(".tmp")
            temporary.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True)
                + "\n",
                encoding="utf-8",
            )
            os.replace(temporary, decisions_path)
            return self._decorate(record)

    def video_path(self, web_job_id: str, owner_id: str | None = None) -> Path:
        self._safe_id(web_job_id, "web_job_id")
        record = self._owned_record(web_job_id, owner_id)
        media_job_id = record.get("media_job_id")
        if not media_job_id:
            raise WebJobError("job has no media output")
        base = (self.settings.storage_root / "jobs" / media_job_id / "final").resolve()
        self._safe_under(base, self.settings.storage_root / "jobs")
        for name in ("final.mp4", "final.mov"):
            path = base / name
            if path.is_file() and path.stat().st_size > 0:
                return path
        raise WebJobError("final video is not available yet")

    # ------------------------------------------------------------------ internals

    def _default_launcher(self, command: list[str], log_file: Path) -> ProcessLike:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        handle = log_file.open("w", encoding="utf-8")
        return subprocess.Popen(
            command,
            cwd=str(self.repo_root),
            stdout=handle,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        )

    def _dispatch(self) -> None:
        """Start queued jobs up to the configured local concurrency limit."""
        with self._lock:
            if len(self._processes) >= self._max_concurrent_jobs:
                return
            queued: list[dict[str, Any]] = []
            for path in self.jobs_dir.glob("*.json"):
                try:
                    record = json.loads(path.read_text(encoding="utf-8"))
                except Exception:
                    continue
                if record.get("status") == "queued":
                    queued.append(record)
            queued.sort(key=lambda item: str(item.get("created_at") or ""))
            for record in queued:
                if len(self._processes) >= self._max_concurrent_jobs:
                    break
                command = record.get("command")
                if not isinstance(command, list) or not command:
                    record.update(
                        status="failed",
                        stage="launch",
                        error="Persisted job command is missing",
                        updated_at=_utc_now(),
                    )
                    self._write_record(record)
                    continue
                self._start(record, [str(item) for item in command])

    def _start(self, record: dict[str, Any], command: list[str]) -> None:
        web_job_id = record["web_job_id"]
        log_file = self.logs_dir / f"{web_job_id}.log"
        record.update(
            status="starting",
            stage="starting",
            updated_at=_utc_now(),
        )
        self._write_record(record)
        try:
            process = self._launcher(command, log_file)
        except Exception as exc:
            record.update(
                status="failed",
                stage="launch",
                error=f"{type(exc).__name__}: {exc}",
                updated_at=_utc_now(),
            )
            self._write_record(record)
            return
        self._processes[web_job_id] = process
        record.update(
            status="running",
            stage="running",
            pid=process.pid,
            started_at=_utc_now(),
            updated_at=_utc_now(),
        )
        self._write_record(record)
        thread = threading.Thread(
            target=self._watch,
            args=(web_job_id, process),
            name=f"web-job-{web_job_id}",
            daemon=True,
        )
        thread.start()

    def _watch(self, web_job_id: str, process: ProcessLike) -> None:
        try:
            exit_code = process.wait()
        except Exception:
            exit_code = -1
        with self._lock:
            self._processes.pop(web_job_id, None)
        try:
            record = self._read_record(web_job_id)
        except WebJobError:
            return
        record["exit_code"] = exit_code
        record["updated_at"] = _utc_now()
        record["finished_at"] = _utc_now()
        final = self._final_video_path(record)
        if record.get("cancel_requested") and exit_code != 0:
            record["status"] = "cancelled"
            record["stage"] = "cancelled"
            record["error"] = "Cancelled by operator; completed artifacts were preserved."
        elif exit_code == 0 and final is not None:
            record["status"] = "completed"
            record["stage"] = "completed"
            record["progress_percent"] = 100
            record["error"] = None
        else:
            record["status"] = "failed"
            record["stage"] = "failed"
            record["error"] = self._tail_log(web_job_id) or (
                f"Pipeline exited with code {exit_code}"
            )
        self._write_record(record)
        self._dispatch()

    def _decorate(self, record: dict[str, Any]) -> dict[str, Any]:
        web_job_id = record.get("web_job_id")
        if not web_job_id:
            return record
        data = dict(record)
        for private_key in (
            "workflow_dir",
            "log_file",
            "pid",
            "media_job_id",
            "exit_code",
            "command",
        ):
            data.pop(private_key, None)
        data["source"] = dict(record.get("source") or {})
        data["config"] = dict(record.get("config") or {})
        data["video_url"] = (
            f"/api/jobs/{web_job_id}/video"
            if self._final_video_path(record) is not None
            else None
        )
        data["quality_url"] = f"/api/jobs/{web_job_id}/quality"
        data["log_url"] = f"/api/jobs/{web_job_id}/log"
        media_job_id = record.get("media_job_id")
        job = self._media_job(media_job_id) if media_job_id else None
        if job:
            data["status"] = (
                "completed"
                if job.get("status") == "completed"
                else record.get("status", job.get("status"))
            )
            data["progress_percent"] = job.get("progress_percent", data.get("progress_percent", 0))
            data["stage"] = job.get("stage", data.get("stage"))
            data["completed_scenes"] = job.get("completed_scenes", 0)
            data["validated_scenes"] = job.get("validated_scenes", 0)
            data["total_scenes"] = job.get("total_scenes", 0)
            data["media_job_status"] = job.get("status")
            data["failures"] = job.get("failures", [])
        data["scenes"] = self._scene_summaries(media_job_id) if media_job_id else []
        data["chapters"] = []
        if record.get("kind") == "long_form" or (record.get("config") or {}).get(
            "long_form"
        ):
            manifest_path = Path(str(record.get("workflow_dir") or "")) / (
                "long_form_manifest.json"
            )
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except Exception:
                manifest = {}
            chapters = []
            for chapter in manifest.get("chapters") or []:
                chapters.append(
                    {
                        "chapter_id": chapter.get("chapter_id"),
                        "sequence": chapter.get("sequence"),
                        "title": chapter.get("title"),
                        "status": chapter.get("status"),
                        "target_duration_seconds": chapter.get(
                            "target_duration_seconds"
                        ),
                        "measured_duration_seconds": chapter.get(
                            "duration_seconds"
                        ),
                    }
                )
            data["chapters"] = chapters
            data["narration"] = manifest.get("narration") or {}
            data["pronunciation_glossary"] = manifest.get(
                "pronunciation_glossary"
            )
            data["total_chapters"] = len(chapters) or int(
                (record.get("config") or {}).get("max_scenes") or 0
            )
            data["completed_chapters"] = sum(
                1 for item in chapters if item.get("status") == "completed"
            )
            data["pending_chapters"] = max(
                0, data["total_chapters"] - data["completed_chapters"]
            )
            if chapters and data.get("status") not in {"completed", "failed"}:
                data["progress_percent"] = round(
                    100 * data["completed_chapters"] / len(chapters)
                )
                data["total_scenes"] = len(chapters)
                data["completed_scenes"] = data["completed_chapters"]
        data["figures"] = self._figures(record, web_job_id)
        quality = self._quality(record)
        if data["status"] not in {"completed", "failed"}:
            quality = None
        if quality:
            quality = self._public_quality(quality)
        data["quality_status"] = quality.get("status") if quality else None
        data["quality"] = quality
        data["can_cancel"] = data.get("status") in {"queued", "running", "starting"}
        if data.get("status") == "queued":
            queued_ids: list[str] = []
            for path in self.jobs_dir.glob("*.json"):
                try:
                    item = json.loads(path.read_text(encoding="utf-8"))
                except Exception:
                    continue
                if item.get("status") == "queued" and item.get("web_job_id"):
                    queued_ids.append(
                        (str(item.get("created_at") or ""), str(item["web_job_id"]))
                    )
            ordered = [item[1] for item in sorted(queued_ids)]
            data["queue_position"] = (
                ordered.index(web_job_id) + 1 if web_job_id in ordered else None
            )
        return data

    def _media_job(self, media_job_id: str | None) -> dict[str, Any] | None:
        if not media_job_id:
            return None
        path = self.settings.storage_root / "jobs" / media_job_id / "job.json"
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None

    def _scene_summaries(self, media_job_id: str | None) -> list[dict[str, Any]]:
        if not media_job_id:
            return []
        path = self.settings.storage_root / "jobs" / media_job_id / "scene_set.json"
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return []
        scenes = []
        for scene in payload.get("scenes") or []:
            media = scene.get("media") or {}
            video = media.get("video") or {}
            scenes.append(
                {
                    "scene_id": scene.get("scene_id"),
                    "scene_index": scene.get("scene_index"),
                    "title": scene.get("title"),
                    "status": scene.get("status"),
                    "target_duration_seconds": scene.get("target_duration_seconds"),
                    "measured_duration_seconds": video.get("duration_seconds"),
                    "source_figures": [
                        {
                            "figure_id": figure.get("figure_id"),
                            "page_number": figure.get("page_number"),
                            "caption": figure.get("caption"),
                            "layout": figure.get("layout"),
                            "association_confidence": figure.get(
                                "association_confidence"
                            ),
                            "reviewed": figure.get("reviewed"),
                        }
                        for figure in (scene.get("visual") or {}).get(
                            "source_figures"
                        )
                        or []
                    ],
                }
            )
        return scenes

    def public_text(self, text: str) -> str:
        return (
            str(text)
            .replace(str(self.repo_root), "[workspace]")
            .replace(str(self.settings.storage_root.resolve()), "[artifacts]")
        )

    def _public_quality(self, report: dict[str, Any]) -> dict[str, Any]:
        def clean(value: Any) -> Any:
            if isinstance(value, str):
                return self.public_text(value)
            if isinstance(value, dict):
                return {
                    key: clean(item)
                    for key, item in value.items()
                    if key not in {"job_dir", "workflow_dir", "log_file"}
                }
            if isinstance(value, list):
                return [clean(item) for item in value]
            return value

        return clean(dict(report))

    def _quality(self, record: dict[str, Any]) -> dict[str, Any] | None:
        workflow_dir = record.get("workflow_dir")
        if workflow_dir:
            path = Path(workflow_dir) / "quality_report.json"
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                pass
        media_job_id = record.get("media_job_id")
        if media_job_id:
            try:
                from ..video.quality_report import evaluate_job

                report = evaluate_job(
                    self.settings.storage_root / "jobs" / media_job_id
                )
                return report.to_dict()
            except Exception:
                return None
        return None

    def _final_video_path(self, record: dict[str, Any]) -> Path | None:
        media_job_id = record.get("media_job_id")
        if not media_job_id:
            return None
        base = (self.settings.storage_root / "jobs" / media_job_id / "final").resolve()
        for name in ("final.mp4", "final.mov"):
            path = base / name
            if path.is_file() and path.stat().st_size > 0:
                return path
        return None

    def _pdf_command(
        self, record: dict[str, Any], *, rebuild: bool, reuse_planning: bool
    ) -> list[str]:
        config = record.get("config") or {}
        upload_id = str(config.get("upload_id") or "")
        path = self.upload_path(upload_id)
        if config.get("long_form") or float(config.get("duration") or 0) >= 300:
            long_command = [
                sys.executable,
                str(self.repo_root / "scripts" / "run_long_form_video.py"),
                "--pdf",
                str(path),
                "--pages",
                str(config.get("pages") or "1"),
                "--duration",
                str(float(config.get("duration") or 300)),
                "--language",
                str(config.get("language") or "en"),
                "--job-id",
                str(record.get("media_job_id")),
                "--output-dir",
                str(record.get("workflow_dir")),
                "--width",
                "640",
                "--height",
                "360",
                "--fps",
                "12",
                "--plain-logs",
            ]
            if config.get("title"):
                long_command.extend(["--title", str(config["title"])[:500]])
            if rebuild:
                long_command.append("--force-rebuild")
            return long_command
        command = [
            sys.executable,
            str(self.repo_root / "scripts" / "run_pdf_to_video.py"),
            "--pdf",
            str(path),
            "--pages",
            str(config.get("pages") or "1"),
            "--duration",
            str(float(config.get("duration") or 60)),
            "--max-scenes",
            str(int(config.get("max_scenes") or 2)),
            "--language",
            str(config.get("language") or "en"),
            "--level",
            str(config.get("level") or "beginner"),
            "--job-id",
            str(record.get("media_job_id")),
            "--output-dir",
            str(record.get("workflow_dir")),
            "--width",
            "640",
            "--height",
            "360",
            "--fps",
            "12",
            "--plain-logs",
            "--owner-id",
            self._record_owner(record),
        ]
        title = str(config.get("title") or "").strip()
        if title:
            command.extend(["--title", title[:500]])
        ocr_language = config.get("ocr_language")
        if ocr_language:
            command.extend(["--ocr-language", str(ocr_language)])
        if reuse_planning:
            command.append("--reuse-planning")
        if rebuild:
            command.append("--force-rebuild")
        decisions_path = None
        if record.get("workflow_dir"):
            candidate = (
                Path(str(record["workflow_dir"]))
                / "figures"
                / "figure_decisions.json"
            )
            if candidate.is_file():
                decisions_path = candidate
        if decisions_path is not None:
            command.extend(["--figure-decisions", str(decisions_path)])
        return command

    @staticmethod
    def _process_is_owned(pid: int, web_job_id: str, repo_root: Path) -> bool:
        """Verify PID identity on Linux before trusting a persisted PID."""
        proc = Path(f"/proc/{pid}")
        if not proc.is_dir():
            return False
        try:
            command = " ".join(
                (proc / "cmdline").read_bytes()
                .replace(b"\x00", b" ")
                .decode("utf-8", errors="replace")
                .split()
            )
        except OSError:
            return False
        return (
            web_job_id in command
            and str(repo_root) in command
            and (
                "run_pdf_to_video.py" in command
                or "run_lesson_pipeline.py" in command
                or "run_long_form_video.py" in command
            )
        )

    def _recover_interrupted(self) -> None:
        for path in self.jobs_dir.glob("*.json"):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            status = record.get("status")
            if status == "queued":
                # Queue entries are safe to dispatch after restart.
                continue
            if status in {"starting", "running", "cancelling"}:
                pid = record.get("pid")
                web_job_id = str(record.get("web_job_id") or "")
                alive = (
                    isinstance(pid, int)
                    and self._process_is_owned(pid, web_job_id, self.repo_root)
                )
                record["status"] = "interrupted"
                record["stage"] = "interrupted"
                record["error"] = (
                    "Server restarted while this job was active. "
                    + (
                        f"Owned process {pid} is still alive; it was not "
                        "reattached or duplicated. Wait for it to exit, then "
                        "resume from persisted artifacts."
                        if alive
                        else "Use Resume to continue from persisted artifacts."
                    )
                )
                record["updated_at"] = _utc_now()
                record.pop("command", None)
                self._write_record(record)

    def _read_record(self, web_job_id: str) -> dict[str, Any]:
        self._safe_id(web_job_id, "web_job_id")
        path = self.jobs_dir / f"{web_job_id}.json"
        if not path.is_file():
            raise WebJobError("job not found")
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise WebJobError("job manifest is corrupted") from exc

    def _write_record(self, record: dict[str, Any]) -> None:
        web_job_id = self._safe_id(record["web_job_id"], "web_job_id")
        path = self.jobs_dir / f"{web_job_id}.json"
        temporary = self.jobs_dir / f".{web_job_id}.{uuid.uuid4().hex}.tmp"
        temporary.write_text(
            json.dumps(record, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, path)

    def _tail_log(self, web_job_id: str, lines: int = 12) -> str:
        text = self.get_log(web_job_id, tail=lines)
        return self.public_text(text.strip()[-4000:])

    def _new_web_job_id(self, title: str) -> str:
        slug = re.sub(r"[^A-Za-z0-9]+", "-", title).strip("-").lower()[:28] or "lesson"
        stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
        return f"{slug}-{stamp}-{uuid.uuid4().hex[:6]}"[:64]

    @staticmethod
    def _fingerprint(payload: dict[str, Any]) -> str:
        import hashlib

        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()

    @staticmethod
    def _safe_id(value: str, field: str) -> str:
        if not isinstance(value, str) or not _SAFE_ID.fullmatch(value):
            raise WebJobError(f"invalid {field}")
        return value

    @staticmethod
    def _safe_under(path: Path, root: Path) -> None:
        try:
            path.resolve().relative_to(root.resolve())
        except ValueError as exc:
            raise WebJobError("unsafe artifact path") from exc


__all__ = ["WebJobError", "WebJobManager"]
