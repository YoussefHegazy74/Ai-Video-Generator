"""Persisted job loading and integrity checks for resume.

Responsibility: reconstruct a GenerationJob and SceneSet from job artifacts,
verify referenced scene media, and reset only invalid scenes for regeneration.
Workflow: before ``WorkflowOrchestrator.resume`` or the resume CLI.
Inputs: storage root and safe job id.
Outputs: ``RecoveredJob`` with verified/repaired scene state.
Interacts with: local storage, generation contracts, and the orchestrator.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..core.constants import SceneStatus
from ..models.generation_job import GenerationJob
from ..video.generation_contract import (
    RetryInfo,
    SceneMedia,
    SceneSet,
    SceneSpec,
)
from ..utils.identifiers import safe_component
from ..video.media_probe import file_sha256


class JobRecoveryError(ValueError):
    """Raised when a persisted job cannot be reconstructed safely."""


@dataclass(frozen=True, slots=True)
class RecoveredJob:
    job: GenerationJob
    scene_set: SceneSet
    job_dir: Path
    verified_scene_ids: tuple[str, ...]
    reset_scene_ids: tuple[str, ...]


def _read_json(path: Path) -> Any:
    if not path.is_file():
        raise JobRecoveryError(f"Job artifact is missing: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise JobRecoveryError(f"Job artifact is not readable JSON: {path}") from exc


def _sanitize_scene_payload(data: dict[str, Any]) -> dict[str, Any]:
    """Drop computed validation fields emitted by model_dump()."""
    validation = data.get("validation")
    if isinstance(validation, dict):
        allowed = {
            "scene_id",
            "policy_version",
            "checks",
            "block_on_warnings",
            "checked_at",
        }
        data["validation"] = {
            key: value for key, value in validation.items() if key in allowed
        }
    return data


def _reset_scene(scene: SceneSpec) -> SceneSpec:
    return scene.model_copy(
        update={
            "status": SceneStatus.PENDING,
            "media": SceneMedia(),
            "generation": None,
            "validation": None,
            "failure": None,
            "sync": None,
            "retry": RetryInfo(),
        }
    )


def _media_is_intact(root: Path, scene: SceneSpec) -> bool:
    video = scene.media.video
    if video is None:
        return False
    path = (root / video.artifact_key).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        return False
    if not path.is_file() or path.stat().st_size != video.size_bytes:
        return False
    try:
        return file_sha256(path) == video.sha256
    except OSError:
        return False


def load_job_for_resume(
    storage_root: Path | str, job_id: str
) -> RecoveredJob:
    """Load and verify a persisted job, resetting only damaged scene media."""
    safe_component(job_id, field="job_id")
    root = Path(storage_root).expanduser().resolve()
    job_dir = (root / "jobs" / job_id).resolve()
    try:
        job_dir.relative_to(root)
    except ValueError as exc:
        raise JobRecoveryError("Job directory escapes the storage root") from exc
    if not job_dir.is_dir():
        raise JobRecoveryError(f"Job directory is missing: {job_dir}")

    job_payload = _read_json(job_dir / "job.json")
    scene_set_payload = _read_json(job_dir / "scene_set.json")
    try:
        job = GenerationJob.model_validate(job_payload)
    except Exception as exc:
        raise JobRecoveryError("job.json failed contract validation") from exc
    try:
        scenes = scene_set_payload.get("scenes") or []
        if not isinstance(scenes, list) or not scenes:
            raise ValueError("scene_set.json contains no scenes")
        for scene_payload in scenes:
            if not isinstance(scene_payload, dict):
                raise ValueError("scene entries must be objects")
            _sanitize_scene_payload(scene_payload)
        scene_set = SceneSet.model_validate(scene_set_payload)
    except Exception as exc:
        raise JobRecoveryError("scene_set.json failed contract validation") from exc

    ordered = scene_set.ordered_scenes
    scene_ids = [scene.scene_id for scene in ordered]
    if scene_ids != list(job.scene_ids):
        raise JobRecoveryError(
            "job.json scene_ids do not match scene_set.json ordering"
        )
    if len(scene_ids) != job.total_scenes:
        raise JobRecoveryError(
            "job total_scenes does not match the persisted scene set"
        )
    if job.project_id and scene_set.project_id != job.project_id:
        raise JobRecoveryError("job and scene set project_id values disagree")

    verified: list[str] = []
    reset: list[str] = []
    revised_scenes: list[SceneSpec] = []
    for scene in ordered:
        if scene.status in {SceneStatus.GENERATED, SceneStatus.VALIDATED}:
            if not _media_is_intact(root, scene):
                scene = _reset_scene(scene)
                reset.append(scene.scene_id)
            else:
                verified.append(scene.scene_id)
        revised_scenes.append(scene)

    if reset or revised_scenes:
        scene_set = scene_set.model_copy(update={"scenes": revised_scenes})
    job = job.model_copy(
        update={
            "completed_scenes": sum(
                1
                for scene in revised_scenes
                if scene.status in {SceneStatus.GENERATED, SceneStatus.VALIDATED}
            ),
            "validated_scenes": sum(
                1
                for scene in revised_scenes
                if scene.status == SceneStatus.VALIDATED
            ),
        }
    )
    return RecoveredJob(
        job=job,
        scene_set=scene_set,
        job_dir=job_dir,
        verified_scene_ids=tuple(verified),
        reset_scene_ids=tuple(reset),
    )


__all__ = ["JobRecoveryError", "RecoveredJob", "load_job_for_resume"]
