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
from ai_video_generator.agents.orchestration.runtime_adapter import SceneRuntimeAdapter
from ai_video_generator.integrations.deterministic_whiteboard_provider import DeterministicWhiteboardProvider
from ai_video_generator.models.visual_plan import VisualPlan
from ai_video_generator.video.scene_contract import ScenePackage
from ai_video_generator.video.scene_timing import DurationLimits, build_scene_timeline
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
        and action.region_id == "diagram-1"
    ]
    assert len(boundaries) == 4
    region = first.layout.region_by_id("diagram-1")
    xs = sorted({round(action.points[0].x, 6) for action in boundaries})
    assert len(xs) == 4
    assert all(region.x <= x <= region.x + region.width for x in xs)
    gaps = [round(right - left, 6) for left, right in zip(xs, xs[1:])]
    assert max(gaps) - min(gaps) < 1e-6


def test_invalid_semantic_values_are_rejected():
    planning_input, script = _inputs()
    with pytest.raises(SemanticWhiteboardError):
        compile_semantic_whiteboard(
            _semantic("fraction_bar", {"partitions": 1, "selected_partitions": 1}),
            script=script,
            planning_input=planning_input,
        )
    with pytest.raises(SemanticWhiteboardError, match="must be an integer"):
        compile_semantic_whiteboard(
            _semantic(
                "fraction_bar",
                {"partitions": [4], "selected_partitions": 2},
            ),
            script=script,
            planning_input=planning_input,
        )
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="selected_partitions must be between"):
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
    assert '"action_id"' not in rendered
    assert '"region_id"' not in rendered
    assert '"drawing"' not in rendered
    assert "coordinate" not in rendered.lower() or "coordinate_graph" in rendered
    assert len(rendered) < 9000


def test_semantic_schema_types_fraction_data():
    schema = semantic_whiteboard_schema()
    data = schema["properties"]["diagrams"]["items"]["properties"]["data"]
    assert data["properties"]["partitions"]["type"] == "integer"
    assert data["properties"]["selected_partitions"]["type"] == "integer"
    assert data["additionalProperties"] is False


def test_two_diagrams_get_distinct_non_overlapping_regions():
    planning_input, script = _inputs()
    semantic = SemanticWhiteboardPlan(
        scene_id="scene-001",
        objective="Explain one half.",
        steps=[
            {"step_id": "s1", "segment_id": "seg-1", "text": "A fraction is part of a whole."},
            {"step_id": "s2", "segment_id": "seg-1", "diagram_id": "bar"},
            {"step_id": "s3", "segment_id": "seg-2", "diagram_id": "line"},
        ],
        diagrams=[
            {
                "diagram_id": "bar",
                "diagram_type": "fraction_bar",
                "segment_id": "seg-1",
                "data": {"partitions": 2, "selected_partitions": 1},
            },
            {
                "diagram_id": "line",
                "diagram_type": "number_line",
                "segment_id": "seg-2",
                "data": {"min": 0, "max": 1, "ticks": 5},
            },
        ],
    )

    plan = compile_semantic_whiteboard(
        semantic, script=script, planning_input=planning_input
    )
    first = plan.layout.region_by_id("diagram-1")
    second = plan.layout.region_by_id("diagram-2")

    assert not first.overlaps(second)
    report = validate_whiteboard(plan, script, planning_input)
    assert report.is_valid, [issue.code for issue in report.errors]
    assert "layout.region_collision" not in {issue.code for issue in report.issues}


def test_two_fraction_bars_get_unique_action_ids():
    planning_input, script = _inputs()
    semantic = SemanticWhiteboardPlan(
        scene_id="scene-001",
        objective="Compare one half and one third.",
        steps=[
            {"step_id": "s1", "segment_id": "seg-1", "text": "Two fractions."},
            {"step_id": "s2", "segment_id": "seg-1", "diagram_id": "bar-a"},
            {"step_id": "s3", "segment_id": "seg-1", "diagram_id": "bar-b"},
        ],
        diagrams=[
            {
                "diagram_id": "bar-a",
                "diagram_type": "fraction_bar",
                "segment_id": "seg-1",
                "data": {"partitions": 2, "selected_partitions": 1},
            },
            {
                "diagram_id": "bar-b",
                "diagram_type": "fraction_bar",
                "segment_id": "seg-1",
                "data": {"partitions": 3, "selected_partitions": 1},
            },
        ],
    )

    plan = compile_semantic_whiteboard(
        semantic, script=script, planning_input=planning_input
    )
    ids = [action.action_id for action in plan.drawing.actions]

    assert len(ids) == len(set(ids))
    assert "bar1" in ids
    assert "bar-b-bar1" in ids
    for diagram in plan.diagrams:
        object_ids = {item.object_id for item in diagram.objects}
        for label in diagram.labels:
            assert label.target_object_id in object_ids
        for partition in diagram.partitions:
            assert partition.container_object_id in object_ids
            assert set(partition.boundary_object_ids) <= object_ids
            assert set(partition.highlighted_segment_object_ids) <= object_ids


def test_compiler_derives_fraction_formula_and_equal_parts_caption():
    planning_input, script = _inputs()
    planning_input = planning_input
    script = SceneScript(
        scene_id=script.scene_id,
        language=script.language,
        segments=(
            NarrationSegment(
                segment_id="seg-1",
                text="One fifth plus two fifths equals three fifths.",
                estimated_duration_seconds=10.0,
                key_point_ids=("kp-1",),
            ),
        ),
        key_points=(
            KeyPoint(
                key_point_id="kp-1",
                text="One fifth plus two fifths equals three fifths.",
                source_ids=("src-1",),
            ),
        ),
    )
    semantic = SemanticWhiteboardPlan(
        scene_id="scene-001",
        steps=[
            {
                "step_id": "s1",
                "segment_id": "seg-1",
                "text": "One fifth plus two fifths equals three fifths.",
                "diagram_id": "bar",
            }
        ],
        diagrams=[
            {
                "diagram_id": "bar",
                "diagram_type": "fraction_bar",
                "segment_id": "seg-1",
                "data": {"partitions": 5, "selected_partitions": 3},
            }
        ],
    )

    plan = compile_semantic_whiteboard(
        semantic, script=script, planning_input=planning_input
    )
    texts = [action.text for action in plan.drawing.actions if action.text]

    assert "1/5 + 2/5 = 3/5" in texts
    assert any("five equal parts" in text for text in texts)
    assert any(
        action.label == "3/5" for action in plan.drawing.actions
    )


def test_text_overflow_is_an_error_for_strict_layout():
    planning_input, script = _inputs()
    payload = {
        "schema_version": "1.0",
        "scene_id": "scene-001",
        "layout": {
            "regions": [
                {
                    "region_id": "content",
                    "kind": "content",
                    "x": 0.05,
                    "y": 0.10,
                    "width": 0.30,
                    "height": 0.05,
                }
            ]
        },
        "layout_contract": {"version": "1.1"},
        "drawing": {
            "actions": [
                {
                    "action_id": "long",
                    "action_type": "write_text",
                    "segment_id": "seg-1",
                    "region_id": "content",
                    "order": 1,
                    "text": "This explanation is deliberately much too long for "
                    "the tiny content region and must not be silently truncated.",
                }
            ]
        },
        "handwriting": {"cues": []},
        "highlights": {"cues": []},
        "continuity": {
            "mode": "fresh_board",
            "carry_over_action_ids": [],
            "clear_region_ids": [],
            "notes": [],
        },
    }
    plan = WhiteboardPlan.from_dict(payload)

    report = validate_whiteboard(plan, script, planning_input)

    assert not report.is_valid
    assert "layout.text_overflow" in {issue.code for issue in report.errors}


def test_overlapping_diagram_regions_are_an_error():
    planning_input, script = _inputs()
    semantic = SemanticWhiteboardPlan(
        scene_id="scene-001",
        steps=[
            {"step_id": "s1", "segment_id": "seg-1", "diagram_id": "bar"},
            {"step_id": "s2", "segment_id": "seg-2", "diagram_id": "line"},
        ],
        diagrams=[
            {
                "diagram_id": "bar",
                "diagram_type": "fraction_bar",
                "segment_id": "seg-1",
                "data": {"partitions": 2, "selected_partitions": 1},
            },
            {
                "diagram_id": "line",
                "diagram_type": "number_line",
                "segment_id": "seg-2",
                "data": {"min": 0, "max": 1, "ticks": 5},
            },
        ],
    )
    plan = compile_semantic_whiteboard(
        semantic, script=script, planning_input=planning_input
    )
    payload = plan.to_dict()
    payload["layout"]["regions"][2]["y"] = payload["layout"]["regions"][1]["y"]
    payload["layout"]["regions"][2]["height"] = payload["layout"]["regions"][1]["height"]
    overlapping = WhiteboardPlan.from_dict(payload)

    report = validate_whiteboard(overlapping, script, planning_input)

    assert not report.is_valid
    assert "layout.region_collision" in {issue.code for issue in report.errors}


def test_previous_scene_one_collision_fixture_renders_without_missing_labels():
    planning_input, script = _inputs()
    semantic = SemanticWhiteboardPlan.model_validate(
        json.loads(FIXTURE.with_name("semantic_fraction_collision.json").read_text())
    )
    plan = compile_semantic_whiteboard(
        semantic, script=script, planning_input=planning_input
    )
    report = validate_whiteboard(plan, script, planning_input)
    assert report.is_valid, [issue.code for issue in report.errors]

    first = plan.layout.region_by_id("diagram-1")
    second = plan.layout.region_by_id("diagram-2")
    assert not first.overlaps(second)

    timeline = build_scene_timeline(
        script,
        DurationLimits(minimum_seconds=5.0, maximum_seconds=120.0),
        target_duration_seconds=20.0,
    )
    package = ScenePackage(
        lesson_id=planning_input.lesson_id,
        scene_id=script.scene_id,
        script=script,
        visual=VisualPlan(scene_id=script.scene_id, items=()),
        whiteboard=plan,
        timeline=timeline,
        source_excerpts=planning_input.scene.source_excerpts,
    )
    scene = SceneRuntimeAdapter().adapt_scene(
        package, planning_input.scene, scene_index=0
    )
    provider = DeterministicWhiteboardProvider(
        None, None, width=640, height=360, fps=12
    )

    image = provider._render_frame(scene, 1.0)

    assert image.size == (640, 360)
    assert len(scene.visual.drawing_actions) > 0
    assert any(action.label_required for action in scene.visual.drawing_actions)


def test_latex_fraction_steps_are_normalized_and_deduplicated():
    planning_input, script = _inputs()
    semantic = SemanticWhiteboardPlan(
        scene_id="scene-001",
        steps=[
            {
                "step_id": "s1",
                "segment_id": "seg-1",
                "expression": r"\(\frac{1}{5} + \frac{2}{5}\) = \frac{3}{5}",
            },
            {
                "step_id": "s2",
                "segment_id": "seg-1",
                "expression": r"\(\frac{1}{5} + \frac{2}{5} = \frac{3}{5}\)",
            },
        ],
    )

    plan = compile_semantic_whiteboard(
        semantic, script=script, planning_input=planning_input
    )
    formulas = [
        action.text
        for action in plan.drawing.actions
        if action.action_type.value == "write_equation"
    ]

    assert formulas == ["1/5 + 2/5 = 3/5"]


def test_latex_text_wrapped_fraction_is_normalized():
    planning_input, script = _inputs()
    semantic = SemanticWhiteboardPlan(
        scene_id="scene-001",
        steps=[
            {
                "step_id": "s1",
                "segment_id": "seg-1",
                "expression": r"\frac{\text{numerator}}{\text{denominator}}",
            },
        ],
    )

    plan = compile_semantic_whiteboard(
        semantic, script=script, planning_input=planning_input
    )
    formulas = [
        action.text
        for action in plan.drawing.actions
        if action.action_type.value == "write_equation"
    ]

    assert formulas == ["numerator/denominator"]


def test_latex_sqrt_and_superscripts_are_normalized():
    planning_input, script = _inputs()
    semantic = SemanticWhiteboardPlan(
        scene_id="scene-001",
        steps=[
            {
                "step_id": "s1",
                "segment_id": "seg-1",
                "expression": r"3² + 4² = 25",
            },
            {
                "step_id": "s2",
                "segment_id": "seg-1",
                "expression": r"\sqrt{25} = 5",
            },
        ],
    )

    plan = compile_semantic_whiteboard(
        semantic, script=script, planning_input=planning_input
    )
    formulas = [
        action.text
        for action in plan.drawing.actions
        if action.action_type.value == "write_equation"
    ]

    assert formulas == ["3^2 + 4^2 = 25", "sqrt(25) = 5"]


def test_split_equation_steps_merge_when_equivalent():
    planning_input, script = _inputs()
    semantic = SemanticWhiteboardPlan(
        scene_id="scene-001",
        steps=[
            {
                "step_id": "s1",
                "segment_id": "seg-1",
                "expression": "3^2 + 4^2",
            },
            {
                "step_id": "s2",
                "segment_id": "seg-1",
                "expression": "9 + 16 = 25",
            },
        ],
    )

    plan = compile_semantic_whiteboard(
        semantic, script=script, planning_input=planning_input
    )
    formulas = [
        action.text
        for action in plan.drawing.actions
        if action.action_type.value == "write_equation"
    ]

    assert formulas == ["3^2 + 4^2 = 25"]


def test_split_equation_steps_do_not_merge_when_not_equivalent():
    planning_input, script = _inputs()
    semantic = SemanticWhiteboardPlan(
        scene_id="scene-001",
        steps=[
            {
                "step_id": "s1",
                "segment_id": "seg-1",
                "expression": "3^2 + 4^2",
            },
            {
                "step_id": "s2",
                "segment_id": "seg-1",
                "expression": "9 + 16 = 26",
            },
        ],
    )

    plan = compile_semantic_whiteboard(
        semantic, script=script, planning_input=planning_input
    )
    formulas = [
        action.text
        for action in plan.drawing.actions
        if action.action_type.value == "write_equation"
    ]

    assert formulas == ["3^2 + 4^2", "9 + 16 = 26"]


def test_flowchart_with_seven_nodes_stays_inside_its_region():
    planning_input, script = _inputs()
    nodes = [
        {"node_id": f"n{index}", "text": f"Step {index}"}
        for index in range(1, 8)
    ]
    edges = [
        {"from": f"n{index}", "to": f"n{index + 1}"}
        for index in range(1, 7)
    ]
    plan = compile_semantic_whiteboard(
        _semantic("flowchart", {"nodes": nodes, "edges": edges}),
        script=script,
        planning_input=planning_input,
    )

    region = plan.layout.region_by_id("diagram-1")
    for action in plan.drawing.actions:
        for point in action.points:
            assert region.x <= point.x <= region.x + region.width
            assert region.y <= point.y <= region.y + region.height
