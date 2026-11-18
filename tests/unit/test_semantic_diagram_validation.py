"""Tests for semantic diagram intent and shared safe-area validation."""

from __future__ import annotations

import copy

from ai_video_generator.agents.scene_planning.validation import validate_whiteboard
from ai_video_generator.models.scene import SceneScript
from ai_video_generator.whiteboard.diagram_intent import DiagramIntent
from ai_video_generator.whiteboard.layout_contract import LayoutContract
from ai_video_generator.whiteboard.plan import WhiteboardPlan


def _action(
    action_id: str,
    action_type: str,
    *,
    order: int,
    segment_id: str = "seg-1",
    region_id: str = "diagram",
    text: str | None = None,
    label: str | None = None,
    points: list[tuple[float, float]] | None = None,
) -> dict:
    value = {
        "action_id": action_id,
        "action_type": action_type,
        "segment_id": segment_id,
        "region_id": region_id,
        "order": order,
        "label": label,
    }
    if text is not None:
        value["text"] = text
    if points is not None:
        value["points"] = [{"x": x, "y": y} for x, y in points]
    return value


def _base_payload(
    actions: list[dict],
    *,
    diagrams: list[dict] | None = None,
    highlights: list[dict] | None = None,
    layout_contract: dict | None = None,
    regions: list[dict] | None = None,
) -> dict:
    return {
        "scene_id": "scene-001",
        "layout": {
            "regions": regions
            or [
                {
                    "region_id": "title",
                    "kind": "title",
                    "x": 0.0,
                    "y": 0.0,
                    "width": 1.0,
                    "height": 0.15,
                },
                {
                    "region_id": "diagram",
                    "kind": "diagram",
                    "x": 0.04,
                    "y": 0.16,
                    "width": 0.92,
                    "height": 0.56,
                },
                {
                    "region_id": "caption",
                    "kind": "caption",
                    "x": 0.04,
                    "y": 0.73,
                    "width": 0.92,
                    "height": 0.11,
                },
            ]
        },
        "drawing": {"actions": actions},
        "handwriting": {"cues": []},
        "highlights": {"cues": highlights or []},
        "continuity": {
            "mode": "fresh_board",
            "carry_over_action_ids": [],
            "clear_region_ids": [],
            "notes": [],
        },
        "presentation_notes": [],
        "diagrams": diagrams or [],
        "layout_contract": layout_contract or {"version": "1.0"},
    }


def _circle_diagram(**overrides) -> dict:
    value = {
        "diagram_id": "quarters",
        "diagram_type": "circle_partition",
        "purpose": "Show four equal sectors in one whole circle.",
        "region_id": "diagram",
        "segment_id": "seg-1",
        "source_concept": "four equal parts",
        "objects": [
            {"object_id": "whole", "role": "circle", "action_ids": ["circle"]},
            {"object_id": "horizontal", "role": "diameter", "action_ids": ["line-h"]},
            {"object_id": "vertical", "role": "diameter", "action_ids": ["line-v"]},
        ],
        "relationships": [],
        "partitions": [
            {
                "partition_id": "quarters-partition",
                "container_object_id": "whole",
                "expected_count": 4,
                "boundary_object_ids": ["horizontal", "vertical"],
                "equal": True,
            }
        ],
        "labels": [
            {
                "label_id": "whole-label",
                "text": "whole",
                "target_object_id": "whole",
                "position": "below",
            },
            {
                "label_id": "quarter-label",
                "text": "1/4",
                "target_object_id": "whole",
                "position": "inside",
            },
        ],
        "highlights": [
            {
                "highlight_id": "circle-highlight",
                "target_object_id": "whole",
                "style": "marker",
            }
        ],
        "invariants": [
            "equal_partitions",
            "endpoints_on_boundary",
            "perpendicular_diameters",
            "shared_center",
        ],
    }
    value.update(overrides)
    return value


def _circle_actions() -> list[dict]:
    return [
        _action(
            "circle",
            "draw_circle",
            order=1,
            segment_id="seg-1",
            label="whole",
            points=[(0.25, 0.2), (0.75, 0.7)],
        ),
        _action(
            "line-h",
            "draw_line",
            order=2,
            segment_id="seg-2",
            points=[(0.25, 0.45), (0.75, 0.45)],
        ),
        _action(
            "line-v",
            "draw_line",
            order=3,
            segment_id="seg-2",
            points=[(0.5, 0.2), (0.5, 0.7)],
        ),
        _action(
            "quarter-label",
            "write_text",
            order=4,
            segment_id="seg-3",
            text="1/4",
        ),
    ]


def _circle_highlights() -> list[dict]:
    return [
        {
            "highlight_id": "hl-circle",
            "target_action_id": "circle",
            "segment_id": "seg-1",
            "style": "marker",
            "order": 1,
        }
    ]


def _report(payload, planning_input, script_payload):
    plan = WhiteboardPlan.from_dict(copy.deepcopy(payload))
    script = SceneScript.from_dict(copy.deepcopy(script_payload))
    return validate_whiteboard(plan, script, planning_input)


def _codes(report) -> set[str]:
    return {issue.code for issue in report.issues}


def test_semantic_contracts_round_trip():
    payload = _base_payload(
        _circle_actions(),
        diagrams=[_circle_diagram()],
        highlights=_circle_highlights(),
    )
    plan = WhiteboardPlan.from_dict(payload)
    assert isinstance(plan.diagrams[0], DiagramIntent)
    assert isinstance(plan.layout_contract, LayoutContract)
    assert WhiteboardPlan.from_dict(plan.to_dict()).to_dict() == plan.to_dict()


def test_four_equal_sectors_pass_semantic_validation(planning_input, script_payload):
    report = _report(
        _base_payload(
            _circle_actions(),
            diagrams=[_circle_diagram()],
            highlights=_circle_highlights(),
        ),
        planning_input,
        script_payload,
    )
    diagram_errors = {
        issue.code
        for issue in report.errors
        if issue.code.startswith("diagram.")
    }
    assert not diagram_errors
    assert report.is_valid


def test_missing_diameter_is_a_blocking_error(planning_input, script_payload):
    diagram = _circle_diagram()
    diagram["partitions"][0]["boundary_object_ids"] = ["horizontal"]
    report = _report(
        _base_payload(
            _circle_actions(),
            diagrams=[diagram],
            highlights=_circle_highlights(),
        ),
        planning_input,
        script_payload,
    )
    assert not report.is_valid
    assert "diagram.circle_boundary_count" in _codes(report)


def test_diameter_off_circle_is_a_blocking_error(planning_input, script_payload):
    actions = _circle_actions()
    actions[1]["points"] = [
        {"x": 0.1, "y": 0.45},
        {"x": 0.75, "y": 0.45},
    ]
    report = _report(
        _base_payload(
            actions,
            diagrams=[_circle_diagram()],
            highlights=_circle_highlights(),
        ),
        planning_input,
        script_payload,
    )
    assert "diagram.diameter_endpoint_off_circle" in _codes(report)


def test_non_perpendicular_diameters_are_rejected(planning_input, script_payload):
    actions = _circle_actions()
    actions[1]["points"] = [
        {"x": 0.25, "y": 0.45},
        {"x": 0.75, "y": 0.45},
    ]
    actions[2]["points"] = [
        {"x": 0.5, "y": 0.2},
        {"x": 0.5, "y": 0.25},
    ]
    diagram = _circle_diagram()
    diagram["partitions"][0]["boundary_object_ids"] = ["horizontal"]
    diagram["partitions"][0]["expected_count"] = 2
    report = _report(
        _base_payload(
            actions,
            diagrams=[diagram],
            highlights=_circle_highlights(),
        ),
        planning_input,
        script_payload,
    )
    assert not report.is_valid


def test_missing_required_label_is_a_blocking_error(planning_input, script_payload):
    actions = [item for item in _circle_actions() if item["action_id"] != "quarter-label"]
    report = _report(
        _base_payload(
            actions,
            diagrams=[_circle_diagram()],
            highlights=_circle_highlights(),
        ),
        planning_input,
        script_payload,
    )
    assert "diagram.missing_label" in _codes(report)


def test_missing_declared_highlight_is_a_blocking_error(planning_input, script_payload):
    report = _report(
        _base_payload(
            _circle_actions(),
            diagrams=[_circle_diagram()],
            highlights=[],
        ),
        planning_input,
        script_payload,
    )
    assert "diagram.missing_highlight" in _codes(report)


def test_strict_layout_rejects_caption_in_reserved_band(planning_input, script_payload):
    regions = [
        {
            "region_id": "title",
            "kind": "title",
            "x": 0.0,
            "y": 0.0,
            "width": 1.0,
            "height": 0.15,
        },
        {
            "region_id": "diagram",
            "kind": "diagram",
            "x": 0.04,
            "y": 0.16,
            "width": 0.92,
            "height": 0.56,
        },
        {
            "region_id": "caption",
            "kind": "caption",
            "x": 0.04,
            "y": 0.9,
            "width": 0.92,
            "height": 0.1,
        },
    ]
    actions = [
        _action(
            "circle",
            "draw_circle",
            order=1,
            points=[(0.25, 0.2), (0.75, 0.7)],
        )
    ]
    report = _report(
        _base_payload(
            actions,
            diagrams=[_circle_diagram()],
            highlights=_circle_highlights(),
            regions=regions,
        ),
        planning_input,
        script_payload,
    )
    assert "layout.region_in_reserved_band" in _codes(report)
    assert not report.is_valid


def test_legacy_layout_without_metadata_remains_valid(planning_input, script_payload):
    actions = [
        _action(
            "circle",
            "draw_circle",
            order=1,
            region_id="main",
            points=[(0.2, 0.2), (0.6, 0.6)],
        )
    ]
    payload = {
        "scene_id": "scene-001",
        "layout": {
            "regions": [
                {
                    "region_id": "main",
                    "kind": "content",
                    "x": 0.02,
                    "y": 0.16,
                    "width": 0.96,
                    "height": 0.72,
                }
            ]
        },
        "drawing": {"actions": actions},
        "handwriting": {"cues": []},
        "highlights": {"cues": []},
        "continuity": {
            "mode": "fresh_board",
            "carry_over_action_ids": [],
            "clear_region_ids": [],
            "notes": [],
        },
    }
    report = _report(payload, planning_input, script_payload)
    assert report.is_valid
    assert "diagram.legacy_geometry_without_intent" in _codes(report)
    assert "layout.legacy_region_in_reserved_band" in _codes(report)


def _fraction_bar_payload(
    *,
    positions: tuple[float, ...] = (0.32, 0.44, 0.56, 0.68),
    boundary_count: int = 4,
    labels: bool = True,
) -> dict:
    bar_points = [(0.2, 0.25), (0.8, 0.6)]
    actions = [
        _action(
            "bar",
            "draw_rectangle",
            order=1,
            label="whole",
            points=bar_points,
        )
    ]
    object_ids = ["bar"]
    for index, x in enumerate(positions[:boundary_count], start=1):
        action_id = f"boundary-{index}"
        actions.append(
            _action(
                action_id,
                "draw_line",
                order=index + 1,
                segment_id="seg-2",
                points=[(x, 0.25), (x, 0.6)],
            )
        )
        object_ids.append(action_id)
    actions.append(
        _action(
            "label-fifths",
            "write_text",
            order=10,
            segment_id="seg-3",
            text="1/5",
        )
    )
    objects = [
        {"object_id": "bar", "role": "bar", "action_ids": ["bar"]},
        *[
            {
                "object_id": object_id,
                "role": "partition_boundary",
                "action_ids": [object_id],
            }
            for object_id in object_ids[1:]
        ],
    ]
    diagram = {
        "diagram_id": "fifths-bar",
        "diagram_type": "fraction_bar",
        "purpose": "Show one fifth of a whole bar.",
        "region_id": "diagram",
        "segment_id": "seg-1",
        "objects": objects,
        "partitions": [
            {
                "partition_id": "fifths",
                "container_object_id": "bar",
                "expected_count": 5,
                "boundary_object_ids": object_ids[1:],
                "equal": True,
            }
        ],
        "labels": (
            [
                {
                    "label_id": "fifths-label",
                    "text": "1/5",
                    "target_object_id": "bar",
                }
            ]
            if labels
            else []
        ),
        "highlights": [],
        "invariants": ["equal_partitions"],
    }
    return _base_payload(actions, diagrams=[diagram])


def test_fraction_bar_fifths_pass(planning_input, script_payload):
    report = _report(_fraction_bar_payload(), planning_input, script_payload)
    assert report.is_valid, [issue.code for issue in report.errors]


def test_fraction_bar_wrong_boundary_count_is_rejected(planning_input, script_payload):
    report = _report(
        _fraction_bar_payload(boundary_count=3),
        planning_input,
        script_payload,
    )
    assert "diagram.bar_boundary_count" in _codes(report)
    assert not report.is_valid


def test_fraction_bar_uneven_partitions_are_rejected(planning_input, script_payload):
    report = _report(
        _fraction_bar_payload(positions=(0.3, 0.35, 0.55, 0.75)),
        planning_input,
        script_payload,
    )
    assert "diagram.bar_unequal_partitions" in _codes(report)


def test_fraction_bar_requires_labels(planning_input, script_payload):
    report = _report(
        _fraction_bar_payload(labels=False),
        planning_input,
        script_payload,
    )
    assert "diagram.bar_missing_labels" in _codes(report)


def _flowchart_payload() -> dict:
    actions = [
        _action(
            "node-start",
            "draw_rectangle",
            order=1,
            label="Start",
            points=[(0.12, 0.22), (0.32, 0.38)],
        ),
        _action(
            "node-end",
            "draw_rectangle",
            order=2,
            label="End",
            points=[(0.68, 0.22), (0.88, 0.38)],
        ),
        _action(
            "edge-1",
            "draw_arrow",
            order=3,
            segment_id="seg-2",
            points=[(0.32, 0.3), (0.68, 0.3)],
        ),
    ]
    diagram = {
        "diagram_id": "simple-flow",
        "diagram_type": "flowchart",
        "purpose": "Show a two-step process.",
        "region_id": "diagram",
        "segment_id": "seg-2",
        "objects": [
            {"object_id": "start", "role": "node", "action_ids": ["node-start"]},
            {"object_id": "end", "role": "node", "action_ids": ["node-end"]},
            {"object_id": "edge", "role": "edge", "action_ids": ["edge-1"]},
        ],
        "relationships": [
            {
                "relationship_id": "start-to-end",
                "kind": "directed_edge",
                "source_object_id": "start",
                "target_object_id": "end",
                "via_object_id": "edge",
            }
        ],
        "labels": [
            {
                "label_id": "start-label",
                "text": "Start",
                "target_object_id": "start",
            },
            {
                "label_id": "end-label",
                "text": "End",
                "target_object_id": "end",
            },
        ],
        "invariants": ["connected_nodes"],
    }
    return _base_payload(actions, diagrams=[diagram])


def test_flowchart_with_directed_edge_passes(planning_input, script_payload):
    report = _report(_flowchart_payload(), planning_input, script_payload)
    assert report.is_valid, [issue.code for issue in report.errors]


def test_flowchart_missing_directed_edge_is_rejected(planning_input, script_payload):
    payload = _flowchart_payload()
    payload["diagrams"][0]["relationships"] = []
    report = _report(payload, planning_input, script_payload)
    assert "diagram.flowchart_directions" in _codes(report)


def _graph_payload() -> dict:
    actions = [
        _action(
            "x-axis",
            "draw_line",
            order=1,
            label="x",
            points=[(0.15, 0.62), (0.85, 0.62)],
        ),
        _action(
            "y-axis",
            "draw_line",
            order=2,
            label="y",
            points=[(0.25, 0.2), (0.25, 0.68)],
        ),
        _action(
            "point-a",
            "draw_circle",
            order=3,
            segment_id="seg-2",
            label="A",
            points=[(0.45, 0.35), (0.5, 0.4)],
        ),
    ]
    diagram = {
        "diagram_id": "simple-graph",
        "diagram_type": "coordinate_graph",
        "purpose": "Show one point on coordinate axes.",
        "region_id": "diagram",
        "segment_id": "seg-2",
        "objects": [
            {"object_id": "x", "role": "axis", "action_ids": ["x-axis"]},
            {"object_id": "y", "role": "axis", "action_ids": ["y-axis"]},
            {"object_id": "a", "role": "point", "action_ids": ["point-a"]},
        ],
        "labels": [
            {"label_id": "x-label", "text": "x", "target_object_id": "x"},
            {"label_id": "y-label", "text": "y", "target_object_id": "y"},
            {"label_id": "a-label", "text": "A", "target_object_id": "a"},
        ],
        "invariants": ["axis_labels"],
    }
    return _base_payload(actions, diagrams=[diagram])


def test_coordinate_graph_with_axes_and_labels_passes(planning_input, script_payload):
    report = _report(_graph_payload(), planning_input, script_payload)
    assert report.is_valid, [issue.code for issue in report.errors]


def test_coordinate_graph_requires_two_axes(planning_input, script_payload):
    payload = _graph_payload()
    payload["diagrams"][0]["objects"] = [
        item
        for item in payload["diagrams"][0]["objects"]
        if item["object_id"] != "y"
    ]
    payload["diagrams"][0]["labels"] = [
        item
        for item in payload["diagrams"][0]["labels"]
        if item["label_id"] != "y-label"
    ]
    report = _report(payload, planning_input, script_payload)
    assert "diagram.graph_axes" in _codes(report)


def _geometry_payload(*, perpendicular: bool = True) -> dict:
    actions = [
        _action(
            "horizontal",
            "draw_line",
            order=1,
            label="base",
            points=[(0.2, 0.45), (0.8, 0.45)],
        ),
        _action(
            "vertical",
            "draw_line",
            order=2,
            segment_id="seg-2",
            label="height",
            points=[(0.5, 0.2), (0.5, 0.7)]
            if perpendicular
            else [(0.2, 0.2), (0.8, 0.7)],
        ),
    ]
    diagram = {
        "diagram_id": "right-angle",
        "diagram_type": "geometry",
        "purpose": "Show a base and a perpendicular height.",
        "region_id": "diagram",
        "segment_id": "seg-2",
        "objects": [
            {"object_id": "base", "role": "line", "action_ids": ["horizontal"]},
            {"object_id": "height", "role": "line", "action_ids": ["vertical"]},
        ],
        "relationships": [
            {
                "relationship_id": "right-angle",
                "kind": "perpendicular",
                "source_object_id": "base",
                "target_object_id": "height",
            }
        ],
        "labels": [
            {"label_id": "base-label", "text": "base", "target_object_id": "base"},
            {"label_id": "height-label", "text": "height", "target_object_id": "height"},
        ],
    }
    return _base_payload(actions, diagrams=[diagram])


def test_geometry_perpendicular_relationship_passes(planning_input, script_payload):
    report = _report(_geometry_payload(), planning_input, script_payload)
    assert report.is_valid, [issue.code for issue in report.errors]


def test_geometry_false_perpendicular_relationship_is_rejected(
    planning_input, script_payload
):
    report = _report(
        _geometry_payload(perpendicular=False),
        planning_input,
        script_payload,
    )
    assert "diagram.objects_not_perpendicular" in _codes(report)


def _quality_layout() -> dict:
    return {"version": "1.1"}


def _fraction_two_fifths_payload(**overrides) -> dict:
    bar_points = [(0.2, 0.25), (0.8, 0.6)]
    actions = [
        _action("bar", "draw_rectangle", order=1, label="whole", points=bar_points),
        _action("b1", "draw_line", order=2, segment_id="seg-2", points=[(0.32, 0.25), (0.32, 0.6)]),
        _action("b2", "draw_line", order=3, segment_id="seg-2", points=[(0.44, 0.25), (0.44, 0.6)]),
        _action("b3", "draw_line", order=4, segment_id="seg-2", points=[(0.56, 0.25), (0.56, 0.6)]),
        _action("b4", "draw_line", order=5, segment_id="seg-2", points=[(0.68, 0.25), (0.68, 0.6)]),
        _action("s1", "draw_rectangle", order=6, segment_id="seg-2", points=[(0.2, 0.25), (0.32, 0.6)]),
        _action("s2", "draw_rectangle", order=7, segment_id="seg-2", points=[(0.32, 0.25), (0.44, 0.6)]),
        _action("label", "write_text", order=8, segment_id="seg-3", text="2/5"),
    ]
    objects = [
        {"object_id": "bar", "role": "bar", "action_ids": ["bar"]},
        *[
            {"object_id": f"b{i}", "role": "partition_boundary", "action_ids": [f"b{i}"]}
            for i in range(1, 5)
        ],
        {"object_id": "s1", "role": "segment", "action_ids": ["s1"]},
        {"object_id": "s2", "role": "segment", "action_ids": ["s2"]},
    ]
    diagram = {
        "diagram_id": "two-fifths",
        "diagram_type": "fraction_bar",
        "purpose": "Show two of five equal parts.",
        "region_id": "diagram",
        "segment_id": "seg-1",
        "objects": objects,
        "partitions": [
            {
                "partition_id": "fifths",
                "container_object_id": "bar",
                "expected_count": 5,
                "boundary_object_ids": ["b1", "b2", "b3", "b4"],
                "equal": True,
                "numerator": 2,
                "denominator": 5,
                "highlighted_segment_object_ids": ["s1", "s2"],
            }
        ],
        "labels": [
            {"label_id": "fraction", "text": "2/5", "target_object_id": "bar", "required": True}
        ],
        "highlights": [
            {"highlight_id": "h1", "target_object_id": "s1", "style": "marker"},
            {"highlight_id": "h2", "target_object_id": "s2", "style": "marker"},
        ],
        "invariants": ["equal_partitions"],
    }
    highlights = [
        {"highlight_id": "h1", "target_action_id": "s1", "segment_id": "seg-2", "style": "marker", "order": 1},
        {"highlight_id": "h2", "target_action_id": "s2", "segment_id": "seg-2", "style": "marker", "order": 2},
    ]
    payload = _base_payload(
        actions,
        diagrams=[diagram],
        highlights=highlights,
        layout_contract=_quality_layout(),
    )
    payload.update(overrides)
    return payload


def test_fraction_two_fifths_with_two_highlighted_segments_passes(planning_input, script_payload):
    report = _report(_fraction_two_fifths_payload(), planning_input, script_payload)
    assert report.is_valid, [issue.code for issue in report.errors]


def test_fraction_wrong_denominator_is_rejected(planning_input, script_payload):
    payload = _fraction_two_fifths_payload()
    payload["diagrams"][0]["partitions"][0]["denominator"] = 4
    report = _report(payload, planning_input, script_payload)
    assert "diagram.fraction_denominator_mismatch" in _codes(report)


def test_fraction_wrong_highlight_count_is_rejected(planning_input, script_payload):
    payload = _fraction_two_fifths_payload()
    payload["diagrams"][0]["partitions"][0]["highlighted_segment_object_ids"] = ["s1"]
    report = _report(payload, planning_input, script_payload)
    assert "diagram.fraction_highlight_count" in _codes(report)


def test_fraction_label_mismatch_is_rejected(planning_input, script_payload):
    payload = _fraction_two_fifths_payload()
    payload["diagrams"][0]["partitions"][0]["numerator"] = 1
    payload["diagrams"][0]["partitions"][0]["highlighted_segment_object_ids"] = ["s1"]
    report = _report(payload, planning_input, script_payload)
    assert "diagram.fraction_label_mismatch" in _codes(report)


def test_fraction_segment_overlap_is_rejected(planning_input, script_payload):
    payload = _fraction_two_fifths_payload()
    payload["drawing"]["actions"][6]["points"] = [
        {"x": 0.2, "y": 0.25},
        {"x": 0.32, "y": 0.6},
    ]
    report = _report(payload, planning_input, script_payload)
    assert "diagram.fraction_segment_overlap" in _codes(report)


def test_fraction_segment_without_runtime_cue_is_rejected(planning_input, script_payload):
    payload = _fraction_two_fifths_payload()
    payload["highlights"]["cues"] = payload["highlights"]["cues"][:1]
    report = _report(payload, planning_input, script_payload)
    assert "diagram.fraction_segment_highlight_missing" in _codes(report)


def _circle_with_construction_highlight(allow: bool = False, layout_version: str = "1.1") -> dict:
    diagram = _circle_diagram()
    diagram["highlights"] = [
        {
            "highlight_id": "diameter-highlight",
            "target_object_id": "horizontal",
            "style": "box",
            "target_role": "diameter",
            "purpose": "show a construction line",
            "allow_construction": allow,
        }
    ]
    highlights = [
        {
            "highlight_id": "hl-diameter",
            "target_action_id": "line-h",
            "segment_id": "seg-2",
            "style": "box",
            "order": 1,
        }
    ]
    return _base_payload(
        _circle_actions(),
        diagrams=[diagram],
        highlights=highlights,
        layout_contract={"version": layout_version},
    )


def test_construction_highlight_is_warning_on_legacy_policy(planning_input, script_payload):
    report = _report(_circle_with_construction_highlight(layout_version="1.0"), planning_input, script_payload)
    assert report.is_valid
    assert "diagram.construction_highlight" in _codes(report)


def test_construction_highlight_is_blocking_on_quality_policy(planning_input, script_payload):
    report = _report(_circle_with_construction_highlight(), planning_input, script_payload)
    assert not report.is_valid
    assert "diagram.construction_highlight" in _codes(report)


def test_construction_highlight_can_be_explicitly_allowed(planning_input, script_payload):
    report = _report(
        _circle_with_construction_highlight(allow=True),
        planning_input,
        script_payload,
    )
    assert report.is_valid, [issue.code for issue in report.errors]


def _circle_with_redundant_style(allow: bool = False) -> dict:
    diagram = _circle_diagram()
    diagram["highlights"] = [
        {
            "highlight_id": "circle-outline",
            "target_object_id": "whole",
            "style": "circle",
            "allow_redundant_style": allow,
        }
    ]
    highlights = [
        {
            "highlight_id": "hl-circle",
            "target_action_id": "circle",
            "segment_id": "seg-1",
            "style": "circle",
            "order": 1,
        }
    ]
    return _base_payload(
        _circle_actions(),
        diagrams=[diagram],
        highlights=highlights,
        layout_contract=_quality_layout(),
    )


def test_redundant_circle_highlight_is_blocking(planning_input, script_payload):
    report = _report(_circle_with_redundant_style(), planning_input, script_payload)
    assert "diagram.redundant_circle_highlight" in _codes(report)
    assert not report.is_valid


def test_redundant_circle_highlight_can_be_explicitly_allowed(planning_input, script_payload):
    report = _report(_circle_with_redundant_style(allow=True), planning_input, script_payload)
    assert report.is_valid


def test_circle_labels_are_blocking_on_quality_policy(planning_input, script_payload):
    diagram = _circle_diagram()
    diagram["labels"] = []
    payload = _base_payload(
        _circle_actions(),
        diagrams=[diagram],
        highlights=_circle_highlights(),
        layout_contract=_quality_layout(),
    )
    report = _report(payload, planning_input, script_payload)
    assert not report.is_valid
    assert "diagram.circle_missing_labels" in _codes(report)


def test_flowchart_start_terminal_and_dangling_edge_validation(planning_input, script_payload):
    payload = _flowchart_payload()
    payload["diagrams"][0]["start_object_id"] = "start"
    payload["diagrams"][0]["terminal_object_ids"] = ["end"]
    assert _report(payload, planning_input, script_payload).is_valid

    payload = _flowchart_payload()
    payload["diagrams"][0]["start_object_id"] = "start"
    payload["diagrams"][0]["terminal_object_ids"] = ["end"]
    payload["diagrams"][0]["relationships"] = []
    report = _report(payload, planning_input, script_payload)
    assert "diagram.dangling_edges" in _codes(report)
    assert "diagram.terminal_unreachable" in _codes(report)


def test_graph_point_coordinate_mismatch_is_rejected(planning_input, script_payload):
    payload = _graph_payload()
    payload["diagrams"][0]["objects"][2]["plot_x"] = 0.75
    payload["diagrams"][0]["objects"][2]["plot_y"] = 0.75
    report = _report(payload, planning_input, script_payload)
    assert "diagram.graph_point_coordinate_mismatch" in _codes(report)


def test_graph_axis_labels_invariant_requires_two_axis_labels(planning_input, script_payload):
    payload = _graph_payload()
    payload["diagrams"][0]["labels"] = [
        item for item in payload["diagrams"][0]["labels"] if item["label_id"] != "y-label"
    ]
    report = _report(payload, planning_input, script_payload)
    assert "diagram.graph_axis_labels" in _codes(report)


def test_duplicate_label_is_blocking_on_quality_policy(planning_input, script_payload):
    diagram = _circle_diagram()
    diagram["labels"].append(
        {
            "label_id": "duplicate-whole",
            "text": "whole",
            "target_object_id": "whole",
        }
    )
    payload = _base_payload(
        _circle_actions(),
        diagrams=[diagram],
        highlights=_circle_highlights(),
        layout_contract=_quality_layout(),
    )
    report = _report(payload, planning_input, script_payload)
    assert "diagram.duplicate_label" in _codes(report)
    assert not report.is_valid
