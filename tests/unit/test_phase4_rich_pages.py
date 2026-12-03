"""Policy 3.0.0 tests: one dominant concept page, rich drawings, rich panel."""

from __future__ import annotations

import copy

import pytest

from ai_video_generator.agents.orchestration.workflow_orchestrator import (
    WorkflowOrchestrator,
)
from ai_video_generator.agents.planning import PLANNING_OUTPUT_SCHEMA
from ai_video_generator.agents.scene_planning.errors import AgentOutputError
from ai_video_generator.agents.visual_design.schemas import (
    VISUAL_PLAN_OUTPUT_SCHEMA,
)
from ai_video_generator.agents.visual_design.validation import (
    validate_visual_plan,
)
from ai_video_generator.models.base import ContractError
from ai_video_generator.models.lesson_plan import SceneBrief
from ai_video_generator.models.scene import SceneScript
from ai_video_generator.models.visual_plan import VisualPlan
from ai_video_generator.models.visual_planning import (
    VisualPlanningInput,
    VisualPlanningResult,
)
from ai_video_generator.prompts import (
    MAX_CONTENT_REGIONS,
    PROJECT_POLICY_VERSION,
    policy_version_at_least,
)
from ai_video_generator.video.visual_qa import (
    _diagram_metrics,
    _layout_metrics,
    _panel_metrics,
)
from ai_video_generator.whiteboard.drawing_instructions import (
    DrawingActionType,
    DrawingSemanticRole,
)
from ai_video_generator.whiteboard.plan import WhiteboardPlan


def _script_payload() -> dict:
    return {
        "schema_version": "1.0",
        "scene_id": "scene-001",
        "language": "en",
        "segments": [
            {
                "segment_id": f"seg-{index}",
                "text": (
                    "The network receives an input, transforms it through a "
                    "hidden layer, and produces an output."
                ),
                "estimated_duration_seconds": 10.0,
                "key_point_ids": ["kp-1"],
            }
            for index in range(1, 5)
        ],
        "key_points": [
            {
                "key_point_id": "kp-1",
                "text": "Layers transform representations from input to output.",
                "source_ids": ["src-1"],
                "importance": "core",
            }
        ],
    }


def _region(region_id: str, kind: str, x: float, y: float, w: float, h: float):
    return {
        "region_id": region_id,
        "kind": kind,
        "x": x,
        "y": y,
        "width": w,
        "height": h,
        "label": region_id.replace("-", " ").title(),
    }


def _action(
    action_id: str,
    action_type: str,
    segment_id: str,
    order: int,
    points: list[tuple[float, float]],
    *,
    text: str | None = None,
    region_id: str = "main",
    rows: int | None = None,
    columns: int | None = None,
    role: str = "component",
):
    return {
        "action_id": action_id,
        "action_type": action_type,
        "segment_id": segment_id,
        "region_id": region_id,
        "order": order,
        "text": text,
        "points": [{"x": x, "y": y} for x, y in points],
        "rows": rows,
        "columns": columns,
        "semantic_role": role,
    }


def _rich_whiteboard_payload() -> dict:
    actions = []
    order = 1
    for segment_index in range(1, 5):
        segment_id = f"seg-{segment_index}"
        base_x = 0.08 + (segment_index - 1) * 0.21
        base_y = 0.18
        actions.append(
            _action(
                f"label-{segment_index}",
                "write_label",
                segment_id,
                order,
                [(base_x, base_y - 0.04)],
                text=f"Stage {segment_index}",
                role="label",
            )
        )
        order += 1
        actions.append(
            _action(
                f"dot-{segment_index}",
                "draw_dot",
                segment_id,
                order,
                [(base_x, base_y)],
                role="data",
            )
        )
        order += 1
        actions.append(
            _action(
                f"rect-{segment_index}",
                "draw_rectangle",
                segment_id,
                order,
                [(base_x + 0.02, base_y + 0.05), (base_x + 0.13, base_y + 0.16)],
                role="structure",
            )
        )
        order += 1
        actions.append(
            _action(
                f"grid-{segment_index}",
                "draw_grid",
                segment_id,
                order,
                [(base_x + 0.02, base_y + 0.18), (base_x + 0.14, base_y + 0.32)],
                rows=3,
                columns=4,
                role="data",
            )
        )
        order += 1
        actions.append(
            _action(
                f"arrow-{segment_index}",
                "draw_arrow",
                segment_id,
                order,
                [(base_x + 0.13, base_y + 0.10), (base_x + 0.19, base_y + 0.10)],
                role="flow",
            )
        )
        order += 1
        actions.append(
            _action(
                f"curve-{segment_index}",
                "draw_curve",
                segment_id,
                order,
                [
                    (base_x + 0.02, base_y + 0.46),
                    (base_x + 0.06, base_y + 0.40),
                    (base_x + 0.11, base_y + 0.44),
                    (base_x + 0.16, base_y + 0.36),
                ],
                role="data",
            )
        )
        order += 1
        actions.append(
            _action(
                f"axis-{segment_index}",
                "draw_axis",
                segment_id,
                order,
                [(base_x + 0.02, base_y + 0.52), (base_x + 0.17, base_y + 0.34)],
                role="structure",
            )
        )
        order += 1
        if segment_index <= 2:
            actions.append(
                _action(
                    f"strip-{segment_index}",
                    "write_text",
                    segment_id,
                    order,
                    [],
                    text=f"Key label {segment_index}",
                    region_id="strip",
                    role="label",
                )
            )
            order += 1
    return {
        "scene_id": "scene-001",
        "layout": {
            "regions": [
                _region("title", "title", 0.0, 0.0, 1.0, 0.07),
                _region("main", "diagram", 0.02, 0.10, 0.96, 0.62),
                _region("strip", "summary", 0.02, 0.76, 0.96, 0.14),
            ]
        },
        "drawing": {"actions": actions},
        "handwriting": {"cues": []},
        "highlights": {"cues": []},
        "continuity": {"mode": "fresh_board"},
    }


def _explanations(count: int = 4) -> list[dict]:
    return [
        {
            "explanation_id": f"exp-{index}",
            "segment_ids": [f"seg-{index}"],
            "title": "Layer transformation",
            "definition": (
                "A layer applies learned weights to the representation it "
                "receives."
            ),
            "how_it_works": [
                "Receive the input representation.",
                "Apply weights and a nonlinearity.",
                "Pass the transformed representation forward.",
            ],
            "key_terms": [
                "weights: learned connection strengths",
                "activation: nonlinear transformation",
            ],
            "relationship": "The output of one layer is the input to the next.",
            "formula": "h = f(Wx + b)",
            "example": "A hidden layer turns pixels into edge features.",
            "takeaway": "Each layer builds a more useful representation.",
            "why_it_matters": (
                "Composition of layers lets the network learn complex functions."
            ),
        }
        for index in range(1, count + 1)
    ]


def _visual_plan(count: int = 4) -> VisualPlan:
    return VisualPlan.from_dict(
        {
            "scene_id": "scene-001",
            "items": [
                {
                    "visual_id": "vis-main",
                    "purpose": "explain_concept",
                    "kind": "diagram",
                    "description": "One dominant neural-network data-flow diagram.",
                    "segment_ids": [f"seg-{index}" for index in range(1, count + 1)],
                }
            ],
            "explanations": _explanations(count),
        }
    )


def _scene(planning_input) -> SceneBrief:
    return SceneBrief(
        scene_id="scene-001",
        sequence=1,
        title="Layer transformations",
        objective="Explain one dominant data-flow illustration.",
        main_concept="How a layer transforms its input representation",
        visual_focus="One dominant neural-network layer diagram with data flow.",
        topics=("layers", "weights", "activation"),
        target_duration_seconds=60.0,
        source_excerpts=planning_input.scene.source_excerpts,
    )


def test_policy_3_is_runtime_and_requires_rich_page_contracts():
    assert PROJECT_POLICY_VERSION == "4.0.0"
    assert MAX_CONTENT_REGIONS == 3
    assert policy_version_at_least("3.0.0")
    assert policy_version_at_least("3.1.0")
    assert not policy_version_at_least("2.0.0")
    planning_props = PLANNING_OUTPUT_SCHEMA["properties"]["scenes"]["items"]
    assert {"main_concept", "visual_focus"} <= set(planning_props["required"])
    assert planning_props["properties"]["topics"]["maxItems"] == 6


def test_scene_brief_round_trips_main_concept_and_visual_focus(planning_input):
    scene = _scene(planning_input)
    restored = SceneBrief.from_dict(scene.to_dict())
    assert restored.main_concept == scene.main_concept
    assert restored.visual_focus == scene.visual_focus
    assert restored.topics == ("layers", "weights", "activation")


def test_rich_drawing_contract_accepts_new_primitives():
    payload = _rich_whiteboard_payload()
    plan = WhiteboardPlan.from_dict(payload)
    types = {action.action_type for action in plan.drawing.actions}
    assert DrawingActionType.WRITE_LABEL in types
    assert DrawingActionType.DRAW_DOT in types
    assert DrawingActionType.DRAW_GRID in types
    assert DrawingActionType.DRAW_CURVE in types
    assert DrawingActionType.DRAW_AXIS in types
    grid = next(
        action
        for action in plan.drawing.actions
        if action.action_type is DrawingActionType.DRAW_GRID
    )
    assert grid.rows == 3 and grid.columns == 4
    assert grid.semantic_role is DrawingSemanticRole.DATA


def test_rich_drawing_contract_rejects_invalid_label_and_grid():
    with pytest.raises(ContractError, match="anchor point"):
        WhiteboardPlan.from_dict(
            {
                **_rich_whiteboard_payload(),
                "drawing": {
                    "actions": [
                        {
                            "action_id": "label-bad",
                            "action_type": "write_label",
                            "segment_id": "seg-1",
                            "region_id": "main",
                            "order": 1,
                            "text": "Bad label",
                            "points": [],
                        }
                    ]
                },
            }
        )
    with pytest.raises(ContractError, match="action.rows"):
        WhiteboardPlan.from_dict(
            {
                **_rich_whiteboard_payload(),
                "drawing": {
                    "actions": [
                        {
                            "action_id": "grid-bad",
                            "action_type": "draw_grid",
                            "segment_id": "seg-1",
                            "region_id": "main",
                            "order": 1,
                            "rows": 0,
                            "columns": 3,
                            "points": [
                                {"x": 0.1, "y": 0.1},
                                {"x": 0.2, "y": 0.2},
                            ],
                        }
                    ]
                },
            }
        )


def test_explanation_panel_contract_and_schema_are_synchronized():
    plan = _visual_plan()
    assert len(plan.explanations) == 4
    assert plan.explanations[0].segment_ids == ("seg-1",)
    assert plan.explanations[0].formula == "h = f(Wx + b)"
    restored = VisualPlan.from_dict(plan.to_dict())
    assert restored == plan

    schema = VISUAL_PLAN_OUTPUT_SCHEMA
    assert "explanations" in schema["required"]
    card_schema = schema["properties"]["explanations"]["items"]
    assert card_schema["properties"]["segment_ids"]["maxItems"] == 3
    assert card_schema["properties"]["how_it_works"]["minItems"] == 2


def test_visual_validation_warns_when_panel_does_not_cover_all_segments(
    planning_input, script_payload
):
    script = SceneScript.from_dict(script_payload)
    plan = VisualPlan.from_dict(
        {
            "scene_id": "scene-001",
            "items": [
                {
                    "visual_id": "vis-main",
                    "purpose": "explain_concept",
                    "kind": "diagram",
                    "description": "One dominant diagram.",
                }
            ],
            "explanations": _explanations(1),
        }
    )
    report = validate_visual_plan(
        plan,
        VisualPlanningInput(planning_input=planning_input, script=script),
    )
    assert report.is_valid
    assert any(
        issue.code == "visual.explanation_coverage" for issue in report.warnings
    )


def test_orchestrator_accepts_one_dominant_rich_page(planning_input):
    script = SceneScript.from_dict(_script_payload())
    whiteboard = WhiteboardPlan.from_dict(_rich_whiteboard_payload())
    scene = _scene(planning_input)
    WorkflowOrchestrator._validate_whiteboard_quality(whiteboard, script, scene)
    metrics = _layout_metrics(whiteboard.to_dict())
    assert metrics["content_region_count"] == 2
    assert metrics["dominant_region_share"] > 0.5
    assert metrics["grid_2x2"] is False


def test_orchestrator_rejects_multi_card_and_generic_pages(planning_input):
    script = SceneScript.from_dict(_script_payload())
    scene = _scene(planning_input)

    multi_regions = [
        _region("title", "title", 0.0, 0.0, 1.0, 0.07),
        _region("a", "diagram", 0.02, 0.10, 0.45, 0.35),
        _region("b", "diagram", 0.51, 0.10, 0.45, 0.35),
        _region("c", "diagram", 0.02, 0.50, 0.45, 0.35),
        _region("d", "diagram", 0.51, 0.50, 0.45, 0.35),
    ]
    multi_actions = []
    order = 1
    for index, region in enumerate(multi_regions[1:], start=1):
        x = region["x"]
        y = region["y"]
        multi_actions.extend(
            [
                _action(
                    f"label-{index}",
                    "write_label",
                    f"seg-{index}",
                    order,
                    [(x + 0.06, y + 0.06)],
                    text=f"Concept {index}",
                    region_id=region["region_id"],
                    role="label",
                ),
                _action(
                    f"rect-{index}",
                    "draw_rectangle",
                    f"seg-{index}",
                    order + 1,
                    [(x + 0.02, y + 0.12), (x + 0.18, y + 0.24)],
                    region_id=region["region_id"],
                ),
                _action(
                    f"dot-{index}",
                    "draw_dot",
                    f"seg-{index}",
                    order + 2,
                    [(x + 0.08, y + 0.28)],
                    region_id=region["region_id"],
                ),
            ]
        )
        order += 3
    multi = {
        "scene_id": "scene-001",
        "layout": {"regions": multi_regions},
        "drawing": {"actions": multi_actions},
        "handwriting": {"cues": []},
        "highlights": {"cues": []},
        "continuity": {"mode": "fresh_board"},
    }
    multi_plan = WhiteboardPlan.from_dict(multi)
    with pytest.raises(AgentOutputError, match="at most 3"):
        WorkflowOrchestrator._validate_whiteboard_quality(
            multi_plan, script, scene
        )

    generic = copy.deepcopy(_rich_whiteboard_payload())
    generic_actions = []
    for action in generic["drawing"]["actions"]:
        if action["action_type"] in {"write_label", "write_text"}:
            generic_actions.append(action)
        elif action["action_type"] == "draw_dot":
            generic_actions.append(
                {
                    **action,
                    "action_type": "draw_rectangle",
                    "points": [
                        {"x": 0.1, "y": 0.1},
                        {"x": 0.16, "y": 0.16},
                    ],
                }
            )
        elif action["action_type"] in {"draw_curve", "draw_grid", "draw_axis"}:
            generic_actions.append(
                {
                    **action,
                    "action_type": "draw_arrow",
                    "points": [
                        {"x": 0.1, "y": 0.1},
                        {"x": 0.2, "y": 0.1},
                    ],
                }
            )
        else:
            generic_actions.append(action)
    generic["drawing"]["actions"] = generic_actions
    generic_plan = WhiteboardPlan.from_dict(generic)
    with pytest.raises(AgentOutputError, match="rich primitive|distinct drawing"):
        WorkflowOrchestrator._validate_whiteboard_quality(
            generic_plan, script, scene
        )


def test_orchestrator_requires_panel_coverage(planning_input):
    script = SceneScript.from_dict(_script_payload())
    scene = _scene(planning_input)
    complete = VisualPlanningResult(scene_id="scene-001", plan=_visual_plan())
    WorkflowOrchestrator._validate_visual_quality(complete, script, scene)

    incomplete = VisualPlanningResult(
        scene_id="scene-001",
        plan=VisualPlan.from_dict(
            {
                "scene_id": "scene-001",
                "items": [
                    {
                        "visual_id": "vis-main",
                        "purpose": "explain_concept",
                        "kind": "diagram",
                        "description": "One dominant diagram.",
                    }
                ],
                "explanations": _explanations(1),
            }
        ),
    )
    with pytest.raises(AgentOutputError, match="without a Key Idea"):
        WorkflowOrchestrator._validate_visual_quality(
            incomplete, script, scene
        )


def test_phase4_qa_metrics_detect_layout_and_panel_issues():
    scene = {
        "audioSegments": [
            {"segmentId": "seg-1"},
            {"segmentId": "seg-2"},
        ],
        "explanations": _explanations(1),
        "actions": [
            {"actionType": "write_label", "segmentId": "seg-1"},
            {"actionType": "draw_rectangle", "segmentId": "seg-1"},
        ],
        "layout": {
            "regions": [
                _region("title", "title", 0.0, 0.0, 1.0, 0.07),
                _region("a", "diagram", 0.02, 0.10, 0.45, 0.35),
                _region("b", "diagram", 0.51, 0.10, 0.45, 0.35),
                _region("c", "diagram", 0.02, 0.50, 0.45, 0.35),
                _region("d", "diagram", 0.51, 0.50, 0.45, 0.35),
            ]
        },
    }
    layout = _layout_metrics(scene)
    panel = _panel_metrics(scene)
    diagram = _diagram_metrics(scene)
    assert layout["grid_2x2"] is True
    assert layout["content_region_count"] == 4
    assert panel["covers_all_segments"] is False
    assert panel["missing_segment_ids"] == ["seg-2"]
    assert diagram["anchored_label_count"] == 1
    assert diagram["rich_primitive_count"] == 0
