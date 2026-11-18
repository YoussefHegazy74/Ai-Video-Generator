"""Semantic whiteboard compiler and compatibility regression tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from ai_video_generator.agents.scene_planning.validation import validate_whiteboard
from ai_video_generator.models.lesson_plan import (
    AudienceLevel,
    PersonalizationBrief,
    SceneBrief,
)
from ai_video_generator.models.scene import (
    KeyPoint,
    NarrationSegment,
    ScenePlanningInput,
    SceneScript,
)
from ai_video_generator.models.source import PageRange, SourceExcerpt, SourceReference
from ai_video_generator.whiteboard.plan import WhiteboardPlan
from ai_video_generator.whiteboard.semantic_plan import (
    SemanticWhiteboardError,
    SemanticWhiteboardPlan,
    compile_semantic_whiteboard,
    semantic_whiteboard_schema,
)

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "whiteboard_invalid_fraction_bar.json"


def _inputs():
    excerpt = SourceExcerpt(
        source_id="src-1",
        reference=SourceReference(
            document_id="lesson", page_number=1, section_title="Fraction basics"
        ),
        text="A fraction is part of a whole. One half is one of two equal parts.",
    )
    brief = SceneBrief(
        scene_id="scene-001",
        sequence=1,
        title="Fraction basics",
        objective="Explain one half.",
        topics=("fraction", "half"),
        target_duration_seconds=20.0,
        source_excerpts=(excerpt,),
    )
    planning_input = ScenePlanningInput(
        lesson_id="lesson-1",
        scene=brief,
        preferences=PersonalizationBrief(
            audience_level=AudienceLevel.BEGINNER,
            language="en",
            teaching_style="clear step-by-step explanation",
        ),
        selected_pages=(PageRange(1, 1),),
    )
    script = SceneScript(
        scene_id="scene-001",
        language="en",
        segments=(
            NarrationSegment(
                segment_id="seg-1",
                text="A fraction is part of a whole.",
                estimated_duration_seconds=10.0,
                key_point_ids=("kp-1",),
            ),
            NarrationSegment(
                segment_id="seg-2",
                text="One half is one of two equal parts.",
                estimated_duration_seconds=10.0,
                key_point_ids=("kp-2",),
            ),
        ),
        key_points=(
            KeyPoint(key_point_id="kp-1", text="A fraction is part of a whole.", source_ids=("src-1",)),
            KeyPoint(key_point_id="kp-2", text="One half is one of two equal parts.", source_ids=("src-1",)),
        ),
    )
    return planning_input, script


def _semantic(diagram_type: str, data: dict) -> SemanticWhiteboardPlan:
    return SemanticWhiteboardPlan(
        scene_id="scene-001",
        objective="Explain one half.",
        key_point="A fraction is part of a whole.",
        steps=[
            {
                "step_id": "step-1",
                "segment_id": "seg-1",
                "text": "A fraction is part of a whole.",
                "diagram_id": "diagram-1",
                "highlight": True,
            },
            {
                "step_id": "step-2",
                "segment_id": "seg-2",
                "text": "One half is one of two equal parts.",
            },
        ],
        diagrams=[
            {
                "diagram_id": "diagram-1",
                "diagram_type": diagram_type,
                "purpose": "Explain the concept.",
                "segment_id": "seg-1",
                "labels": [],
                "data": data,
            }
        ],
    )


@pytest.mark.parametrize(
    ("diagram_type", "data"),
    [
        ("fraction_bar", {"partitions": 4, "selected_partitions": 2}),
        ("rectangle", {"width": 6, "height": 4}),
        ("circle", {"radius": 2}),
        (
            "coordinate_graph",
            {
                "x_min": 0,
                "x_max": 10,
                "y_min": 0,
                "y_max": 10,
                "points": [{"x": 3, "y": 4, "label": "(3,4)"}],
            },
        ),
        ("number_line", {"min": 0, "max": 10, "ticks": 5}),
        (
            "flowchart",
            {
                "nodes": [
                    {"node_id": "start", "text": "Start"},
                    {"node_id": "end", "text": "End"},
                ],
                "edges": [{"from": "start", "to": "end"}],
            },
        ),
    ],
)
def test_supported_semantic_diagrams_compile_to_valid_plans(
    diagram_type, data
):
    planning_input, script = _inputs()
    plan = compile_semantic_whiteboard(
        _semantic(diagram_type, data),
        script=script,
        planning_input=planning_input,
    )
    report = validate_whiteboard(plan, script, planning_input)
    assert report.is_valid, [issue.code for issue in report.errors]
    assert plan.drawing.actions
    assert all(
        0 <= point.x <= 1 and 0 <= point.y <= 1
        for action in plan.drawing.actions
        for point in action.points
    )


def test_fraction_bar_geometry_is_deterministic_and_partitioned():
    planning_input, script = _inputs()
    semantic = _semantic(
        "fraction_bar", {"partitions": 5, "selected_partitions": 2}
    )
    first = compile_semantic_whiteboard(
        semantic, script=script, planning_input=planning_input
    )
    second = compile_semantic_whiteboard(
        semantic, script=script, planning_input=planning_input
    )
    assert first.to_dict() == second.to_dict()
    assert first.diagrams[0].partitions[0].expected_count == 5
    boundaries = [
        action
        for action in first.drawing.actions
        if action.action_type.value == "draw_line"
        and action.region_id == "diagram"
    ]
    assert len(boundaries) == 4
    xs = sorted({round(action.points[0].x, 6) for action in boundaries})
    assert xs == [0.32, 0.44, 0.56, 0.68]


def test_invalid_semantic_values_are_rejected():
    planning_input, script = _inputs()
    with pytest.raises(SemanticWhiteboardError):
        compile_semantic_whiteboard(
            _semantic("fraction_bar", {"partitions": 1, "selected_partitions": 1}),
            script=script,
            planning_input=planning_input,
        )
    with pytest.raises(SemanticWhiteboardError):
        compile_semantic_whiteboard(
            _semantic(
                "fraction_bar", {"partitions": 4, "selected_partitions": 5}
            ),
            script=script,
            planning_input=planning_input,
        )
    with pytest.raises(SemanticWhiteboardError):
        compile_semantic_whiteboard(
            _semantic(
                "coordinate_graph",
                {
                    "x_min": 0,
                    "x_max": 10,
                    "y_min": 0,
                    "y_max": 10,
                    "points": [{"x": 20, "y": 4}],
                },
            ),
            script=script,
            planning_input=planning_input,
        )
    with pytest.raises(ValidationError):
        _semantic("unknown_diagram", {})


def test_legacy_whiteboard_plan_remains_compatible():
    payload = json.loads(FIXTURE.read_text())
    payload["diagrams"] = []
    payload["drawing"]["actions"] = [
        action
        for action in payload["drawing"]["actions"]
        if action["action_type"] in {"write_text", "write_equation"}
    ]
    plan = WhiteboardPlan.from_dict(payload)
    assert plan.scene_id == "scene-001"
    assert plan.diagrams == ()
    assert any(
        action.action_type.value == "write_text" for action in plan.drawing.actions
    )


def test_semantic_schema_is_compact_and_has_no_low_level_geometry():
    schema = semantic_whiteboard_schema()
    rendered = json.dumps(schema)
    assert "actions" not in rendered
    assert "points" not in rendered
    assert "coordinate" not in rendered.lower() or "coordinate_graph" in rendered
    assert len(rendered) < 9000
