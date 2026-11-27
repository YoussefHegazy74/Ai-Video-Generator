"""Tests for the richer semantic visual compositions."""

from __future__ import annotations

import pytest

from ai_video_generator.integrations.deterministic_whiteboard_provider import (
    DeterministicWhiteboardProvider,
)
from ai_video_generator.integrations.visual_storytelling import (
    COMPOSITION_CONCEPTS,
    build_composition_visual,
)
from ai_video_generator.video.generation_contract import SceneSpec
from ai_video_generator.video.visual_coverage import frame_visual_stats


def _visual(concept: str, language: str = "en"):
    return build_composition_visual(
        concept,
        language=language,
        duration=12.0,
        reveal_fraction=0.55,
    )


def _labels(concept: str, language: str = "en") -> set[str]:
    return {
        action.label
        for action in _visual(concept, language).drawing_actions
        if action.label
    }


def _scene(concept: str, language: str = "en") -> SceneSpec:
    visual = _visual(concept, language)
    return SceneSpec(
        scene_id=f"proto-{concept}",
        scene_index=0,
        title=COMPOSITION_CONCEPTS[concept][
            "ar" if language.startswith("ar") else "en"
        ],
        learning_objective="Review a semantic visual composition.",
        narration=COMPOSITION_CONCEPTS[concept]["narration"],
        visual=visual,
        target_duration_seconds=12.0,
        language=language,
    )


def test_all_required_compositions_are_registered():
    assert {
        "spam",
        "house_price",
        "neural_network",
        "confusion_matrix",
        "lifecycle",
    } <= set(COMPOSITION_CONCEPTS)


def test_spam_composition_is_an_inbox_with_classifier_and_verdict():
    visual = _visual("spam")
    labels = _labels("spam")
    action_types = {action.action_type for action in visual.drawing_actions}

    assert {"Inbox (3)", "Suspicious email", "ML classifier", "SPAM"} <= labels
    assert "sender?" in labels
    assert "subject" in labels
    assert "draw_path" in action_types
    assert any(event.visual_type == "illustration" for event in visual.story_events)


def test_house_composition_connects_features_to_a_price_estimate():
    visual = _visual("house_price")
    labels = _labels("house_price")

    assert {"Property", "Size 120 m²", "Age 5 yrs", "Rooms 3"} <= labels
    assert {"Regression model", "Predicted price", "$300k"} <= labels
    assert {"220k", "300k", "410k"} <= labels
    assert any(
        action.action_type == "draw_arrow"
        and action.label is None
        for action in visual.drawing_actions
    )


def test_network_composition_has_layers_nodes_and_a_highlighted_path():
    visual = _visual("neural_network")
    labels = _labels("neural_network")
    circles = [
        action
        for action in visual.drawing_actions
        if action.action_type == "draw_circle"
    ]

    assert {"Input", "Hidden", "Output"} <= labels
    assert {"features", "pattern", "prediction"} <= labels
    assert "w=0.8" in labels
    assert len(circles) >= 11
    assert any(
        action.action_type == "draw_arrow"
        for action in visual.drawing_actions
    )


def test_confusion_composition_contains_codes_counts_and_metrics():
    visual = _visual("confusion_matrix")
    labels = _labels("confusion_matrix")

    assert {"Pred Spam", "Pred Normal", "Actual Spam", "Actual Normal"} <= labels
    assert {"TP", "FP", "FN", "TN"} <= labels
    assert {"15", "5", "10", "70"} <= labels
    assert {"Precision = 0.75", "Recall = 0.60"} <= labels


def test_lifecycle_composition_has_all_stages_and_feedback():
    visual = _visual("lifecycle")
    labels = _labels("lifecycle")

    assert {
        "Dataset",
        "Training",
        "Evaluation",
        "Deployment",
        "Monitoring",
        "Retraining",
    } <= labels
    assert "data drift" in labels
    assert "ML lifecycle" in labels
    arrows = [
        action
        for action in visual.drawing_actions
        if action.action_type == "draw_arrow"
    ]
    assert len(arrows) >= 6


def test_arabic_compositions_use_rtl_text_and_translated_labels():
    visual = _visual("spam", "ar-EG")
    labels = _labels("spam", "ar-EG")
    text_actions = [
        action
        for action in visual.drawing_actions
        if action.action_type == "write_text"
    ]

    assert "الوارد (3)" in labels
    assert "مصنّف ML" in labels
    assert "سبام" in labels
    assert text_actions
    assert all(action.language == "ar-EG" for action in text_actions)
    assert all(action.direction == "rtl" for action in text_actions)
    assert not any("\u2026" in label for label in labels)


def test_composition_labels_have_room_to_render():
    for concept in COMPOSITION_CONCEPTS:
        for language in ("en", "ar-EG"):
            visual = _visual(concept, language)
            for action in visual.drawing_actions:
                if not action.label or action.action_type != "draw_rectangle":
                    continue
                ys = [point.y for point in action.points]
                height = max(ys) - min(ys)
                assert height >= 0.035, (
                    f"{concept}/{language}: label {action.label!r} "
                    f"has only {height:.3f} canvas height"
                )


def test_reveal_fraction_controls_progression():
    visual = _visual("neural_network")
    starts = sorted(
        {
            round(action.start_fraction, 4)
            for action in visual.drawing_actions
            if action.action_type in {"draw_circle", "draw_line", "draw_arrow"}
        }
    )

    assert len(starts) >= 6
    assert starts[0] < 0.10
    assert starts[-1] >= 0.40


@pytest.mark.parametrize("concept", list(COMPOSITION_CONCEPTS))
@pytest.mark.parametrize("language", ["en", "ar-EG"])
def test_compositions_render_to_visible_panels(concept: str, language: str):
    scene = _scene(concept, language)
    provider = DeterministicWhiteboardProvider(
        None, None, width=480, height=270, fps=6
    )
    image = provider._render_frame(scene, 0.92).convert("RGB")
    stats = frame_visual_stats(
        image.tobytes(), image.width, image.height, (0.50, 0.18, 0.96, 0.84)
    )

    assert stats["ink_fraction"] > 0.03
    assert stats["edge_density"] > 0.01


@pytest.mark.parametrize(
    "text,expected_label",
    [
        ("A spam filter reads the email and predicts spam.", "Inbox (3)"),
        ("The house price model uses size, age, and rooms.", "Property"),
        ("A neural network has layers of nodes and weights.", "Input"),
        ("The confusion matrix shows precision and recall.", "Pred Spam"),
        ("Deployment adds monitoring, drift, and retraining.", "ML lifecycle"),
    ],
)
def test_narration_selects_the_richer_composition(
    text: str, expected_label: str
):
    from ai_video_generator.integrations.visual_storytelling import (
        build_story_visual,
    )
    from ai_video_generator.video.generation_contract import VisualSpec

    visual = build_story_visual(
        VisualSpec(instructions=["test"], text_elements=[], drawing_steps=[]),
        scene_id="selection-test",
        title="Machine learning",
        segments=[("seg-1", text, 40.0)],
        key_points=["Machine learning"],
        total_seconds=40.0,
        language="en",
    )
    labels = {
        action.label for action in visual.drawing_actions if action.label
    }

    assert expected_label in labels


def _plan_from_text(text: str):
    from ai_video_generator.integrations.visual_storytelling import (
        build_story_visual,
    )
    from ai_video_generator.video.generation_contract import VisualSpec

    visual = build_story_visual(
        VisualSpec(instructions=["test"], text_elements=[], drawing_steps=[]),
        scene_id="production-selection",
        title="Machine learning",
        segments=[("seg-1", text, 40.0)],
        key_points=["Machine learning"],
        total_seconds=40.0,
        language="en",
    )
    return {
        action.label for action in visual.drawing_actions if action.label
    }


def test_production_house_feature_beat_does_not_preview_price():
    labels = _plan_from_text(
        "For a house-price model, the inputs are size, age, and rooms, "
        "and the label is the sale price."
    )

    assert "Property" in labels
    assert "$300k" not in labels


def test_production_house_prediction_beat_shows_price():
    labels = _plan_from_text(
        "We fit a linear regression on the training rows and predict the sale price."
    )

    assert "Regression model" in labels
    assert "$300k" in labels


def test_production_mae_beat_does_not_show_unspoken_rmse():
    labels = _plan_from_text(
        "The mean absolute error tells us the average mistake in the same currency."
    )

    assert "MAE" in labels
    assert "RMSE" not in labels


def test_production_calibration_beat_uses_reliability_composition():
    labels = _plan_from_text(
        "Calibration and the reliability diagram compare predicted probabilities "
        "with observed frequencies."
    )

    assert {"Predicted", "Observed", "perfect", "gap"} <= labels


def test_production_regression_metrics_show_mae_mse_and_rmse():
    labels = _plan_from_text(
        "Regression metrics include mean absolute error, mean squared error, "
        "and root mean squared error."
    )

    assert {"MAE", "MSE", "RMSE"} <= labels
