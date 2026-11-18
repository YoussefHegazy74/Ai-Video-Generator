"""Deterministic educational-quality dimensions over persisted artifacts.

Responsibility: report separate measurable dimensions instead of one opaque
score: objectives, progression, source grounding, narration, visual relevance,
duration, and semantic diagram coverage.
Workflow: evaluator CLI / quality consumers after planning or media generation.
Inputs: optional PDF workflow directory and/or media job directory.
Outputs: QualityCheck values and a coverage dictionary of dimension statuses.
Interacts with: lesson_plan.json, ingestion.json, planning artifacts, and
scene_set.json.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .quality_report import QualityCheck

_WORD = re.compile(r"\S+")


def _load(path: Path) -> Any | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _check(name: str, status: str, message: str) -> QualityCheck:
    return QualityCheck(name, status, message)


def evaluate_educational_quality(
    *,
    workflow_dir: Path | str | None = None,
    job_dir: Path | str | None = None,
) -> tuple[tuple[QualityCheck, ...], dict[str, Any]]:
    checks: list[QualityCheck] = []
    coverage: dict[str, Any] = {}
    plan_payload = None
    planning_results: list[dict[str, Any]] = []
    workflow = Path(workflow_dir) if workflow_dir else None
    if workflow:
        plan_payload = _load(workflow / "lesson_plan.json")
        planning_dir = workflow / "planning"
        if planning_dir.is_dir():
            for path in sorted(planning_dir.glob("*.scene_planning.json")):
                payload = _load(path)
                if isinstance(payload, dict):
                    planning_results.append(payload)

    if not isinstance(plan_payload, dict):
        checks.append(
            _check(
                "education.plan",
                "warning",
                "lesson plan is unavailable; lesson-level objectives and progression "
                "cannot be evaluated",
            )
        )
        plan = None
    else:
        try:
            from ..models.lesson_plan import LessonPlan

            plan = LessonPlan.from_dict(plan_payload)
        except Exception as exc:
            checks.append(_check("education.plan", "fail", f"lesson plan invalid: {exc}"))
            plan = None
        else:
            objectives = list(plan.learning_objectives)
            if objectives and len(set(item.casefold() for item in objectives)) == len(objectives):
                checks.append(
                    _check(
                        "education.objectives",
                        "pass",
                        f"{len(objectives)} distinct learning objective(s)",
                    )
                )
                coverage["objectives"] = "pass"
            else:
                checks.append(
                    _check(
                        "education.objectives",
                        "fail",
                        "lesson plan has no distinct learning objectives",
                    )
                )
                coverage["objectives"] = "fail"
            titles = [scene.title.strip() for scene in plan.scenes]
            if all(titles) and len(set(item.casefold() for item in titles)) == len(titles):
                checks.append(
                    _check(
                        "education.progression",
                        "pass",
                        f"{len(titles)} distinct ordered scene(s)",
                    )
                )
                coverage["progression"] = "pass"
            else:
                checks.append(
                    _check(
                        "education.progression",
                        "fail",
                        "scene titles are empty or duplicated",
                    )
                )
                coverage["progression"] = "fail"
            coverage["scene_count"] = len(plan.scenes)
            coverage["target_duration_seconds"] = plan.total_target_duration_seconds
            if len(plan.scenes) > 8:
                checks.append(
                    _check(
                        "education.scope",
                        "warning",
                        f"{len(plan.scenes)} scenes may make the lesson too long for "
                        "one focused video",
                    )
                )
            else:
                checks.append(
                    _check("education.scope", "pass", "scene count is focused")
                )

    # Source grounding and semantic visual relevance from planning artifacts.
    grounding_errors: list[str] = []
    visual_missing: list[str] = []
    geometry_without_intent: list[str] = []
    narration_texts: list[str] = []
    for result in planning_results:
        scene = result.get("scene") or {}
        scene_id = str(scene.get("scene_id") or "?")
        allowed = {
            excerpt.get("source_id")
            for excerpt in scene.get("source_excerpts") or []
            if isinstance(excerpt, dict)
        }
        script = result.get("script") or {}
        for point in script.get("key_points") or []:
            unknown = set(point.get("source_ids") or []) - allowed
            if unknown:
                grounding_errors.append(
                    f"{scene_id}: key point cites {', '.join(sorted(unknown))}"
                )
        narration_texts.append(str(script.get("narration") or "").strip())
        whiteboard = result.get("whiteboard") or {}
        actions = (whiteboard.get("drawing") or {}).get("actions") or []
        if not actions:
            visual_missing.append(scene_id)
        if any(
            action.get("action_type")
            in {"draw_circle", "draw_rectangle", "draw_line", "draw_arrow", "draw_path"}
            for action in actions
        ) and not whiteboard.get("diagrams"):
            geometry_without_intent.append(scene_id)
    if planning_results:
        if grounding_errors:
            checks.append(
                _check("education.source_grounding", "fail", "; ".join(grounding_errors))
            )
            coverage["source_grounding"] = "fail"
        else:
            checks.append(
                _check(
                    "education.source_grounding",
                    "pass",
                    f"{len(planning_results)} scene planning artifact(s) ground key "
                    "points in supplied sources",
                )
            )
            coverage["source_grounding"] = "pass"
        if visual_missing:
            checks.append(
                _check(
                    "education.visual_relevance",
                    "warning",
                    "scene(s) have no whiteboard drawing actions: "
                    + ", ".join(visual_missing),
                )
            )
            coverage["visual_relevance"] = "warning"
        else:
            checks.append(
                _check(
                    "education.visual_relevance",
                    "pass",
                    "every planned scene has a whiteboard visual plan",
                )
            )
            coverage["visual_relevance"] = "pass"
        if geometry_without_intent:
            checks.append(
                _check(
                    "education.diagram_intent",
                    "warning",
                    "geometry exists without semantic diagram metadata in: "
                    + ", ".join(geometry_without_intent),
                )
            )
            coverage["diagram_intent"] = "warning"
        else:
            checks.append(
                _check(
                    "education.diagram_intent",
                    "pass",
                    "geometry is covered by semantic diagram declarations or absent",
                )
            )
            coverage["diagram_intent"] = "pass"
        duplicates = {
            text.casefold()
            for text in narration_texts
            if text and sum(1 for other in narration_texts if other.casefold() == text.casefold()) > 1
        }
        if duplicates:
            checks.append(
                _check(
                    "education.narration",
                    "warning",
                    f"{len(duplicates)} narration text(s) repeat across scenes",
                )
            )
            coverage["narration"] = "warning"
        else:
            checks.append(
                _check(
                    "education.narration",
                    "pass",
                    "scene narration texts are non-empty and non-duplicated",
                )
            )
            coverage["narration"] = "pass"

    # Media scene narration lengths, when available.
    if job_dir:
        scene_set = _load(Path(job_dir) / "scene_set.json")
        scenes = (scene_set or {}).get("scenes") or []
        if scenes:
            lengths = [len(_WORD.findall(str(scene.get("narration") or ""))) for scene in scenes]
            coverage["narration_word_counts"] = lengths
            if any(length < 5 for length in lengths):
                checks.append(
                    _check(
                        "education.narration_length",
                        "warning",
                        "one or more scenes have fewer than 5 narration words",
                    )
                )
            else:
                checks.append(
                    _check(
                        "education.narration_length",
                        "pass",
                        f"narration lengths: {lengths} word(s)",
                    )
                )
    return tuple(checks), coverage


__all__ = ["evaluate_educational_quality"]
