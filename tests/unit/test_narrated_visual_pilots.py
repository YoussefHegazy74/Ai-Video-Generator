"""Tests for the narrated visual-design pilot plans and audio selection."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from scripts.build_narrated_visual_pilots import (
    _build_pilots,
    _build_visual,
    _extract_audio,
)


def test_pilot_plans_are_contiguous_and_short():
    pilots = _build_pilots()

    assert set(pilots) == {"en", "ar-EG"}
    for pilot in pilots.values():
        duration = pilot.end - pilot.start
        assert 60.0 <= duration <= 90.0
        assert pilot.acts[0].start == 0.0
        assert pilot.acts[-1].end == pytest.approx(duration, abs=0.01)
        for left, right in zip(pilot.acts, pilot.acts[1:]):
            assert left.end == pytest.approx(right.start, abs=0.01)
        assert "house-price" in pilot.transcript.casefold() or "Confusion Matrix" in pilot.transcript
        assert any(
            act.composition in {"house", "confusion", "calibration", "error_analysis"}
            for act in pilot.acts
        )


def test_pilot_visuals_reference_valid_story_actions():
    for pilot in _build_pilots().values():
        visual = _build_visual(pilot)
        action_ids = {action.action_id for action in visual.drawing_actions}
        assert visual.story_events
        for event in visual.story_events:
            assert event.action_ids
            assert set(event.action_ids) <= action_ids


def test_pilot_audio_extraction_matches_approved_pcm(tmp_path: Path):
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg is not available")
    for pilot in _build_pilots().values():
        destination = tmp_path / f"{pilot.key}.wav"
        record = _extract_audio(
            shutil.which("ffmpeg") or "ffmpeg",
            pilot.source_audio,
            destination,
            pilot.start,
            pilot.end,
        )
        assert record["pcm_matches_independent_extraction"] is True
        assert record["duration_seconds"] == pytest.approx(pilot.end - pilot.start, abs=0.01)
        assert destination.is_file()


def test_pilot_visuals_keep_the_required_compositions():
    en = _build_pilots()["en"]
    ar = _build_pilots()["ar-EG"]

    assert {act.composition for act in en.acts} >= {
        "house_features",
        "price_label",
        "split",
        "workflow",
        "metrics",
        "error_analysis",
        "data_quality",
        "comparison",
    }
    assert {act.composition for act in ar.acts} >= {
        "confusion",
        "metrics",
        "calibration",
        "subgroup_gap",
        "summary",
    }
