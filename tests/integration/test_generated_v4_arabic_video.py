"""Integration checks for the complete Egyptian Arabic v4 lesson."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LESSON = ROOT / "data" / "generated" / "deep_learning_intermediate_whiteboard_v4_ar"
VIDEO = ROOT / "data" / "generated" / "deep_learning_intermediate_whiteboard_v4_ar.mp4"

pytestmark = pytest.mark.skipif(
    not VIDEO.is_file() or not (LESSON / "validation.json").is_file(),
    reason="Run the Arabic v4 full generation pipeline first.",
)


def _load(name: str):
    return json.loads((LESSON / name).read_text(encoding="utf-8"))


def test_arabic_v4_is_full_and_technically_valid():
    metadata = _load("run_metadata.json")
    validation = _load("validation.json")
    assert metadata["status"] == "success"
    assert metadata["mode"] == "full"
    assert metadata["language"] == "ar-EG"
    assert metadata["generation_policy"]["version"] == "4.0.0"
    assert metadata["lesson"]["scenes"] == 18
    assert metadata["lesson"]["duration_mode"] == "automatic"
    assert validation["valid"] is True
    assert validation["width"] == 1920
    assert validation["height"] == 1080
    assert abs(validation["fps"] - 30.0) < 0.5
    assert validation["duration_seconds"] > 600
    assert metadata["full_ffmpeg_decode"]["passed"] is True


def test_arabic_v4_preserves_structure_and_bilingual_narration():
    props = _load("render_props.json")
    assert props["language"] == "ar-EG"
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
        segments = {segment["segmentId"] for segment in scene["audioSegments"]}
        covered = set()
        for card in scene["explanations"]:
            covered.update(card["segmentIds"])
            assert card["title"]
            assert card["definition"]
            assert card["takeaway"]
        assert segments <= covered


def test_arabic_v4_uses_mixed_voice_and_measured_boundaries():
    manifest = _load("narration_manifest.json")
    assert manifest
    for scene in manifest:
        assert scene["provider"] == "edge-tts-mixed"
        assert "ar-EG-ShakirNeural" in scene["voice"]
        assert "en-US-GuyNeural" in scene["voice"]
        for segment in scene["segments"]:
            assert segment["sentence_boundaries"]
            boundaries = segment["sentence_boundaries"]
            assert boundaries[0]["start_seconds"] == 0.0
            for boundary in boundaries:
                assert boundary["duration_seconds"] > 0


def test_arabic_v4_qa_passed_without_critical_issues():
    qa = _load("qa/visual_qa.json")
    assert qa["passed"] is True
    assert len(qa["frames_inspected"]) >= 54
    assert not any(issue["severity"] == "critical" for issue in qa["issues"])
    assert qa["checks"]["grid_2x2_scenes"] == []
    assert qa["checks"]["weak_dominant_scenes"] == []
    assert qa["checks"]["counter_text_hits"] == []
    assert qa["checks"]["source_counter_hits"] == []
    audio = _load("qa/audio_qa.json")
    assert audio["passed"] is True
    assert audio["missing_segments"] == []
    assert audio["silent_segments"] == []
    assert audio["clipped_segments"] == []
