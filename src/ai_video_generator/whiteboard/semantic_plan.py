"""Compact semantic whiteboard plan and deterministic compiler.

The model describes *what* to teach: ordered steps, formulas, semantic diagram
types, values, labels, points, and highlights. This module derives safe board
regions, drawing primitives, diagram intents, handwriting cues, and renderer
metadata deterministically. Legacy low-level ``WhiteboardPlan`` payloads remain
supported by the existing contract.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal, Mapping

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..models.base import ContractError
from ..models.scene import SceneScript
from ..models.scene import ScenePlanningInput
from .plan import WhiteboardPlan

SEMANTIC_WHITEBOARD_SCHEMA_VERSION = "2.0"


class SemanticDiagramType(str, Enum):
    FRACTION_BAR = "fraction_bar"
    RECTANGLE = "rectangle"
    CIRCLE = "circle"
    COORDINATE_GRAPH = "coordinate_graph"
    NUMBER_LINE = "number_line"
    EQUATION_STEPS = "equation_steps"
    FLOWCHART = "flowchart"


class SemanticWhiteboardError(ValueError):
    pass


class SemanticStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step_id: str = Field(min_length=1, max_length=64)
    segment_id: str = Field(min_length=1, max_length=128)
    text: str | None = Field(default=None, max_length=300)
    expression: str | None = Field(default=None, max_length=300)
    diagram_id: str | None = Field(default=None, max_length=64)
    highlight: bool = False
    emphasis: bool = False

    @model_validator(mode="after")
    def _has_content(self) -> "SemanticStep":
        if not (self.text or self.expression or self.diagram_id):
            raise ValueError("semantic step must contain text, expression, or diagram_id")
        return self


class SemanticDiagram(BaseModel):
    model_config = ConfigDict(extra="forbid")

    diagram_id: str = Field(min_length=1, max_length=64)
    diagram_type: SemanticDiagramType
    purpose: str = Field(default="", max_length=500)
    segment_id: str = Field(min_length=1, max_length=128)
    labels: list[str] = Field(default_factory=list, max_length=20)
    data: dict[str, Any] = Field(default_factory=dict)


class SemanticWhiteboardPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["2.0"] = "2.0"
    scene_id: str = Field(min_length=1, max_length=64)
    objective: str = Field(default="", max_length=2_000)
    key_point: str = Field(default="", max_length=2_000)
    steps: list[SemanticStep] = Field(min_length=1, max_length=40)
    diagrams: list[SemanticDiagram] = Field(default_factory=list, max_length=4)

    @model_validator(mode="after")
    def _references(self) -> "SemanticWhiteboardPlan":
        step_ids = [step.step_id for step in self.steps]
        if len(step_ids) != len(set(step_ids)):
            raise ValueError("semantic step IDs must be unique")
        diagram_ids = [diagram.diagram_id for diagram in self.diagrams]
        if len(diagram_ids) != len(set(diagram_ids)):
            raise ValueError("semantic diagram IDs must be unique")
        for step in self.steps:
            if step.diagram_id and step.diagram_id not in set(diagram_ids):
                raise ValueError(
                    f"step {step.step_id!r} references unknown diagram {step.diagram_id!r}"
                )
        return self


def semantic_whiteboard_schema() -> dict[str, Any]:
    """Return a compact provider-facing schema without low-level geometry."""
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "SemanticWhiteboardPlan",
        "type": "object",
        "additionalProperties": False,
        "required": ["schema_version", "scene_id", "steps"],
        "properties": {
            "schema_version": {"type": "string", "enum": ["2.0"]},
            "scene_id": {"type": "string", "minLength": 1, "maxLength": 64},
            "objective": {"type": "string", "maxLength": 2000},
            "key_point": {"type": "string", "maxLength": 2000},
            "steps": {
                "type": "array",
                "minItems": 1,
                "maxItems": 40,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["step_id", "segment_id"],
                    "properties": {
                        "step_id": {"type": "string", "maxLength": 64},
                        "segment_id": {"type": "string", "maxLength": 128},
                        "text": {"type": "string", "maxLength": 300},
                        "expression": {"type": "string", "maxLength": 300},
                        "diagram_id": {"type": "string", "maxLength": 64},
                        "highlight": {"type": "boolean"},
                        "emphasis": {"type": "boolean"},
                    },
                },
            },
            "diagrams": {
                "type": "array",
                "maxItems": 4,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["diagram_id", "diagram_type", "segment_id"],
                    "properties": {
                        "diagram_id": {"type": "string", "maxLength": 64},
                        "diagram_type": {
                            "type": "string",
                            "enum": [item.value for item in SemanticDiagramType],
                        },
                        "purpose": {"type": "string", "maxLength": 500},
                        "segment_id": {"type": "string", "maxLength": 128},
                        "labels": {
                            "type": "array",
                            "maxItems": 20,
                            "items": {"type": "string", "maxLength": 200},
                        },
                        "data": {"type": "object"},
                    },
                },
            },
        },
    }


def _ids(prefix: str, index: int) -> str:
    return f"{prefix}{index}"


def _region(kind: str, region_id: str, x: float, y: float, width: float, height: float) -> dict[str, Any]:
    return {
        "region_id": region_id,
        "kind": kind,
        "x": x,
        "y": y,
        "width": width,
        "height": height,
        "label": None,
    }


def _action(
    action_id: str,
    action_type: str,
    order: int,
    segment_id: str,
    *,
    region_id: str = "content",
    text: str | None = None,
    points: list[tuple[float, float]] | None = None,
    label: str | None = None,
    color: str = "black",
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "action_id": action_id,
        "action_type": action_type,
        "segment_id": segment_id,
        "region_id": region_id,
        "order": order,
        "text": text,
        "points": [
            {"x": round(float(x), 6), "y": round(float(y), 6)}
            for x, y in (points or [])
        ],
        "label": label,
        "duration_seconds": None,
        "stroke_width": 2 if points else None,
        "color": color,
    }
    return result


def _diagram_action_ids(prefix: str, count: int) -> list[str]:
    return [f"{prefix}{index}" for index in range(1, count + 1)]


def _compile_fraction_bar(
    diagram: SemanticDiagram,
    *,
    segment_id: str,
    start_order: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    data = diagram.data
    partitions = int(data.get("partitions", 5))
    selected = int(data.get("selected_partitions", 1))
    if partitions < 2 or partitions > 20:
        raise SemanticWhiteboardError("fraction_bar.partitions must be between 2 and 20")
    if selected < 0 or selected > partitions:
        raise SemanticWhiteboardError(
            "fraction_bar.selected_partitions must be between 0 and partitions"
        )
    labels = list(diagram.labels)
    if not labels:
        labels = [f"{selected}/{partitions}"]
    x0, y0, x1, y1 = 0.2, 0.28, 0.8, 0.56
    actions: list[dict[str, Any]] = []
    objects: list[dict[str, Any]] = []
    bar_id = _ids("bar", 1)
    actions.append(
        _action(
            bar_id,
            "draw_rectangle",
            start_order,
            segment_id,
            region_id="diagram",
            points=[(x0, y0), (x1, y1)],
            label="whole",
        )
    )
    objects.append({"object_id": bar_id, "role": "bar", "action_ids": [bar_id]})
    boundaries: list[str] = []
    for index in range(1, partitions):
        action_id = _ids("boundary", index)
        x = x0 + (x1 - x0) * index / partitions
        actions.append(
            _action(
                action_id,
                "draw_line",
                start_order + len(actions),
                segment_id,
                region_id="diagram",
                points=[(x, y0), (x, y1)],
            )
        )
        boundaries.append(action_id)
        objects.append(
            {
                "object_id": action_id,
                "role": "partition_boundary",
                "action_ids": [action_id],
            }
        )
    segments: list[str] = []
    for index in range(partitions):
        action_id = _ids("segment", index + 1)
        left = x0 + (x1 - x0) * index / partitions
        right = x0 + (x1 - x0) * (index + 1) / partitions
        actions.append(
            _action(
                action_id,
                "draw_rectangle",
                start_order + len(actions),
                segment_id,
                region_id="diagram",
                points=[(left, y0), (right, y1)],
            )
        )
        segments.append(action_id)
        objects.append(
            {"object_id": action_id, "role": "segment", "action_ids": [action_id]}
        )
    label_target = segments[0] if segments else bar_id
    labels_payload = []
    for index, label in enumerate(labels, start=1):
        action_id = _ids("label", index)
        actions.append(
            _action(
                action_id,
                "write_text",
                start_order + len(actions),
                segment_id,
                region_id="diagram",
                text=label,
            )
        )
        labels_payload.append(
            {
                "label_id": action_id,
                "text": label,
                "target_object_id": label_target,
                "position": "below",
                "required": True,
                "purpose": "fraction label",
            }
        )
    intent = {
        "diagram_id": diagram.diagram_id,
        "diagram_type": "fraction_bar",
        "purpose": diagram.purpose or "Show equal parts of a whole.",
        "region_id": "diagram",
        "segment_id": segment_id,
        "objects": objects,
        "partitions": [
            {
                "partition_id": "partition-1",
                "container_object_id": bar_id,
                "expected_count": partitions,
                "boundary_object_ids": boundaries,
                "equal": True,
                "numerator": selected,
                "denominator": partitions,
                "highlighted_segment_object_ids": segments[:selected],
            }
        ],
        "labels": labels_payload,
        "highlights": [
            {
                "highlight_id": f"highlight-{index}",
                "target_object_id": segment,
                "style": "marker",
                "instructional": True,
            }
            for index, segment in enumerate(segments[:selected], start=1)
        ],
        "invariants": ["equal_partitions"],
    }
    return actions, [intent], start_order + len(actions)


def _compile_rectangle(
    diagram: SemanticDiagram, *, segment_id: str, start_order: int
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    data = diagram.data
    width = float(data.get("width", 6))
    height = float(data.get("height", 4))
    if width <= 0 or height <= 0:
        raise SemanticWhiteboardError("rectangle dimensions must be positive")
    x0, y0, x1, y1 = 0.22, 0.26, 0.72, 0.58
    actions = [
        _action(
            "rect1",
            "draw_rectangle",
            start_order,
            diagram.segment_id,
            region_id="diagram",
            points=[(x0, y0), (x1, y1)],
            label=f"{width:g} by {height:g}",
        )
    ]
    labels = list(diagram.labels) or [f"{width:g}", f"{height:g}"]
    label_payload = []
    for index, label in enumerate(labels[:4], start=1):
        action_id = f"label{index}"
        actions.append(
            _action(
                action_id,
                "write_text",
                start_order + len(actions),
                diagram.segment_id,
                region_id="diagram",
                text=label,
            )
        )
        label_payload.append(
            {
                "label_id": action_id,
                "text": label,
                "target_object_id": "rect1",
                "position": "inside",
                "required": True,
            }
        )
    intent = {
        "diagram_id": diagram.diagram_id,
        "diagram_type": "geometry",
        "purpose": diagram.purpose or "Show a rectangle.",
        "region_id": "diagram",
        "segment_id": diagram.segment_id,
        "objects": [{"object_id": "rect1", "role": "rectangle", "action_ids": ["rect1"]}],
        "labels": label_payload,
        "invariants": [],
    }
    return actions, [intent], start_order + len(actions)


def _compile_circle(
    diagram: SemanticDiagram, *, segment_id: str, start_order: int
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    actions = [
        _action(
            "circle1",
            "draw_circle",
            start_order,
            diagram.segment_id,
            region_id="diagram",
            points=[(0.34, 0.28), (0.66, 0.54)],
            label="circle",
        )
    ]
    labels = list(diagram.labels) or ["circle"]
    label_payload = []
    for index, label in enumerate(labels[:4], start=1):
        action_id = f"label{index}"
        actions.append(
            _action(
                action_id,
                "write_text",
                start_order + len(actions),
                diagram.segment_id,
                region_id="diagram",
                text=label,
            )
        )
        label_payload.append(
            {
                "label_id": action_id,
                "text": label,
                "target_object_id": "circle1",
                "position": "below",
                "required": True,
            }
        )
    intent = {
        "diagram_id": diagram.diagram_id,
        "diagram_type": "geometry",
        "purpose": diagram.purpose or "Show a circle.",
        "region_id": "diagram",
        "segment_id": diagram.segment_id,
        "objects": [{"object_id": "circle1", "role": "circle", "action_ids": ["circle1"]}],
        "labels": label_payload,
        "invariants": [],
    }
    return actions, [intent], start_order + len(actions)


def _compile_graph(
    diagram: SemanticDiagram, *, segment_id: str, start_order: int
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    data = diagram.data
    x_min = float(data.get("x_min", 0))
    x_max = float(data.get("x_max", 10))
    y_min = float(data.get("y_min", 0))
    y_max = float(data.get("y_max", 10))
    if not (x_max > x_min and y_max > y_min):
        raise SemanticWhiteboardError("coordinate graph bounds must increase")
    points = data.get("points") or []
    if not isinstance(points, list):
        raise SemanticWhiteboardError("coordinate_graph.points must be a list")
    graph_left, graph_right = 0.22, 0.82
    graph_top, graph_bottom = 0.28, 0.56
    actions = [
        _action("x-axis", "draw_line", start_order, diagram.segment_id, region_id="diagram", points=[(graph_left, graph_bottom), (graph_right, graph_bottom)], label="x"),
        _action("y-axis", "draw_line", start_order + 1, diagram.segment_id, region_id="diagram", points=[(graph_left, graph_bottom), (graph_left, graph_top)], label="y"),
    ]
    objects = [
        {"object_id": "x-axis", "role": "axis", "action_ids": ["x-axis"]},
        {"object_id": "y-axis", "role": "axis", "action_ids": ["y-axis"]},
    ]
    labels_payload = [
        {"label_id": "x-label", "text": "x", "target_object_id": "x-axis", "position": "right"},
        {"label_id": "y-label", "text": "y", "target_object_id": "y-axis", "position": "above"},
    ]
    for index, point in enumerate(points, start=1):
        if not isinstance(point, Mapping):
            raise SemanticWhiteboardError("each coordinate point must be an object")
        x_value = float(point.get("x"))
        y_value = float(point.get("y"))
        if not (x_min <= x_value <= x_max and y_min <= y_value <= y_max):
            raise SemanticWhiteboardError(
                f"point ({x_value:g}, {y_value:g}) lies outside graph bounds"
            )
        px = graph_left + (x_value - x_min) / (x_max - x_min) * (graph_right - graph_left)
        py = graph_bottom - (y_value - y_min) / (y_max - y_min) * (graph_bottom - graph_top)
        action_id = f"point{index}"
        actions.append(
            _action(
                action_id,
                "draw_circle",
                start_order + len(actions),
                diagram.segment_id,
                region_id="diagram",
                points=[(px - 0.008, py - 0.008), (px + 0.008, py + 0.008)],
                label=str(point.get("label") or f"({x_value:g},{y_value:g})"),
            )
        )
        objects.append(
            {
                "object_id": action_id,
                "role": "point",
                "action_ids": [action_id],
                "plot_x": round(px, 6),
                "plot_y": round(py, 6),
            }
        )
        label_text = str(point.get("label") or f"({x_value:g},{y_value:g})")
        label_id = f"point-label{index}"
        labels_payload.append(
            {"label_id": label_id, "text": label_text, "target_object_id": action_id, "position": "above"}
        )
    intent = {
        "diagram_id": diagram.diagram_id,
        "diagram_type": "coordinate_graph",
        "purpose": diagram.purpose or "Plot coordinate points.",
        "region_id": "diagram",
        "segment_id": diagram.segment_id,
        "objects": objects,
        "labels": labels_payload,
        "invariants": ["axis_labels"],
    }
    return actions, [intent], start_order + len(actions)


def _compile_number_line(
    diagram: SemanticDiagram, *, segment_id: str, start_order: int
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    data = diagram.data
    minimum = float(data.get("min", 0))
    maximum = float(data.get("max", 10))
    if maximum <= minimum:
        raise SemanticWhiteboardError("number_line bounds must increase")
    left, right = 0.22, 0.82
    y = 0.44
    actions = [
        _action("line1", "draw_line", start_order, diagram.segment_id, region_id="diagram", points=[(left, y), (right, y)], label="number line")
    ]
    labels_payload = []
    ticks = int(data.get("ticks", 5))
    for index in range(ticks + 1):
        x = left + (right - left) * index / ticks
        actions.append(
            _action(
                f"tick{index}",
                "draw_line",
                start_order + len(actions),
                diagram.segment_id,
                region_id="diagram",
                points=[(x, y - 0.02), (x, y + 0.02)],
            )
        )
        value = minimum + (maximum - minimum) * index / ticks
        label = f"{value:g}"
        action_id = f"tick-label{index}"
        actions.append(
            _action(action_id, "write_text", start_order + len(actions), diagram.segment_id, region_id="diagram", text=label)
        )
        labels_payload.append({"label_id": action_id, "text": label, "target_object_id": "line1", "position": "below"})
    intent = {
        "diagram_id": diagram.diagram_id,
        "diagram_type": "number_line",
        "purpose": diagram.purpose or "Mark values on a number line.",
        "region_id": "diagram",
        "segment_id": diagram.segment_id,
        "objects": [{"object_id": "line1", "role": "line", "action_ids": ["line1"]}],
        "labels": labels_payload,
    }
    return actions, [intent], start_order + len(actions)


def _compile_flowchart(
    diagram: SemanticDiagram, *, segment_id: str, start_order: int
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    data = diagram.data
    nodes = data.get("nodes") or []
    edges = data.get("edges") or []
    if not isinstance(nodes, list) or not nodes:
        raise SemanticWhiteboardError("flowchart.nodes must not be empty")
    actions: list[dict[str, Any]] = []
    objects: list[dict[str, Any]] = []
    labels: list[dict[str, Any]] = []
    node_ids: dict[str, str] = {}
    for index, node in enumerate(nodes, start=1):
        if not isinstance(node, Mapping) or not node.get("node_id"):
            raise SemanticWhiteboardError("flowchart nodes require node_id")
        node_id = str(node["node_id"])
        action_id = f"node{index}"
        node_ids[node_id] = action_id
        y = 0.27 + (index - 1) * 0.14
        actions.append(
            _action(
                action_id,
                "draw_rectangle",
                start_order + len(actions),
                diagram.segment_id,
                region_id="diagram",
                points=[(0.2, y), (0.5, y + 0.1)],
                label=str(node.get("text") or node_id),
            )
        )
        objects.append({"object_id": action_id, "role": "node", "action_ids": [action_id]})
        labels.append(
            {
                "label_id": f"label{index}",
                "text": str(node.get("text") or node_id),
                "target_object_id": action_id,
                "position": "inside",
                "required": True,
            }
        )
    relationships = []
    for index, edge in enumerate(edges, start=1):
        if not isinstance(edge, Mapping):
            continue
        source = node_ids.get(str(edge.get("from")))
        target = node_ids.get(str(edge.get("to")))
        if not source or not target:
            raise SemanticWhiteboardError("flowchart edge references unknown node")
        action_id = f"edge{index}"
        actions.append(
            _action(
                action_id,
                "draw_arrow",
                start_order + len(actions),
                diagram.segment_id,
                region_id="diagram",
                points=[(0.35, 0.32 + (list(node_ids).index(str(edge.get("from"))) * 0.14)), (0.35, 0.32 + (list(node_ids).index(str(edge.get("to"))) * 0.14))],
            )
        )
        objects.append({"object_id": action_id, "role": "edge", "action_ids": [action_id]})
        relationships.append(
            {
                "relationship_id": f"relationship{index}",
                "kind": "directed_edge",
                "source_object_id": source,
                "target_object_id": target,
                "via_object_id": action_id,
            }
        )
    intent = {
        "diagram_id": diagram.diagram_id,
        "diagram_type": "flowchart",
        "purpose": diagram.purpose or "Show a process.",
        "region_id": "diagram",
        "segment_id": diagram.segment_id,
        "objects": objects,
        "labels": labels,
        "relationships": relationships,
        "invariants": ["connected_nodes"],
    }
    return actions, [intent], start_order + len(actions)


def compile_semantic_whiteboard(
    semantic: SemanticWhiteboardPlan,
    *,
    script: SceneScript,
    planning_input: ScenePlanningInput,
) -> WhiteboardPlan:
    """Compile semantic steps and diagrams into the existing runtime contract."""
    if semantic.scene_id != script.scene_id:
        raise SemanticWhiteboardError("semantic scene_id does not match the script")
    segment_ids = {segment.segment_id for segment in script.segments}
    for step in semantic.steps:
        if step.segment_id not in segment_ids:
            raise SemanticWhiteboardError(
                f"semantic step references unknown segment {step.segment_id!r}"
            )
    if semantic.diagrams:
        regions = [
            _region("title", "title", 0.05, 0.02, 0.9, 0.1),
            _region("content", "content", 0.05, 0.16, 0.9, 0.07),
            _region("diagram", "diagram", 0.15, 0.25, 0.7, 0.33),
            _region("summary", "summary", 0.05, 0.72, 0.9, 0.1),
        ]
    else:
        regions = [
            _region("title", "title", 0.05, 0.02, 0.9, 0.1),
            _region("content", "content", 0.05, 0.16, 0.9, 0.5),
        ]
    layout = {"regions": regions}
    actions: list[dict[str, Any]] = []
    diagrams: list[dict[str, Any]] = []
    handwriting: list[dict[str, Any]] = []
    highlights: list[dict[str, Any]] = []
    diagram_by_id = {item.diagram_id: item for item in semantic.diagrams}
    order = 1
    emitted_diagrams: set[str] = set()
    for step in semantic.steps:
        action_id = f"step{order}"
        if step.text or step.expression:
            action_type = "write_equation" if step.expression else "write_text"
            text = step.expression or step.text or ""
            actions.append(
                _action(
                    action_id,
                    action_type,
                    order,
                    step.segment_id,
                    region_id="content" if not step.diagram_id else "summary",
                    text=text,
                )
            )
            handwriting.append(
                {
                    "cue_id": f"hw{order}",
                    "action_id": action_id,
                    "mode": "equation" if step.expression else "handwrite",
                    "order": order,
                    "reveal_duration_seconds": 0.8,
                }
            )
            if step.highlight:
                highlights.append(
                    {
                        "highlight_id": f"hl{order}",
                        "target_action_id": action_id,
                        "segment_id": step.segment_id,
                        "style": "marker",
                        "order": order,
                        "color": "yellow",
                        "duration_seconds": 0.6,
                    }
                )
            order += 1
        if step.diagram_id and step.diagram_id not in emitted_diagrams:
            diagram = diagram_by_id[step.diagram_id]
            if diagram.diagram_type is SemanticDiagramType.EQUATION_STEPS:
                steps = diagram.data.get("steps") or []
                if not isinstance(steps, list) or not steps:
                    raise SemanticWhiteboardError("equation_steps requires steps")
                for value in steps:
                    equation_action = _action(
                        f"eq{order}",
                        "write_equation",
                        order,
                        diagram.segment_id,
                        region_id="diagram",
                        text=str(value),
                    )
                    actions.append(equation_action)
                    handwriting.append(
                        {
                            "cue_id": f"hw{order}",
                            "action_id": equation_action["action_id"],
                            "mode": "equation",
                            "order": order,
                            "reveal_duration_seconds": 0.8,
                        }
                    )
                    order += 1
            else:
                compiler = {
                    SemanticDiagramType.FRACTION_BAR: _compile_fraction_bar,
                    SemanticDiagramType.RECTANGLE: _compile_rectangle,
                    SemanticDiagramType.CIRCLE: _compile_circle,
                    SemanticDiagramType.COORDINATE_GRAPH: _compile_graph,
                    SemanticDiagramType.NUMBER_LINE: _compile_number_line,
                    SemanticDiagramType.FLOWCHART: _compile_flowchart,
                }.get(diagram.diagram_type)
                if compiler is None:
                    raise SemanticWhiteboardError(
                        f"unsupported semantic diagram type {diagram.diagram_type.value!r}"
                    )
                new_actions, new_diagrams, order = compiler(
                    diagram, segment_id=diagram.segment_id, start_order=order
                )
                actions.extend(new_actions)
                diagrams.extend(new_diagrams)
                emitted_diagrams.add(step.diagram_id)
    if not actions:
        raise SemanticWhiteboardError("semantic plan produced no drawing actions")
    # If a diagram exists but no step explicitly references it, compile it in
    # scene order rather than silently dropping it.
    for diagram in semantic.diagrams:
        if diagram.diagram_id in emitted_diagrams:
            continue
        compiler = {
            SemanticDiagramType.FRACTION_BAR: _compile_fraction_bar,
            SemanticDiagramType.RECTANGLE: _compile_rectangle,
            SemanticDiagramType.CIRCLE: _compile_circle,
            SemanticDiagramType.COORDINATE_GRAPH: _compile_graph,
            SemanticDiagramType.NUMBER_LINE: _compile_number_line,
            SemanticDiagramType.FLOWCHART: _compile_flowchart,
        }.get(diagram.diagram_type)
        if compiler is None:
            raise SemanticWhiteboardError(
                f"unsupported semantic diagram type {diagram.diagram_type.value!r}"
            )
        new_actions, new_diagrams, order = compiler(
            diagram, segment_id=diagram.segment_id, start_order=order
        )
        actions.extend(new_actions)
        diagrams.extend(new_diagrams)
    # Materialize diagram highlight declarations as runtime cues so the same
    # semantic intent is checked end to end.
    highlight_index = len(highlights) + 1
    for intent in diagrams:
        objects_by_id = {
            str(item.get("object_id")): item
            for item in intent.get("objects") or []
            if isinstance(item, dict)
        }
        for declaration in intent.get("highlights") or []:
            if not isinstance(declaration, dict):
                continue
            target_id = str(declaration.get("target_object_id") or "")
            target = objects_by_id.get(target_id)
            if not target:
                continue
            for action_id in target.get("action_ids") or []:
                highlights.append(
                    {
                        "highlight_id": _ids("diagram-highlight", highlight_index),
                        "target_action_id": str(action_id),
                        "segment_id": intent.get("segment_id"),
                        "style": declaration.get("style") or "marker",
                        "order": highlight_index,
                        "color": "yellow",
                        "duration_seconds": 0.6,
                    }
                )
                highlight_index += 1

    payload = {
        "scene_id": semantic.scene_id,
        "layout": layout,
        "layout_contract": {"version": "1.1"},
        "drawing": {"actions": actions},
        "handwriting": {"cues": handwriting},
        "highlights": {"cues": highlights},
        "continuity": {
            "mode": "fresh_board",
            "carry_over_action_ids": [],
            "clear_region_ids": [],
            "notes": [],
        },
        "diagrams": diagrams,
        "presentation_notes": [
            semantic.objective or planning_input.scene.objective,
            "Compiled from semantic whiteboard plan 2.0.",
        ],
    }
    try:
        return WhiteboardPlan.from_dict(payload)
    except ContractError as exc:
        raise SemanticWhiteboardError(str(exc)) from exc


__all__ = [
    "SEMANTIC_WHITEBOARD_SCHEMA_VERSION",
    "SemanticDiagram",
    "SemanticDiagramType",
    "SemanticStep",
    "SemanticWhiteboardError",
    "SemanticWhiteboardPlan",
    "compile_semantic_whiteboard",
    "semantic_whiteboard_schema",
]
