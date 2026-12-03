"""Integration checks for the full policy 4.0.0 v4 lesson."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LESSON = ROOT / "data" / "generated" / "deep_learning_intermediate_whiteboard_v4"
VIDEO = ROOT / "data" / "generated" / "deep_learning_intermediate_whiteboard_v4.mp4"

pytestmark = pytest.mark.skipif(
    not VIDEO.is_file() or not (LESSON / "validation.json").is_file(),
    reason="Run the v4 full generation pipeline first.",
)


def _load(name: str):
    return json.loads((LESSON / name).read_text(encoding="utf-8"))


def test_v4_is_full_dynamic_and_technically_valid():
    metadata = _load("run_metadata.json")
    validation = _load("validation.json")
    assert metadata["status"] == "success"
    assert metadata["mode"] == "full"
    assert metadata["generation_policy"]["version"] == "4.0.0"
    assert metadata["lesson"]["scenes"] == 18
    assert metadata["lesson"]["duration_mode"] == "automatic"
    assert metadata["lesson"]["target_duration_seconds"] is None
    assert validation["valid"] is True
    assert validation["width"] == 1920
    assert validation["height"] == 1080
    assert abs(validation["fps"] - 30.0) < 0.5
    assert validation["duration_seconds"] > 600


def test_v4_uses_transparent_annotations_and_readable_takeaways():
    props = _load("render_props.json")
    assert props["generationMode"] == "full"
    assert props["generationPolicyVersion"] == "4.0.0"
    assert props["annotationStyle"]["backgroundOpacity"] <= 0.10
    assert props["annotationStyle"]["shapeAvoidance"] is True
    assert props["annotationStyle"]["maxVisibleLabels"] <= 14
    assert props["typography"]["takeawayFontSize"] >= 18
    assert props["typography"]["panelBodyMinFontSize"] >= 13
    for scene in props["scenes"]:
        assert scene["mainConcept"]
        assert scene["visualFocus"]
        assert scene["explanations"]


def test_v4_panel_covers_every_segment_and_has_no_counters():
    props = _load("render_props.json")
    text_values = [props["lessonTitle"], props["sourceTitle"]]
    for scene in props["scenes"]:
        segments = {segment["segmentId"] for segment in scene["audioSegments"]}
        covered = set()
        for card in scene["explanations"]:
            covered.update(card["segmentIds"])
            text_values.extend(
                [
                    card.get("title") or "",
                    card.get("definition") or "",
                    card.get("takeaway") or "",
                ]
            )
        assert segments <= covered
        text_values.extend(segment["text"] for segment in scene["audioSegments"])
        text_values.extend(action.get("text") or "" for action in scene["actions"])
    assert "scene 1" not in " ".join(text_values).lower()


def test_v4_qa_passed_with_only_structural_density_warnings():
    qa = _load("qa/visual_qa.json")
    assert qa["passed"] is True
    assert len(qa["frames_inspected"]) >= 56
    assert not any(
        issue["severity"] == "critical" for issue in qa["issues"]
    )
    warning_codes = {
        issue["code"] for issue in qa["issues"] if issue["severity"] == "warning"
    }
    assert warning_codes <= {"annotation_density_scene"}
    assert qa["checks"]["grid_2x2_scenes"] == []
    assert qa["checks"]["weak_dominant_scenes"] == []
    assert len(qa["checks"]["panel_complete_scenes"]) == 18
    assert qa["checks"]["counter_text_hits"] == []
    assert qa["checks"]["source_counter_hits"] == []
