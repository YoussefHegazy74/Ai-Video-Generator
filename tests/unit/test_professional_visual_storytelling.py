"""Regression tests for the professional-v3 visual path."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageChops

from ai_video_generator.integrations.deterministic_whiteboard_provider import (
    DeterministicWhiteboardProvider,
)
from ai_video_generator.integrations.visual_storytelling import (
    build_premium_composition_visual,
    build_story_visual,
)
from ai_video_generator.video.generation_contract import (
    SceneSpec,
    VisualSpec,
)
from ai_video_generator.video.professional_quality import (
    evaluate_professional_scenes,
)

SEGMENTS = (
    (
        "seg-1",
        "A workflow starts with a problem, then data, training, evaluation, and deployment.",
        22.0,
    ),
    (
        "seg-2",
        "A neural network passes features through hidden layers and produces a prediction.",
        22.0,
    ),
)


def _premium_scene(visual: VisualSpec) -> SceneSpec:
    text = " ".join(SEGMENTS[0][1].split() + SEGMENTS[1][1].split())
    return SceneSpec(
        scene_id="professional-test",
        scene_index=0,
        title="Professional test",
        learning_objective="Verify professional motion and semantics.",
        narration=text,
        speech_narration=text,
        narration_segments=[
            {
                "segment_id": "seg-1",
                "text": SEGMENTS[0][1],
                "speech_text": SEGMENTS[0][1],
                "visual_text": SEGMENTS[0][1],
                "estimated_duration_seconds": 22.0,
            },
            {
                "segment_id": "seg-2",
                "text": SEGMENTS[1][1],
                "speech_text": SEGMENTS[1][1],
                "visual_text": SEGMENTS[1][1],
                "estimated_duration_seconds": 22.0,
            },
        ],
        visual=visual,
        target_duration_seconds=44.0,
        language="en",
    )


def test_professional_plan_has_motion_semantics_and_event_bounded_actions():
    visual = build_story_visual(
        VisualSpec(instructions=["base"]),
        scene_id="professional-plan",
        title="Professional plan",
        segments=SEGMENTS,
        key_points=[],
        total_seconds=44.0,
        language="en",
        professional=True,
    )

    motions = {action.motion for action in visual.drawing_actions}
    assert {"draw", "scale_in"} <= motions
    assert len(motions) >= 3
    assert all(event.concept for event in visual.story_events)
    assert all(event.relationships for event in visual.story_events)
    assert all(event.expected_understanding for event in visual.story_events)
    actions = {action.action_id: action for action in visual.drawing_actions}
    for event in visual.story_events:
        for action_id in event.action_ids:
            action = actions[action_id]
            assert action.start_fraction >= event.start_fraction - 0.03
            assert action.end_fraction <= event.end_fraction + 0.03


def test_legacy_plan_does_not_opt_into_new_motion_or_semantics():
    visual = build_story_visual(
        VisualSpec(instructions=["base"]),
        scene_id="legacy-plan",
        title="Legacy plan",
        segments=SEGMENTS,
        key_points=["A key point"],
        total_seconds=44.0,
        language="en",
    )

    assert all(action.motion == "draw" for action in visual.drawing_actions)
    assert all(event.concept is None for event in visual.story_events)
    assert any(
        action.region and action.region.region_id == "story-text"
        for action in visual.drawing_actions
    )


def test_professional_render_moves_and_finishes_without_text_loss():
    provider = DeterministicWhiteboardProvider(
        None,
        None,
        width=960,
        height=540,
        fps=15,
        premium_visuals=True,
    )
    visual = build_premium_composition_visual(
        "network",
        language="en",
        excerpt=(
            "A neural network passes features through hidden layers and produces "
            "a prediction. The layers learn weighted patterns."
        ),
        duration=16.0,
        scene_id="professional-network",
        professional=True,
    )
    scene = _premium_scene(visual)
    early = provider._render_frame(scene, 0.18)
    middle = provider._render_frame(scene, 0.50)
    final = provider._render_frame(scene, 0.78)

    assert ImageChops.difference(early, middle).getbbox() is not None
    assert ImageChops.difference(middle, final).getbbox() is not None
    records = provider.audit_scene_text(scene)
    assert records
    assert not any(
        record.get("kind") == "label" and not record.get("fits")
        for record in records
    )
    assert not any(
        "…" in str(record.get("text") or record.get("label") or "")
        for record in records
    )


def test_professional_quality_audit_passes_clean_plan():
    provider = DeterministicWhiteboardProvider(
        None,
        None,
        width=960,
        height=540,
        fps=15,
        premium_visuals=True,
    )
    visual = build_story_visual(
        VisualSpec(instructions=["base"]),
        scene_id="professional-quality",
        title="Professional quality",
        segments=SEGMENTS,
        key_points=[],
        total_seconds=44.0,
        language="en",
        professional=True,
    )
    scene = _premium_scene(visual)
    records = provider.audit_scene_text(scene)
    quality = evaluate_professional_scenes(
        [scene], text_records_by_scene={scene.scene_id: records}
    )

    assert quality.passed
    assert quality.to_dict()["summary"]["derived_focus_ratio"] == 1.0
    assert quality.to_dict()["summary"]["semantic_metadata_ratio"] == 1.0
    assert quality.to_dict()["summary"]["missing_labels"] == 0


def test_professional_visuals_env_setting_enables_production_mode(tmp_path: Path):
    from ai_video_generator.core.settings import load_settings

    config = tmp_path / "config"
    config.mkdir()
    (config / "settings.yaml").write_text("{}\n", encoding="utf-8")
    (config / "video_generation.yaml").write_text("{}\n", encoding="utf-8")
    settings = load_settings(
        config,
        project_root=tmp_path,
        env={"AIVG_PLANNING_PROFESSIONAL_VISUALS": "1"},
        load_dotenv_file=False,
    )
    assert settings.planning.professional_visuals is True
    default = load_settings(
        config,
        project_root=tmp_path,
        env={},
        load_dotenv_file=False,
    )
    assert default.planning.professional_visuals is False


def test_professional_setting_reaches_provider_factory(tmp_path: Path):
    from ai_video_generator.core.settings import load_settings
    from ai_video_generator.integrations.provider_factory import build_provider

    config = tmp_path / "config"
    config.mkdir()
    (config / "settings.yaml").write_text("{}\n", encoding="utf-8")
    (config / "video_generation.yaml").write_text("{}\n", encoding="utf-8")
    settings = load_settings(
        config,
        project_root=tmp_path,
        env={"AIVG_PLANNING_PROFESSIONAL_VISUALS": "true"},
        load_dotenv_file=False,
    )

    provider = build_provider(settings, None, narrator=object())

    assert provider.premium_visuals is True
