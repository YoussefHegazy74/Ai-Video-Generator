"""Tests for concept-driven composition selection and diversity QA."""

from __future__ import annotations

from ai_video_generator.integrations.visual_storytelling import build_story_visual
from ai_video_generator.video.concept_registry import classify_concept
from ai_video_generator.video.generation_contract import (
    DrawingActionSpec,
    DrawingPoint,
    DrawingRegion,
    SceneSpec,
    StoryEvent,
    VisualSpec,
)
from ai_video_generator.video.visual_diversity import evaluate_visual_diversity

SENTENCES = (
    "Collect data that match the real use case.",
    "A clean pipeline splits first, fits preprocessing on training data only.",
    "A dataset is a collection of examples.",
    "We fit a simple linear regression on the training rows.",
    "Classification predicts a category using a decision boundary.",
    "A neural network passes features through hidden layers.",
    "A small training loop makes the mechanics concrete.",
    "Overfitting means validation loss rises.",
    "Regression metrics include mean absolute error and RMSE.",
    "A confusion matrix separates true positives and false negatives.",
    "Precision is fifteen divided by twenty, which is 0.75.",
    "Gradient descent moves parameters downhill.",
    "Clustering groups samples that are similar.",
    "Deployment adds latency, monitoring, and drift.",
    "Inference uses the trained model on a new request.",
    "Generalization is performance on data the model has not seen.",
    "Data leakage occurs when test data enters preprocessing.",
    "Bias can enter through sampling and labels.",
)


def _scene(visual: VisualSpec, *, language: str = "en") -> SceneSpec:
    return SceneSpec(
        scene_id="diversity-test",
        scene_index=0,
        title="Diversity test",
        learning_objective="Validate concept-driven visuals.",
        narration=" ".join(SENTENCES),
        speech_narration=" ".join(SENTENCES),
        narration_segments=[
            {
                "segment_id": f"seg-{index}",
                "text": text,
                "speech_text": text,
                "visual_text": text,
                "estimated_duration_seconds": 8.0,
            }
            for index, text in enumerate(SENTENCES)
        ],
        visual=visual,
        target_duration_seconds=8.0 * len(SENTENCES),
        language=language,
    )


def test_concept_classifier_selects_specific_compositions():
    expectations = {
        "Collect data that match the real use case.": "data_collection",
        "A clean pipeline splits first, fits preprocessing on training data only.": "data_preprocessing",
        "Feature engineering derives a ratio feature.": "feature_engineering",
        "Linear regression fits a line and minimizes residuals.": "linear_regression",
        "Classification predicts a category with a decision boundary.": "classification",
        "Gradient descent moves parameters downhill.": "gradient_descent",
        "Confusion matrix has TP, FP, FN, and TN.": "confusion_matrix",
        "Data leakage occurs when test data enters training.": "leakage",
        "Deployment adds monitoring and drift.": "deployment",
    }
    for text, concept_id in expectations.items():
        definition = classify_concept(text)
        assert definition is not None
        assert definition.concept_id == concept_id


def test_professional_plan_has_no_generic_repeated_structure():
    visual = build_story_visual(
        VisualSpec(instructions=["base"]),
        scene_id="diversity-test",
        title="Diversity test",
        segments=[(f"seg-{i}", text, 8.0) for i, text in enumerate(SENTENCES)],
        key_points=[],
        total_seconds=8.0 * len(SENTENCES),
        language="en",
        professional=True,
    )
    scene = _scene(visual)
    report = evaluate_visual_diversity([scene])

    assert report.passed
    assert report.to_dict()["summary"]["events"] == len(SENTENCES)
    assert report.to_dict()["summary"]["unique_concepts"] == len(SENTENCES)
    assert report.to_dict()["summary"]["unique_structures"] == len(SENTENCES)
    assert report.to_dict()["summary"]["shared_structures"] == 0
    assert report.to_dict()["summary"]["unsupported"] == 0
    assert all(not event.unsupported_concept for event in visual.story_events)


def test_unsupported_concept_is_explicit_not_a_generic_diagram():
    visual = build_story_visual(
        VisualSpec(instructions=["base"]),
        scene_id="unsupported-test",
        title="Unsupported test",
        segments=[
            (
                "seg-1",
                "Machine learning governance requires careful institutional review.",
                8.0,
            )
        ],
        key_points=[],
        total_seconds=8.0,
        language="en",
        professional=True,
    )
    event = visual.story_events[0]
    assert event.unsupported_concept is True
    assert event.concept_id == "unsupported_concept"
    scene = SceneSpec(
        scene_id="unsupported-test",
        scene_index=0,
        title="Unsupported test",
        learning_objective="Ensure explicit fallback.",
        narration="Machine learning governance requires careful institutional review.",
        speech_narration="Machine learning governance requires careful institutional review.",
        narration_segments=[
            {
                "segment_id": "seg-1",
                "text": "Machine learning governance requires careful institutional review.",
                "speech_text": "Machine learning governance requires careful institutional review.",
                "visual_text": "Machine learning governance requires careful institutional review.",
                "estimated_duration_seconds": 8.0,
            }
        ],
        visual=visual,
        target_duration_seconds=8.0,
        language="en",
    )
    report = evaluate_visual_diversity([scene])
    assert report.passed is False
    assert "unsupported concept" in " ".join(report.errors).casefold()


def test_diversity_flags_shared_structure_across_unrelated_families():
    region = DrawingRegion(
        region_id="visual",
        kind="diagram",
        x=0.5,
        y=0.2,
        width=0.4,
        height=0.5,
    )
    action = DrawingActionSpec(
        action_id="rect",
        action_type="draw_rectangle",
        order=1,
        points=[DrawingPoint(x=0.55, y=0.3), DrawingPoint(x=0.8, y=0.5)],
        region_id="visual",
        region=region,
    )
    events = [
        StoryEvent(
            event_id="ev1",
            segment_id="s1",
            start_fraction=0.0,
            end_fraction=0.4,
            start_seconds=0.0,
            end_seconds=4.0,
            objective="concept visual: one",
            visual_type="concept",
            concept="Concept one",
            concept_id="concept_one",
            composition_family="family_one",
            action_ids=["rect"],
            narration_excerpt="One concept.",
        ),
        StoryEvent(
            event_id="ev2",
            segment_id="s2",
            start_fraction=0.5,
            end_fraction=0.9,
            start_seconds=5.0,
            end_seconds=9.0,
            objective="concept visual: two",
            visual_type="concept",
            concept="Concept two",
            concept_id="concept_two",
            composition_family="family_two",
            action_ids=["rect"],
            narration_excerpt="A different concept.",
        ),
    ]
    visual = VisualSpec(
        instructions=["base"],
        drawing_actions=[action],
        story_events=events,
    )
    scene = SceneSpec(
        scene_id="shared-test",
        scene_index=0,
        title="Shared",
        learning_objective="Flag generic reuse.",
        narration="One concept. A different concept.",
        speech_narration="One concept. A different concept.",
        narration_segments=[
            {
                "segment_id": "s1",
                "text": "One concept.",
                "speech_text": "One concept.",
                "visual_text": "One concept.",
                "estimated_duration_seconds": 4.0,
            },
            {
                "segment_id": "s2",
                "text": "A different concept.",
                "speech_text": "A different concept.",
                "visual_text": "A different concept.",
                "estimated_duration_seconds": 4.0,
            },
        ],
        visual=visual,
        target_duration_seconds=9.0,
        language="en",
    )
    report = evaluate_visual_diversity([scene])
    assert report.passed is False
    assert "shared structure" in " ".join(report.errors).casefold()
