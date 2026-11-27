#!/usr/bin/env python
"""Generate a narrated whiteboard video from selected pages of a text PDF.

Workflow:

    PDF validation -> page selection -> source excerpts
      -> LLM LessonPlan -> deterministic validation
      -> existing Script/Whiteboard/Visual planning
      -> ScenePackager -> SceneRuntimeAdapter
      -> deterministic renderer + flite narration + FFmpeg assembly
      -> final MP4 + deterministic quality report

Examples:

    # Inspect what would be extracted and planned (no LLM calls)
    python scripts/run_pdf_to_video.py --pdf examples/mini_lesson.pdf --pages 1-2 --dry-run

    # Generate and validate the LessonPlan and scene-planning artifacts only
    python scripts/run_pdf_to_video.py --pdf examples/mini_lesson.pdf --pages 1-2 \
        --duration 30 --planning-only

    # Render the full video, then reuse planning for a second render
    python scripts/run_pdf_to_video.py --pdf examples/mini_lesson.pdf --pages 1-2 \
        --duration 30 --job-id pdf-demo
    python scripts/run_pdf_to_video.py --pdf examples/mini_lesson.pdf --pages 1-2 \
        --duration 30 --job-id pdf-demo-r2 --reuse-planning

Scanned/image-only PDFs are reported as requiring OCR; OCR is not included.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
SCRIPTS = Path(__file__).resolve().parent
for extra_path in (SRC, SCRIPTS):
    if str(extra_path) not in sys.path:
        sys.path.insert(0, str(extra_path))

from ai_video_generator.agents.scene_planning.errors import (  # noqa: E402
    ScenePlanningError,
)
from ai_video_generator.core.exceptions import AppError  # noqa: E402
from ai_video_generator.core.logging import configure_logging, get_logger  # noqa: E402
from ai_video_generator.core.settings import load_settings  # noqa: E402
from ai_video_generator.ingestion.page_extractor import parse_page_ranges  # noqa: E402
from ai_video_generator.models.lesson_plan import AudienceLevel  # noqa: E402
from ai_video_generator.video.figure_integration import load_decisions as load_figure_decisions
from ai_video_generator.services.pdf_workflow import (  # noqa: E402
    PDFWorkflow,
    PDFWorkflowError,
    PDFWorkflowRequest,
)

from _shared import apply_overrides, resolve_input_path  # noqa: E402

logger = get_logger(__name__)
_ID_SAFE = re.compile(r"[^A-Za-z0-9._:-]+")


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--pdf", required=True, help="Path to a text-based PDF")
    parser.add_argument(
        "--pages",
        default=None,
        help="Page selection such as 1-2 or 1-3,5 (default: all pages)",
    )
    parser.add_argument("--title", default=None, help="Fixed lesson title")
    parser.add_argument(
        "--document-title",
        default=None,
        help="Source document title (default: PDF metadata or filename)",
    )
    parser.add_argument(
        "--document-id",
        default=None,
        help="Stable document ID used in source provenance (default: filename stem)",
    )
    parser.add_argument("--lesson-id", default=None, help="Optional lesson ID")
    parser.add_argument(
        "--language", default="en", help="Lesson/narration language (default: en)"
    )
    parser.add_argument(
        "--level",
        choices=[level.value for level in AudienceLevel],
        default=AudienceLevel.BEGINNER.value,
        help="Target learner level (default: beginner)",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=60.0,
        help="Requested total lesson duration in seconds (default: 60)",
    )
    parser.add_argument(
        "--style",
        default="clear step-by-step explanation",
        help="Teaching style passed to the planning agents",
    )
    parser.add_argument(
        "--style-guidance",
        default="",
        help="Optional additional style guidance",
    )
    parser.add_argument(
        "--objective",
        action="append",
        default=None,
        help="Requested learning objective (repeatable)",
    )
    parser.add_argument(
        "--ocr-language",
        default=None,
        help="OCR empty selected pages with a local Tesseract language (e.g. eng, ara, eng+ara)",
    )
    parser.add_argument(
        "--max-scenes",
        type=int,
        default=5,
        help="Maximum number of lesson scenes (1-8, default: 5)",
    )
    parser.add_argument(
        "--max-chars-per-page",
        type=int,
        default=4000,
        help=(
            "Maximum source characters retained per page before planning "
            "(default: 4000; raise for dense long-form source pages)"
        ),
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help=(
            "Workflow artifact directory for ingestion, lesson plan, planning cache, "
            "and quality report (default: artifacts/pdf_runs/<pdf-stem>)"
        ),
    )
    parser.add_argument(
        "--job-id",
        default=None,
        help="Media job ID (default: pdf-<document>-<UTC timestamp>)",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Extract and inspect the PDF and planned request without LLM calls",
    )
    mode.add_argument(
        "--planning-only",
        action="store_true",
        help="Generate/validate the LessonPlan and scene planning without media",
    )
    parser.add_argument(
        "--reuse-planning",
        action="store_true",
        help=(
            "Reuse cached LessonPlan and planning artifacts only if their input, "
            "model, prompt, and configuration fingerprints match"
        ),
    )
    parser.add_argument(
        "--config-dir",
        default=None,
        help="Configuration directory (default: <repo>/config)",
    )
    parser.add_argument(
        "--provider",
        choices=["deterministic_whiteboard", "gemini_omni"],
        default=None,
        help="Override the configured media provider",
    )
    parser.add_argument("--width", type=int, default=None, help="Output width")
    parser.add_argument("--height", type=int, default=None, help="Output height")
    parser.add_argument("--fps", type=int, default=None, help="Output frame rate")
    parser.add_argument("--no-intro", action="store_true", help="Disable intro card")
    parser.add_argument("--no-outro", action="store_true", help="Disable outro card")
    parser.add_argument(
        "--plain-logs", action="store_true", help="Use plain text logs instead of JSON"
    )
    parser.add_argument(
        "--log-level", default=None, help="Override the configured log level"
    )
    parser.add_argument(
        "--cancel-file",
        default=None,
        help="Cancellation flag file; creating it requests a cooperative stop",
    )
    parser.add_argument(
        "--force-rebuild",
        action="store_true",
        help="Ignore verified scene clips in the cross-job render cache",
    )
    parser.add_argument(
        "--owner-id",
        default=None,
        help="Immutable owner identifier persisted in job manifests",
    )
    parser.add_argument(
        "--usage-json",
        default=None,
        help="Write provider token-usage records to this JSON file",
    )
    parser.add_argument(
        "--figure-decisions",
        default=None,
        help="Reviewed source-figure decisions JSON",
    )
    parser.add_argument(
        "--no-source-figures",
        action="store_true",
        help="Extract figures for review but never render them",
    )
    args = parser.parse_args(argv)
    if args.reuse_planning and args.dry_run:
        parser.error("--reuse-planning cannot be combined with --dry-run")
    if args.max_scenes < 1 or args.max_scenes > 8:
        parser.error("--max-scenes must be between 1 and 8")
    return args


def _default_output_dir(pdf_path: Path) -> Path:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", pdf_path.stem).strip("-._") or "document"
    return ROOT / "artifacts" / "pdf_runs" / stem


def _default_job_id(pdf_path: Path) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", pdf_path.stem).strip("-._") or "document"
    stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    return f"pdf-{stem}-{stamp}"[:64]


def _write_usage(path: str | None, workflow, settings) -> None:
    if not path:
        return
    try:
        client = workflow._get_llm_client()
        usage_history = list(getattr(client, "usage_history", []))
        list_cost_usd = getattr(client, "list_cost_usd", None)
        session_id = getattr(client, "session_id", None)
    except Exception:
        usage_history = []
        list_cost_usd = None
        session_id = None
    usage_path = Path(path).expanduser().resolve()
    usage_path.parent.mkdir(parents=True, exist_ok=True)
    usage_path.write_text(
        json.dumps(
            {
                "provider": settings.llm.provider,
                "model": settings.llm.selected_model,
                "list_cost_usd": list_cost_usd,
                "session_id": session_id,
                "requests": usage_history,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )


def _print(payload: dict) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        settings = load_settings(config_dir=args.config_dir)
        settings = apply_overrides(settings, args)
        configure_logging(
            args.log_level or settings.log_level,
            json_logs=not args.plain_logs,
        )

        pdf_path = resolve_input_path(args.pdf)
        output_dir = (
            Path(args.output_dir).expanduser().resolve()
            if args.output_dir
            else _default_output_dir(pdf_path)
        )
        page_ranges = (
            parse_page_ranges(args.pages) if args.pages else None
        )
        request = PDFWorkflowRequest(
            pdf_path=pdf_path,
            page_ranges=page_ranges,
            document_id=args.document_id,
            document_title=args.document_title,
            lesson_id=args.lesson_id,
            lesson_title=args.title,
            language=args.language,
            audience_level=AudienceLevel(args.level),
            requested_duration_seconds=args.duration,
            teaching_style=args.style,
            style_guidance=args.style_guidance,
            learning_objectives=tuple(args.objective or ()),
            max_scenes=args.max_scenes,
            max_chars_per_page=args.max_chars_per_page,
            ocr_language=args.ocr_language,
            render_source_figures=not args.no_source_figures,
            owner_id=args.owner_id,
            figure_decisions=(
                load_figure_decisions(args.figure_decisions)
                if args.figure_decisions
                else ()
            ),
        )

        cancel_path = (
            Path(args.cancel_file).expanduser().resolve()
            if args.cancel_file
            else None
        )

        def cancellation_check() -> bool:
            return bool(cancel_path and cancel_path.exists())

        def progress_callback(job, message: str) -> None:
            logger.info(
                "Pipeline progress",
                extra={
                    "job_id": job.job_id,
                    "stage": job.stage.value,
                    "progress_percent": job.progress_percent,
                    "progress_message": message,
                },
            )

        workflow = PDFWorkflow(
            request,
            settings,
            output_dir,
            progress_callback=progress_callback,
            cancellation_check=cancellation_check,
            sleep=time.sleep,
            scene_cache_enabled=(False if args.force_rebuild else None),
        )
        job_id = (
            None
            if args.dry_run or args.planning_only
            else (args.job_id or _default_job_id(pdf_path))
        )
        result = workflow.run(
            dry_run=args.dry_run,
            planning_only=args.planning_only,
            reuse_planning=args.reuse_planning,
            job_id=job_id,
        )
        _write_usage(args.usage_json, workflow, settings)
        try:
            client = workflow._get_llm_client()
            usage_history = list(getattr(client, "usage_history", []))
        except Exception:
            usage_history = []
        payload = result.to_dict()
        payload["llm_usage"] = usage_history
        payload.update(
            {
                "provider": settings.llm.provider,
                "model": settings.llm.selected_model,
                "requested_duration_seconds": args.duration,
                "language": args.language,
                "audience_level": args.level,
            }
        )
        if args.dry_run:
            planner_request = workflow.planner_request()
            payload["planned_request"] = {
                "document_title": planner_request.document_title,
                "selected_pages": [
                    page_range.label for page_range in planner_request.selected_pages
                ],
                "source_excerpts": [
                    {
                        "source_id": excerpt.source_id,
                        "page_number": excerpt.page_number,
                        "section_title": excerpt.reference.section_title,
                        "char_count": len(excerpt.text),
                        "preview": " ".join(excerpt.text.split())[:160],
                    }
                    for excerpt in planner_request.source_excerpts
                ],
                "requested_duration_seconds": (
                    planner_request.requested_duration_seconds
                ),
            }
        _print(payload)
        if result.status == "failed":
            return 1
        return 0
    except (
        PDFWorkflowError,
        AppError,
        ScenePlanningError,
        ValueError,
        OSError,
    ) as exc:
        stage = getattr(exc, "stage", None)
        logger.error(
            "PDF-to-video workflow aborted",
            extra={
                "error": f"{type(exc).__name__}: {exc}",
                **({"stage": stage} if stage else {}),
            },
        )
        if "workflow" in locals():
            _write_usage(args.usage_json, workflow, settings)
        payload = {
            "status": "error",
            "error": f"{type(exc).__name__}: {exc}",
        }
        if stage:
            payload["stage"] = stage
        cause = getattr(exc, "cause", None)
        if cause is not None:
            payload["cause"] = f"{type(cause).__name__}: {cause}"
        _print(payload)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
