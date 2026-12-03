"""Render-payload tests for real scene contracts and audio timing."""

from __future__ import annotations

from pathlib import Path

from ai_video_generator.agents.scene_packaging import ScenePackager
from ai_video_generator.models.lesson_plan import LessonPlan
from ai_video_generator.models.scene import SceneScript
from ai_video_generator.models.scene_planning import ScenePlanningResult
from ai_video_generator.models.visual_plan import VisualPlan
from ai_video_generator.models.visual_planning import VisualPlanningResult
from ai_video_generator.tts.edge_tts_provider import AudioSegment, SceneAudio
from ai_video_generator.video.render_payload import SceneArtifact, build_render_props
from ai_video_generator.video.scene_timing import DurationLimits
from ai_video_generator.whiteboard.plan import WhiteboardPlan


def test_build_render_props_uses_measured_audio_timing(
    planning_input, script_payload, whiteboard_payload
):
    script = SceneScript.from_dict(script_payload)
    whiteboard = WhiteboardPlan.from_dict(whiteboard_payload)
    visual_plan = VisualPlan(scene_id="scene-001", items=())
    planning_result = ScenePlanningResult(
        lesson_id="lesson-001",
        scene=planning_input.scene,
        script=script,
        whiteboard=whiteboard,
    )
    visual_result = VisualPlanningResult(
        scene_id="scene-001", plan=visual_plan
    )
    package = ScenePackager().package(
        planning_result,
        visual_result,
        DurationLimits(minimum_seconds=20.0, maximum_seconds=60.0),
    )
    lesson_plan = LessonPlan(
        lesson_id="lesson-001",
        title="Neural Networks",
        selected_pages=planning_input.selected_pages,
        preferences=planning_input.preferences,
        scenes=(planning_input.scene,),
    )
    measured = (12.0, 10.0, 8.0)
    audio = SceneAudio(
        scene_id="scene-001",
        segments=[
            AudioSegment(
                segment_id=segment.segment_id,
                path=Path(f"{segment.segment_id}.mp3"),
                relative_path=f"audio/scene-001/{segment.segment_id}.mp3",
                duration_seconds=duration,
                text=segment.text,
                provider="edge-tts",
                voice="en-US-AriaNeural",
            )
            for segment, duration in zip(script.segments, measured, strict=True)
        ],
        provider="edge-tts",
        voice="en-US-AriaNeural",
    )
    artifact = SceneArtifact(
        sequence=1,
        scene=planning_input.scene,
        planning_result=planning_result,
        visual_result=visual_result,
        package=package,
        audio=audio,
    )
    props = build_render_props(
        lesson_plan=lesson_plan,
        artifacts=[artifact],
        width=1920,
        height=1080,
        fps=30,
        language="en",
    )
    assert props["width"] == 1920
    assert props["height"] == 1080
    assert props["fps"] == 30
    assert props["scenes"][0]["durationInFrames"] > 900
    audio_segments = props["scenes"][0]["audioSegments"]
    assert [segment["startFrame"] for segment in audio_segments] == [
        0,
        365,
        670,
    ]
    assert props["totalDurationInFrames"] == (
        props["titleDurationInFrames"]
        + props["scenes"][0]["durationInFrames"]
    )
    assert props["syncMode"] == "sentence_boundary"
    actions = props["scenes"][0]["actions"]
    assert actions
    assert all(action["revealStartFrame"] >= 0 for action in actions)
    assert all(action["revealDurationInFrames"] > 0 for action in actions)
    assert len({action["revealStartFrame"] for action in actions}) > 1
    assert any(action["actionType"].startswith("draw_") for action in actions)


def test_build_render_props_includes_v3_panel_and_rich_action_fields(
    planning_input, script_payload, whiteboard_payload
):
    script = SceneScript.from_dict(script_payload)
    whiteboard = WhiteboardPlan.from_dict(whiteboard_payload)
    explanations = [
        {
            "explanation_id": f"exp-{index}",
            "segment_ids": [f"seg-{index}"],
            "title": "Layer transformation",
            "definition": "A layer transforms its input representation.",
            "how_it_works": [
                "Receive the representation.",
                "Apply weights and nonlinearity.",
            ],
            "key_terms": ["weights: learned strengths"],
            "formula": "h = f(Wx + b)",
            "takeaway": "Layers build representations.",
            "why_it_matters": "Depth enables complex functions.",
        }
        for index in range(1, 4)
    ]
    visual_plan = VisualPlan.from_dict(
        {
            "scene_id": "scene-001",
            "items": [
                {
                    "visual_id": "vis-main",
                    "purpose": "explain_concept",
                    "kind": "diagram",
                    "description": "One dominant layer diagram.",
                }
            ],
            "explanations": explanations,
        }
    )
    planning_result = ScenePlanningResult(
        lesson_id="lesson-001",
        scene=planning_input.scene,
        script=script,
        whiteboard=whiteboard,
    )
    visual_result = VisualPlanningResult(
        scene_id="scene-001", plan=visual_plan
    )
    package = ScenePackager().package(
        planning_result,
        visual_result,
        DurationLimits(minimum_seconds=20.0, maximum_seconds=60.0),
    )
    lesson_plan = LessonPlan(
        lesson_id="lesson-001",
        title="Neural Networks",
        selected_pages=planning_input.selected_pages,
        preferences=planning_input.preferences,
        scenes=(planning_input.scene,),
    )
    audio = SceneAudio(
        scene_id="scene-001",
        segments=[
            AudioSegment(
                segment_id=segment.segment_id,
                path=Path(f"{segment.segment_id}.mp3"),
                relative_path=f"audio/scene-001/{segment.segment_id}.mp3",
                duration_seconds=10.0,
                text=segment.text,
                provider="edge-tts",
                voice="en-US-AriaNeural",
            )
            for segment in script.segments
        ],
        provider="edge-tts",
        voice="en-US-AriaNeural",
    )
    artifact = SceneArtifact(
        sequence=1,
        scene=planning_input.scene,
        planning_result=planning_result,
        visual_result=visual_result,
        package=package,
        audio=audio,
    )
    props = build_render_props(
        lesson_plan=lesson_plan,
        artifacts=[artifact],
        width=1920,
        height=1080,
        fps=30,
        language="en",
    )

    assert props["generationPolicyVersion"] == "4.0.0"
    assert props["generationMode"] == "full"
    assert props["annotationStyle"]["backgroundOpacity"] == 0.0
    assert props["annotationStyle"]["shapeAvoidance"] is True
    assert props["annotationStyle"]["maxVisibleLabels"] <= 14
    assert props["typography"]["takeawayFontSize"] >= 18
    assert props["typography"]["panelBodyMinFontSize"] >= 13
    scene = props["scenes"][0]
    assert len(scene["explanations"]) == 3
    assert scene["explanations"][0]["howItWorks"]
    assert scene["explanations"][0]["formula"] == "h = f(Wx + b)"
    assert "mainConcept" in scene
    assert "visualFocus" in scene
    assert all(
        {"strokeWidth", "rows", "columns", "semanticRole"} <= set(action)
        for action in scene["actions"]
    )
