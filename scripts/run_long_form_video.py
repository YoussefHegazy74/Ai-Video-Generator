#!/usr/bin/env python
"""Generate a chapter-based long-form educational video from a PDF."""

from __future__ import annotations

import argparse
import json
import signal
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_video_generator.core.logging import configure_logging, get_logger
from ai_video_generator.core.settings import load_settings
from ai_video_generator.ingestion.page_extractor import parse_page_ranges
from ai_video_generator.long_form.models import LongFormLessonPlan
from ai_video_generator.long_form.orchestrator import (
    LongFormError,
    LongFormOrchestrator,
    LongFormQuotaExhausted,
)
from ai_video_generator.long_form.planner import (
    LongFormPlanningError,
    build_long_form_plan,
)

logger = get_logger(__name__)


def _args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--duration", type=float, required=True)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--title", default=None)
    parser.add_argument("--pages", default=None)
    parser.add_argument("--language", default="en")
    parser.add_argument("--resume", action="store_true", default=True)
    parser.add_argument("--force-rebuild", action="store_true")
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=360)
    parser.add_argument("--fps", type=int, default=12)
    parser.add_argument("--plain-logs", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _args(argv)
    settings = load_settings()
    configure_logging(settings.log_level, json_logs=not args.plain_logs)
    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    plan_path = output_dir / "long_form_plan.json"
    pdf_path = Path(args.pdf).expanduser().resolve()
    if not pdf_path.is_file():
        print(json.dumps({"status": "error", "error": "PDF file not found"}))
        return 1
    ranges = tuple(parse_page_ranges(args.pages)) if args.pages else None
    try:
        if plan_path.is_file() and args.resume and not args.force_rebuild:
            plan = LongFormLessonPlan.from_dict(
                json.loads(plan_path.read_text(encoding="utf-8"))
            )
        else:
            plan = build_long_form_plan(
                pdf_path,
                requested_duration_seconds=float(args.duration),
                lesson_id=f"lesson-{args.job_id}"[:128],
                lesson_title=args.title,
                page_ranges=ranges,
                language=args.language,
            )
            plan_path.write_text(
                json.dumps(plan.to_dict(), indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
    except LongFormPlanningError as exc:
        print(json.dumps({"status": "error", "stage": "planning", "error": str(exc)}))
        return 1

    cancelled = {"value": False}

    def _signal_handler(signum, frame):  # noqa: ARG001
        cancelled["value"] = True

    old_term = signal.signal(signal.SIGTERM, _signal_handler)
    old_int = signal.signal(signal.SIGINT, _signal_handler)

    def progress(message: str, extra: dict) -> None:
        payload = {"event": "long_form_progress", "message": message, **extra}
        print(json.dumps(payload, ensure_ascii=False, default=str), flush=True)

    orchestrator = LongFormOrchestrator(
        plan,
        settings,
        output_dir,
        job_id=args.job_id,
        pdf_path=pdf_path,
        progress_callback=progress,
        cancellation_check=lambda: cancelled["value"],
        force_rebuild=args.force_rebuild,
        width=args.width,
        height=args.height,
        fps=args.fps,
    )
    try:
        state = orchestrator.run(resume=not args.force_rebuild)
    except LongFormQuotaExhausted as exc:
        print(json.dumps({"status": "quota_exhausted", "error": str(exc)}))
        return 2
    except LongFormError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 1
    finally:
        signal.signal(signal.SIGTERM, old_term)
        signal.signal(signal.SIGINT, old_int)

    quality_path = output_dir / "quality_report.json"
    quality = {}
    try:
        quality = json.loads(quality_path.read_text(encoding="utf-8"))
    except Exception:
        quality = {}
    print(
        json.dumps(
            {
                "status": state.get("status"),
                "job_id": args.job_id,
                "final_video": state.get("final_video"),
                "measured_duration_seconds": state.get(
                    "measured_duration_seconds"
                ),
                "quality_status": quality.get("status"),
                "chapters": [
                    {
                        "chapter_id": item.get("chapter_id"),
                        "status": item.get("status"),
                        "duration_seconds": item.get("duration_seconds"),
                    }
                    for item in state.get("chapters", {}).values()
                ],
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0 if state.get("status") == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
