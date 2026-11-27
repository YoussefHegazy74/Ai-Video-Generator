"""Tests for narration-linked visual storytelling planning."""

from __future__ import annotations

from ai_video_generator.integrations.visual_storytelling import (
    build_story_visual,
)
from ai_video_generator.video.generation_contract import VisualSpec


def _plan(text: str, *, language: str = "en", duration: float = 60.0):
    visual = build_story_visual(
        VisualSpec(instructions=["test"], text_elements=[], drawing_steps=[]),
        scene_id="scene-test",
        title="Machine Learning test scene",
        segments=[("seg-1", text, duration)],
        key_points=["Machine learning learns from examples"],
        total_seconds=duration,
        language=language,
    )
    return visual


def _labels(visual: VisualSpec) -> set[str]:
    return {action.label for action in visual.drawing_actions if action.label}


def test_story_events_link_to_narration_and_actions():
    text = (
        "A dataset contains samples and features. "
        "In supervised learning the model compares a prediction with a label. "
        "A loss function measures the error, and gradient descent updates the weights."
    )
    visual = _plan(text)

    assert visual.story_events
    action_ids = {action.action_id for action in visual.drawing_actions}
    for event in visual.story_events:
        assert event.segment_id == "seg-1"
        assert event.action_ids
        assert set(event.action_ids) <= action_ids
        assert event.start_seconds <= event.end_seconds
        assert 0.0 <= event.start_fraction <= event.end_fraction <= 1.0

    events = sorted(visual.story_events, key=lambda item: item.start_seconds)
    assert events[0].start_seconds == 0.0
    assert events[-1].end_seconds == 60.0
    for left, right in zip(events, events[1:]):
        assert right.start_seconds - left.end_seconds < 1.0


def test_visual_types_are_varied_for_mixed_narration():
    text = (
        "Traditional programming writes rules, while machine learning learns from examples. "
        "A spam filter receives an email and classifies it as spam or not spam. "
        "In Python, scikit-learn fits a logistic regression model. "
        "Training curves show overfitting when validation loss rises."
    )
    visual = _plan(text, duration=120.0)
    types = {event.visual_type for event in visual.story_events}

    assert len(types) >= 3
    assert "code" in types
    assert "comparison" in types
    assert "chart" in types


def test_spam_sequence_contains_email_classifier_and_both_outcomes():
    text = (
        "The spam filter reads the sender and subject, highlights the prize wording "
        "and the unknown link, sends the email to a machine learning classifier, "
        "and predicts spam. A normal email with a known sender is classified as not spam."
    )
    visual = _plan(text, duration=50.0)
    types = {event.visual_type for event in visual.story_events}
    labels = _labels(visual)

    assert types & {"illustration", "comparison"}
    assert {"sender?", "subject", "ML classifier", "SPAM", "NOT SPAM"} <= labels
    assert any("spam" in event.objective.lower() for event in visual.story_events)


def test_workflow_is_a_connected_input_to_prediction_sequence():
    text = (
        "The workflow starts with house data, extracts size, age, and rooms as features, "
        "trains a regression model, and produces a price prediction."
    )
    visual = _plan(text, duration=45.0)
    workflow = next(
        event
        for event in visual.story_events
        if event.visual_type == "workflow"
    )
    labels = {
        action.label
        for action in visual.drawing_actions
        if action.action_id in workflow.action_ids and action.label
    }
    arrows = [
        action
        for action in visual.drawing_actions
        if action.action_id in workflow.action_ids
        and action.action_type == "draw_arrow"
    ]

    assert {"House data", "Features", "Regression", "Price"} <= labels
    assert len(arrows) >= 3


def test_comparison_has_two_named_sides_and_a_divider():
    text = (
        "Supervised learning uses labelled examples, versus unsupervised learning, "
        "which discovers structure without labels."
    )
    visual = _plan(text, duration=35.0)
    comparison = next(
        event
        for event in visual.story_events
        if event.visual_type == "comparison"
    )
    labels = {
        action.label
        for action in visual.drawing_actions
        if action.action_id in comparison.action_ids and action.label
    }

    assert {"Supervised", "Unsupervised"} <= labels
    assert "vs" in labels


def test_overfitting_chart_contains_three_fit_curves_and_labels():
    text = (
        "Underfitting misses the pattern in both training and validation. "
        "A good fit captures the relationship. Overfitting memorises noise and "
        "validation loss rises while training loss falls."
    )
    visual = _plan(text, duration=50.0)
    chart = next(
        event for event in visual.story_events if event.visual_type == "chart"
    )
    labels = {
        action.label
        for action in visual.drawing_actions
        if action.action_id in chart.action_ids and action.label
    }
    curve_actions = [
        action
        for action in visual.drawing_actions
        if action.action_id in chart.action_ids
        and action.action_type in {"draw_line", "draw_path"}
    ]

    assert {"Underfit", "Good fit", "Overfit"} <= labels
    assert len(curve_actions) >= 3


def test_code_demo_highlights_readable_lines_not_a_whole_block():
    text = (
        "In Python, scikit-learn provides a consistent interface. "
        "Create a train-test split, fit a logistic regression model, "
        "predict on the test set, and report accuracy."
    )
    visual = _plan(text, duration=40.0)
    code_events = [
        event for event in visual.story_events if event.visual_type == "code"
    ]
    code_actions = [
        action
        for action in visual.drawing_actions
        if action.action_type == "write_equation"
        and "fit(" in (action.text or "")
    ]

    assert code_events
    assert code_actions
    assert all(len(action.text or "") < 80 for action in code_actions)


def test_arabic_plan_uses_rtl_text_and_same_visual_architecture():
    text = (
        "الـ Dataset مجموعة من الأمثلة. كل Sample بيوصفها Features، "
        "والـ Label هي الإجابة. في الـ Supervised Learning بنقارن التوقع بالإجابة. "
        "الـ Overfitting بيخلي التدريب ممتاز والتحقق ضعيف."
    )
    visual = _plan(text, language="ar-EG", duration=55.0)
    types = {event.visual_type for event in visual.story_events}
    text_actions = [
        action
        for action in visual.drawing_actions
        if action.action_type == "write_text"
    ]

    assert visual.story_events
    assert "chart" in types or "comparison" in types
    assert text_actions
    assert all(action.language == "ar-EG" for action in text_actions)
    assert all(action.direction == "rtl" for action in text_actions)


def test_progressive_actions_have_staggered_timing_and_panel_resets():
    text = (
        "Input data goes through preprocessing, then the model, and finally produces "
        "a prediction. The first step cleans the features, the second fits the model, "
        "and the third evaluates the result."
    )
    visual = _plan(text, duration=70.0)
    action_starts = [
        action.start_fraction for action in visual.drawing_actions
    ]
    fills = [
        action
        for action in visual.drawing_actions
        if action.action_type == "draw_rectangle"
        and action.fill
        and action.region is not None
        and action.region.region_id == "story-visual-bg"
    ]

    assert len(set(action_starts)) > 3
    assert fills
    assert all(action.fill for action in fills)


def test_non_ml_and_source_figure_visuals_are_untouched():
    original = VisualSpec(
        instructions=["keep me"],
        text_elements=[{"text": "A poem about the sea"}],
        drawing_steps=["keep me too"],
    )
    unchanged = build_story_visual(
        original,
        scene_id="scene-poem",
        title="A poem",
        segments=[("seg-1", "The sea is calm tonight.", 20.0)],
        key_points=["The sea"],
        total_seconds=20.0,
        language="en",
    )

    assert unchanged is original
    assert unchanged.story_events == []


def test_story_action_culling_is_pixel_identical():
    from ai_video_generator.integrations.deterministic_whiteboard_provider import (
        DeterministicWhiteboardProvider,
    )
    from ai_video_generator.video.generation_contract import SceneSpec

    text = (
        "A dataset contains samples and features. "
        "Overfitting memorises noise while validation loss rises."
    )
    visual = build_story_visual(
        VisualSpec(instructions=["test"], text_elements=[], drawing_steps=[]),
        scene_id="scene-cull",
        title="Machine learning",
        segments=[("seg-1", text, 40.0)],
        key_points=["Machine learning"],
        total_seconds=40.0,
        language="en",
    )
    scene = SceneSpec(
        scene_id="scene-cull",
        scene_index=0,
        title="Machine learning",
        learning_objective="Explain machine learning.",
        narration=text,
        speech_narration=text,
        narration_segments=[
            {
                "segment_id": "seg-1",
                "text": text,
                "speech_text": text,
                "visual_text": text,
                "estimated_duration_seconds": 40.0,
            }
        ],
        visual=visual,
        target_duration_seconds=40.0,
    )
    provider = DeterministicWhiteboardProvider(None, None, width=320, height=180, fps=5)
    provider.story_action_culling = False
    unculled = provider._render_frame(scene, 0.75).tobytes()
    provider.story_action_culling = True
    culled = provider._render_frame(scene, 0.75).tobytes()

    assert culled == unculled
