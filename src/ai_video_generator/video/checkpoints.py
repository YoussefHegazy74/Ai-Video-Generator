"""Safe per-scene checkpoint discovery and resume manifests.

Checkpoints are written by the orchestrator after a scene's narration is
complete. A website retry may reuse only a contiguous, validated prefix of
those scenes for the same source content, language, policy, and media settings.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..core.settings import Settings
from ..models.lesson_plan import LessonPlan
from ..models.scene_planning import ScenePlanningResult
from ..models.visual_planning import VisualPlanningResult
from ..prompts import PROJECT_POLICY_VERSION
from ..tts.edge_tts_provider import (
    AudioSegment,
    SceneAudio,
    SentenceBoundary,
)
from .render_payload import SceneArtifact
from .scene_contract import ScenePackage
from ..whiteboard.plan import WhiteboardPlan

RESUME_MANIFEST_SCHEMA_VERSION = "1.0"
RESUME_MANIFEST_NAME = "resume_manifest.json"


class CheckpointError(RuntimeError):
    """Raised when checkpoints cannot be reused safely."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def normalize_language(value: str) -> str:
    normalized = (value or "").strip().lower()
    if normalized.startswith("ar"):
        return "ar"
    if normalized.startswith("en"):
        return "en"
    return normalized


def _audio_from_dict(data: dict[str, Any]) -> SceneAudio:
    segments = []
    for raw in data.get("segments", []):
        boundaries = tuple(
            SentenceBoundary(
                start_seconds=float(item["start_seconds"]),
                duration_seconds=float(item["duration_seconds"]),
                text=str(item["text"]),
            )
            for item in raw.get("sentence_boundaries", [])
        )
        segments.append(
            AudioSegment(
                segment_id=str(raw["segment_id"]),
                path=Path(raw["path"]),
                relative_path=str(raw["relative_path"]),
                duration_seconds=float(raw["duration_seconds"]),
                text=str(raw["text"]),
                provider=str(raw["provider"]),
                voice=str(raw["voice"]),
                sentence_boundaries=boundaries,
            )
        )
    return SceneAudio(
        scene_id=str(data["scene_id"]),
        segments=segments,
        provider=str(data["provider"]),
        voice=str(data["voice"]),
    )


def artifact_from_dict(data: dict[str, Any]) -> SceneArtifact:
    planning_result = ScenePlanningResult.from_dict(data["planning_result"])
    visual_result = VisualPlanningResult.from_dict(data["visual_result"])
    package = ScenePackage.from_dict(data["package"])
    audio = _audio_from_dict(data["audio"]) if data.get("audio") else None
    return SceneArtifact(
        sequence=int(data["sequence"]),
        scene=planning_result.scene,
        planning_result=planning_result,
        visual_result=visual_result,
        package=package,
        audio=audio,
    )


@dataclass(frozen=True, slots=True)
class CheckpointSelection:
    artifacts: tuple[SceneArtifact, ...]
    next_scene_index: int
    previous_whiteboard: WhiteboardPlan | None
    manifest: dict[str, Any] | None
    adopted_legacy: bool
    plan_sha256: str


def _manifest_payload(
    *,
    settings: Settings,
    lesson_plan: LessonPlan,
    lesson_plan_path: Path,
    source_sha256: str,
    language: str,
    generation_job_id: str,
) -> dict[str, Any]:
    return {
        "schema_version": RESUME_MANIFEST_SCHEMA_VERSION,
        "lesson_id": lesson_plan.lesson_id,
        "lesson_plan_sha256": sha256_file(lesson_plan_path),
        "source_sha256": source_sha256,
        "language": normalize_language(language),
        "policy_version": PROJECT_POLICY_VERSION,
        "tts_provider": settings.tts_provider,
        "tts_voice_en": settings.tts_voice_en,
        "tts_voice_ar": settings.tts_voice_ar,
        "tts_rate": settings.tts_rate,
        "tts_volume": settings.tts_volume,
        "video_width": settings.video_width,
        "video_height": settings.video_height,
        "video_fps": settings.video_fps,
        "last_generation_job_id": generation_job_id,
    }


def _check_manifest(
    manifest: dict[str, Any],
    expected: dict[str, Any],
) -> None:
    for field in (
        "lesson_id",
        "lesson_plan_sha256",
        "source_sha256",
        "language",
        "policy_version",
        "tts_provider",
        "tts_voice_en",
        "tts_voice_ar",
        "tts_rate",
        "tts_volume",
        "video_width",
        "video_height",
        "video_fps",
    ):
        if manifest.get(field) != expected.get(field):
            raise CheckpointError(
                f"Checkpoint manifest mismatch for '{field}': "
                f"checkpoint={manifest.get(field)!r}, current={expected.get(field)!r}."
            )


def write_resume_manifest(
    *,
    settings: Settings,
    lesson_plan: LessonPlan,
    lesson_plan_path: Path,
    lesson_dir: Path,
    source_sha256: str,
    language: str,
    generation_job_id: str,
    adopted_legacy: bool = False,
) -> dict[str, Any]:
    payload = _manifest_payload(
        settings=settings,
        lesson_plan=lesson_plan,
        lesson_plan_path=lesson_plan_path,
        source_sha256=source_sha256,
        language=language,
        generation_job_id=generation_job_id,
    )
    payload["adopted_legacy"] = adopted_legacy
    path = lesson_dir / RESUME_MANIFEST_NAME
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    temporary.replace(path)
    return payload


def load_resume_checkpoints(
    *,
    lesson_dir: Path,
    lesson_plan: LessonPlan,
    lesson_plan_path: Path,
    settings: Settings,
    expected_source_sha256: str,
    expected_language: str,
    source_path: Path,
    generation_job_id: str = "",
) -> CheckpointSelection:
    """Load and validate a contiguous prefix of completed scene checkpoints.

    Invalid or missing checkpoints stop the prefix at the earliest unsafe scene.
    Cross-document, cross-language, or configuration-mismatched checkpoints are
    rejected rather than silently used.
    """
    if not lesson_dir.is_dir():
        raise CheckpointError("The checkpoint lesson directory does not exist.")
    plan_language = normalize_language(lesson_plan.preferences.language)
    required_language = normalize_language(expected_language)
    if plan_language != required_language:
        raise CheckpointError(
            f"Lesson plan language '{lesson_plan.preferences.language}' does not "
            f"match requested language '{expected_language}'."
        )
    if not source_path.is_file():
        raise CheckpointError("The source document for the checkpoint is missing.")
    actual_source_sha256 = sha256_file(source_path)
    if actual_source_sha256 != expected_source_sha256:
        raise CheckpointError(
            "The source document hash does not match the checkpoint source."
        )
    document_json = lesson_dir / "document.json"
    if document_json.is_file():
        try:
            document_data = json.loads(document_json.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise CheckpointError("The checkpoint document.json is unreadable.") from exc
        recorded_source = str(document_data.get("source_path") or "").strip()
        if recorded_source:
            recorded = Path(recorded_source).resolve()
            if recorded != source_path.resolve():
                raise CheckpointError(
                    "The checkpoint belongs to a different source document."
                )

    expected_manifest = _manifest_payload(
        settings=settings,
        lesson_plan=lesson_plan,
        lesson_plan_path=lesson_plan_path,
        source_sha256=expected_source_sha256,
        language=expected_language,
        generation_job_id=generation_job_id,
    )
    manifest_path = lesson_dir / RESUME_MANIFEST_NAME
    manifest: dict[str, Any] | None = None
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise CheckpointError("The checkpoint manifest is unreadable.") from exc
        if not isinstance(manifest, dict):
            raise CheckpointError("The checkpoint manifest is invalid.")
        _check_manifest(manifest, expected_manifest)

    artifacts: list[SceneArtifact] = []
    checkpoint_dir = lesson_dir / "scene_artifacts"
    for scene in lesson_plan.scenes:
        path = checkpoint_dir / f"{scene.scene_id}.json"
        if not path.is_file():
            break
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            artifact = artifact_from_dict(data)
        except Exception:
            # Treat an unreadable/incomplete checkpoint as the first missing
            # scene; never report it as completed.
            break
        if (
            artifact.sequence != scene.sequence
            or artifact.package.scene_id != scene.scene_id
            or artifact.scene.scene_id != scene.scene_id
        ):
            raise CheckpointError(
                f"Checkpoint '{scene.scene_id}' does not match the lesson plan."
            )
        artifact_language = normalize_language(artifact.package.script.language)
        if artifact_language != required_language:
            raise CheckpointError(
                f"Checkpoint '{scene.scene_id}' belongs to language "
                f"'{artifact.package.script.language}', not '{expected_language}'."
            )
        if artifact.audio is None or not artifact.audio.segments:
            break
        expected_voice = settings.voice_for_language(artifact.package.script.language)
        lesson_root = lesson_dir.resolve()
        for segment in artifact.audio.segments:
            audio_path = (
                segment.path
                if segment.path.is_absolute()
                else (lesson_dir / segment.path)
            ).resolve()
            if (
                not audio_path.is_file()
                or not audio_path.is_relative_to(lesson_root)
            ):
                # Incomplete/out-of-scope audio means the scene is not safely
                # reusable.
                return _selection_from(
                    artifacts,
                    lesson_plan,
                    manifest,
                    expected_manifest["lesson_plan_sha256"],
                    adopted_legacy=manifest is None,
                )
            if segment.voice != expected_voice:
                raise CheckpointError(
                    f"Checkpoint '{scene.scene_id}' was generated with voice "
                    f"'{segment.voice}', not the configured '{expected_voice}'."
                )
        artifacts.append(artifact)

    return _selection_from(
        artifacts,
        lesson_plan,
        manifest,
        expected_manifest["lesson_plan_sha256"],
        adopted_legacy=manifest is None,
    )


def _selection_from(
    artifacts: list[SceneArtifact],
    lesson_plan: LessonPlan,
    manifest: dict[str, Any] | None,
    plan_sha256: str,
    *,
    adopted_legacy: bool,
) -> CheckpointSelection:
    return CheckpointSelection(
        artifacts=tuple(artifacts),
        next_scene_index=len(artifacts),
        previous_whiteboard=(
            artifacts[-1].package.whiteboard if artifacts else None
        ),
        manifest=manifest,
        adopted_legacy=adopted_legacy,
        plan_sha256=plan_sha256,
    )


__all__ = [
    "CheckpointError",
    "CheckpointSelection",
    "RESUME_MANIFEST_NAME",
    "artifact_from_dict",
    "load_resume_checkpoints",
    "normalize_language",
    "sha256_file",
    "write_resume_manifest",
]
