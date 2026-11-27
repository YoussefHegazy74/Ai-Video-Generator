"""Tests for content-driven duration estimation."""

from __future__ import annotations

import pytest

from ai_video_generator.agents.planning.content_duration import (
    decide_duration,
    estimate_content_duration,
)

SHORT = """
Fractions. A fraction has a numerator and a denominator.
The denominator tells how many equal parts make one whole.
The numerator tells how many parts we have.
""".strip()

MEDIUM = "\n".join(
    [
        "Lesson: Linear models and evaluation",
        "A linear model combines features with weights.",
        "Training fits the weights to examples.",
        "Validation estimates performance on unseen data.",
        "A loss function measures prediction error.",
        "Gradient descent reduces the loss.",
        "Regularization controls model capacity.",
        "Accuracy, precision, and recall answer different questions.",
        "A confusion matrix separates error types.",
        "Calibration compares confidence with observed frequency.",
        "Deployment adds monitoring and retraining.",
    ]
    * 18
)

LONG = "\n".join(
    [
        "Chapter: Advanced production machine learning",
        "Data collection, preprocessing, feature engineering, and leakage.",
        "Training, optimization, generalization, and evaluation.",
        "Deployment, monitoring, drift, rollback, and governance.",
    ]
    * 180
)


def test_short_medium_long_durations_are_content_driven():
    short = estimate_content_duration(SHORT, page_count=1)
    medium = estimate_content_duration(MEDIUM, page_count=8)
    long = estimate_content_duration(LONG, page_count=30)

    assert short.estimated_duration_seconds < 300
    assert 300 < medium.estimated_duration_seconds < 1800
    assert long.estimated_duration_seconds > 1800
    assert short.estimated_duration_seconds < medium.estimated_duration_seconds
    assert medium.estimated_duration_seconds < long.estimated_duration_seconds
    assert long.episode_count >= 2


def test_no_fixed_thirty_minute_target():
    short = estimate_content_duration(SHORT, page_count=1)
    medium = estimate_content_duration(MEDIUM, page_count=8)
    long = estimate_content_duration(LONG, page_count=30)

    assert short.estimated_duration_seconds != 1800
    assert medium.estimated_duration_seconds != 1800
    assert long.estimated_duration_seconds != 1800
    assert medium.recommended_chapter_count != 30 or long.recommended_chapter_count != 30


def test_preference_inside_supported_range_is_preserved():
    estimate = estimate_content_duration(MEDIUM, page_count=8)
    preference = estimate.estimated_duration_seconds * 0.95
    decision = decide_duration(estimate, preference)

    assert decision.mode == "preference"
    assert decision.adjusted is False
    assert decision.target_seconds == pytest.approx(preference)


def test_impossible_preference_does_not_truncate_or_pad():
    estimate = estimate_content_duration(MEDIUM, page_count=8)

    too_short = decide_duration(estimate, 30)
    too_long = decide_duration(estimate, 3600)

    assert too_short.adjusted is True
    assert too_short.target_seconds == pytest.approx(
        estimate.estimated_duration_seconds
    )
    assert too_long.adjusted is True
    assert too_long.target_seconds == pytest.approx(
        estimate.estimated_duration_seconds
    )


def test_auto_mode_uses_estimate_and_reports_rationale():
    estimate = estimate_content_duration(MEDIUM, page_count=8)
    decision = decide_duration(estimate, None)

    assert decision.mode == "auto"
    assert decision.target_seconds == pytest.approx(
        estimate.estimated_duration_seconds
    )
    assert "source words" in estimate.rationale
    assert estimate.narration_words > estimate.source_words


def test_empty_source_is_rejected():
    with pytest.raises(ValueError):
        estimate_content_duration("   \n\t ")
