"""Persistence and verified reuse of scene-planning artifacts.

Responsibility: write and load the per-scene artifacts produced by the Script,
Whiteboard Director, and Visual Design agents, with optional integrity metadata.
Workflow: after live planning (or before media generation when reusing planning),
shared by ``run_lesson_pipeline.py`` and the PDF workflow.
Inputs: ``ScenePackage`` values, the source ``LessonPlan``, and a directory.
Outputs: scene JSON files plus a ``planning_manifest.json`` with hashes.
Interacts with: ``LessonPlanningPipeline``, ``ScenePackager``, PDF workflow
caching, and the existing artifact CLI.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from ..education.provenance import (
    PROVENANCE_REPORT_NAME,
    build_provenance_report,
    write_provenance_report,
)
from ..models.lesson_plan import LessonPlan
from ..models.scene_planning import ScenePlanningResult
from ..models.visual_planning import VisualPlanningResult
from ..video.scene_contract import ScenePackage

PLANNING_MANIFEST_SCHEMA_VERSION = "1.0"
PLANNING_MANIFEST_NAME = "planning_manifest.json"


class PlanningArtifactError(ValueError):
    """Raised when persisted planning artifacts are missing, stale, or corrupt."""


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha256(path: Path) -> str:
    if not path.is_file():
        raise PlanningArtifactError(f"Planning artifact not found: {path}")
    return _sha256_bytes(path.read_bytes())


def lesson_plan_sha256(lesson_plan: LessonPlan) -> str:
    if not isinstance(lesson_plan, LessonPlan):
        raise TypeError("lesson_plan must be a LessonPlan")
    return _sha256_bytes(lesson_plan.to_json().encode("utf-8"))


def build_planning_fingerprint(
    lesson_plan: LessonPlan,
    *,
    llm_provider: str | None,
    llm_model: str | None,
    temperature: float | None,
    prompt_versions: dict[str, str],
    speech_words_per_second: float | None,
    calibrate_script_durations: bool = True,
) -> str:
    """Hash every input that can change generated planning artifacts."""
    payload = {
        "schema_version": PLANNING_MANIFEST_SCHEMA_VERSION,
        "lesson_plan_sha256": lesson_plan_sha256(lesson_plan),
        "llm_provider": llm_provider,
        "llm_model": llm_model,
        "temperature": temperature,
        "prompt_versions": dict(sorted(prompt_versions.items())),
        "speech_words_per_second": speech_words_per_second,
        "calibrate_script_durations": calibrate_script_durations,
    }
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return _sha256_bytes(encoded)


def _artifact_records(
    packages: Iterable[ScenePackage],
    lesson_plan: LessonPlan,
    directory: Path,
) -> list[dict[str, str]]:
    records: list[dict[str, str]] = []
    for package, brief in zip(packages, lesson_plan.scenes):
        if package.scene_id != brief.scene_id:
            raise PlanningArtifactError(
                f"scene package {package.scene_id!r} does not match lesson scene "
                f"{brief.scene_id!r}"
            )
        planning_result = ScenePlanningResult(
            lesson_id=lesson_plan.lesson_id,
            scene=brief,
            script=package.script,
            whiteboard=package.whiteboard,
        )
        visual_result = VisualPlanningResult(
            scene_id=package.scene_id,
            plan=package.visual,
        )
        scene_name = f"{package.scene_id}.scene_planning.json"
        visual_name = f"{package.scene_id}.visual_planning.json"
        scene_bytes = (
            json.dumps(planning_result.to_dict(), indent=2, ensure_ascii=False)
            + "\n"
        ).encode("utf-8")
        visual_bytes = (
            json.dumps(visual_result.to_dict(), indent=2, ensure_ascii=False)
            + "\n"
        ).encode("utf-8")
        (directory / scene_name).write_bytes(scene_bytes)
        (directory / visual_name).write_bytes(visual_bytes)
        records.append(
            {
                "scene_id": package.scene_id,
                "scene_planning_file": scene_name,
                "scene_planning_sha256": _sha256_bytes(scene_bytes),
                "visual_planning_file": visual_name,
                "visual_planning_sha256": _sha256_bytes(visual_bytes),
                "planned_target_seconds": brief.target_duration_seconds,
                "predicted_narration_seconds": (
                    package.timeline.total_duration_seconds
                ),
            }
        )
    if len(records) != len(lesson_plan.scenes):
        raise PlanningArtifactError(
            "scene package count does not match the lesson scene count"
        )
    return records


def write_planning_artifacts(
    packages: Iterable[ScenePackage],
    lesson_plan: LessonPlan,
    directory: Path | str,
    *,
    fingerprint: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Write validated planning artifacts and an integrity manifest."""
    package_list = list(packages)
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True)
    records = _artifact_records(package_list, lesson_plan, target)
    provenance_report = build_provenance_report(lesson_plan, package_list)
    write_provenance_report(target / PROVENANCE_REPORT_NAME, provenance_report)
    manifest: dict[str, Any] = {
        "schema_version": PLANNING_MANIFEST_SCHEMA_VERSION,
        "lesson_id": lesson_plan.lesson_id,
        "lesson_plan_sha256": lesson_plan_sha256(lesson_plan),
        "fingerprint": fingerprint,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "metadata": metadata or {},
        "provenance_file": PROVENANCE_REPORT_NAME,
        "provenance_summary": provenance_report.summary,
        "scenes": records,
    }
    (target / PLANNING_MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return manifest


def load_planning_artifacts(
    directory: Path | str,
    lesson_plan: LessonPlan,
    *,
    require_manifest: bool = False,
    expected_fingerprint: str | None = None,
) -> list[tuple[ScenePlanningResult, VisualPlanningResult]]:
    """Load scene artifacts, optionally requiring a matching integrity manifest.

    ``require_manifest=False`` preserves the original authored-artifact CLI
    behavior. PDF-workflow cache reuse passes ``require_manifest=True`` so a
    changed lesson plan, provider, model, or prompt version is never reused
    silently.
    """
    target = Path(directory)
    if not target.is_dir():
        raise PlanningArtifactError(f"Planning directory not found: {target}")
    manifest_path = target / PLANNING_MANIFEST_NAME
    if require_manifest or manifest_path.is_file():
        if not manifest_path.is_file():
            raise PlanningArtifactError(
                f"Planning manifest not found: {manifest_path}; rerun planning "
                "without --reuse-planning"
            )
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("schema_version") != PLANNING_MANIFEST_SCHEMA_VERSION:
            raise PlanningArtifactError(
                "Planning manifest schema_version is unsupported: "
                f"{manifest.get('schema_version')!r}"
            )
        if manifest.get("lesson_plan_sha256") != lesson_plan_sha256(lesson_plan):
            raise PlanningArtifactError(
                "Planning artifacts were generated from a different lesson plan; "
                "rerun planning without --reuse-planning"
            )
        if expected_fingerprint is not None and manifest.get("fingerprint") != expected_fingerprint:
            raise PlanningArtifactError(
                "Planning artifacts are stale for the current provider, model, or "
                "prompt configuration; rerun planning without --reuse-planning"
            )
        by_scene = {
            str(record.get("scene_id")): record
            for record in manifest.get("scenes", [])
            if isinstance(record, dict)
        }
        for brief in lesson_plan.scenes:
            record = by_scene.get(brief.scene_id)
            if record is None:
                raise PlanningArtifactError(
                    f"Planning manifest has no entry for scene {brief.scene_id!r}"
                )
            for file_key, hash_key in (
                ("scene_planning_file", "scene_planning_sha256"),
                ("visual_planning_file", "visual_planning_sha256"),
            ):
                artifact_path = target / str(record.get(file_key))
                actual = file_sha256(artifact_path)
                if actual != record.get(hash_key):
                    raise PlanningArtifactError(
                        f"Planning artifact {artifact_path.name} does not match "
                        "its recorded hash; rerun planning"
                    )

    artifacts: list[tuple[ScenePlanningResult, VisualPlanningResult]] = []
    for brief in lesson_plan.scenes:
        scene_path = target / f"{brief.scene_id}.scene_planning.json"
        visual_path = target / f"{brief.scene_id}.visual_planning.json"
        planning_result = ScenePlanningResult.from_dict(_read_json(scene_path))
        visual_result = VisualPlanningResult.from_dict(_read_json(visual_path))
        if planning_result.scene.scene_id != brief.scene_id:
            raise PlanningArtifactError(
                f"{scene_path} describes scene "
                f"{planning_result.scene.scene_id!r}, expected {brief.scene_id!r}"
            )
        if visual_result.scene_id != brief.scene_id:
            raise PlanningArtifactError(
                f"{visual_path} describes scene {visual_result.scene_id!r}, "
                f"expected {brief.scene_id!r}"
            )
        artifacts.append((planning_result, visual_result))
    return artifacts


def _read_json(path: Path) -> Any:
    if not path.is_file():
        raise PlanningArtifactError(f"Planning artifact not found: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PlanningArtifactError(
            f"Planning artifact is not readable JSON: {path}"
        ) from exc


__all__ = [
    "PLANNING_MANIFEST_NAME",
    "PLANNING_MANIFEST_SCHEMA_VERSION",
    "PlanningArtifactError",
    "build_planning_fingerprint",
    "file_sha256",
    "lesson_plan_sha256",
    "load_planning_artifacts",
    "write_planning_artifacts",
]
