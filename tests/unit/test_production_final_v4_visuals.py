"""Focused regression tests for the production-final V4 visual repairs."""

from __future__ import annotations

import math

from ai_video_generator.integrations.visual_storytelling import (
    _Builder,
    _premium_loss_curve,
    _pro_classification,
    _pro_data_collection,
    _pro_deployment,
    _pro_gradient_descent,
    _pro_leakage,
    _pro_preprocessing,
    _pro_regression,
)


def _actions(text: str, function, *, language: str = "en", duration: float = 0.2):
    # _pro_* helpers receive normalized scene fractions, not seconds.
    builder = _Builder("v4-test", reveal_fraction=0.95)
    function(
        builder,
        "seg-1",
        0.0,
        duration,
        text,
        (),
        language=language,
    )
    return builder.actions


def _action(actions, suffix: str):
    matches = [action for action in actions if action.action_id.endswith(suffix)]
    assert matches, f"missing action suffix {suffix}"
    return matches[0]


def test_overfitting_curves_use_training_and_validation_across_capacity():
    actions = _actions(
        "Overfitting means validation error rises while training loss falls.",
        _premium_loss_curve,
    )
    training = _action(actions, "pl-train")
    validation = _action(actions, "pl-valid")
    note = _action(actions, "pl-note")
    labels = {action.label for action in actions if action.label}
    assert "Underfit" in labels
    assert "Good fit" in labels
    assert "Overfit" in labels
    assert note.label == "Validation error rises"
    # Loss decreases toward the bottom of the panel for training.
    train_y = [point.y for point in training.points]
    assert train_y[-1] > train_y[0]
    # Validation is U-shaped on screen: it reaches a low-loss floor and then
    # rises again toward the upper-right (a smaller y value).
    valid_y = [point.y for point in validation.points]
    floor = max(valid_y)
    assert valid_y.index(floor) < len(valid_y) - 1
    assert valid_y[-1] < floor
    assert floor > valid_y[0]
    assert "Model complexity" in _action(actions, "pl-x-label").label
    assert "Epoch" not in _action(actions, "pl-x-label").label


def test_gradient_minimum_ring_is_on_the_valley_floor():
    actions = _actions(
        "Gradient descent moves parameters in the downhill direction.",
        _pro_gradient_descent,
    )
    curve = _action(actions, "gd-curve")
    minimum = _action(actions, "gd-min")
    lowest = max(curve.points, key=lambda point: point.y)
    assert math.isclose(minimum.points[0].x, lowest.x, abs_tol=0.02)
    assert math.isclose(minimum.points[0].y, lowest.y, abs_tol=0.02)


def test_deployment_feedback_runs_monitor_retrain_redeploy():
    actions = _actions(
        "Deployment adds monitoring, drift detection, and retraining.",
        _pro_deployment,
    )
    observe = _action(actions, "dp-feedback3")
    retrain = _action(actions, "dp-feedback1")
    redeploy = _action(actions, "dp-feedback2")
    assert observe.points[0].y <= observe.points[1].y  # prediction -> monitoring
    assert retrain.points[1].x > retrain.points[0].x
    assert redeploy.points[0].y > redeploy.points[1].y  # retrain -> model
    assert _action(actions, "dp-monitor").label
    assert _action(actions, "dp-retrain").label


def test_regression_prediction_is_on_the_fitted_line():
    actions = _actions(
        "We fit a linear regression and the mean absolute error is in price units.",
        _pro_regression,
    )
    fit = _action(actions, "rg-fit")
    prediction = _action(actions, "rg-new")
    x0, y0 = fit.points[0].x, fit.points[0].y
    x1, y1 = fit.points[1].x, fit.points[1].y
    slope = (y1 - y0) / (x1 - x0)
    expected = y0 + slope * (prediction.points[0].x - x0)
    assert math.isclose(prediction.points[0].y, expected, abs_tol=0.003)
    assert _action(actions, "rg-mae").label
    assert _action(actions, "rg-mae-value").label


def test_leakage_examples_and_arabic_result_have_no_missing_arrow():
    text = "Leakage occurs when scaling happens before the split."
    actions = _actions(text, _pro_leakage, language="ar-EG")
    labels = [action.label for action in actions if action.label]
    assert any("Scaling" in label for label in labels)
    assert any("المريض" in label for label in labels)
    assert any("Identifier" in label for label in labels)
    result = _action(actions, "lk-result").label
    assert "→" not in result
    assert "ثم" in result


def test_arabic_preprocessing_uses_outliers_small_data_and_provenance():
    actions = _actions(
        "القيم الناقصة والـ Outliers لازم يتعالجوا قبل التدريب.",
        _pro_preprocessing,
        language="ar-EG",
    )
    labels = " | ".join(action.label or "" for action in actions)
    assert "القيم الناقصة" in labels
    assert "Outliers" in labels
    assert "Data قليلة" in labels
    assert "مصدر البيانات" in labels
    assert _action(actions, "pp-point-out")
    assert _action(actions, "pp-small-ring")
    assert _action(actions, "pp-op0")


def test_data_collection_flags_ambiguous_label():
    actions = _actions(
        "Inspect the data, correct obvious label errors, and record ambiguous cases.",
        _pro_data_collection,
    )
    labels = " | ".join(action.label or "" for action in actions)
    assert "A?" in labels
    assert _action(actions, "dc-label-error")
    assert _action(actions, "dc-label-fix")


def test_english_classification_price_band_replaces_boundary_only_when_asked():
    english = _actions(
        "Classification predicts a category. A price band turns price into classification.",
        _pro_classification,
        language="en",
    )
    arabic = _actions(
        "الـ Classification Model ممكن يتعلم Boundary.",
        _pro_classification,
        language="ar-EG",
    )
    assert any("cl-price-band0" in action.action_id for action in english)
    assert any("cl-price-dot" in action.action_id for action in english)
    assert not any("cl-price-band0" in action.action_id for action in arabic)
    assert any(action.action_id.endswith("cl-boundary") for action in arabic)
    assert not any("→" in (action.label or "") for action in arabic)


def test_all_arabic_phase_lines_contain_arabic_script():
    from scripts.production_readiness_v3_plan import CONCEPTS

    for concept in CONCEPTS:
        for phase in concept.phases_ar:
            assert any("\u0600" <= char <= "\u06ff" for char in phase), (
                concept.concept_id,
                phase,
            )
