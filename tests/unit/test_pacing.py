"""Tests for deterministic narration pacing calibration."""

from __future__ import annotations

import pytest

from ai_video_generator.agents.scene_planning.pacing import (
    PacingError,
    calibrate_script_durations,
    word_count,
)
from ai_video_generator.models.scene import SceneScript


def _script(segments: list[tuple[str, str]]) -> SceneScript:
    return SceneScript.from_dict(
        {
            "scene_id": "scene-001",
            "language": "en",
            "segments": [
                {
                    "segment_id": segment_id,
                    "text": text,
                    "estimated_duration_seconds": 1.0,
                    "key_point_ids": ["kp-1"],
                }
                for segment_id, text in segments
            ],
            "key_points": [
                {
                    "key_point_id": "kp-1",
                    "text": "Key point",
                    "source_ids": ["src-1"],
                }
            ],
        }
    )


def test_word_count_is_whitespace_based():
    assert word_count("one two  three\nfour") == 4
    assert word_count("   ") == 0


def test_calibration_uses_words_per_second_and_preserves_text():
    script = _script(
        [
            ("s1", "one two three four five"),
            ("s2", "one two three four five six seven"),
        ]
    )

    calibrated = calibrate_script_durations(script, words_per_second=2.5)

    assert [s.estimated_duration_seconds for s in calibrated.segments] == [2.0, 2.8]
    assert [s.text for s in calibrated.segments] == [
        "one two three four five",
        "one two three four five six seven",
    ]
    assert [s.key_point_ids for s in calibrated.segments] == [("kp-1",), ("kp-1",)]


def test_calibration_enforces_minimum_segment_duration():
    script = _script([("s1", "one")])
    calibrated = calibrate_script_durations(script, words_per_second=100)
    assert calibrated.segments[0].estimated_duration_seconds == 0.5


def test_invalid_speech_rate_is_rejected():
    script = _script([("s1", "one")])
    for value in (0, -1, float("nan"), float("inf")):
        with pytest.raises(PacingError):
            calibrate_script_durations(script, words_per_second=value)
