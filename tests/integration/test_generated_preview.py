"""Integration checks for the policy 4.0.0 60-second preview."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LESSON = (
    ROOT
    / "data"
    / "generated"
    / "deep_learning_intermediate_whiteboard_preview_60s"
)
VIDEO = (
    ROOT
    / "data"
    / "generated"
    / "deep_learning_intermediate_whiteboard_preview_60s.mp4"
)
V3 = ROOT / "data" / "generated" / "deep_learning_intermediate_whiteboard_v3.mp4"

pytestmark = pytest.mark.skipif(
    not VIDEO.is_file() or not (LESSON / "validation.json").is_file(),
    reason="Run the preview generation pipeline first.",
)


def _load(name: str):
    return json.loads((LESSON / name).read_text(encoding="utf-8"))


def test_preview_mode_is_isolated_and_around_sixty_seconds():
    metadata = _load("run_metadata.json")
    validation = _load("validation.json")
    assert metadata["mode"] == "preview"
    assert metadata["generation_policy"]["version"] == "4.0.0"
    assert metadata["lesson"]["scenes"] == 1
    assert metadata["lesson"]["duration_mode"] == "preview"
    assert 50.0 <= validation["duration_seconds"] <= 70.0
    assert validation["valid"] is True
    assert V3.is_file()
    assert VIDEO != V3


def test_preview_uses_real_renderer_annotations_and_readable_takeaways():
    props = _load("render_props.json")
    assert props["generationMode"] == "preview"
    assert props["generationPolicyVersion"] == "4.0.0"
    assert props["annotationStyle"]["backgroundOpacity"] <= 0.10
    assert props["annotationStyle"]["shapeAvoidance"] is True
    assert props["annotationStyle"]["maxVisibleLabels"] <= 7
    assert props["typography"]["takeawayFontSize"] >= 18
    assert props["typography"]["panelBodyMinFontSize"] >= 13
    assert len(props["scenes"]) == 1


def test_preview_qa_checks_layout_labels_and_takeaways():
    qa = _load("qa/visual_qa.json")
    assert qa["passed"] is True
    assert qa["checks"]["generation_mode"] == "preview"
    assert qa["checks"]["preview_duration_ok"] is True
    assert qa["checks"]["takeaway_font_size"] >= 18
    assert qa["checks"]["annotation_background_opacity"] <= 0.10
    assert not any(
        issue["severity"] == "critical" for issue in qa["issues"]
    )
    assert len(qa["frames_inspected"]) >= 5
    assert qa["manual_review"]["required"] is True
