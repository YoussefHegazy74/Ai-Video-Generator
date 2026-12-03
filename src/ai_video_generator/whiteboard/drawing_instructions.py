"""Whiteboard drawing-action contract.

Responsibility: define ordered, typed drawing primitives (writing, equations,
arrows, shapes, paths, erasing) anchored to narration segments.
Workflow: produced by the Whiteboard Director Agent, refined by handwriting and
highlighting plans, then mapped to renderer instructions by scene packaging.
Inputs: action identifiers, action types, narration segment IDs, board region
IDs, normalized points, text, and optional styling.
Outputs: validated ``DrawingPlan`` and ``DrawingAction`` objects.
Interacts with: ``whiteboard.board_layout``, ``whiteboard.handwriting_plan``,
``whiteboard.highlighting``, ``whiteboard.plan``, and validation.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from ..models.base import (
    ContractError,
    ContractModel,
    ensure_sequence,
    optional_number,
    optional_text,
    require_enum,
    require_id,
    require_int,
    require_keys,
    require_number,
    require_strictly_increasing,
    require_text,
    require_unique,
)

_WRITE_ACTION_TYPES = frozenset({"write_text", "write_equation"})
_TEXT_ACTION_TYPES = _WRITE_ACTION_TYPES | {"write_label"}

# Shared with the provider-facing JSON Schema and the renderer contract.
MAX_ACTION_POINTS = 20
MAX_DRAWING_ACTIONS = 80
MAX_NON_WRITE_TEXT_LENGTH = 300
MAX_WRITE_TEXT_LENGTH = 2_000
MAX_LABEL_TEXT_LENGTH = 600
MAX_GRID_DIVISIONS = 20

_ONE_POINT_ACTION_TYPES = frozenset({"write_label", "draw_dot"})
_TWO_POINT_ACTION_TYPES = frozenset(
    {
        "draw_line",
        "draw_arrow",
        "draw_rectangle",
        "draw_circle",
        "draw_grid",
        "draw_axis",
    }
)
_MULTI_POINT_ACTION_TYPES = frozenset({"draw_path", "draw_curve", "erase"})
_POLYGON_ACTION_TYPES = frozenset({"draw_polygon"})


class DrawingSemanticRole(str, Enum):
    """Semantic purpose of a drawing action, used for color and QA."""

    STRUCTURE = "structure"
    COMPONENT = "component"
    FLOW = "flow"
    DATA = "data"
    EQUATION = "equation"
    LABEL = "label"
    EMPHASIS = "emphasis"
    ANNOTATION = "annotation"


class DrawingActionType(str, Enum):
    """Supported whiteboard drawing primitives.

    ``write_text`` and ``write_equation`` are unanchored text actions used for a
    short bottom strip. ``write_label`` is an anchored annotation placed next to
    the component it explains. The drawing primitives include curves, axes,
    grids, polygons, and dots so diagrams can represent real technical
    structures rather than generic boxes.
    """

    WRITE_TEXT = "write_text"
    WRITE_EQUATION = "write_equation"
    WRITE_LABEL = "write_label"
    DRAW_LINE = "draw_line"
    DRAW_ARROW = "draw_arrow"
    DRAW_RECTANGLE = "draw_rectangle"
    DRAW_CIRCLE = "draw_circle"
    DRAW_PATH = "draw_path"
    DRAW_CURVE = "draw_curve"
    DRAW_POLYGON = "draw_polygon"
    DRAW_GRID = "draw_grid"
    DRAW_AXIS = "draw_axis"
    DRAW_DOT = "draw_dot"
    ERASE = "erase"


@dataclass(frozen=True, slots=True)
class Point(ContractModel):
    """A normalized point on the whiteboard canvas."""

    x: float
    y: float

    def __post_init__(self) -> None:
        require_number(self.x, "point.x", min_value=0.0, max_value=1.0)
        require_number(self.y, "point.y", min_value=0.0, max_value=1.0)

    @classmethod
    def from_dict(cls, data: Any) -> "Point":
        mapping = require_keys(
            data,
            allowed={"x", "y"},
            required={"x", "y"},
            field="point",
        )
        return cls(
            x=require_number(mapping["x"], "point.x", min_value=0.0, max_value=1.0),
            y=require_number(mapping["y"], "point.y", min_value=0.0, max_value=1.0),
        )


@dataclass(frozen=True, slots=True)
class DrawingAction(ContractModel):
    """One ordered drawing step aligned to the narration.

    ``segment_id`` is the synchronization anchor. Absolute timestamps are
    intentionally absent because narration audio timing is resolved downstream.
    """

    action_id: str
    action_type: DrawingActionType
    segment_id: str
    region_id: str
    order: int
    text: str | None = None
    points: tuple[Point, ...] = ()
    color: str | None = None
    stroke_width: float | None = None
    duration_seconds: float | None = None
    label: str | None = None
    rows: int | None = None
    columns: int | None = None
    semantic_role: DrawingSemanticRole | None = None

    def __post_init__(self) -> None:
        require_id(self.action_id, "action.action_id")
        if not isinstance(self.action_type, DrawingActionType):
            object.__setattr__(
                self,
                "action_type",
                require_enum(self.action_type, DrawingActionType, "action.action_type"),
            )
        if self.semantic_role is not None and not isinstance(
            self.semantic_role, DrawingSemanticRole
        ):
            object.__setattr__(
                self,
                "semantic_role",
                require_enum(
                    self.semantic_role,
                    DrawingSemanticRole,
                    "action.semantic_role",
                ),
            )
        require_id(self.segment_id, "action.segment_id")
        require_id(self.region_id, "action.region_id")
        require_int(self.order, "action.order", min_value=1)

        points = ensure_sequence(self.points, "action.points")
        if not all(isinstance(point, Point) for point in points):
            raise ContractError("action.points must contain Point objects")
        object.__setattr__(self, "points", tuple(points))
        if len(self.points) > MAX_ACTION_POINTS:
            raise ContractError(
                f"action.points must contain at most {MAX_ACTION_POINTS} points"
            )

        action_type = self.action_type.value
        if self.action_type in {
            DrawingActionType.WRITE_TEXT,
            DrawingActionType.WRITE_EQUATION,
        }:
            require_text(self.text, "action.text", max_length=MAX_WRITE_TEXT_LENGTH)
            if self.points:
                raise ContractError("write actions must not define points")
        elif self.action_type is DrawingActionType.WRITE_LABEL:
            require_text(self.text, "action.text", max_length=MAX_LABEL_TEXT_LENGTH)
            if len(self.points) != 1:
                raise ContractError(
                    f"action '{self.action_id}' requires exactly 1 anchor point for "
                    "write_label"
                )
        else:
            optional_text(self.text, "action.text", max_length=MAX_NON_WRITE_TEXT_LENGTH)
            if action_type in _ONE_POINT_ACTION_TYPES and len(self.points) != 1:
                raise ContractError(
                    f"action '{self.action_id}' requires exactly 1 point for "
                    f"{action_type}"
                )
            if action_type in _TWO_POINT_ACTION_TYPES and len(self.points) != 2:
                raise ContractError(
                    f"action '{self.action_id}' requires exactly 2 points for "
                    f"{action_type}"
                )
            if action_type in _MULTI_POINT_ACTION_TYPES and len(self.points) < 2:
                raise ContractError(
                    f"action '{self.action_id}' requires at least 2 points for "
                    f"{action_type}"
                )
            if action_type in _POLYGON_ACTION_TYPES and len(self.points) < 3:
                raise ContractError(
                    f"action '{self.action_id}' requires at least 3 points for "
                    f"{action_type}"
                )

        optional_text(self.color, "action.color", max_length=32)
        optional_number(
            self.stroke_width, "action.stroke_width", min_value=0.5, max_value=20.0
        )
        optional_number(
            self.duration_seconds,
            "action.duration_seconds",
            min_value=0.1,
            max_value=600.0,
        )
        optional_text(self.label, "action.label", max_length=200)
        if self.rows is not None:
            require_int(
                self.rows,
                "action.rows",
                min_value=1,
                max_value=MAX_GRID_DIVISIONS,
            )
        if self.columns is not None:
            require_int(
                self.columns,
                "action.columns",
                min_value=1,
                max_value=MAX_GRID_DIVISIONS,
            )

    @classmethod
    def from_dict(cls, data: Any) -> "DrawingAction":
        mapping = require_keys(
            data,
            allowed={
                "action_id",
                "action_type",
                "segment_id",
                "region_id",
                "order",
                "text",
                "points",
                "color",
                "stroke_width",
                "duration_seconds",
                "label",
                "rows",
                "columns",
                "semantic_role",
            },
            required={
                "action_id",
                "action_type",
                "segment_id",
                "region_id",
                "order",
            },
            field="action",
        )
        point_items = ensure_sequence(mapping.get("points", []), "action.points")
        action_type = require_enum(
            mapping["action_type"], DrawingActionType, "action.action_type"
        )
        text_max_length = (
            MAX_WRITE_TEXT_LENGTH
            if action_type.value in _WRITE_ACTION_TYPES
            else MAX_LABEL_TEXT_LENGTH
            if action_type is DrawingActionType.WRITE_LABEL
            else MAX_NON_WRITE_TEXT_LENGTH
        )
        return cls(
            action_id=require_id(mapping["action_id"], "action.action_id"),
            action_type=action_type,
            segment_id=require_id(mapping["segment_id"], "action.segment_id"),
            region_id=require_id(mapping["region_id"], "action.region_id"),
            order=require_int(mapping["order"], "action.order", min_value=1),
            text=optional_text(
                mapping.get("text"),
                "action.text",
                max_length=text_max_length,
            ),
            points=tuple(Point.from_dict(item) for item in point_items),
            color=optional_text(mapping.get("color"), "action.color", max_length=32),
            stroke_width=optional_number(
                mapping.get("stroke_width"),
                "action.stroke_width",
                min_value=0.5,
                max_value=20.0,
            ),
            duration_seconds=optional_number(
                mapping.get("duration_seconds"),
                "action.duration_seconds",
                min_value=0.1,
                max_value=600.0,
            ),
            label=optional_text(mapping.get("label"), "action.label", max_length=200),
            rows=(
                None
                if mapping.get("rows") is None
                else require_int(
                    mapping["rows"],
                    "action.rows",
                    min_value=1,
                    max_value=MAX_GRID_DIVISIONS,
                )
            ),
            columns=(
                None
                if mapping.get("columns") is None
                else require_int(
                    mapping["columns"],
                    "action.columns",
                    min_value=1,
                    max_value=MAX_GRID_DIVISIONS,
                )
            ),
            semantic_role=(
                None
                if mapping.get("semantic_role") is None
                else require_enum(
                    mapping["semantic_role"],
                    DrawingSemanticRole,
                    "action.semantic_role",
                )
            ),
        )


@dataclass(frozen=True, slots=True)
class DrawingPlan(ContractModel):
    """Ordered set of drawing actions for one scene."""

    actions: tuple[DrawingAction, ...]

    def __post_init__(self) -> None:
        actions = ensure_sequence(self.actions, "drawing.actions")
        if not actions:
            raise ContractError("drawing.actions must contain at least one action")
        if len(actions) > MAX_DRAWING_ACTIONS:
            raise ContractError(
                f"drawing.actions must contain at most {MAX_DRAWING_ACTIONS} actions"
            )
        if not all(isinstance(action, DrawingAction) for action in actions):
            raise ContractError("drawing.actions must contain DrawingAction objects")
        object.__setattr__(self, "actions", tuple(actions))
        require_unique(
            [action.action_id for action in self.actions],
            "drawing.actions.action_id",
        )
        require_unique(
            [action.order for action in self.actions], "drawing.actions.order"
        )
        require_strictly_increasing(
            [action.order for action in self.actions], "drawing.actions.order"
        )

    @property
    def action_ids(self) -> tuple[str, ...]:
        return tuple(action.action_id for action in self.actions)

    @property
    def write_action_ids(self) -> tuple[str, ...]:
        return tuple(
            action.action_id
            for action in self.actions
            if action.action_type.value in _WRITE_ACTION_TYPES
        )

    @property
    def label_action_ids(self) -> tuple[str, ...]:
        return tuple(
            action.action_id
            for action in self.actions
            if action.action_type is DrawingActionType.WRITE_LABEL
        )

    def action_by_id(self, action_id: str) -> DrawingAction:
        for action in self.actions:
            if action.action_id == action_id:
                return action
        raise ContractError(f"drawing plan does not contain action_id '{action_id}'")

    @classmethod
    def from_dict(cls, data: Any) -> "DrawingPlan":
        mapping = require_keys(
            data,
            allowed={"actions"},
            required={"actions"},
            field="drawing",
        )
        action_items = ensure_sequence(mapping["actions"], "drawing.actions")
        return cls(
            actions=tuple(DrawingAction.from_dict(item) for item in action_items)
        )


__all__ = [
    "DrawingAction",
    "DrawingActionType",
    "DrawingPlan",
    "DrawingSemanticRole",
    "MAX_ACTION_POINTS",
    "MAX_DRAWING_ACTIONS",
    "MAX_GRID_DIVISIONS",
    "MAX_LABEL_TEXT_LENGTH",
    "MAX_NON_WRITE_TEXT_LENGTH",
    "MAX_WRITE_TEXT_LENGTH",
    "Point",
]
