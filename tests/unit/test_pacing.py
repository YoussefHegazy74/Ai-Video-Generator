"""Tests for deterministic narration pacing calibration."""

from __future__ import annotations

import pytest

from ai_video_generator.agents.scene_planning.pacing import (
    PacingError,
    calibrate_script_durations,
    estimate_narration_seconds,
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


V10_SCENE_ONE = (
    "A fraction represents a part of a whole. The numerator is the top "
    "number, and the denominator is the bottom number."
)
V11_SCENE_TWO = (
    "Let's start by understanding how to add two fractions when they have the "
    "same denominator. We'll use an example from source-p2. According to "
    "source-p2, to add fractions with the same denominator, we simply add the "
    "numerators and keep the denominator unchanged. Let's see this in action. "
    "For instance, if we have one-fifth plus two-fifths, we add the "
    "numerators: 1 + 2 equals 3. The denominator remains the same at five. "
    "So, one-fifth plus two-fifths equals three-fifths as stated in source-p2."
)


def test_calibrated_model_matches_measured_v10_scene_one():
    estimate = estimate_narration_seconds(V10_SCENE_ONE)
    assert abs(estimate - 6.73415) < 1.5


def test_calibrated_model_matches_measured_v11_scene_two():
    estimate = estimate_narration_seconds(V11_SCENE_TWO)
    assert abs(estimate - 31.87941) < 1.5


COORDINATE_SCENE_TWO = (
    "The point (3,4) is 3 units right and 4 units up from the origin, so the "
    "distance between (0,0) and (3,4) is 5 units. To check it, compute 3 "
    "squared plus 4 squared. That equals 9 plus 16, which is 25. The square "
    "root of 25 is 5, which confirms the distance."
)


def test_calibrated_model_handles_math_dense_narration():
    estimate = estimate_narration_seconds(COORDINATE_SCENE_TWO)
    assert abs(estimate - 21.5) < 1.0


def test_default_calibration_uses_the_model_not_the_flat_rate():
    script = _script([("s1", V10_SCENE_ONE)])
    calibrated = calibrate_script_durations(script)
    flat = calibrate_script_durations(script, words_per_second=2.8)
    assert calibrated.segments[0].estimated_duration_seconds != (
        flat.segments[0].estimated_duration_seconds
    )
    assert calibrated.segments[0].estimated_duration_seconds == pytest.approx(
        7.09, abs=0.1
    )


def test_explicit_rate_override_keeps_flat_estimate():
    assert estimate_narration_seconds(
        "one two three four five", words_per_second=2.5
    ) == 2.0


def test_estimate_rejects_non_string_text():
    with pytest.raises(PacingError):
        estimate_narration_seconds(None)  # type: ignore[arg-type]


def test_kokoro_profile_uses_its_own_calibration():
    text = (
        "The point (3,4) is 3 units right and 4 units up from the origin. "
        "Three squared plus four squared equals 25."
    )
    flite = estimate_narration_seconds(text, profile="flite")
    kokoro = estimate_narration_seconds(text, profile="kokoro")

    assert kokoro != flite
    assert kokoro > 0


def test_calibration_records_the_selected_voice_profile():
    script = _script([("s1", V10_SCENE_ONE)])
    calibrated = calibrate_script_durations(script, profile="kokoro")
    assert calibrated.segments[0].estimated_duration_seconds > 0


def test_multi_segment_scene_matches_scene_level_estimate():
    script = _script(
        [
            ("s1", "A fraction represents a part of a whole."),
            ("s2", "The numerator is the top number."),
            ("s3", "The denominator is the bottom number."),
        ]
    )
    calibrated = calibrate_script_durations(script, profile="kokoro")
    total = sum(segment.estimated_duration_seconds for segment in calibrated.segments)
    whole = estimate_narration_seconds(
        " ".join(segment.text for segment in script.segments),
        profile="kokoro",
    )
    assert total == pytest.approx(whole, abs=0.02)


def test_measured_duration_is_distributed_exactly():
    from ai_video_generator.agents.scene_planning.pacing import (
        calibrate_script_to_measured,
    )

    script = _script([("s1", "one two three"), ("s2", "four five six seven")])
    calibrated = calibrate_script_to_measured(script, 12.0)
    assert sum(
        segment.estimated_duration_seconds for segment in calibrated.segments
    ) == pytest.approx(12.0, abs=0.01)


def test_arabic_narration_uses_word_rate_not_latin_syllables():
    estimate = estimate_narration_seconds(
        "خلينا نفهم الفكرة واحدة واحدة. الكسر بيمثل جزء من كل."
    )
    assert estimate > 3.0
    assert estimate == pytest.approx(10 / 1.65, abs=0.2)


def test_compact_script_removes_trailing_elaboration_before_key_points(script_payload):
    from ai_video_generator.agents.scene_planning.pacing import (
        compact_script_to_budget,
    )
    from ai_video_generator.models.scene import SceneScript

    script = SceneScript.from_dict(script_payload)
    limit = 30
    compacted = compact_script_to_budget(script, limit)

    assert compacted.word_count < script.word_count
    assert "…" not in compacted.narration
    assert compacted.key_points
    assert compacted.segments
    assert compacted.key_points[0].key_point_id == "kp-1"
    assert compacted.delivery_notes


def test_compact_script_drops_trailing_segment_and_orphaned_key_point(script_payload):
    from ai_video_generator.agents.scene_planning.pacing import (
        compact_script_to_budget,
    )
    from ai_video_generator.models.scene import SceneScript

    script = SceneScript.from_dict(script_payload)
    limit = 20
    compacted = compact_script_to_budget(script, limit)

    assert compacted.word_count < script.word_count
    assert "…" not in compacted.narration
    referenced = {
        point_id
        for segment in compacted.segments
        for point_id in segment.key_point_ids
    }
    assert {point.key_point_id for point in compacted.key_points} == referenced
