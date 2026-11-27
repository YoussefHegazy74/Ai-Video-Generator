"""Tests for per-concept semantic visual auditing."""

from __future__ import annotations

from ai_video_generator.video.generation_contract import (
    DrawingActionSpec,
    DrawingPoint,
    DrawingRegion,
    SceneSpec,
    StoryEvent,
    VisualSpec,
)
from ai_video_generator.video.semantic_visual_audit import (
    evaluate_semantic_visuals,
)


def _region() -> DrawingRegion:
    return DrawingRegion(
        region_id="visual", kind="diagram", x=0.5, y=0.2, width=0.4, height=0.5
    )


def _action(action_id: str, *, order: int, text: str | None = None) -> DrawingActionSpec:
    return DrawingActionSpec(
        action_id=action_id,
        action_type="write_text" if text else "draw_rectangle",
        order=order,
        text=text,
        points=[] if text else [DrawingPoint(x=0.55, y=0.3), DrawingPoint(x=0.8, y=0.5)],
        region_id="visual",
        region=_region(),
        start_fraction=0.0,
        end_fraction=0.1,
        semantic_role="focus_statement" if text else None,
    )


def _scene(actions: list[DrawingActionSpec], event: StoryEvent) -> SceneSpec:
    return SceneSpec(
        scene_id="semantic-test",
        scene_index=0,
        title="Semantic test",
        learning_objective="Validate semantic visual audit.",
        narration=event.narration_excerpt,
        speech_narration=event.narration_excerpt,
        narration_segments=[
            {
                "segment_id": "seg-1",
                "text": event.narration_excerpt,
                "speech_text": event.narration_excerpt,
                "visual_text": event.narration_excerpt,
                "estimated_duration_seconds": 8.0,
            }
        ],
        visual=VisualSpec(
            instructions=["test"],
            drawing_actions=actions,
            story_events=[event],
        ),
        target_duration_seconds=8.0,
        language="en",
    )


def _dataset_event(action_ids: list[str], *, composition: str = "dataset") -> StoryEvent:
    return StoryEvent(
        event_id="ev1",
        segment_id="seg-1",
        start_fraction=0.0,
        end_fraction=0.2,
        start_seconds=0.0,
        end_seconds=8.0,
        objective=f"{composition} visual: A dataset is a table of examples.",
        visual_type="concept",
        concept="Dataset",
        concept_id="dataset",
        composition_family="data",
        narration_excerpt="A dataset is a table of examples.",
        action_ids=action_ids,
    )


def _dataset_actions() -> list[DrawingActionSpec]:
    return [
        _action("focus", order=1, text="A dataset is a table of examples."),
        _action("table", order=2),
        _action("sample-row", order=3),
        _action("label-col", order=4),
        _action("sample-tag", order=5),
        _action("label-tag", order=6),
    ]


def test_correct_concept_objects_and_relationships_pass():
    actions = _dataset_actions()
    event = _dataset_event([action.action_id for action in actions])
    report = evaluate_semantic_visuals([_scene(actions, event)])

    assert report.passed, report.errors
    assert report.rows[0].objects_missing == []
    assert report.rows[0].relationships_missing == []
    assert report.rows[0].relevance == 1.0


def test_missing_required_object_fails():
    actions = [action for action in _dataset_actions() if action.action_id != "label-col"]
    event = _dataset_event([action.action_id for action in actions])
    report = evaluate_semantic_visuals([_scene(actions, event)])

    assert not report.passed
    assert any("label-col" in error for error in report.errors)


def test_wrong_composition_dispatch_fails():
    actions = _dataset_actions()
    event = _dataset_event(
        [action.action_id for action in actions], composition="preprocessing"
    )
    report = evaluate_semantic_visuals([_scene(actions, event)])

    assert not report.passed
    assert any("does not match registry" in error for error in report.errors)


def test_unsupported_concept_fails_explicitly():
    actions = _dataset_actions()
    event = _dataset_event([action.action_id for action in actions])
    event.concept_id = "unsupported_concept"
    event.concept = "Unsupported"
    event.unsupported_concept = True
    report = evaluate_semantic_visuals([_scene(actions, event)])

    assert not report.passed
    assert any("unsupported concept" in error for error in report.errors)
