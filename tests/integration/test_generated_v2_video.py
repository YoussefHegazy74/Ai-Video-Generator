"""Integration checks for the improved automatic-duration v2 video."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ai_video_generator.prompts import find_counter_patterns

ROOT = Path(__file__).resolve().parents[2]
LESSON = ROOT / "data" / "generated" / "deep_learning_intermediate_whiteboard_v2"
VIDEO = ROOT / "data" / "generated" / "deep_learning_intermediate_whiteboard_v2.mp4"

pytestmark = pytest.mark.skipif(
    not VIDEO.is_file() or not (LESSON / "validation.json").is_file(),
    reason="Run the v2 generation pipeline first.",
)


def _load(name: str):
    return json.loads((LESSON / name).read_text(encoding="utf-8"))


def test_v2_is_dynamic_and_technically_valid():
    metadata = _load("run_metadata.json")
    validation = _load("validation.json")
    assert metadata["status"] == "success"
    assert metadata["lesson"]["duration_mode"] == "automatic"
    assert metadata["lesson"]["target_duration_seconds"] is None
    assert metadata["lesson"]["scenes"] >= 3
    assert validation["valid"] is True
    assert validation["width"] == 1920
    assert validation["height"] == 1080
    assert abs(validation["fps"] - 30.0) < 0.5
    assert validation["duration_seconds"] > 120


def test_v2_has_no_scene_counters_and_no_missing_visuals():
    props = _load("render_props.json")
    all_text = [props.get("lessonTitle", ""), props.get("sourceTitle", "")]
    for scene in props["scenes"]:
        all_text.extend([scene["title"], scene["objective"]])
        all_text.extend(segment["text"] for segment in scene["audioSegments"])
        all_text.extend(action.get("text") or "" for action in scene["actions"])
        all_text.extend(point["text"] for point in scene.get("keyPoints", []))
        assert scene["actions"], f"scene {scene['sequence']} has no actions"
        assert all(action["revealDurationInFrames"] > 0 for action in scene["actions"])
        action_segments = {action["segmentId"] for action in scene["actions"]}
        assert all(
            segment["segmentId"] in action_segments
            for segment in scene["audioSegments"]
        )
        shapes = [
            action
            for action in scene["actions"]
            if action["actionType"].startswith("draw_")
        ]
        assert len(shapes) / len(scene["actions"]) >= 0.4
    for text in all_text:
        assert find_counter_patterns(text) == []


def test_v2_sentence_timing_and_progressive_actions():
    props = _load("render_props.json")
    assert props["syncMode"] == "sentence_boundary"
    total_boundaries = 0
    for scene in props["scenes"]:
        boundaries = sum(
            len(segment.get("sentenceBoundaries", []))
            for segment in scene["audioSegments"]
        )
        total_boundaries += boundaries
        assert boundaries > 0
        starts = {action["revealStartFrame"] for action in scene["actions"]}
        assert len(starts) > 1
        assert all(
            action["revealStartFrame"] < scene["durationInFrames"]
            for action in scene["actions"]
        )
    assert total_boundaries >= len(props["scenes"])


def test_v2_visual_qa_report_passed_and_frames_were_extracted():
    qa = _load("qa/visual_qa.json")
    assert qa["passed"] is True
    assert qa["frames_inspected"]
    assert len(qa["frames_inspected"]) >= len(qa["scenes"]) * 3 + 2
    assert qa["manual_review"]["required"] is True
    assert not any(
        issue["severity"] == "critical" for issue in qa["issues"]
    )
    assert not qa["checks"]["counter_text_hits"]
    assert not qa["checks"]["source_counter_hits"]
