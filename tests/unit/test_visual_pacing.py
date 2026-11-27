"""Tests for narration-aware visual pacing and the v2 teaching plan."""

from __future__ import annotations

import re

from ai_video_generator.video.concept_registry import concept_by_id
from ai_video_generator.video.generation_contract import (
    DrawingActionSpec,
    DrawingPoint,
    DrawingRegion,
    SceneSpec,
    StoryEvent,
    VisualSpec,
)
from ai_video_generator.video.visual_pacing import (
    PacingThresholds,
    evaluate_visual_pacing,
)
from scripts.concept_pilot_v2_plan import CONCEPTS, focus_for


def _region(region_id: str = "visual") -> DrawingRegion:
    return DrawingRegion(
        region_id=region_id,
        kind="diagram",
        x=0.5,
        y=0.2,
        width=0.4,
        height=0.5,
    )


def _action(
    action_id: str,
    *,
    order: int,
    start_fraction: float,
    end_fraction: float,
    action_type: str = "draw_rectangle",
    text: str | None = None,
) -> DrawingActionSpec:
    return DrawingActionSpec(
        action_id=action_id,
        action_type=action_type,
        order=order,
        points=(
            []
            if action_type in {"write_text", "write_equation"}
            else [DrawingPoint(x=0.55, y=0.3), DrawingPoint(x=0.8, y=0.5)]
        ),
        text=text,
        region_id="visual",
        region=_region(),
        start_fraction=start_fraction,
        end_fraction=end_fraction,
        motion="draw",
        easing="ease_out",
    )


def _scene(
    *,
    duration: float,
    actions: list[DrawingActionSpec],
    events: list[StoryEvent],
    scene_id: str = "pacing-test",
) -> SceneSpec:
    return SceneSpec(
        scene_id=scene_id,
        scene_index=0,
        title="Pacing test",
        learning_objective="Validate pacing checks.",
        narration="Narration for the pacing test.",
        speech_narration="Narration for the pacing test.",
        narration_segments=[
            {
                "segment_id": "seg-1",
                "text": "Narration for the pacing test.",
                "speech_text": "Narration for the pacing test.",
                "visual_text": "Narration for the pacing test.",
                "estimated_duration_seconds": duration,
            }
        ],
        visual=VisualSpec(
            instructions=["test"],
            drawing_actions=actions,
            story_events=events,
        ),
        target_duration_seconds=duration,
        language="en",
    )


def _event(
    *,
    event_id: str,
    start: float,
    end: float,
    action_ids: list[str],
    concept_id: str = "dataset",
    composition: str = "dataset",
    total: float = 100.0,
) -> StoryEvent:
    return StoryEvent(
        event_id=event_id,
        segment_id="seg-1",
        start_fraction=start / total,
        end_fraction=end / total,
        start_seconds=start,
        end_seconds=end,
        objective=f"{composition} visual: A dataset is a table of examples.",
        visual_type="concept",
        concept="Dataset",
        concept_id=concept_id,
        composition_family="data",
        narration_excerpt="A dataset is a table of examples.",
        action_ids=action_ids,
    )


def test_pacing_accepts_slow_reveal_and_completed_hold():
    actions = [
        _action(
            "focus",
            order=1,
            start_fraction=0.0,
            end_fraction=0.0,
            action_type="write_text",
            text="A dataset is a table of examples.",
        ),
        _action("a1", order=2, start_fraction=0.02, end_fraction=0.05),
        _action("b1", order=3, start_fraction=0.05, end_fraction=0.07),
        _action("c1", order=4, start_fraction=0.07, end_fraction=0.09),
        _action("d1", order=5, start_fraction=0.09, end_fraction=0.10),
        _action("e1", order=6, start_fraction=0.10, end_fraction=0.11),
    ]
    actions[0].semantic_role = "focus_statement"
    event = _event(event_id="ev1", start=0.0, end=20.0, action_ids=[a.action_id for a in actions])
    report = evaluate_visual_pacing([_scene(duration=100.0, actions=actions, events=[event])])

    assert report.passed
    row = report.rows[0]
    assert row.reveal_seconds == 9.0
    assert row.hold_seconds >= 9.0
    assert row.semantic_relevance == 1.0


def test_pacing_flags_short_hold_and_late_actions():
    actions = [
        _action(
            "focus",
            order=1,
            start_fraction=0.0,
            end_fraction=0.0,
            action_type="write_text",
            text="A dataset is a table of examples.",
        ),
        _action("a1", order=2, start_fraction=0.02, end_fraction=0.10),
        _action("b1", order=3, start_fraction=0.10, end_fraction=0.15),
        _action("c1", order=4, start_fraction=0.15, end_fraction=0.18),
        _action("d1", order=5, start_fraction=0.18, end_fraction=0.197),
        _action("e1", order=6, start_fraction=0.196, end_fraction=0.198),
    ]
    actions[0].semantic_role = "focus_statement"
    event = _event(event_id="ev1", start=0.0, end=20.0, action_ids=[a.action_id for a in actions])
    report = evaluate_visual_pacing([_scene(duration=100.0, actions=actions, events=[event])])

    assert not report.passed
    joined = " ".join(report.errors)
    assert "hold is" in joined
    assert "start during the hold" in joined


def test_pacing_flags_excessive_transition_rate():
    actions: list[DrawingActionSpec] = []
    events: list[StoryEvent] = []
    order = 0
    for index in range(10):
        start = index * 15.0
        end = start + 15.0
        order += 1
        focus = _action(
            f"focus{index}",
            order=order,
            start_fraction=start / 150.0,
            end_fraction=start / 150.0,
            action_type="write_text",
            text="A dataset is a table of examples.",
        )
        focus.semantic_role = "focus_statement"
        actions.append(focus)
        visual_ids = [focus.action_id]
        for part in range(3):
            order += 1
            action = _action(
                f"v{index}p{part}",
                order=order,
                start_fraction=(start + 1 + part * 4) / 150.0,
                end_fraction=(start + 3 + part * 4) / 150.0,
            )
            actions.append(action)
            visual_ids.append(action.action_id)
        events.append(
            _event(
                event_id=f"ev{index}",
                start=start,
                end=end,
                action_ids=visual_ids,
                concept_id=f"concept{index}",
                composition=f"composition{index}",
                total=150.0,
            )
        )
    report = evaluate_visual_pacing(
        [_scene(duration=150.0, actions=actions, events=events)]
    )

    assert not report.passed
    assert any("transitions are" in error for error in report.errors)


def test_pacing_thresholds_are_explained():
    report = evaluate_visual_pacing(
        [],
        thresholds=PacingThresholds(min_hold_seconds=2.5),
    )
    data = report.to_dict()

    assert data["thresholds"]["values"]["min_hold_seconds"] == 2.5
    assert "min_hold_seconds" in data["thresholds"]["rationale"]


def test_v2_teaching_plan_has_three_beats_per_concept_and_derived_focus():
    assert len(CONCEPTS) == 14
    seen: set[str] = set()
    for concept in CONCEPTS:
        assert concept.concept_id not in seen
        seen.add(concept.concept_id)
        definition = concept_by_id(concept.concept_id)
        assert definition is not None
        assert definition.composition
        for language in ("en", "ar-EG"):
            sentences = concept.sentences(language)
            assert len(sentences) == 3
            assert all(sentence.strip() for sentence in sentences)
            focus = focus_for(concept.concept_id, language)
            normalization = re.compile(r"[^\w\s]", re.UNICODE)
            normalized_focus = normalization.sub(" ", focus.casefold())
            normalized_excerpt = normalization.sub(
                " ", " ".join(sentences).casefold()
            )
            assert normalized_focus.strip() in normalized_excerpt
