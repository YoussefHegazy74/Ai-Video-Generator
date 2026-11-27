"""Evidence loading for educational benchmark evaluation.

Responsibility: merge optional lesson-plan, scene-planning, visual-planning,
runtime scene-set, assembly, and final-video artifacts into one scene-keyed
evidence model.
Workflow: benchmark runner -> evidence loader -> deterministic validators.
Inputs: optional workflow directory and media job directory.
Outputs: immutable evidence records with explicit missing-artifact states.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping


def _load(path: Path) -> Any | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _mapping(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


@dataclass(slots=True)
class SceneEvidence:
    scene_id: str
    title: str = ""
    objective: str = ""
    section_title: str | None = None
    topics: tuple[str, ...] = ()
    covered_objectives: tuple[str, ...] = ()
    target_duration_seconds: float | None = None
    measured_duration_seconds: float | None = None
    narration: str = ""
    script: dict[str, Any] = field(default_factory=dict)
    whiteboard: dict[str, Any] = field(default_factory=dict)
    visual: dict[str, Any] = field(default_factory=dict)
    runtime: dict[str, Any] = field(default_factory=dict)
    source_ids: tuple[str, ...] = ()
    visible_texts: tuple[str, ...] = ()
    drawing_actions: tuple[dict[str, Any], ...] = ()
    diagrams: tuple[dict[str, Any], ...] = ()
    source_figures: tuple[dict[str, Any], ...] = ()
    validation: dict[str, Any] = field(default_factory=dict)
    media: dict[str, Any] = field(default_factory=dict)

    @property
    def all_text(self) -> str:
        parts = [self.title, self.objective, self.narration, *self.visible_texts]
        return "\n".join(part for part in parts if part)

    @property
    def narration_word_count(self) -> int:
        return len(self.narration.split())

    def to_dict(self) -> dict[str, Any]:
        return {
            "scene_id": self.scene_id,
            "title": self.title,
            "objective": self.objective,
            "section_title": self.section_title,
            "topics": list(self.topics),
            "covered_objectives": list(self.covered_objectives),
            "target_duration_seconds": self.target_duration_seconds,
            "measured_duration_seconds": self.measured_duration_seconds,
            "narration": self.narration,
            "source_ids": list(self.source_ids),
            "visible_texts": list(self.visible_texts),
            "drawing_actions": list(self.drawing_actions),
            "diagrams": list(self.diagrams),
            "source_figures": list(self.source_figures),
            "validation": self.validation,
            "media": self.media,
        }


@dataclass(slots=True)
class BenchmarkEvidence:
    workflow_dir: Path | None = None
    job_dir: Path | None = None
    lesson_plan: dict[str, Any] | None = None
    planning_results: tuple[dict[str, Any], ...] = ()
    scene_set: dict[str, Any] | None = None
    job: dict[str, Any] | None = None
    assembly: dict[str, Any] | None = None
    final_video: Path | None = None
    scenes: tuple[SceneEvidence, ...] = ()
    ingestion: dict[str, Any] | None = None
    source_manifest: dict[str, Any] | None = None
    missing_artifacts: tuple[str, ...] = ()
    artifacts_found: tuple[str, ...] = ()

    def scene_by_id(self, scene_id: str) -> SceneEvidence | None:
        return next((scene for scene in self.scenes if scene.scene_id == scene_id), None)

    @property
    def scene_ids(self) -> tuple[str, ...]:
        return tuple(scene.scene_id for scene in self.scenes)

    @property
    def narration(self) -> str:
        return "\n".join(scene.narration for scene in self.scenes if scene.narration)

    @property
    def visible_text(self) -> str:
        return "\n".join(
            text for scene in self.scenes for text in scene.visible_texts
        )

    @property
    def all_text(self) -> str:
        return "\n".join(scene.all_text for scene in self.scenes)

    @property
    def source_ids(self) -> set[str]:
        return {
            source_id for scene in self.scenes for source_id in scene.source_ids
        }

    @property
    def lesson_objectives(self) -> tuple[str, ...]:
        if self.lesson_plan:
            value = self.lesson_plan.get("learning_objectives")
            if isinstance(value, list):
                return tuple(str(item) for item in value)
        return ()

    @property
    def lesson_prerequisites(self) -> tuple[str, ...]:
        if self.lesson_plan:
            value = self.lesson_plan.get("prerequisites")
            if isinstance(value, list):
                return tuple(str(item) for item in value)
        return ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow_dir": str(self.workflow_dir) if self.workflow_dir else None,
            "job_dir": str(self.job_dir) if self.job_dir else None,
            "lesson_objectives": list(self.lesson_objectives),
            "lesson_prerequisites": list(self.lesson_prerequisites),
            "scene_ids": list(self.scene_ids),
            "scenes": [scene.to_dict() for scene in self.scenes],
            "final_video": str(self.final_video) if self.final_video else None,
            "missing_artifacts": list(self.missing_artifacts),
            "artifacts_found": list(self.artifacts_found),
        }


def _merge_scene(
    scene_id: str,
    *,
    lesson_scene: Mapping[str, Any] | None = None,
    planning: Mapping[str, Any] | None = None,
    visual_plan: Mapping[str, Any] | None = None,
    runtime: Mapping[str, Any] | None = None,
) -> SceneEvidence:
    lesson = _mapping(lesson_scene)
    plan = _mapping(planning)
    plan_scene = _mapping(plan.get("scene"))
    script = _mapping(plan.get("script"))
    whiteboard = _mapping(plan.get("whiteboard"))
    visual = _mapping(visual_plan.get("plan")) if visual_plan else _mapping(plan.get("visual"))
    run = _mapping(runtime)
    run_visual = _mapping(run.get("visual"))

    title = (
        _text(lesson.get("title"))
        or _text(plan_scene.get("title"))
        or _text(run.get("title"))
    )
    objective = (
        _text(lesson.get("objective"))
        or _text(plan_scene.get("objective"))
        or _text(run.get("learning_objective"))
    )
    covered = lesson.get("covered_objectives") or plan_scene.get("covered_objectives") or []
    topics = lesson.get("topics") or plan_scene.get("topics") or []
    narration = _text(run.get("narration")) or _text(script.get("narration"))
    if not narration and isinstance(script.get("segments"), list):
        narration = " ".join(
            _text(segment.get("text"))
            for segment in script["segments"]
            if isinstance(segment, Mapping)
        )
    source_ids: set[str] = set()
    for excerpt in lesson.get("source_excerpts") or []:
        if isinstance(excerpt, Mapping) and excerpt.get("source_id"):
            source_ids.add(str(excerpt["source_id"]))
    for excerpt in plan_scene.get("source_excerpts") or []:
        if isinstance(excerpt, Mapping) and excerpt.get("source_id"):
            source_ids.add(str(excerpt["source_id"]))
    for point in script.get("key_points") or []:
        if isinstance(point, Mapping):
            source_ids.update(str(item) for item in point.get("source_ids") or [])

    tick_action_ids: set[str] = set()
    for diagram in whiteboard.get("diagrams") or []:
        if not isinstance(diagram, Mapping):
            continue
        if str(diagram.get("diagram_type")) not in {
            "number_line",
            "coordinate_graph",
        }:
            continue
        for item in diagram.get("objects") or []:
            if not isinstance(item, Mapping):
                continue
            if str(item.get("role")) not in {"axis", "line"}:
                continue
            tick_action_ids.update(
                str(action_id) for action_id in item.get("action_ids") or []
            )

    visible_texts: list[str] = []
    actions: list[dict[str, Any]] = []
    for action in (whiteboard.get("drawing") or {}).get("actions") or []:
        if not isinstance(action, Mapping):
            continue
        actions.append(dict(action))
        if action.get("text"):
            visible_texts.append(str(action["text"]))
    for item in visual.get("items") or []:
        if isinstance(item, Mapping):
            visible_texts.extend(str(text) for text in item.get("exact_text") or [])
    for element in run_visual.get("text_elements") or []:
        if isinstance(element, Mapping) and element.get("text"):
            visible_texts.append(str(element["text"]))
    for action in run_visual.get("drawing_actions") or []:
        if isinstance(action, Mapping):
            actions.append(dict(action))
            if action.get("text"):
                visible_texts.append(str(action["text"]))
            if (
                action.get("label")
                and str(action.get("action_id")) not in tick_action_ids
            ):
                visible_texts.append(str(action["label"]))
    figures = tuple(
        dict(item)
        for item in (run_visual.get("source_figures") or [])
        if isinstance(item, Mapping)
    )
    for figure in figures:
        if figure.get("caption"):
            visible_texts.append(str(figure["caption"]))

    diagrams = tuple(
        dict(item)
        for item in (whiteboard.get("diagrams") or [])
        if isinstance(item, Mapping)
    )
    media = _mapping(run.get("media"))
    measured = None
    video = _mapping(media.get("video"))
    if video.get("duration_seconds") is not None:
        try:
            measured = float(video["duration_seconds"])
        except (TypeError, ValueError):
            measured = None
    target = None
    for value in (
        lesson.get("target_duration_seconds"),
        plan_scene.get("target_duration_seconds"),
        run.get("target_duration_seconds"),
    ):
        if value is not None:
            try:
                target = float(value)
                break
            except (TypeError, ValueError):
                continue
    return SceneEvidence(
        scene_id=scene_id,
        title=title,
        objective=objective,
        section_title=(
            _text(lesson.get("section_title"))
            or _text(run.get("section_title"))
            or None
        ),
        topics=tuple(str(item) for item in topics),
        covered_objectives=tuple(str(item) for item in covered),
        target_duration_seconds=target,
        measured_duration_seconds=measured,
        narration=narration,
        script=dict(script),
        whiteboard=dict(whiteboard),
        visual=dict(visual),
        runtime=dict(run),
        source_ids=tuple(sorted(source_ids)),
        visible_texts=tuple(dict.fromkeys(text for text in visible_texts if text)),
        drawing_actions=tuple(actions),
        diagrams=diagrams,
        source_figures=figures,
        validation=_mapping(run.get("validation")),
        media=media,
    )


def load_benchmark_evidence(
    *,
    workflow_dir: Path | str | None = None,
    job_dir: Path | str | None = None,
) -> BenchmarkEvidence:
    workflow = Path(workflow_dir).expanduser().resolve() if workflow_dir else None
    job = Path(job_dir).expanduser().resolve() if job_dir else None
    missing: list[str] = []
    found: list[str] = []
    lesson_plan: dict[str, Any] | None = None
    planning_results: list[dict[str, Any]] = []
    scene_set: dict[str, Any] | None = None
    job_manifest: dict[str, Any] | None = None
    assembly: dict[str, Any] | None = None
    final_video: Path | None = None
    ingestion: dict[str, Any] | None = None

    if workflow:
        lesson_path = workflow / "lesson_plan.json"
        if lesson_path.is_file():
            value = _load(lesson_path)
            if isinstance(value, dict):
                lesson_plan = value
                found.append("lesson_plan")
            else:
                missing.append("lesson_plan.json is unreadable")
        else:
            missing.append("lesson_plan.json is missing")
        ingestion_path = workflow / "ingestion.json"
        if ingestion_path.is_file():
            value = _load(ingestion_path)
            if isinstance(value, dict):
                ingestion = value
                found.append("ingestion")
        planning_dir = workflow / "planning"
        if planning_dir.is_dir():
            for path in sorted(planning_dir.glob("*.scene_planning.json")):
                value = _load(path)
                if isinstance(value, dict):
                    planning_results.append(value)
            if planning_results:
                found.append("scene_planning")
            else:
                missing.append("no readable scene_planning artifacts")
        else:
            missing.append("planning/ is missing")
        if scene_set is None and (workflow / "scene_set.json").is_file():
            value = _load(workflow / "scene_set.json")
            if isinstance(value, dict):
                scene_set = value
                found.append("scene_set")

    if job:
        scene_path = job / "scene_set.json"
        if scene_path.is_file():
            value = _load(scene_path)
            if isinstance(value, dict):
                scene_set = value
                found.append("runtime_scene_set")
            else:
                missing.append("job scene_set.json is unreadable")
        else:
            missing.append("job scene_set.json is missing")
        job_path = job / "job.json"
        if job_path.is_file():
            value = _load(job_path)
            if isinstance(value, dict):
                job_manifest = value
                found.append("job_manifest")
        else:
            missing.append("job.json is missing")
        assembly_path = job / "final" / "assembly_manifest.json"
        if assembly_path.is_file():
            value = _load(assembly_path)
            if isinstance(value, dict):
                assembly = value
                found.append("assembly_manifest")
        else:
            missing.append("assembly_manifest.json is missing")
        for name in ("final.mp4", "final.mov"):
            candidate = job / "final" / name
            if candidate.is_file() and candidate.stat().st_size > 0:
                final_video = candidate
                found.append("final_video")
                break
        if final_video is None:
            missing.append("final video is missing")

    lesson_scenes = {
        str(item.get("scene_id")): item
        for item in (lesson_plan or {}).get("scenes") or []
        if isinstance(item, Mapping) and item.get("scene_id")
    }
    planning_by_scene: dict[str, dict[str, Any]] = {}
    visual_by_scene: dict[str, dict[str, Any]] = {}
    for result in planning_results:
        scene = result.get("scene") or {}
        scene_id = str(scene.get("scene_id") or "")
        if scene_id:
            planning_by_scene[scene_id] = result
    if workflow and (workflow / "planning").is_dir():
        for path in sorted((workflow / "planning").glob("*.visual_planning.json")):
            value = _load(path)
            if not isinstance(value, dict):
                continue
            plan = value.get("plan") or {}
            scene_id = str(plan.get("scene_id") or value.get("scene_id") or "")
            if scene_id:
                visual_by_scene[scene_id] = value
    runtime_by_scene = {
        str(item.get("scene_id")): item
        for item in (scene_set or {}).get("scenes") or []
        if isinstance(item, Mapping) and item.get("scene_id")
    }
    scene_ids = list(
        dict.fromkeys(
            [
                *lesson_scenes.keys(),
                *planning_by_scene.keys(),
                *runtime_by_scene.keys(),
            ]
        )
    )
    scenes = tuple(
        _merge_scene(
            scene_id,
            lesson_scene=lesson_scenes.get(scene_id),
            planning=planning_by_scene.get(scene_id),
            visual_plan=visual_by_scene.get(scene_id),
            runtime=runtime_by_scene.get(scene_id),
        )
        for scene_id in scene_ids
    )
    return BenchmarkEvidence(
        workflow_dir=workflow,
        job_dir=job,
        lesson_plan=lesson_plan,
        planning_results=tuple(planning_results),
        scene_set=scene_set,
        job=job_manifest,
        assembly=assembly,
        final_video=final_video,
        scenes=scenes,
        ingestion=ingestion,
        missing_artifacts=tuple(dict.fromkeys(missing)),
        artifacts_found=tuple(dict.fromkeys(found)),
    )


__all__ = [
    "BenchmarkEvidence",
    "SceneEvidence",
    "load_benchmark_evidence",
]
