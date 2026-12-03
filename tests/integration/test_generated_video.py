"""Integration checks against the generated real MVP video artifacts.

These tests skip until the end-to-end pipeline has produced the lesson output.
They validate the actual MP4, scene packages, audio manifest, and render timing.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LESSON_DIR = ROOT / "data" / "generated" / "deep_learning_intermediate_whiteboard"
VIDEO = ROOT / "data" / "generated" / "deep_learning_intermediate_whiteboard.mp4"

pytestmark = pytest.mark.skipif(
    not VIDEO.is_file() or not (LESSON_DIR / "validation.json").is_file(),
    reason="Run scripts/generate_video.py first to produce the MVP artifacts.",
)


def _load(name: str):
    return json.loads((LESSON_DIR / name).read_text(encoding="utf-8"))


def test_final_video_and_validation_report():
    report = _load("validation.json")
    assert report["valid"] is True
    assert report["exists"] is True
    assert report["size_bytes"] > 1_000_000
    assert report["audio_codec"]
    assert report["video_codec"] == "h264"
    assert report["width"] == 1920
    assert report["height"] == 1080
    assert abs(report["fps"] - 30.0) < 0.5
    assert report["duration_seconds"] > 300


def test_lesson_has_all_scenes_and_grounded_packages():
    packages = _load("scene_packages.json")
    assert len(packages) == 8
    for package in packages:
        assert package["package"]["scene_id"] == package["scene"]["scene_id"]
        assert package["package"]["source_excerpts"]
        assert package["package"]["script"]["segments"]
        assert package["audio"]["segments"]
        assert package["audio"]["total_duration_seconds"] > 30


def test_render_props_match_audio_and_scene_timing():
    props = _load("render_props.json")
    assert props["width"] == 1920
    assert props["height"] == 1080
    assert props["fps"] == 30
    assert len(props["scenes"]) == 8
    assert props["totalDurationInFrames"] == (
        props["titleDurationInFrames"]
        + sum(scene["durationInFrames"] for scene in props["scenes"])
    )
    for scene in props["scenes"]:
        segments = scene["audioSegments"]
        assert segments
        starts = [segment["startFrame"] for segment in segments]
        assert starts == sorted(starts)
        assert starts[0] == 0
        assert all(
            segment["startFrame"] + segment["durationInFrames"]
            <= scene["durationInFrames"]
            for segment in segments
        )
        assert all(
            action["revealStartFrame"] < scene["durationInFrames"]
            for action in scene["actions"]
        )


def test_run_metadata_uses_approved_provider_and_voice():
    metadata = _load("run_metadata.json")
    assert metadata["status"] == "success"
    assert metadata["provider"]["provider"] == "opencode-go"
    assert metadata["provider"]["model"] == "deepseek-v4.1-flash"
    assert metadata["provider"]["fallback_provider"] == "none"
    assert metadata["tts"]["provider"] == "edge-tts"
    assert metadata["tts"]["voice"] == "en-US-AriaNeural"
    assert metadata["video"]["path"].endswith(".mp4")
