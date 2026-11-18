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


def _source_figure_dimensions(
    *, workflow: Path | None, job_dir: Path | None
) -> tuple[tuple[QualityCheck, ...], dict[str, Any]]:
    checks: list[QualityCheck] = []
    coverage: dict[str, Any] = {}
    if workflow is None:
        return (), {}
    decisions_payload = _load(workflow / "figures" / "figure_decisions.json")
    associations_payload = _load(workflow / "figures" / "figure_associations.json")
    if not isinstance(decisions_payload, dict) and not isinstance(
        associations_payload, dict
    ):
        return (), {}
    associations = (
        associations_payload.get("associations") or []
        if isinstance(associations_payload, dict)
        else []
    )
    decisions = (
        decisions_payload.get("decisions") or []
        if isinstance(decisions_payload, dict)
        else []
    )
    decision_by_id = {
        str(item.get("figure_id")): item
        for item in decisions
        if isinstance(item, dict)
    }
    provenance_failures = [
        str(item.get("figure_id"))
        for item in associations
        if not item.get("page_number") or not item.get("figure_sha256")
    ]
    if provenance_failures:
        checks.append(
            _check(
                "figure.provenance",
                "fail",
                "figure(s) missing page or content hash: "
                + ", ".join(provenance_failures),
            )
        )
        coverage["source_figure_provenance"] = "fail"
    elif associations:
        checks.append(
            _check(
                "figure.provenance",
                "pass",
                f"{len(associations)} figure association(s) retain page and hash "
                "provenance",
            )
        )
        coverage["source_figure_provenance"] = "pass"

    uncertain = [
        str(item.get("figure_id"))
        for item in associations
        if item.get("status") in {"probable", "unmapped"}
    ]
    checks.append(
        _check(
            "figure.association",
            "pass" if not uncertain else "warning",
            "all figure associations are confirmed"
            if not uncertain
            else "figure(s) require review: " + ", ".join(uncertain),
        )
    )
    coverage["figure_association"] = "pass" if not uncertain else "warning"

    legacy = (
        isinstance(associations_payload, dict)
        and str(associations_payload.get("schema_version") or "1.0") == "1.0"
    )
    missing = [
        str(item.get("figure_id"))
        for item in associations
        if str(item.get("figure_id")) not in decision_by_id
    ]
    unjustified = [
        str(figure_id)
        for figure_id, decision in decision_by_id.items()
        if not str(decision.get("reason") or "").strip()
    ]
    if missing and legacy and not decisions:
        checks.append(
            _check(
                "figure.usage_justification",
                "warning",
                "legacy figure associations have no usage decisions; review is "
                "required before rendering them",
            )
        )
        coverage["figure_usage_justification"] = "warning"
    elif missing or unjustified:
        checks.append(
            _check(
                "figure.usage_justification",
                "fail",
                "missing figure decisions: "
                + ", ".join(missing + unjustified),
            )
        )
        coverage["figure_usage_justification"] = "fail"
    elif associations:
        checks.append(
            _check(
                "figure.usage_justification",
                "pass",
                "every figure has an explicit decision and reason",
            )
        )
        coverage["figure_usage_justification"] = "pass"

    if not job_dir:
        return tuple(checks), coverage
    scene_set = _load(job_dir / "scene_set.json")
    scenes = (scene_set or {}).get("scenes") or []
    rendered: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for scene in scenes:
        for figure in (scene.get("visual") or {}).get("source_figures") or []:
            if isinstance(figure, dict):
                rendered.append((scene, figure))
    coverage["figures_rendered"] = len(rendered)
    integrity_errors: list[str] = []
    caption_errors: list[str] = []
    relevance_warnings: list[str] = []
    for scene, figure in rendered:
        figure_id = str(figure.get("figure_id") or "?")
        if figure.get("association_confidence") == "unmapped" and not figure.get(
            "reviewed"
        ):
            integrity_errors.append(f"{figure_id}: unmapped figure rendered")
        if figure.get("association_confidence") == "probable" and not figure.get(
            "reviewed"
        ):
            integrity_errors.append(f"{figure_id}: probable figure rendered unreviewed")
        candidate = (workflow / str(figure.get("artifact_key") or "")).resolve()
        try:
            candidate.relative_to(workflow.resolve())
        except ValueError:
            integrity_errors.append(f"{figure_id}: asset escaped workflow root")
        else:
            if not candidate.is_file():
                integrity_errors.append(f"{figure_id}: asset missing")
            else:
                import hashlib

                if hashlib.sha256(candidate.read_bytes()).hexdigest() != figure.get(
                    "figure_sha256"
                ):
                    integrity_errors.append(f"{figure_id}: hash mismatch")
        if figure.get("layout") == "highlight" and not figure.get("highlight_box"):
            caption_errors.append(f"{figure_id}: highlight without coordinates")
        if figure.get("caption") and not figure.get("association_source"):
            caption_errors.append(f"{figure_id}: caption without section provenance")
        caption_words = {
            word.casefold()
            for word in re.findall(
                r"[A-Za-z\u0600-\u06FF]{4,}", str(figure.get("caption") or "")
            )
        }
        excerpt_words = {
            word.casefold()
            for word in re.findall(
                r"[A-Za-z\u0600-\u06FF]{4,}", str(figure.get("source_excerpt") or "")
            )
        }
        narration_words = {
            word.casefold()
            for word in re.findall(
                r"[A-Za-z\u0600-\u06FF]{4,}", str(scene.get("narration") or "")
            )
        }
        anchors = caption_words or excerpt_words
        if anchors and not (anchors & narration_words):
            relevance_warnings.append(
                f"{figure_id}: no shared content word with narration"
            )
    if integrity_errors:
        checks.append(_check("figure.rendering_integrity", "fail", "; ".join(integrity_errors)))
        coverage["figure_rendering_integrity"] = "fail"
    else:
        checks.append(
            _check(
                "figure.rendering_integrity",
                "pass",
                f"{len(rendered)} rendered source figure(s) have verified assets and "
                "review state",
            )
        )
        coverage["figure_rendering_integrity"] = "pass"
    if caption_errors:
        checks.append(
            _check("figure.caption_layout", "fail", "; ".join(caption_errors))
        )
        coverage["figure_caption_layout"] = "fail"
    else:
        checks.append(
            _check(
                "figure.caption_layout",
                "pass",
                "figure captions and layout declarations are coherent",
            )
        )
        coverage["figure_caption_layout"] = "pass"
    if relevance_warnings:
        checks.append(
            _check(
                "figure.narration_relevance",
                "warning",
                "; ".join(relevance_warnings),
            )
        )
        coverage["figure_narration_relevance"] = "warning"
    else:
        checks.append(
            _check(
                "figure.narration_relevance",
                "pass",
                "figure captions/excerpts share vocabulary with narration"
                if rendered
                else "no source figures were rendered",
            )
        )
        coverage["figure_narration_relevance"] = "pass"
    return tuple(checks), coverage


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

    # Source-figure dimensions are reported separately, never folded into one
    # aggregate score. Rendering evidence comes from the persisted scene set.
    figure_checks, figure_coverage = _source_figure_dimensions(
        workflow=workflow, job_dir=Path(job_dir) if job_dir else None
    )
    checks.extend(figure_checks)
    coverage.update(figure_coverage)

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
