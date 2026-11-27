"""Tests for visual coverage evaluation and blank-frame detection."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from ai_video_generator.integrations.visual_storytelling import (
    build_story_visual,
)
from ai_video_generator.video.generation_contract import (
    SceneSet,
    SceneSpec,
    VisualSpec,
)
from ai_video_generator.video.visual_coverage import (
    CoverageThresholds,
    analyze_video_frames,
    evaluate_scene_set,
    expected_visual_type,
    frame_visual_stats,
)




def _scene(
    scene_id: str = "scene-1",
    *,
    index: int = 0,
    text: str = (
        "A dataset contains samples and features. In supervised learning the model "
        "compares predictions with labels. A loss function measures the error and "
        "gradient descent updates the weights. Training curves reveal overfitting, "
        "and evaluation uses accuracy, precision, recall, and a confusion matrix."
    ),
    duration: float = 90.0,
) -> SceneSpec:
    visual = build_story_visual(
        VisualSpec(instructions=["test"], text_elements=[], drawing_steps=[]),
        scene_id=scene_id,
        title="Machine Learning lesson",
        segments=[("seg-1", text, duration)],
        key_points=["Machine learning learns from examples"],
        total_seconds=duration,
        language="en",
    )
    return SceneSpec(
        scene_id=scene_id,
        scene_index=index,
        title="Machine Learning lesson",
        learning_objective="Explain machine learning.",
        narration=text,
        speech_narration=text,
        narration_segments=[
            {
                "segment_id": "seg-1",
                "text": text,
                "speech_text": text,
                "visual_text": text,
                "estimated_duration_seconds": duration,
            }
        ],
        visual=visual,
        target_duration_seconds=duration,
    )


def test_planned_story_scene_passes_coverage():
    scene_set = SceneSet(scenes=[_scene()])
    report = evaluate_scene_set(
        scene_set,
        CoverageThresholds(max_update_gap=70.0),
    )

    assert report.passed, report.to_markdown()
    assert report.metrics["meaningful_coverage"] == 1.0
    assert report.metrics["event_count"] > 0
    assert report.metrics["relevance_ratio"] == 1.0


def test_missing_story_events_fail_with_timestamped_finding():
    scene = _scene()
    scene.visual = scene.visual.model_copy(update={"story_events": []})
    report = evaluate_scene_set(SceneSet(scenes=[scene]))

    assert not report.passed
    finding = next(
        item for item in report.findings if item.code == "missing_story_events"
    )
    assert finding.scene_id == "scene-1"
    assert finding.start_seconds == 0.0
    assert finding.end_seconds == 90.0


def test_text_only_event_is_low_information():
    scene = _scene()
    text_action = next(
        action
        for action in scene.visual.drawing_actions
        if action.action_type == "write_text"
    )
    scene.visual = scene.visual.model_copy(
        update={
            "drawing_actions": [text_action],
            "story_events": [
                scene.visual.story_events[0].model_copy(
                    update={"action_ids": [text_action.action_id]}
                )
            ],
        }
    )
    report = evaluate_scene_set(SceneSet(scenes=[scene]))

    assert not report.passed
    assert any(
        finding.code == "low_information_event"
        for finding in report.findings
    )
    assert report.metrics["low_information_ratio"] > 0


def test_mismatched_visual_type_is_flagged():
    assert expected_visual_type("In Python, scikit-learn fits a model.") == "code"
    assert expected_visual_type("Overfitting raises validation loss.") == "chart"
    assert expected_visual_type("The spam email is classified.") == "illustration"

    scene = _scene()
    event = scene.visual.story_events[0].model_copy(
        update={"visual_type": "chart", "narration_excerpt": "spam email"}
    )
    scene.visual = scene.visual.model_copy(update={"story_events": [event]})
    report = evaluate_scene_set(SceneSet(scenes=[scene]))

    assert any(
        finding.code == "narration_visual_mismatch"
        for finding in report.findings
    )


def test_blank_and_filled_frame_statistics():
    width, height = 100, 60
    blank = bytes([248, 250, 252] * (width * height))
    blank_stats = frame_visual_stats(blank, width, height, (0.0, 0.0, 1.0, 1.0))
    assert blank_stats["ink_fraction"] < 0.001

    pixels = bytearray(blank)
    for y in range(10, 40):
        for x in range(20, 70):
            offset = (y * width + x) * 3
            pixels[offset : offset + 3] = b"\x25\x63\xeb"
    filled_stats = frame_visual_stats(
        bytes(pixels), width, height, (0.0, 0.0, 1.0, 1.0)
    )
    assert filled_stats["ink_fraction"] > 0.15
    assert filled_stats["edge_density"] > 0


def test_blank_video_produces_timestamped_blank_interval(tmp_path: Path):
    if not shutil.which("ffmpeg"):
        import pytest

        pytest.skip("ffmpeg is not available")
    video = tmp_path / "blank.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=#F8FAFC:s=320x180:d=4:r=5",
            "-pix_fmt",
            "yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            str(video),
        ],
        check=True,
    )
    thresholds = CoverageThresholds(
        frame_sample_fps=1.0,
        frame_panel=(0.0, 0.0, 1.0, 1.0),
        frame_blank_ink=0.001,
        frame_blank_edges=0.0001,
        frame_low_ink=0.001,
        max_blank_interval=2.0,
    )
    report = analyze_video_frames(video, thresholds=thresholds)

    assert not report.passed
    assert report.metrics["frames_sampled"] >= 3
    assert report.metrics["blank_frame_ratio"] > 0.9
    assert any(
        finding.code == "blank_screen_interval"
        for finding in report.findings
    )


def test_report_serializes_without_slots_failures():
    report = evaluate_scene_set(SceneSet(scenes=[_scene()]))
    payload = report.to_dict()
    assert json.dumps(payload)
    assert payload["thresholds"]["min_meaningful_coverage"] == 0.85
    assert "# Visual Coverage Report" in report.to_markdown()
