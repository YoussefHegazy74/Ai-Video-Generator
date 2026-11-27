"""End-to-end PDF -> LessonPlan -> existing video pipeline workflow.

Responsibility: coordinate PDF ingestion, source-grounded lesson planning,
verified planning-artifact reuse, the existing scene-planning agents, and the
existing media orchestrator without duplicating any pipeline stage.
Workflow: PDF validation -> page selection -> excerpts -> LLM LessonPlan ->
deterministic validation -> ``LessonPlanningPipeline`` -> ``SceneRuntimeAdapter``
-> ``WorkflowOrchestrator`` -> quality report.
Inputs: a ``PDFWorkflowRequest``, validated ``AppSettings``, and optional
injected LLM client/progress/cancellation hooks.
Outputs: persisted ingestion/planning artifacts and a ``PDFWorkflowResult``.
Interacts with: ``ingestion``, ``agents.planning``, ``pipeline_factory``,
``planning_artifacts``, runtime adapter, and the deterministic quality report.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from ..agents.planning.contracts import LessonPlannerRequest, LessonPlanningResult
from ..agents.planning.lesson_planner_agent import LessonPlannerAgent
from ..agents.planning.prompts import LESSON_PLANNER_PROMPT_VERSION
from ..agents.planning.validation import (
    validate_lesson_plan,
)
from ..agents.orchestration.runtime_adapter import (
    RuntimeSceneOptions,
    SceneRuntimeAdapter,
)
from ..agents.scene_packaging.scene_packager_agent import ScenePackager
from ..agents.scene_planning.llm import LLMClient
from ..agents.scene_planning.pacing import duration_model_metadata
from ..agents.scene_planning.prompts import (
    SCRIPT_PROMPT_VERSION,
    WHITEBOARD_PROMPT_VERSION,
)
from ..agents.visual_design.prompts import VISUAL_PROMPT_VERSION
from ..core.logging import get_logger
from ..core.settings import AppSettings
from ..ingestion.figure_extractor import (
    PdfFigure,
    extract_page_figures,
    save_figures,
)
from ..ingestion.figure_mapping import FigureAssociation, associate_figures
from ..ingestion.figure_usage import (
    FigureUsageDecision,
    build_figure_decisions,
)
from ..ingestion.page_extractor import select_pages
from ..ingestion.pdf_parser import PdfDocument
from ..models.lesson_plan import AudienceLevel, LessonPlan
from ..models.source import PageRange, SourceExcerpt
from ..services.document_service import ingest_pdf_document
from ..services.planning_artifacts import (
    build_planning_fingerprint,
    lesson_plan_sha256,
    load_planning_artifacts,
    write_planning_artifacts,
)
from ..services.pipeline_factory import (
    build_llm_client,
    build_planning_pipeline,
    build_runtime_pipeline,
)
from ..video.figure_integration import (
    attach_source_figures,
    rendered_source_figures,
)
from ..video.generation_contract import SceneSet
from ..video.scene_timing import DurationLimits

PDF_WORKFLOW_SCHEMA_VERSION = "1.0"
INGESTION_MANIFEST_NAME = "ingestion.json"
LESSON_PLAN_NAME = "lesson_plan.json"
LESSON_PLAN_META_NAME = "lesson_plan.meta.json"
PLANNING_DIR_NAME = "planning"
QUALITY_REPORT_NAME = "quality_report.json"
_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_JOB_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
logger = get_logger(__name__)


class PDFWorkflowError(ValueError):
    """Base class for PDF workflow failures."""


class PDFWorkflowStageError(PDFWorkflowError):
    """A workflow stage failed; the original exception is chained as the cause."""

    def __init__(self, stage: str, cause: Exception) -> None:
        super().__init__(
            f"PDF workflow stage '{stage}' failed: "
            f"{type(cause).__name__}: {cause}"
        )
        self.stage = stage
        self.cause = cause


class WorkflowCacheError(PDFWorkflowError):
    """Requested cache reuse is missing, stale, or inconsistent."""


@dataclass(frozen=True, slots=True)
class PDFWorkflowRequest:
    """User-facing input for the PDF-to-video workflow."""

    pdf_path: Path
    page_ranges: tuple[PageRange, ...] | None = None
    document_id: str | None = None
    document_title: str | None = None
    lesson_id: str | None = None
    lesson_title: str | None = None
    language: str = "en"
    audience_level: AudienceLevel = AudienceLevel.BEGINNER
    requested_duration_seconds: float = 60.0
    teaching_style: str = "clear step-by-step explanation"
    style_guidance: str = ""
    learning_objectives: tuple[str, ...] = ()
    min_scene_duration_seconds: float | None = None
    max_scene_duration_seconds: float | None = None
    max_scenes: int = 5
    max_chars_per_page: int = 4_000
    ocr_language: str | None = None
    render_source_figures: bool = True
    figure_decisions: tuple[FigureUsageDecision | dict[str, Any], ...] = ()
    owner_id: str | None = None
    measure_narration_durations: bool = False

    def __post_init__(self) -> None:
        path = Path(self.pdf_path)
        if not path.name:
            raise PDFWorkflowError("pdf_path must name a PDF file")
        object.__setattr__(self, "pdf_path", path)
        if self.page_ranges is not None:
            ranges = tuple(self.page_ranges)
            if not ranges or not all(isinstance(item, PageRange) for item in ranges):
                raise PDFWorkflowError(
                    "page_ranges must contain at least one PageRange"
                )
            object.__setattr__(self, "page_ranges", ranges)
        if not 5.0 <= float(self.requested_duration_seconds) <= 3_600.0:
            raise PDFWorkflowError(
                "requested_duration_seconds must be between 5 and 3600"
            )
        from ..core.languages import UnsupportedLanguageError, normalize_language

        try:
            object.__setattr__(self, "language", normalize_language(self.language))
        except UnsupportedLanguageError as exc:
            raise PDFWorkflowError(str(exc)) from exc
        if not isinstance(self.audience_level, AudienceLevel):
            raise PDFWorkflowError("audience_level must be an AudienceLevel")
        if self.max_scenes < 1 or self.max_scenes > 8:
            raise PDFWorkflowError("max_scenes must be between 1 and 8")
        if self.max_chars_per_page < 1:
            raise PDFWorkflowError("max_chars_per_page must be positive")
        if self.ocr_language is not None and not self.ocr_language.strip():
            raise PDFWorkflowError("ocr_language must not be blank")
        if not isinstance(self.render_source_figures, bool):
            raise PDFWorkflowError("render_source_figures must be a boolean")
        if not isinstance(self.measure_narration_durations, bool):
            raise PDFWorkflowError("measure_narration_durations must be a boolean")
        if self.owner_id is not None:
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", self.owner_id):
                raise PDFWorkflowError("owner_id must be a safe identifier")
        decisions = tuple(self.figure_decisions)
        for decision in decisions:
            if not isinstance(decision, (FigureUsageDecision, dict)):
                raise PDFWorkflowError(
                    "figure_decisions must contain FigureUsageDecision values "
                    "or mappings"
                )
        object.__setattr__(self, "figure_decisions", decisions)
        if (
            self.min_scene_duration_seconds is not None
            and self.max_scene_duration_seconds is not None
            and self.max_scene_duration_seconds < self.min_scene_duration_seconds
        ):
            raise PDFWorkflowError(
                "max_scene_duration_seconds must be >= min_scene_duration_seconds"
            )


@dataclass(frozen=True, slots=True)
class IngestedPDF:
    """Normalized ingestion result retained inside the workflow."""

    document: PdfDocument
    selected_ranges: tuple[PageRange, ...]
    excerpts: tuple[SourceExcerpt, ...]
    source_sha256: str
    document_id: str
    document_title: str
    manifest_path: Path
    figures: tuple[PdfFigure, ...] = ()


@dataclass(frozen=True, slots=True)
class PDFWorkflowResult:
    """Machine-readable outcome of one workflow invocation."""

    status: str
    workflow_dir: Path
    lesson_id: str
    job_id: str | None = None
    lesson_plan_path: Path | None = None
    planning_dir: Path | None = None
    final_video: Path | None = None
    quality_report_path: Path | None = None
    warnings: tuple[str, ...] = ()
    scenes: tuple[dict[str, Any], ...] = ()
    provenance: dict[str, Any] | None = None
    reused_lesson_plan: bool = False
    reused_planning: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "workflow_dir": str(self.workflow_dir),
            "lesson_id": self.lesson_id,
            "job_id": self.job_id,
            "lesson_plan": str(self.lesson_plan_path) if self.lesson_plan_path else None,
            "planning_dir": str(self.planning_dir) if self.planning_dir else None,
            "final_video": str(self.final_video) if self.final_video else None,
            "quality_report": (
                str(self.quality_report_path)
                if self.quality_report_path
                else None
            ),
            "warnings": list(self.warnings),
            "scenes": list(self.scenes),
            "provenance": self.provenance or {},
            "reused_lesson_plan": self.reused_lesson_plan,
            "reused_planning": self.reused_planning,
        }


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _redact_diagnostic_text(value: str, source_texts: list[str]) -> str:
    text = str(value)
    for excerpt in source_texts:
        if excerpt.strip():
            text = text.replace(excerpt, "[source excerpt redacted]")
    text = re.sub(
        r"(?i)(api[_-]?key|authorization|bearer|password|secret|token)"
        r"[^:=]{0,8}[:=]\s*[\"']?[^\"',}\s]+",
        r"\1=<redacted>",
        text,
    )
    return text


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise WorkflowCacheError(f"Cached artifact is not readable JSON: {path}") from exc


def _safe_identifier(value: str, *, fallback: str) -> str:
    candidate = re.sub(r"[^A-Za-z0-9._:-]+", "-", value.strip())
    candidate = candidate.strip("-._:")
    candidate = candidate[:64].strip("-._:")
    if not candidate or not candidate[0].isalnum():
        candidate = fallback
    return candidate


def _humanize_stem(stem: str) -> str:
    text = re.sub(r"[_-]+", " ", stem).strip()
    return text[:500] or "Selected Document"


def _merge_page_ranges(
    ranges: tuple[PageRange, ...] | None,
    *,
    page_count: int,
) -> tuple[PageRange, ...]:
    if ranges is None:
        return (PageRange(1, page_count),)
    ordered = sorted(ranges, key=lambda item: (item.start_page, item.end_page))
    merged: list[PageRange] = []
    for page_range in ordered:
        if page_range.end_page > page_count:
            raise PDFWorkflowError(
                f"page range {page_range.label} exceeds PDF page count {page_count}"
            )
        if merged and page_range.start_page <= merged[-1].end_page + 1:
            previous = merged[-1]
            merged[-1] = PageRange(
                previous.start_page, max(previous.end_page, page_range.end_page)
            )
        else:
            merged.append(page_range)
    return tuple(merged)


class PDFWorkflow:
    """Coordinate the implemented stages for one PDF-to-video run."""

    def __init__(
        self,
        request: PDFWorkflowRequest,
        settings: AppSettings,
        output_dir: Path | str,
        *,
        llm_client: LLMClient | None = None,
        progress_callback: Callable[..., None] | None = None,
        cancellation_check: Callable[[], bool] | None = None,
        sleep: Callable[[float], None] = time.sleep,
        scene_cache_enabled: bool | None = None,
    ) -> None:
        self.request = request
        self.settings = settings
        self.output_dir = Path(output_dir).expanduser().resolve()
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.planning_dir = self.output_dir / PLANNING_DIR_NAME
        self._llm_client = llm_client
        self._planner_agent: LessonPlannerAgent | None = None
        self._progress_callback = progress_callback
        self._cancellation_check = cancellation_check
        self._sleep = sleep
        self._scene_cache_enabled = scene_cache_enabled
        self._ingested: IngestedPDF | None = None
        self._planner_request: LessonPlannerRequest | None = None
        self._lesson_result: LessonPlanningResult | None = None
        self._reused_lesson_plan = False
        self._reused_planning = False
        self._figure_associations: tuple[FigureAssociation, ...] = ()
        self._figure_decisions: tuple[FigureUsageDecision, ...] = ()
        self.cache_warnings: list[str] = []

    # --------------------------------------------------------------- ingestion
    def prepare(self) -> IngestedPDF:
        """Validate/extract the PDF and persist the ingestion manifest."""
        if self._ingested is not None:
            return self._ingested
        request = self.request
        if not request.pdf_path.is_file():
            raise PDFWorkflowError(f"PDF file does not exist: {request.pdf_path}")
        raw_stem = request.pdf_path.stem
        document_id = (
            request.document_id
            if request.document_id is not None
            else _safe_identifier(raw_stem, fallback="document")
        )
        if not _ID_PATTERN.fullmatch(document_id):
            raise PDFWorkflowError(
                "document_id must start with a letter or digit and use only "
                "letters, digits, '.', '_', ':', or '-'"
            )
        try:
            ingestion = ingest_pdf_document(
                request.pdf_path,
                request.page_ranges,
                document_id=document_id,
                max_chars_per_page=request.max_chars_per_page,
                ocr_language=request.ocr_language,
            )
        except Exception as exc:
            raise PDFWorkflowStageError("pdf_ingestion", exc) from exc

        selected_ranges = _merge_page_ranges(
            request.page_ranges,
            page_count=ingestion.document.page_count,
        )
        # Re-run page selection with canonical merged ranges so the lesson plan
        # records the exact selection that was extracted.
        canonical_pages = select_pages(ingestion.document, selected_ranges)
        if [page.page_number for page in canonical_pages] != [
            page.page_number for page in ingestion.selected_pages
        ]:
            raise PDFWorkflowError(
                "canonical page selection does not match extracted pages"
            )
        metadata_title = (
            ingestion.document.metadata.get("title", "").strip()
            if ingestion.document.metadata
            else ""
        )
        if metadata_title.casefold() in {
            "",
            "untitled",
            "unknown",
            "document",
            "microsoft word",
        }:
            metadata_title = ""
        document_title = (
            (request.document_title or "").strip()
            or metadata_title
            or _humanize_stem(raw_stem)
        )[:500]
        source_sha256 = _sha256_file(request.pdf_path)
        figure_records: list[dict[str, Any]] = []
        figure_warnings: list[str] = []
        figures: tuple[PdfFigure, ...] = ()
        try:
            figures = extract_page_figures(
                request.pdf_path,
                [page.page_number for page in canonical_pages],
            )
            if figures:
                save_figures(figures, self.output_dir / "figures")
                figure_records = [
                    {
                        **figure.metadata(),
                        "path": f"figures/{figure.name}",
                    }
                    for figure in figures
                ]
                figure_warnings.append(
                    f"Extracted {len(figures)} embedded figure(s); source-figure "
                    "usage is decided after lesson planning and review."
                )
        except Exception as exc:
            figure_warnings.append(
                f"Embedded figure extraction unavailable: "
                f"{type(exc).__name__}: {exc}"
            )
        manifest = {
            "schema_version": PDF_WORKFLOW_SCHEMA_VERSION,
            "status": "ok",
            "source": {
                "path": str(request.pdf_path.resolve()),
                "sha256": source_sha256,
                "size_bytes": request.pdf_path.stat().st_size,
            },
            "document": {
                "document_id": document_id,
                "title": document_title,
                "page_count": ingestion.document.page_count,
                "metadata": ingestion.document.metadata,
                "warnings": list(ingestion.document.warnings),
            },
            "selection": {
                "requested": (
                    [item.label for item in request.page_ranges]
                    if request.page_ranges is not None
                    else None
                ),
                "ranges": [item.label for item in selected_ranges],
                "pages": [page.page_number for page in canonical_pages],
                "page_char_counts": {
                    str(page.page_number): len(page.text)
                    for page in canonical_pages
                },
                "page_extraction_sources": {
                    str(page.page_number): page.extraction_source
                    for page in canonical_pages
                },
            },
            "excerpts": [excerpt.to_dict() for excerpt in ingestion.excerpts],
            "figures": figure_records,
            "figure_warnings": figure_warnings,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        manifest_path = self.output_dir / INGESTION_MANIFEST_NAME
        _write_json(manifest_path, manifest)
        self._ingested = IngestedPDF(
            document=ingestion.document,
            selected_ranges=selected_ranges,
            excerpts=ingestion.excerpts,
            source_sha256=source_sha256,
            document_id=document_id,
            document_title=document_title,
            manifest_path=manifest_path,
            figures=figures,
        )
        return self._ingested

    # ------------------------------------------------------------ lesson plan
    def _pacing_profile(self) -> str:
        whiteboard = self.settings.provider.whiteboard
        from ..core.languages import normalize_language

        selected = (
            whiteboard.narrator_ar
            if normalize_language(self.request.language) == "ar-EG"
            else whiteboard.narrator
        )
        kokoro = Path(whiteboard.kokoro_model_path).expanduser()
        piper = Path(whiteboard.piper_model_path).expanduser()
        if not kokoro.is_absolute():
            kokoro = self.settings.project_root / kokoro
        if not piper.is_absolute():
            piper = self.settings.project_root / piper
        from ..agents.scene_planning.pacing import resolve_pacing_profile

        return resolve_pacing_profile(
            selected,
            kokoro_available=kokoro.is_file(),
            piper_available=piper.is_file(),
        )

    def _resolve_min_scene_duration(self) -> float:
        if self.request.min_scene_duration_seconds is not None:
            return float(self.request.min_scene_duration_seconds)
        return float(self.settings.planning.min_scene_duration_seconds)

    def _resolve_max_scene_duration(self) -> float:
        if self.request.max_scene_duration_seconds is not None:
            return float(self.request.max_scene_duration_seconds)
        return float(self.settings.planning.max_scene_duration_seconds)

    def _build_planner_request(self, ingested: IngestedPDF) -> LessonPlannerRequest:
        lesson_id = self.request.lesson_id or _safe_identifier(
            f"lesson-{ingested.document_id}", fallback="lesson-document"
        )
        if not _ID_PATTERN.fullmatch(lesson_id):
            raise PDFWorkflowError(
                "lesson_id must start with a letter or digit and use only "
                "letters, digits, '.', '_', ':', or '-'"
            )
        minimum = self._resolve_min_scene_duration()
        maximum = self._resolve_max_scene_duration()
        if minimum > maximum:
            raise PDFWorkflowError(
                "configured min_scene_duration_seconds exceeds "
                "max_scene_duration_seconds"
            )
        return LessonPlannerRequest(
            lesson_id=lesson_id,
            document_id=ingested.document_id,
            document_title=ingested.document_title,
            selected_pages=ingested.selected_ranges,
            source_excerpts=ingested.excerpts,
            language=self.request.language,
            audience_level=self.request.audience_level,
            requested_duration_seconds=float(self.request.requested_duration_seconds),
            teaching_style=self.request.teaching_style,
            style_guidance=self.request.style_guidance,
            lesson_title=self.request.lesson_title,
            learning_objectives=self.request.learning_objectives,
            min_scene_duration_seconds=minimum,
            max_scene_duration_seconds=maximum,
            max_scenes=self.request.max_scenes,
        )

    def planner_request(self) -> LessonPlannerRequest:
        if self._planner_request is None:
            self._planner_request = self._build_planner_request(self.prepare())
        return self._planner_request

    def _get_llm_client(self) -> LLMClient:
        if self._llm_client is None:
            configured = build_llm_client(self.settings)
            configured.check_ready()
            self._llm_client = configured
        return self._llm_client

    def _planner_fingerprint(
        self,
        request: LessonPlannerRequest,
        ingested: IngestedPDF,
    ) -> str:
        payload = {
            "schema_version": PDF_WORKFLOW_SCHEMA_VERSION,
            "prompt_version": LESSON_PLANNER_PROMPT_VERSION,
            "provider": self.settings.llm.provider,
            "model": self.settings.llm.selected_model,
            "temperature": self.settings.llm.temperature,
            "source_sha256": ingested.source_sha256,
            "request": request.to_dict(),
        }
        return hashlib.sha256(
            json.dumps(
                payload,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()

    def _lesson_plan_meta(
        self,
        request: LessonPlannerRequest,
        result: LessonPlanningResult,
        fingerprint: str,
    ) -> dict[str, Any]:
        return {
            "schema_version": PDF_WORKFLOW_SCHEMA_VERSION,
            "fingerprint": fingerprint,
            "lesson_plan_sha256": lesson_plan_sha256(result.lesson_plan),
            "lesson_id": result.lesson_plan.lesson_id,
            "prompt_version": result.prompt_version,
            "provider": result.provider or self.settings.llm.provider,
            "model": result.model or self.settings.llm.selected_model,
            "request": request.to_dict(),
            "warnings": list(result.warnings),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

    def plan_lesson(self, *, reuse: bool = False) -> LessonPlanningResult:
        """Generate or safely reuse the LLM lesson plan."""
        if self._lesson_result is not None:
            return self._lesson_result
        ingested = self.prepare()
        request = self.planner_request()
        fingerprint = self._planner_fingerprint(request, ingested)
        plan_path = self.output_dir / LESSON_PLAN_NAME
        meta_path = self.output_dir / LESSON_PLAN_META_NAME
        if reuse:
            if not plan_path.is_file() or not meta_path.is_file():
                raise WorkflowCacheError(
                    "No cached lesson plan found; run without --reuse-planning first"
                )
            meta = _read_json(meta_path)
            if meta.get("fingerprint") != fingerprint:
                raise WorkflowCacheError(
                    "Cached lesson plan is stale for the current PDF, page "
                    "selection, duration, language, level, or model; rerun without "
                    "--reuse-planning"
                )
            try:
                plan = LessonPlan.from_dict(_read_json(plan_path))
            except Exception as exc:
                raise WorkflowCacheError(
                    "Cached lesson_plan.json failed validation; rerun planning"
                ) from exc
            report = validate_lesson_plan(plan, request)
            if not report.is_valid:
                raise WorkflowCacheError(
                    "Cached lesson plan no longer satisfies planner validation: "
                    + report.summary
                )
            result = LessonPlanningResult(
                lesson_plan=plan,
                request=request,
                prompt_version=str(meta.get("prompt_version", LESSON_PLANNER_PROMPT_VERSION)),
                provider=meta.get("provider"),
                model=meta.get("model"),
                warnings=tuple(meta.get("warnings", [])),
            )
            self._reused_lesson_plan = True
        else:
            try:
                if self._planner_agent is None:
                    self._planner_agent = LessonPlannerAgent(
                        self._get_llm_client(),
                        temperature=self.settings.llm.temperature,
                    )
                result = self._planner_agent.plan(request)
            except Exception as exc:
                self._write_planning_diagnostics(exc)
                raise PDFWorkflowStageError("lesson_planning", exc) from exc
            _write_json(plan_path, result.lesson_plan.to_dict())
            _write_json(
                meta_path,
                self._lesson_plan_meta(request, result, fingerprint),
            )
        self._lesson_result = result
        return result

    # ------------------------------------------------------------- scene plan
    def _planning_fingerprint(self, lesson_plan: LessonPlan) -> str:
        return build_planning_fingerprint(
            lesson_plan,
            llm_provider=self.settings.llm.provider,
            llm_model=self.settings.llm.selected_model,
            temperature=self.settings.llm.temperature,
            prompt_versions={
                "lesson_planner": LESSON_PLANNER_PROMPT_VERSION,
                "script": SCRIPT_PROMPT_VERSION,
                "whiteboard": WHITEBOARD_PROMPT_VERSION,
                "visual": VISUAL_PROMPT_VERSION,
            },
            speech_words_per_second=(
                self.settings.planning.speech_words_per_second
                if self.settings.planning.calibrate_script_durations
                else None
            ),
            calibrate_script_durations=(
                self.settings.planning.calibrate_script_durations
            ),
        )

    def _duration_limits(self) -> DurationLimits:
        return DurationLimits(
            minimum_seconds=self.settings.planning.min_scene_duration_seconds,
            maximum_seconds=self.settings.planning.max_scene_duration_seconds,
            tolerance_seconds=self.settings.planning.duration_tolerance_seconds,
        )

    def _write_planning_diagnostics(self, exc: Exception) -> None:
        """Persist actionable rejected-model diagnostics without secrets.

        Raw model output is stored only after redacting configured source
        excerpts and credential-like fields. Diagnostics live under the ignored
        workflow output directory; they are never part of a job manifest.
        """
        try:
            raw_output = None
            details: tuple[str, ...] = ()
            current: BaseException | None = exc
            while current is not None:
                candidate = getattr(current, "raw_output", None)
                if isinstance(candidate, str) and candidate:
                    raw_output = candidate
                    break
                current = current.__cause__ or current.__context__
            current = exc
            while current is not None:
                candidate = getattr(current, "details", None)
                if candidate:
                    details = tuple(str(item) for item in candidate)
                    break
                current = current.__cause__ or current.__context__
            source_texts: list[str] = []
            if self._ingested is not None:
                source_texts = [excerpt.text for excerpt in self._ingested.excerpts]
            safe_details = [
                _redact_diagnostic_text(item, source_texts) for item in details
            ]
            safe_raw = (
                _redact_diagnostic_text(raw_output[:80_000], source_texts)
                if raw_output is not None
                else None
            )
            payload = {
                "schema_version": "1.0",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "stage": "scene_planning",
                "error_type": type(exc).__name__,
                "message": _redact_diagnostic_text(str(exc), source_texts),
                "details": safe_details,
                "raw_output_sha256": (
                    hashlib.sha256(raw_output.encode("utf-8")).hexdigest()
                    if raw_output is not None
                    else None
                ),
                "raw_output_chars": len(raw_output) if raw_output is not None else 0,
                "raw_output": safe_raw,
                "notes": [
                    "Source excerpt text and credential-like fields are redacted.",
                    "Raw output is truncated to 80,000 characters.",
                ],
            }
            directory = self.output_dir / "diagnostics"
            directory.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
            target = directory / f"planning_rejection_{stamp}.json"
            _write_json(target, payload)
            logger.warning(
                "Rejected planning output captured",
                extra={"path": str(target), "error_type": type(exc).__name__},
            )
        except Exception as diagnostic_exc:  # diagnostics must never mask the cause
            logger.warning(
                "Could not write planning diagnostics",
                extra={"error": f"{type(diagnostic_exc).__name__}: {diagnostic_exc}"},
            )

    def run_scene_planning(
        self,
        lesson_plan: LessonPlan,
        *,
        reuse: bool = False,
    ) -> tuple[list[Any], Path]:
        """Run or reuse the existing Script/Whiteboard/Visual planning stage."""
        fingerprint = self._planning_fingerprint(lesson_plan)
        if reuse:
            try:
                artifacts = load_planning_artifacts(
                    self.planning_dir,
                    lesson_plan,
                    require_manifest=True,
                    expected_fingerprint=fingerprint,
                )
            except Exception as exc:
                # The lesson plan is still the authoritative input. Missing,
                # stale, or corrupt scene artifacts are never reused; only the
                # expensive scene-planning stage is regenerated.
                self.cache_warnings.append(
                    "Scene-planning cache was not reused: " + str(exc)
                )
            else:
                packager = ScenePackager()
                limits = self._duration_limits()
                packages = [
                    packager.package(planning_result, visual_result, limits)
                    for planning_result, visual_result in artifacts
                ]
                self._reused_planning = True
                return packages, self.planning_dir

        try:
            components = build_planning_pipeline(
                self.settings,
                self._get_llm_client(),
                measure_narration_durations=self.request.measure_narration_durations,
                language=self.request.language,
            )
            packages = list(components.planning.plan_lesson(lesson_plan))
        except Exception as exc:
            self._write_planning_diagnostics(exc)
            raise PDFWorkflowStageError("scene_planning", exc) from exc
        write_planning_artifacts(
            packages,
            lesson_plan,
            self.planning_dir,
            fingerprint=fingerprint,
            metadata={
                "lesson_id": lesson_plan.lesson_id,
                "provider": self.settings.llm.provider,
                "model": self.settings.llm.selected_model,
                "prompt_versions": {
                    "lesson_planner": LESSON_PLANNER_PROMPT_VERSION,
                    "script": SCRIPT_PROMPT_VERSION,
                    "whiteboard": WHITEBOARD_PROMPT_VERSION,
                    "visual": VISUAL_PROMPT_VERSION,
                },
                "speech_words_per_second": (
                    self.settings.planning.speech_words_per_second
                    if self.settings.planning.calibrate_script_durations
                    else None
                ),
                "duration_model": (
                    duration_model_metadata(
                        words_per_second=self.settings.planning.speech_words_per_second,
                        profile=self._pacing_profile(),
                    )
                    if self.settings.planning.calibrate_script_durations
                    else {"model": "disabled"}
                ),
            },
        )
        return packages, self.planning_dir

    # ---------------------------------------------------------------- runtime
    def _runtime_options(self) -> RuntimeSceneOptions:
        from ..core.languages import normalize_language

        whiteboard = self.settings.provider.whiteboard
        return RuntimeSceneOptions(
            whiteboard_style=self.settings.planning.whiteboard_style,
            background_color=self.settings.planning.background_color,
            accent_color=self.settings.planning.accent_color,
            show_scene_title=self.settings.planning.show_scene_title,
            preserve_english_terms=(
                normalize_language(self.request.language) == "ar-EG"
                and whiteboard.narrator_ar == "gemini_tts"
            ),
            visual_storytelling=(
                self.settings.planning.visual_storytelling
                or self.settings.planning.professional_visuals
            ),
            professional_visuals=self.settings.planning.professional_visuals,
        )

    def _adapt(self, packages: list[Any], lesson_plan: LessonPlan) -> SceneSet:
        try:
            scene_set = SceneRuntimeAdapter().adapt_lesson(
                packages,
                lesson_plan,
                options=self._runtime_options(),
                language=self.request.language,
            )
            if self.request.owner_id is not None:
                scene_set.owner_id = self.request.owner_id
            return scene_set
        except Exception as exc:
            raise PDFWorkflowStageError("runtime_adaptation", exc) from exc

    def _quality_report(
        self,
        *,
        job_dir: Path | None,
        job_id: str | None,
        lesson_id: str,
        warnings: tuple[str, ...],
        scenes: tuple[dict[str, Any], ...],
        provenance: dict[str, Any],
    ) -> PDFWorkflowResult:
        from ..video.quality_report import evaluate_pdf_workflow

        report = evaluate_pdf_workflow(job_dir=job_dir, workflow_dir=self.output_dir)
        report_path = self.output_dir / QUALITY_REPORT_NAME
        _write_json(report_path, report.to_dict())
        return PDFWorkflowResult(
            status=report.status,
            workflow_dir=self.output_dir,
            lesson_id=lesson_id,
            job_id=job_id,
            lesson_plan_path=self.output_dir / LESSON_PLAN_NAME,
            planning_dir=self.planning_dir,
            final_video=(
                job_dir / "final" / "final.mp4" if job_dir is not None else None
            ),
            quality_report_path=report_path,
            warnings=warnings,
            scenes=scenes,
            provenance=provenance,
            reused_lesson_plan=self._reused_lesson_plan,
            reused_planning=self._reused_planning,
        )

    def _provenance(self, lesson_plan: LessonPlan, result: LessonPlanningResult) -> dict[str, Any]:
        used_ids = {
            source_id
            for scene in lesson_plan.scenes
            for source_id in scene.source_ids
        }
        pages = sorted(
            {
                excerpt.page_number
                for scene in lesson_plan.scenes
                for excerpt in scene.source_excerpts
            }
        )
        return {
            "document_id": result.request.document_id,
            "source_ids_used": sorted(used_ids),
            "source_ids_unused": list(result.source_ids_unused),
            "pages_used": pages,
            "selected_pages": [
                item.label for item in result.request.selected_pages
            ],
        }

    def _write_figure_associations(self, lesson_plan: LessonPlan) -> None:
        if not self._ingested or not self._ingested.figures:
            return
        selected_pages = {
            page.page_number: page.text
            for page in self._ingested.document.pages
            if any(
                page_range.contains(page.page_number)
                for page_range in self._ingested.selected_ranges
            )
        }
        self._figure_associations = associate_figures(
            self._ingested.figures,
            page_texts=selected_pages,
            excerpts=self._ingested.excerpts,
            lesson_plan=lesson_plan,
        )
        if self.request.render_source_figures:
            self._figure_decisions = build_figure_decisions(
                self._figure_associations,
                overrides=tuple(self.request.figure_decisions),
            )
        else:
            self._figure_decisions = tuple(
                FigureUsageDecision(
                    figure_id=association.figure_id,
                    usage="preserve_for_review",
                    reviewed=False,
                    reason="Source-figure rendering is disabled for this job.",
                )
                for association in self._figure_associations
            )
        figures_root = self.output_dir / "figures"
        association_payload = {
            "schema_version": "1.1",
            "lesson_id": lesson_plan.lesson_id,
            "source_pdf_sha256": self._ingested.source_sha256,
            "associations": [
                {
                    **association.to_dict(),
                    "decision": (
                        next(
                            (
                                decision.to_dict()
                                for decision in self._figure_decisions
                                if decision.figure_id == association.figure_id
                            ),
                            None,
                        )
                    ),
                }
                for association in self._figure_associations
            ],
        }
        _write_json(figures_root / "figure_associations.json", association_payload)
        _write_json(
            figures_root / "figure_decisions.json",
            {
                "schema_version": "1.0",
                "lesson_id": lesson_plan.lesson_id,
                "source_pdf_sha256": self._ingested.source_sha256,
                "decisions": [
                    decision.to_dict() for decision in self._figure_decisions
                ],
            },
        )

    def _attach_source_figures(self, scene_set: SceneSet) -> SceneSet:
        if (
            not self._ingested
            or not self._ingested.figures
            or not self._figure_decisions
            or not self.request.render_source_figures
        ):
            return scene_set
        try:
            return attach_source_figures(
                scene_set,
                figures=self._ingested.figures,
                associations=self._figure_associations,
                decisions=self._figure_decisions,
                figures_root=self.output_dir / "figures",
                source_pdf_sha256=self._ingested.source_sha256,
            )
        except Exception as exc:
            raise PDFWorkflowStageError("source_figure_attachment", exc) from exc

    # ------------------------------------------------------------------- run
    def run(
        self,
        *,
        dry_run: bool = False,
        planning_only: bool = False,
        reuse_planning: bool = False,
        job_id: str | None = None,
    ) -> PDFWorkflowResult:
        """Execute the requested workflow mode."""
        if reuse_planning and (dry_run or planning_only):
            # Planning-only reuse is meaningful; dry-run must never touch caches.
            if dry_run:
                raise PDFWorkflowError(
                    "--reuse-planning cannot be combined with --dry-run"
                )
        ingested = self.prepare()
        request = self.planner_request()
        if dry_run:
            warnings = tuple(ingested.document.warnings)
            return PDFWorkflowResult(
                status="dry_run",
                workflow_dir=self.output_dir,
                lesson_id=request.lesson_id,
                warnings=warnings,
                provenance={
                    "document_id": ingested.document_id,
                    "selected_pages": [item.label for item in ingested.selected_ranges],
                    "excerpt_ids": [item.source_id for item in ingested.excerpts],
                },
            )

        if job_id is not None and not _JOB_ID_PATTERN.fullmatch(job_id):
            raise PDFWorkflowError(
                "job_id must start with a letter or digit and use at most 64 "
                "letters, digits, '.', '_', or '-'"
            )
        if job_id is None:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
            base = re.sub(
                r"[^A-Za-z0-9._-]+",
                "-",
                f"pdf-{ingested.document_id}-{stamp}",
            ).strip("-._")
            job_id = (base or "pdf-lesson")[:64]

        result = self.plan_lesson(reuse=reuse_planning)
        lesson_plan = result.lesson_plan
        self._write_figure_associations(lesson_plan)
        packages, planning_dir = self.run_scene_planning(
            lesson_plan, reuse=reuse_planning
        )
        scene_set = self._adapt(packages, lesson_plan)
        scene_set = self._attach_source_figures(scene_set)
        warnings = tuple(
            dict.fromkeys(
                (
                    *ingested.document.warnings,
                    *result.warnings,
                    *self.cache_warnings,
                )
            )
        )
        provenance = self._provenance(lesson_plan, result)
        provenance["rendered_source_figures"] = rendered_source_figures(scene_set)
        provenance["figure_associations"] = [
            association.to_dict() for association in self._figure_associations
        ]
        provenance["figure_decisions"] = [
            decision.to_dict() for decision in self._figure_decisions
        ]
        scene_summaries = tuple(
            {
                "scene_id": package.scene_id,
                "title": brief.title,
                "source_ids": [
                    excerpt.source_id for excerpt in package.source_excerpts
                ],
                "target_duration_seconds": brief.target_duration_seconds,
                "predicted_duration_seconds": (
                    package.timeline.total_duration_seconds
                ),
                "planned_duration_seconds": package.timeline.total_duration_seconds,
                "source_figures": [
                    figure.model_dump(mode="json")
                    for figure in scene_set.scenes[index].visual.source_figures
                ],
            }
            for index, (package, brief) in enumerate(
                zip(packages, lesson_plan.scenes)
            )
        )
        duration_by_scene = {
            item["scene_id"]: {
                "target_duration_seconds": item["target_duration_seconds"],
                "predicted_duration_seconds": item["predicted_duration_seconds"],
            }
            for item in scene_summaries
        }
        if planning_only:
            quality = self._quality_report(
                job_dir=None,
                job_id=None,
                lesson_id=lesson_plan.lesson_id,
                warnings=warnings,
                scenes=scene_summaries,
                provenance=provenance,
            )
            return PDFWorkflowResult(
                status="planned",
                workflow_dir=quality.workflow_dir,
                lesson_id=lesson_plan.lesson_id,
                job_id=None,
                lesson_plan_path=quality.lesson_plan_path,
                planning_dir=planning_dir,
                final_video=None,
                quality_report_path=quality.quality_report_path,
                warnings=warnings,
                scenes=scene_summaries,
                provenance=provenance,
                reused_lesson_plan=self._reused_lesson_plan,
                reused_planning=self._reused_planning,
            )

        # Persist approved source figures beside the media job so resume can
        # load the exact same assets without absolute paths in the scene contract.
        media_job_dir = self.settings.storage_root / "jobs" / job_id
        for scene in scene_set.scenes:
            for figure in scene.visual.source_figures:
                source = (self.output_dir / figure.artifact_key).resolve()
                target = (media_job_dir / figure.artifact_key).resolve()
                try:
                    target.relative_to(media_job_dir.resolve())
                except ValueError as exc:
                    raise PDFWorkflowError(
                        "source figure artifact would escape the job directory"
                    ) from exc
                if not source.is_file():
                    raise PDFWorkflowError(
                        f"source figure asset is missing: {figure.figure_id}"
                    )
                target.parent.mkdir(parents=True, exist_ok=True)
                if not target.is_file():
                    target.write_bytes(source.read_bytes())
        try:
            components = build_runtime_pipeline(
                self.settings,
                progress_callback=self._progress_callback,
                cancellation_check=self._cancellation_check,
                sleep=self._sleep,
                scene_cache_enabled=self._scene_cache_enabled,
                source_root=media_job_dir,
                language=self.request.language,
            )
            components.media_tools.ensure_available()
            job = components.orchestrator.run(scene_set, job_id=job_id)
        except Exception as exc:
            # Preserve evidence from a partially completed job.
            job_dir = self.settings.storage_root / "jobs" / job_id
            try:
                self._quality_report(
                    job_dir=job_dir if job_dir.is_dir() else None,
                    job_id=job_id,
                    lesson_id=lesson_plan.lesson_id,
                    warnings=warnings,
                    scenes=scene_summaries,
                    provenance=provenance,
                )
            except Exception as report_exc:
                logger.warning(
                    "Failed to preserve a quality report for a failed job",
                    extra={
                        "job_id": job_id,
                        "error": f"{type(report_exc).__name__}: {report_exc}",
                    },
                )
            raise PDFWorkflowStageError("media_pipeline", exc) from exc

        job_dir = self.settings.storage_root / "jobs" / job.job_id
        scened = tuple(
            {
                "scene_id": scene.scene_id,
                "status": scene.status.value,
                "target_duration_seconds": duration_by_scene.get(
                    scene.scene_id, {}
                ).get("target_duration_seconds"),
                "predicted_duration_seconds": duration_by_scene.get(
                    scene.scene_id, {}
                ).get("predicted_duration_seconds"),
                "measured_duration_seconds": (
                    scene.media.video.duration_seconds
                    if scene.media.video is not None
                    else None
                ),
                "blocking_validation_failures": (
                    scene.validation.blocking_failure_count
                    if scene.validation is not None
                    else None
                ),
            }
            for scene in scene_set.ordered_scenes
        )
        final_video = (
            components.storage.absolute_path(job.final_video_key)
            if job.final_video_key
            else None
        )
        quality = self._quality_report(
            job_dir=job_dir,
            job_id=job.job_id,
            lesson_id=lesson_plan.lesson_id,
            warnings=warnings,
            scenes=scened,
            provenance=provenance,
        )
        return PDFWorkflowResult(
            status=quality.status,
            workflow_dir=quality.workflow_dir,
            lesson_id=lesson_plan.lesson_id,
            job_id=job.job_id,
            lesson_plan_path=quality.lesson_plan_path,
            planning_dir=planning_dir,
            final_video=final_video,
            quality_report_path=quality.quality_report_path,
            warnings=warnings,
            scenes=scened,
            provenance=provenance,
            reused_lesson_plan=self._reused_lesson_plan,
            reused_planning=self._reused_planning,
        )


__all__ = [
    "INGESTION_MANIFEST_NAME",
    "LESSON_PLAN_META_NAME",
    "LESSON_PLAN_NAME",
    "PDF_WORKFLOW_SCHEMA_VERSION",
    "PLANNING_DIR_NAME",
    "QUALITY_REPORT_NAME",
    "IngestedPDF",
    "PDFWorkflow",
    "PDFWorkflowError",
    "PDFWorkflowRequest",
    "PDFWorkflowResult",
    "PDFWorkflowStageError",
    "WorkflowCacheError",
]
