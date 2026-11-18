"""Educational benchmark runner and report builder.

Two modes are supported:

- ``evaluate``: evaluate existing workflow/job artifacts without generating media;
- ``render``: compile an authored benchmark case into the real ``SceneSet``
  contract, render with the deterministic whiteboard provider and local TTS,
  validate, assemble, and then evaluate the final MP4.

``render`` is an offline authored-plan benchmark, not a live LLM planning run.
The mode is recorded explicitly in every result.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from PIL import Image, ImageDraw

from ai_video_generator.core.constants import TransitionStyle
from ai_video_generator.core.settings import AppSettings, load_settings
from ai_video_generator.models.lesson_plan import (
    LessonPlan,
    PersonalizationBrief,
    SceneBrief,
)
from ai_video_generator.models.source import (
    PageRange,
    SourceExcerpt,
    SourceReference as SourceExcerptReference,
)
from ai_video_generator.services.pipeline_factory import build_runtime_pipeline
from ai_video_generator.video.generation_contract import (
    DrawingActionSpec,
    DrawingPoint,
    SceneSet,
    SceneSpec,
    SourceFigureSpec,
    SourceReference,
    TextElement,
    VisualSpec,
)

from .benchmark import BenchmarkCase, BenchmarkSuite
from .validators import CaseEvaluation, evaluate_case

THREE_POINT_ACTIONS = {
    "draw_line",
    "draw_arrow",
    "draw_rectangle",
    "draw_circle",
}
PATH_ACTIONS = {"draw_path"}


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_text(text: str) -> str:
    return _sha256_bytes(text.encode("utf-8"))


def _source_excerpts(case: BenchmarkCase) -> tuple[SourceExcerpt, ...]:
    return tuple(
        SourceExcerpt(
            source_id=item.source_id,
            reference=SourceExcerptReference(
                document_id=case.source_document_id,
                page_number=item.page_number,
                section_title=item.section_title,
                anchor=item.source_id,
            ),
            text=item.text,
        )
        for item in case.excerpts
    )


def _build_lesson_plan(case: BenchmarkCase) -> LessonPlan:
    media = case.media or {}
    scenes_raw = media.get("scenes") or []
    if not isinstance(scenes_raw, list) or not scenes_raw:
        raise ValueError(f"case {case.case_id} has no media scenes")
    excerpts = _source_excerpts(case)
    by_id = {item.source_id: item for item in excerpts}
    objectives = tuple(
        str(item) for item in (media.get("objectives") or case.expected_objectives)
    )
    scenes: list[SceneBrief] = []
    for index, raw in enumerate(scenes_raw, start=1):
        if not isinstance(raw, Mapping):
            raise ValueError(f"case {case.case_id} has a malformed media scene")
        source_ids = [str(item) for item in raw.get("source_ids") or []]
        scene_excerpts = tuple(by_id[item] for item in source_ids if item in by_id)
        if not scene_excerpts:
            scene_excerpts = excerpts
        covered = tuple(
            str(item) for item in raw.get("covered_objectives") or []
        )
        unknown = [item for item in covered if item not in objectives]
        if unknown:
            raise ValueError(
                f"case {case.case_id} scene {raw.get('scene_id')} covers unknown "
                f"objectives: {unknown}"
            )
        scenes.append(
            SceneBrief(
                scene_id=str(raw.get("scene_id") or f"scene-{index:03d}"),
                sequence=index,
                title=str(raw.get("title") or f"Scene {index}"),
                objective=str(raw.get("learning_objective") or ""),
                topics=tuple(
                    str(item) for item in raw.get("topics") or []
                )
                or case.essential_concepts[:3],
                target_duration_seconds=float(
                    raw.get("target_duration_seconds") or 8.0
                ),
                source_excerpts=scene_excerpts,
                covered_objectives=covered,
            )
        )
    pages = max((item.page_number for item in case.excerpts), default=1)
    return LessonPlan(
        lesson_id=f"lesson-{case.case_id}",
        title=str(media.get("lesson_title") or case.title),
        description=str(media.get("description") or case.title),
        learning_objectives=objectives,
        prerequisites=tuple(str(item) for item in media.get("prerequisites") or []),
        selected_pages=(PageRange(1, pages),),
        preferences=PersonalizationBrief(
            audience_level="beginner",
            language="en",
            teaching_style="clear step-by-step explanation",
            style_guidance="Preserve source facts and mathematical notation.",
        ),
        scenes=tuple(scenes),
    )


def _text_kind(value: str) -> str:
    return value if value in {"title", "body", "code", "equation", "label", "caption"} else "body"


def _build_source_figure(
    case: BenchmarkCase, run_dir: Path, scene_raw: Mapping[str, Any]
) -> SourceFigureSpec | None:
    spec = scene_raw.get("figure")
    if not isinstance(spec, Mapping):
        return None
    figures_dir = run_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)
    image_path = figures_dir / "fig-p1-1.png"
    image = Image.new("RGB", (420, 420), (248, 250, 252))
    draw = ImageDraw.Draw(image)
    draw.ellipse((45, 45, 375, 375), fill=(214, 92, 48))
    draw.line((45, 210, 375, 210), fill=(248, 250, 252), width=6)
    draw.line((210, 45, 210, 375), fill=(248, 250, 252), width=6)
    draw.pieslice((45, 45, 375, 375), 270, 360, fill=(85, 91, 61))
    image.save(image_path)
    digest = _sha256_bytes(image_path.read_bytes())
    return SourceFigureSpec(
        figure_id="fig-p1-1",
        page_number=1,
        source_pdf_sha256=_sha256_text(
            "\n".join(item.text for item in case.excerpts)
        ),
        figure_sha256=digest,
        artifact_key=f"figures/{image_path.name}",
        mime_type="image/png",
        width=420,
        height=420,
        caption=str(spec.get("caption") or "Source figure"),
        extraction_method="pdf_embedded_image",
        source_origin="pdf_embedded_figure",
        visual_origin="extracted_image",
        ai_interpretation=False,
        association_confidence="confirmed",
        association_source=str(spec.get("association_source") or ""),
        source_excerpt=str(spec.get("source_excerpt") or ""),
        usage="source_with_explanation",
        layout="side_by_side",
        reviewed=True,
        decision_reason="Benchmark source figure reviewed and approved.",
    )


def _build_scene_set(case: BenchmarkCase, run_dir: Path) -> SceneSet:
    media = case.media or {}
    scenes_raw = media.get("scenes") or []
    excerpts = _source_excerpts(case)
    by_id = {item.source_id: item for item in excerpts}
    scenes: list[SceneSpec] = []
    for index, raw in enumerate(scenes_raw):
        if not isinstance(raw, Mapping):
            raise ValueError("malformed media scene")
        text_elements = [
            TextElement(
                text=str(item.get("text") or ""),
                kind=_text_kind(str(item.get("kind") or "body")),
                emphasis=bool(item.get("emphasis", False)),
            )
            for item in raw.get("text_elements") or []
            if isinstance(item, Mapping) and str(item.get("text") or "").strip()
        ]
        actions: list[DrawingActionSpec] = []
        for order, action in enumerate(raw.get("drawing_actions") or [], start=1):
            if not isinstance(action, Mapping):
                continue
            action_type = str(action.get("action_type") or "write_text")
            points = [
                DrawingPoint(x=float(point[0]), y=float(point[1]))
                for point in action.get("points") or []
                if isinstance(point, (list, tuple)) and len(point) == 2
            ]
            if action_type in {"write_text", "write_equation"}:
                text = str(action.get("text") or "")
                if not text:
                    continue
                actions.append(
                    DrawingActionSpec(
                        action_id=f"act-{order}",
                        action_type=action_type,
                        order=order,
                        text=text,
                        start_fraction=0.0,
                        end_fraction=1.0,
                    )
                )
            elif action_type in THREE_POINT_ACTIONS and len(points) == 2:
                actions.append(
                    DrawingActionSpec(
                        action_id=f"act-{order}",
                        action_type=action_type,
                        order=order,
                        points=points,
                        label=(
                            str(action.get("label"))
                            if action.get("label") is not None
                            else None
                        ),
                        start_fraction=0.0,
                        end_fraction=1.0,
                    )
                )
            elif action_type in PATH_ACTIONS and len(points) >= 2:
                actions.append(
                    DrawingActionSpec(
                        action_id=f"act-{order}",
                        action_type=action_type,
                        order=order,
                        points=points,
                        label=(
                            str(action.get("label"))
                            if action.get("label") is not None
                            else None
                        ),
                        start_fraction=0.0,
                        end_fraction=1.0,
                    )
                )
        figure = _build_source_figure(case, run_dir, raw)
        source_ids = [str(item) for item in raw.get("source_ids") or []]
        scene_excerpts = tuple(by_id[item] for item in source_ids if item in by_id)
        if not scene_excerpts:
            scene_excerpts = excerpts
        scenes.append(
            SceneSpec(
                scene_id=str(raw.get("scene_id") or f"scene-{index + 1:03d}"),
                scene_index=index,
                title=str(raw.get("title") or f"Scene {index + 1}"),
                learning_objective=str(raw.get("learning_objective") or ""),
                section_title=(
                    str(raw.get("section_title"))
                    if raw.get("section_title")
                    else None
                ),
                source_references=[
                    SourceReference(
                        document_id=case.source_document_id,
                        page_numbers=[item.page_number],
                        reference=item.reference.section_title or item.source_id,
                        excerpt=item.text,
                    )
                    for item in scene_excerpts
                ],
                narration=str(raw.get("narration") or ""),
                visual=VisualSpec(
                    whiteboard_style="clean_whiteboard",
                    background_color="#F8FAFC",
                    accent_color="#2563EB",
                    instructions=[
                        str(raw.get("learning_objective") or "Teach the scene.")
                    ],
                    text_elements=text_elements,
                    drawing_actions=actions,
                    source_figures=[figure] if figure else [],
                    show_scene_title=True,
                ),
                target_duration_seconds=float(
                    raw.get("target_duration_seconds") or 8.0
                ),
            )
        )
    return SceneSet(
        project_id=f"bench-{case.case_id}",
        course_title=str(media.get("lesson_title") or case.title),
        expected_style="clean_whiteboard",
        scenes=scenes,
    )


def _benchmark_settings(output_root: Path) -> AppSettings:
    settings = load_settings(config_dir=Path(__file__).resolve().parents[3] / "config")
    storage = settings.storage.model_copy(
        update={
            "root": output_root / "artifacts",
            "temp_root": output_root / "work",
            "registry_path": output_root / "artifacts" / "registry.json",
        }
    )
    return settings.model_copy(
        update={
            "storage": storage,
            "provider": settings.provider.model_copy(
                update={
                    "id": "deterministic_whiteboard",
                    "whiteboard": settings.provider.whiteboard.model_copy(
                        update={"width": 640, "height": 360, "fps": 12}
                    ),
                }
            ),
            "generation": settings.generation.model_copy(
                update={"max_attempts": 1, "max_validation_attempts": 1}
            ),
            "planning": settings.planning.model_copy(
                update={
                    "min_scene_duration_seconds": 2.0,
                    "max_scene_duration_seconds": 60.0,
                    "calibrate_script_durations": False,
                }
            ),
            "validation": settings.validation.model_copy(
                update={
                    "min_scene_duration_seconds": 2.0,
                    "max_scene_duration_seconds": 60.0,
                    "duration_warning_tolerance_seconds": 2.0,
                    "duration_failure_tolerance_seconds": 4.0,
                    "min_width": 320,
                    "min_height": 180,
                    "min_fps": 8.0,
                }
            ),
            "assembly": settings.assembly.model_copy(
                update={
                    "include_intro": False,
                    "include_outro": False,
                    "show_scene_titles": True,
                    "show_progress": True,
                    "width": 640,
                    "height": 360,
                    "fps": 12,
                    "transition": TransitionStyle.CUT,
                }
            ),
        }
    )


@dataclass(slots=True)
class CaseRun:
    case: BenchmarkCase
    run_id: str
    run_dir: Path
    evaluation: CaseEvaluation
    job_id: str | None = None
    job_status: str | None = None
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case.case_id,
            "subject": self.case.subject,
            "difficulty": self.case.difficulty,
            "title": self.case.title,
            "expected_objectives": list(self.case.expected_objectives),
            "essential_concepts": list(self.case.essential_concepts),
            "required_facts": list(self.case.required_facts),
            "required_formulas": list(self.case.required_formulas),
            "expected_diagrams": list(self.case.expected_diagrams),
            "source_excerpts": [item.to_dict() for item in self.case.excerpts],
            "run_id": self.run_id,
            "run_dir": str(self.run_dir),
            "job_id": self.job_id,
            "job_status": self.job_status,
            "metrics": self.metrics,
            "evaluation": self.evaluation.to_dict(),
        }


def _stage_seconds(events: list[dict[str, Any]]) -> dict[str, float]:
    """Estimate stage durations from timestamped progress transitions."""
    if len(events) < 2:
        return {}
    parsed = []
    for event in events:
        try:
            parsed.append(
                (
                    datetime.fromisoformat(str(event.get("at"))),
                    str(event.get("stage") or "unknown"),
                )
            )
        except Exception:
            continue
    durations: dict[str, float] = {}
    for index in range(len(parsed) - 1):
        start, stage = parsed[index]
        end, _next_stage = parsed[index + 1]
        seconds = max(0.0, (end - start).total_seconds())
        durations[stage] = round(durations.get(stage, 0.0) + seconds, 4)
    return durations


def benchmark_run_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"bench-{stamp}"


def render_case(
    case: BenchmarkCase,
    *,
    output_root: Path | str,
    run_id: str,
    evaluation_video: bool = True,
) -> CaseRun:
    if not case.media:
        raise ValueError(f"case {case.case_id} has no authored media specification")
    root = Path(output_root).expanduser().resolve()
    run_dir = root / run_id / case.case_id
    run_dir.mkdir(parents=True, exist_ok=True)
    lesson_plan = _build_lesson_plan(case)
    scene_set = _build_scene_set(case, run_dir)
    (run_dir / "lesson_plan.json").write_text(
        json.dumps(lesson_plan.to_dict(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    settings = _benchmark_settings(run_dir)
    job_id = f"bench-{case.case_id}"[:64]
    job_dir = settings.storage_root / "jobs" / job_id
    # Mirror the PDF workflow: approved figures live beside the media job so
    # rendering, resume, and final-video inspection use one source root.
    for scene in scene_set.scenes:
        for figure in scene.visual.source_figures:
            source = (run_dir / figure.artifact_key).resolve()
            target = (job_dir / figure.artifact_key).resolve()
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read_bytes())
    progress_events: list[dict[str, Any]] = []

    def progress(job, message: str) -> None:
        progress_events.append(
            {
                "at": datetime.now(timezone.utc).isoformat(),
                "stage": job.stage.value,
                "message": message,
                "progress_percent": job.progress_percent,
            }
        )

    started = time.monotonic()
    started_at = datetime.now(timezone.utc).isoformat()
    components = build_runtime_pipeline(
        settings,
        progress_callback=progress,
        sleep=lambda _: None,
        scene_cache_enabled=False,
        source_root=job_dir,
    )
    components.media_tools.ensure_available()
    job = components.orchestrator.run(scene_set, job_id=job_id)
    render_seconds = time.monotonic() - started
    evaluation_started = time.monotonic()
    evaluation = evaluate_case(
        case,
        workflow_dir=run_dir,
        job_dir=job_dir,
        mode="offline_render_authored_plan",
        benchmark_version="1.0.0",
        evaluation_dir=job_dir / "quality" / "evaluation" / run_id,
        evaluate_video=evaluation_video,
        metrics={
            "render_seconds": round(render_seconds, 4),
            "progress_events": len(progress_events),
        },
        run_context={
            "started_at": started_at,
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "provider": settings.provider.id,
            "model": "local_deterministic_renderer",
            "prompt_versions": {
                "lesson_planner": "not_run_authored_plan",
                "script": "not_run_authored_plan",
                "whiteboard": "not_run_authored_plan",
                "visual": "not_run_authored_plan",
            },
            "schema_versions": {
                "benchmark": "1.0",
                "lesson_plan": "1.0",
                "scene_spec": "1.0",
            },
            "cache_status": "scene_cache_disabled",
        },
    )
    evaluation.metrics.update(
        {
            "render_seconds": round(render_seconds, 4),
            "stage_seconds": _stage_seconds(progress_events),
            "evaluation_seconds": round(time.monotonic() - evaluation_started, 4),
            "job_status": job.status.value,
            "scene_count": len(scene_set.scenes),
            "video_duration_seconds": (
                (evaluation.video.metrics or {}).get("duration_seconds")
                if evaluation.video
                else None
            ),
        }
    )
    evaluation_dir = job_dir / "quality" / "evaluation" / run_id
    evaluation_dir.mkdir(parents=True, exist_ok=True)
    (evaluation_dir / "evaluation.json").write_text(
        json.dumps(evaluation.to_dict(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return CaseRun(
        case=case,
        run_id=run_id,
        run_dir=run_dir,
        evaluation=evaluation,
        job_id=job_id,
        job_status=job.status.value,
        metrics=dict(evaluation.metrics),
    )


def evaluate_existing_case(
    case: BenchmarkCase,
    *,
    run_id: str,
    workflow_dir: Path | str | None = None,
    job_dir: Path | str | None = None,
    mode: str = "artifacts",
    evaluation_dir: Path | str | None = None,
    evaluation_video: bool = True,
) -> CaseRun:
    started = time.monotonic()
    started_at = datetime.now(timezone.utc).isoformat()
    evaluation = evaluate_case(
        case,
        workflow_dir=workflow_dir,
        job_dir=job_dir,
        mode=mode,
        benchmark_version="1.0.0",
        evaluation_dir=evaluation_dir,
        evaluate_video=evaluation_video,
        metrics={"evaluation_seconds": None},
        run_context={
            "started_at": started_at,
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "provider": "cached_or_supplied_artifacts",
            "model": None,
            "prompt_versions": {
                "lesson_planner": "unknown",
                "script": "unknown",
                "whiteboard": "unknown",
                "visual": "unknown",
            },
            "schema_versions": {
                "benchmark": "1.0",
                "lesson_plan": "1.0",
                "scene_spec": "1.0",
            },
            "cache_status": mode,
        },
    )
    evaluation.metrics["evaluation_seconds"] = round(time.monotonic() - started, 4)
    if evaluation_dir:
        target = Path(evaluation_dir)
        target.mkdir(parents=True, exist_ok=True)
        (target / "evaluation.json").write_text(
            json.dumps(evaluation.to_dict(), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    return CaseRun(
        case=case,
        run_id=run_id,
        run_dir=Path(workflow_dir).expanduser().resolve()
        if workflow_dir
        else Path(job_dir).expanduser().resolve()
        if job_dir
        else Path("."),
        evaluation=evaluation,
        metrics=dict(evaluation.metrics),
    )


def build_summary(
    suite: BenchmarkSuite, runs: list[CaseRun], *, run_id: str, mode: str
) -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "benchmark_version": suite.benchmark_version,
        "suite_id": suite.suite_id,
        "run_id": run_id,
        "mode": mode,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "cases": [run.to_dict() for run in runs],
        "totals": {
            "cases": len(runs),
            "rejected": sum(1 for run in runs if run.evaluation.overall == "rejected"),
            "needs_revision": sum(
                1 for run in runs if run.evaluation.overall == "needs_revision"
            ),
            "needs_human_review": sum(
                1 for run in runs if run.evaluation.overall == "needs_human_review"
            ),
            "ready_after_review": sum(
                1
                for run in runs
                if run.evaluation.overall
                == "ready_for_educational_use_after_review"
            ),
            "ready_for_review": sum(
                1 for run in runs if run.evaluation.overall == "ready_for_review"
            ),
            "critical_failures": sum(
                len(run.evaluation.critical_failures) for run in runs
            ),
            "failed_checks": sum(len(run.evaluation.failed_checks) for run in runs),
            "warnings": sum(len(run.evaluation.warnings) for run in runs),
            "needs_review_checks": sum(
                len(run.evaluation.needs_review) for run in runs
            ),
        },
    }


def render_markdown_report(summary: Mapping[str, Any]) -> str:
    lines = [
        "# Educational Benchmark Report",
        "",
        f"- Benchmark version: {summary.get('benchmark_version')}",
        f"- Suite: {summary.get('suite_id')}",
        f"- Run: {summary.get('run_id')}",
        f"- Mode: {summary.get('mode')}",
        f"- Created: {summary.get('created_at')}",
        "",
        "Automated results do not prove student learning. Human review remains "
        "required for factual nuance, pedagogical judgement, and learner studies.",
        "",
        "| Case | Overall | Subject | Source | Objectives | Explanation | Visual | Narration | Consistency | Video |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for record in summary.get("cases") or []:
        evaluation = record.get("evaluation") or {}
        dims = {
            item.get("name"): item.get("status")
            for item in evaluation.get("dimensions") or []
        }
        lines.append(
            "| {case} | {overall} | {subject} | {source} | {objectives} | "
            "{explanation} | {visual} | {narration} | {consistency} | {video} |".format(
                case=record.get("case_id"),
                overall=evaluation.get("overall"),
                subject=dims.get("subject_accuracy", "—"),
                source=dims.get("source_fidelity", "—"),
                objectives=dims.get("objective_coverage", "—"),
                explanation=dims.get("explanation_quality", "—"),
                visual=dims.get("visual_pedagogy", "—"),
                narration=dims.get("narration_quality", "—"),
                consistency=dims.get("agent_consistency", "—"),
                video=dims.get("video_integrity", "—"),
            )
        )
    lines.extend(["", "## Case details", ""])
    for record in summary.get("cases") or []:
        evaluation = record.get("evaluation") or {}
        lines.append(f"### {record.get('case_id')} — {evaluation.get('overall')}")
        lines.append("")
        lines.append(f"Subject: {record.get('subject')} · Difficulty: {record.get('difficulty')}")
        if record.get("expected_objectives"):
            lines.append("")
            lines.append("Expected objectives:")
            for objective in record["expected_objectives"]:
                lines.append(f"- {objective}")
        if record.get("essential_concepts"):
            lines.append("")
            lines.append("Essential concepts: " + ", ".join(record["essential_concepts"]))
        lines.append("")
        lines.append(
            f"Mode: `{evaluation.get('mode')}` · input hash `{evaluation.get('input_hash')}`"
        )
        metrics = evaluation.get("metrics") or {}
        if metrics:
            lines.append(
                "Metrics: "
                + ", ".join(f"{key}={value}" for key, value in metrics.items())
            )
        lines.append("")
        for dimension in evaluation.get("dimensions") or []:
            lines.append(
                f"- **{dimension.get('name')}**: {dimension.get('status')} — "
                f"{dimension.get('summary')}"
            )
            for check in dimension.get("checks") or []:
                if check.get("status") in {"fail", "needs_review", "warning"}:
                    lines.append(
                        f"  - {check.get('status')} `{check.get('check_id')}`: "
                        f"{check.get('message')}"
                    )
        if evaluation.get("critical_failures"):
            lines.append("")
            lines.append("**Critical failures**")
            for check in evaluation["critical_failures"]:
                lines.append(f"- {check.get('message')}")
        if evaluation.get("human_review_questions"):
            lines.append("")
            lines.append("**Human review questions**")
            for question in evaluation["human_review_questions"][:12]:
                lines.append(f"- {question}")
        lines.append("")
    lines.extend(
        [
            "## Limitations",
            "",
            "- Offline authored-plan renders do not exercise live LLM planning.",
            "- Automated checks cover curated expectations, not every possible fact.",
            "- Scene-level narration timing is measured; no word-level timestamps exist.",
            "- No learner study was performed.",
            "",
        ]
    )
    return "\n".join(lines)


__all__ = [
    "CaseRun",
    "benchmark_run_id",
    "build_summary",
    "evaluate_existing_case",
    "render_case",
    "render_markdown_report",
]
