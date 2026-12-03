"""Integration checks for the concept-focused policy 3.0.0 v3 video."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ai_video_generator.prompts import find_counter_patterns

ROOT = Path(__file__).resolve().parents[2]
LESSON = ROOT / "data" / "generated" / "deep_learning_intermediate_whiteboard_v3"
VIDEO = ROOT / "data" / "generated" / "deep_learning_intermediate_whiteboard_v3.mp4"

pytestmark = pytest.mark.skipif(
    not VIDEO.is_file() or not (LESSON / "validation.json").is_file(),
    reason="Run the v3 generation pipeline first.",
)


def _load(name: str):
    return json.loads((LESSON / name).read_text(encoding="utf-8"))


def test_v3_is_dynamic_and_technically_valid():
    metadata = _load("run_metadata.json")
    validation = _load("validation.json")
    assert metadata["status"] == "success"
    assert metadata["lesson"]["duration_mode"] == "automatic"
    assert metadata["lesson"]["target_duration_seconds"] is None
    assert metadata["lesson"]["scenes"] >= 3
    assert metadata["generation_policy"]["version"] == "3.0.0"
    assert validation["valid"] is True
    assert validation["width"] == 1920
    assert validation["height"] == 1080
    assert abs(validation["fps"] - 30.0) < 0.5
    assert validation["duration_seconds"] > 120


def test_v3_has_one_dominant_concept_per_page_and_no_counters():
    props = _load("render_props.json")
    assert props["generationPolicyVersion"] == "3.0.0"
    all_text = [props.get("lessonTitle", ""), props.get("sourceTitle", "")]
    rich_types = {
        "draw_curve",
        "draw_axis",
        "draw_grid",
        "draw_polygon",
        "draw_dot",
    }
    for scene in props["scenes"]:
        assert scene.get("mainConcept")
        assert scene.get("visualFocus")
        all_text.extend([scene["title"], scene["objective"]])
        all_text.extend(segment["text"] for segment in scene["audioSegments"])
        all_text.extend(action.get("text") or "" for action in scene["actions"])
        all_text.extend(
            card.get("title") or "" for card in scene.get("explanations", [])
        )
        regions = [
            region
            for region in scene["layout"]["regions"]
            if region["kind"] != "title"
        ]
        assert 1 <= len(regions) <= 3
        areas = [region["width"] * region["height"] for region in regions]
        assert max(areas) / sum(areas) >= 0.5
        shape_types = {
            action["actionType"]
            for action in scene["actions"]
            if action["actionType"].startswith("draw_")
        }
        assert len(shape_types) >= 3
        assert shape_types & rich_types
        assert sum(
            1
            for action in scene["actions"]
            if action["actionType"] == "write_label"
        ) >= 1
    for text in all_text:
        assert find_counter_patterns(text) == []


def test_v3_panel_is_expanded_and_covers_every_segment():
    props = _load("render_props.json")
    for scene in props["scenes"]:
        segments = {segment["segmentId"] for segment in scene["audioSegments"]}
        covered = set()
        assert scene["explanations"]
        for card in scene["explanations"]:
            covered.update(card["segmentIds"])
            assert card["definition"]
            assert len(card["howItWorks"]) >= 2
            assert card["keyTerms"]
            assert card["takeaway"]
            assert card["whyItMatters"]
        assert segments <= covered, scene["sceneId"]


def test_v3_is_progressive_and_sentence_synchronized():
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
        per_segment = {}
        for action in scene["actions"]:
            segment_id = action["segmentId"]
            per_segment[segment_id] = per_segment.get(segment_id, 0) + 1
        assert max(per_segment.values()) <= 14
        assert len(scene["actions"]) <= 60
    assert total_boundaries >= len(props["scenes"])


def test_v3_visual_qa_passed_for_policy_checks():
    qa = _load("qa/visual_qa.json")
    assert qa["passed"] is True
    assert len(qa["frames_inspected"]) >= len(qa["scenes"]) * 3 + 2
    assert qa["manual_review"]["required"] is True
    assert not any(issue["severity"] == "critical" for issue in qa["issues"])
    assert not qa["checks"]["counter_text_hits"]
    assert not qa["checks"]["source_counter_hits"]
    assert qa["checks"]["grid_2x2_scenes"] == []
    assert qa["checks"]["weak_dominant_scenes"] == []
    assert len(qa["checks"]["panel_complete_scenes"]) == len(qa["scenes"])
    assert len(qa["checks"]["rich_diagram_scenes"]) == len(qa["scenes"])
