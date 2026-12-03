"""Checkpoint and resume safety tests for the generation pipeline."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from ai_video_generator.agents.planning.planning_agent import planning_system_prompt
from ai_video_generator.agents.scene_packaging import ScenePackager
from ai_video_generator.agents.visual_design import VisualDesignAgent
from ai_video_generator.agents.whiteboard import WhiteboardDirectorAgent
from ai_video_generator.core.settings import Settings
from ai_video_generator.models.lesson_plan import LessonPlan
from ai_video_generator.models.scene import SceneScript
from ai_video_generator.models.scene_planning import ScenePlanningResult
from ai_video_generator.tts.edge_tts_provider import (
    AudioSegment,
    SceneAudio,
)
from ai_video_generator.video.checkpoints import (
    CheckpointError,
    load_resume_checkpoints,
    write_resume_manifest,
)
from ai_video_generator.video.render_payload import SceneArtifact
from ai_video_generator.video.scene_timing import DurationLimits


def _visual_payload() -> dict:
    return {
        "scene_id": "scene-001",
        "items": [
            {
                "visual_id": "vis-layers",
                "purpose": "explain_concept",
                "kind": "diagram",
                "description": "Show each layer passing information to the next group.",
                "segment_ids": ["seg-1"],
                "key_point_ids": ["kp-1"],
                "source_ids": ["src-1"],
                "exact_text": ["Layer 1 -> Layer 2"],
                "accessibility_notes": ["Describe the flow direction aloud."],
            }
        ],
    }


def _checkpoint_environment(
    tmp_path: Path,
    planning_input,
    script_payload,
    whiteboard_payload,
    fake_llm_factory,
):
    settings = Settings.load()
    source = tmp_path / "source.pdf"
    source.write_bytes(b"resume source bytes")
    source_sha = __import__("hashlib").sha256(source.read_bytes()).hexdigest()
    lesson_dir = tmp_path / "lesson"
    checkpoint_dir = lesson_dir / "scene_artifacts"
    audio_dir = lesson_dir / "audio" / "scene-001"
    checkpoint_dir.mkdir(parents=True)
    audio_dir.mkdir(parents=True)
    audio_path = audio_dir / "seg-1.mp3"
    audio_path.write_bytes(b"fake-audio")

    script = SceneScript.from_dict(script_payload)
    whiteboard = WhiteboardDirectorAgent(
        fake_llm_factory(json.dumps(whiteboard_payload))
    ).generate_for_scene(planning_input, script)
    visual = VisualDesignAgent(
        fake_llm_factory(json.dumps(_visual_payload()))
    ).generate_for_scene(planning_input, script, whiteboard=whiteboard)
    planning_result = ScenePlanningResult(
        lesson_id=planning_input.lesson_id,
        scene=planning_input.scene,
        script=script,
        whiteboard=whiteboard,
    )
    package = ScenePackager().package(
        planning_result,
        visual,
        DurationLimits(minimum_seconds=20.0, maximum_seconds=60.0),
    )
    audio = SceneAudio(
        scene_id="scene-001",
        segments=[
            AudioSegment(
                segment_id="seg-1",
                path=audio_path,
                relative_path="audio/scene-001/seg-1.mp3",
                duration_seconds=10.0,
                text="Example narration.",
                provider="edge-tts",
                voice=settings.voice_for_language("en"),
            )
        ],
        provider="edge-tts",
        voice=settings.voice_for_language("en"),
    )
    artifact = SceneArtifact(
        sequence=1,
        scene=planning_input.scene,
        planning_result=planning_result,
        visual_result=visual,
        package=package,
        audio=audio,
    )
    (checkpoint_dir / "scene-001.json").write_text(
        json.dumps(
            {
                "sequence": artifact.sequence,
                "planning_result": artifact.planning_result.to_dict(),
                "visual_result": artifact.visual_result.to_dict(),
                "package": artifact.package.to_dict(),
                "audio": artifact.audio.to_dict(),
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    scene_two = replace(
        planning_input.scene,
        scene_id="scene-002",
        sequence=2,
        title="Second scene",
    )
    lesson_plan = LessonPlan(
        lesson_id=planning_input.lesson_id,
        title="Checkpoint Test",
        selected_pages=planning_input.selected_pages,
        preferences=planning_input.preferences,
        scenes=(planning_input.scene, scene_two),
    )
    lesson_plan_path = lesson_dir / "lesson_plan.json"
    lesson_plan_path.write_text(
        json.dumps(lesson_plan.to_dict(), ensure_ascii=False),
        encoding="utf-8",
    )
    (lesson_dir / "document.json").write_text(
        json.dumps({"source_path": str(source)}), encoding="utf-8"
    )
    return {
        "settings": settings,
        "source": source,
        "source_sha": source_sha,
        "lesson_dir": lesson_dir,
        "lesson_plan": lesson_plan,
        "lesson_plan_path": lesson_plan_path,
    }


def _load(env, **overrides):
    values = {
        "lesson_dir": env["lesson_dir"],
        "lesson_plan": env["lesson_plan"],
        "lesson_plan_path": env["lesson_plan_path"],
        "settings": env["settings"],
        "expected_source_sha256": env["source_sha"],
        "expected_language": "en",
        "source_path": env["source"],
        "generation_job_id": "gen-test",
    }
    values.update(overrides)
    return load_resume_checkpoints(**values)


def test_valid_checkpoint_prefix_is_reused_and_failed_scene_is_not_complete(
    tmp_path,
    planning_input,
    script_payload,
    whiteboard_payload,
    fake_llm_factory,
) -> None:
    env = _checkpoint_environment(
        tmp_path, planning_input, script_payload, whiteboard_payload, fake_llm_factory
    )
    selection = _load(env)
    assert [item.package.scene_id for item in selection.artifacts] == ["scene-001"]
    assert selection.next_scene_index == 1
    assert selection.previous_whiteboard.scene_id == "scene-001"
    assert selection.adopted_legacy is True


def test_resume_manifest_is_written_and_reused(
    tmp_path,
    planning_input,
    script_payload,
    whiteboard_payload,
    fake_llm_factory,
) -> None:
    env = _checkpoint_environment(
        tmp_path, planning_input, script_payload, whiteboard_payload, fake_llm_factory
    )
    write_resume_manifest(
        settings=env["settings"],
        lesson_plan=env["lesson_plan"],
        lesson_plan_path=env["lesson_plan_path"],
        lesson_dir=env["lesson_dir"],
        source_sha256=env["source_sha"],
        language="en",
        generation_job_id="gen-test",
    )
    selection = _load(env)
    assert selection.adopted_legacy is False
    assert len(selection.artifacts) == 1
    assert selection.manifest is not None


def test_checkpoint_from_another_document_is_rejected(
    tmp_path,
    planning_input,
    script_payload,
    whiteboard_payload,
    fake_llm_factory,
) -> None:
    env = _checkpoint_environment(
        tmp_path, planning_input, script_payload, whiteboard_payload, fake_llm_factory
    )
    other = tmp_path / "other.pdf"
    other.write_bytes(b"other bytes")
    (env["lesson_dir"] / "document.json").write_text(
        json.dumps({"source_path": str(other)}), encoding="utf-8"
    )
    with pytest.raises(CheckpointError, match="different source document"):
        _load(env)


def test_checkpoint_from_another_language_is_rejected(
    tmp_path,
    planning_input,
    script_payload,
    whiteboard_payload,
    fake_llm_factory,
) -> None:
    env = _checkpoint_environment(
        tmp_path, planning_input, script_payload, whiteboard_payload, fake_llm_factory
    )
    with pytest.raises(CheckpointError, match="language"):
        _load(env, expected_language="ar")


def test_stale_manifest_after_voice_config_change_is_rejected(
    tmp_path,
    planning_input,
    script_payload,
    whiteboard_payload,
    fake_llm_factory,
) -> None:
    env = _checkpoint_environment(
        tmp_path, planning_input, script_payload, whiteboard_payload, fake_llm_factory
    )
    write_resume_manifest(
        settings=env["settings"],
        lesson_plan=env["lesson_plan"],
        lesson_plan_path=env["lesson_plan_path"],
        lesson_dir=env["lesson_dir"],
        source_sha256=env["source_sha"],
        language="en",
        generation_job_id="gen-test",
    )
    changed = replace(env["settings"], tts_voice_en="different-voice")
    with pytest.raises(CheckpointError, match="Checkpoint manifest mismatch"):
        _load(env, settings=changed)


def test_missing_audio_checkpoint_is_not_reported_complete(
    tmp_path,
    planning_input,
    script_payload,
    whiteboard_payload,
    fake_llm_factory,
) -> None:
    env = _checkpoint_environment(
        tmp_path, planning_input, script_payload, whiteboard_payload, fake_llm_factory
    )
    (env["lesson_dir"] / "audio" / "scene-001" / "seg-1.mp3").unlink()
    selection = _load(env)
    assert selection.artifacts == ()
    assert selection.next_scene_index == 0


def test_corrupt_checkpoint_is_not_reported_complete(
    tmp_path,
    planning_input,
    script_payload,
    whiteboard_payload,
    fake_llm_factory,
) -> None:
    env = _checkpoint_environment(
        tmp_path, planning_input, script_payload, whiteboard_payload, fake_llm_factory
    )
    (env["lesson_dir"] / "scene_artifacts" / "scene-001.json").write_text(
        "{not-json", encoding="utf-8"
    )
    selection = _load(env)
    assert selection.artifacts == ()
    assert selection.next_scene_index == 0


def test_source_hash_mismatch_is_rejected(
    tmp_path,
    planning_input,
    script_payload,
    whiteboard_payload,
    fake_llm_factory,
) -> None:
    env = _checkpoint_environment(
        tmp_path, planning_input, script_payload, whiteboard_payload, fake_llm_factory
    )
    with pytest.raises(CheckpointError, match="hash"):
        _load(env, expected_source_sha256="wrong")


def test_planning_prompt_honors_language() -> None:
    assert "Keep the plan in English" in planning_system_prompt("en")
    assert "Keep the plan in Arabic" in planning_system_prompt("ar")


def test_scene_artifact_checkpoint_is_persisted(tmp_path) -> None:
    from ai_video_generator.agents.orchestration.workflow_orchestrator import (
        WorkflowOrchestrator,
    )

    # Use a tiny object matching the checkpoint serializer's required fields.
    class DummyPackage:
        scene_id = "scene-001"

        def to_dict(self):
            return {"scene_id": "scene-001"}

    class DummyPlanning:
        def to_dict(self):
            return {"scene": {"scene_id": "scene-001"}}

    class DummyVisual:
        def to_dict(self):
            return {"scene_id": "scene-001"}

    class DummyArtifact:
        sequence = 1

        def __init__(self):
            self.package = DummyPackage()
            self.planning_result = DummyPlanning()
            self.visual_result = DummyVisual()
            self.audio = None

    WorkflowOrchestrator._save_scene_artifact(DummyArtifact(), tmp_path)
    checkpoint = tmp_path / "scene_artifacts" / "scene-001.json"
    assert checkpoint.is_file()
    assert json.loads(checkpoint.read_text(encoding="utf-8"))["sequence"] == 1
