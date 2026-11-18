"""Backward-compatible semantic intent metadata for whiteboard diagrams.

Responsibility: let the Whiteboard Director declare what a diagram represents,
which drawing actions implement each object, how objects relate, and which
partitions/labels/highlights are required.
Workflow: emitted optionally by the Whiteboard Director, then checked
deterministically against the actual drawing actions before rendering.
Inputs: diagram type, action references, relationships, partitions, labels,
highlights, and selected mathematical invariants.
Outputs: validated ``DiagramIntent`` values carried by ``WhiteboardPlan``.
Interacts with: ``whiteboard.plan``, semantic validation, the runtime adapter,
and the provider-facing whiteboard schema.

The contract is intentionally small and composable. It is optional so legacy
plans remain valid; new plans that opt into ``LayoutContract`` and include
geometry must declare semantic diagrams.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from ..models.base import (
    ContractError,
    ContractModel,
    ensure_sequence,
    require_enum,
    require_id,
    require_id_tuple,
    require_int,
    require_keys,
    require_number,
    require_text,
    require_unique,
)
from .highlighting import HighlightStyle

MAX_DIAGRAM_INTENTS = 4
MAX_DIAGRAM_OBJECTS = 40
MAX_OBJECT_ACTIONS = 20
MAX_DIAGRAM_RELATIONSHIPS = 60
MAX_DIAGRAM_PARTITIONS = 12
MAX_PARTITION_BOUNDARIES = 20
MAX_DIAGRAM_LABELS = 20
MAX_DIAGRAM_HIGHLIGHTS = 20
MAX_DIAGRAM_INVARIANTS = 10


class DiagramType(str, Enum):
    CIRCLE_PARTITION = "circle_partition"
    FRACTION_BAR = "fraction_bar"
    NUMBER_LINE = "number_line"
    FLOWCHART = "flowchart"
    COORDINATE_GRAPH = "coordinate_graph"
    GEOMETRY = "geometry"


class DiagramObjectRole(str, Enum):
    CIRCLE = "circle"
    RECTANGLE = "rectangle"
    BAR = "bar"
    LINE = "line"
    DIAMETER = "diameter"
    PARTITION_BOUNDARY = "partition_boundary"
    NODE = "node"
    EDGE = "edge"
    AXIS = "axis"
    POINT = "point"
    CURVE = "curve"
    SHAPE = "shape"
    SEGMENT = "segment"


class DiagramRelationshipKind(str, Enum):
    CONNECTS = "connects"
    DIRECTED_EDGE = "directed_edge"
    PERPENDICULAR = "perpendicular"
    PARALLEL = "parallel"
    SHARED_ENDPOINT = "shared_endpoint"
    CONTAINS = "contains"
    PARTITIONED_BY = "partitioned_by"
    AXIS = "axis"


class DiagramLabelPosition(str, Enum):
    ABOVE = "above"
    BELOW = "below"
    LEFT = "left"
    RIGHT = "right"
    INSIDE = "inside"


class DiagramInvariant(str, Enum):
    EQUAL_PARTITIONS = "equal_partitions"
    ENDPOINTS_ON_BOUNDARY = "endpoints_on_boundary"
    PERPENDICULAR_DIAMETERS = "perpendicular_diameters"
    SHARED_CENTER = "shared_center"
    CONNECTED_NODES = "connected_nodes"
    AXIS_LABELS = "axis_labels"
    CLOSED_SHAPE = "closed_shape"


@dataclass(frozen=True, slots=True)
class DiagramObject(ContractModel):
    object_id: str
    role: DiagramObjectRole
    action_ids: tuple[str, ...]
    plot_x: float | None = None
    plot_y: float | None = None

    def __post_init__(self) -> None:
        require_id(self.object_id, "diagram_object.object_id")
        if not isinstance(self.role, DiagramObjectRole):
            object.__setattr__(
                self,
                "role",
                require_enum(self.role, DiagramObjectRole, "diagram_object.role"),
            )
        actions = require_id_tuple(
            self.action_ids,
            "diagram_object.action_ids",
            min_items=1,
            max_items=MAX_OBJECT_ACTIONS,
        )
        require_unique(actions, "diagram_object.action_ids")
        object.__setattr__(self, "action_ids", actions)
        if (self.plot_x is None) != (self.plot_y is None):
            raise ContractError(
                "diagram_object.plot_x and plot_y must be provided together"
            )
        if self.plot_x is not None:
            require_number(
                self.plot_x, "diagram_object.plot_x", min_value=0.0, max_value=1.0
            )
            require_number(
                self.plot_y, "diagram_object.plot_y", min_value=0.0, max_value=1.0
            )

    @classmethod
    def from_dict(cls, data: Any) -> "DiagramObject":
        mapping = require_keys(
            data,
            allowed={
                "object_id",
                "role",
                "action_ids",
                "plot_x",
                "plot_y",
            },
            required={"object_id", "role", "action_ids"},
            field="diagram_object",
        )
        actions = ensure_sequence(
            mapping["action_ids"], "diagram_object.action_ids"
        )
        return cls(
            object_id=require_id(mapping["object_id"], "diagram_object.object_id"),
            role=require_enum(
                mapping["role"], DiagramObjectRole, "diagram_object.role"
            ),
            action_ids=require_id_tuple(
                actions,
                "diagram_object.action_ids",
                min_items=1,
                max_items=MAX_OBJECT_ACTIONS,
            ),
            plot_x=(
                require_number(
                    mapping["plot_x"],
                    "diagram_object.plot_x",
                    min_value=0.0,
                    max_value=1.0,
                )
                if mapping.get("plot_x") is not None
                else None
            ),
            plot_y=(
                require_number(
                    mapping["plot_y"],
                    "diagram_object.plot_y",
                    min_value=0.0,
                    max_value=1.0,
                )
                if mapping.get("plot_y") is not None
                else None
            ),
        )


@dataclass(frozen=True, slots=True)
class DiagramRelationship(ContractModel):
    relationship_id: str
    kind: DiagramRelationshipKind
    source_object_id: str
    target_object_id: str
    via_object_id: str | None = None

    def __post_init__(self) -> None:
        require_id(self.relationship_id, "diagram_relationship.relationship_id")
        if not isinstance(self.kind, DiagramRelationshipKind):
            object.__setattr__(
                self,
                "kind",
                require_enum(
                    self.kind,
                    DiagramRelationshipKind,
                    "diagram_relationship.kind",
                ),
            )
        require_id(
            self.source_object_id, "diagram_relationship.source_object_id"
        )
        require_id(
            self.target_object_id, "diagram_relationship.target_object_id"
        )
        if self.via_object_id is not None:
            require_id(self.via_object_id, "diagram_relationship.via_object_id")
        if (
            self.source_object_id == self.target_object_id
            and self.kind is not DiagramRelationshipKind.SHARED_ENDPOINT
        ):
            raise ContractError(
                "diagram_relationship source and target objects must differ"
            )

    @classmethod
    def from_dict(cls, data: Any) -> "DiagramRelationship":
        mapping = require_keys(
            data,
            allowed={
                "relationship_id",
                "kind",
                "source_object_id",
                "target_object_id",
                "via_object_id",
            },
            required={
                "relationship_id",
                "kind",
                "source_object_id",
                "target_object_id",
            },
            field="diagram_relationship",
        )
        return cls(
            relationship_id=require_id(
                mapping["relationship_id"],
                "diagram_relationship.relationship_id",
            ),
            kind=require_enum(
                mapping["kind"],
                DiagramRelationshipKind,
                "diagram_relationship.kind",
            ),
            source_object_id=require_id(
                mapping["source_object_id"],
                "diagram_relationship.source_object_id",
            ),
            target_object_id=require_id(
                mapping["target_object_id"],
                "diagram_relationship.target_object_id",
            ),
            via_object_id=(
                require_id(
                    mapping["via_object_id"],
                    "diagram_relationship.via_object_id",
                )
                if mapping.get("via_object_id") is not None
                else None
            ),
        )


@dataclass(frozen=True, slots=True)
class DiagramPartition(ContractModel):
    partition_id: str
    container_object_id: str
    expected_count: int
    boundary_object_ids: tuple[str, ...]
    equal: bool = True
    numerator: int | None = None
    denominator: int | None = None
    highlighted_segment_object_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        require_id(self.partition_id, "diagram_partition.partition_id")
        require_id(
            self.container_object_id, "diagram_partition.container_object_id"
        )
        require_int(
            self.expected_count,
            "diagram_partition.expected_count",
            min_value=2,
            max_value=100,
        )
        boundaries = require_id_tuple(
            self.boundary_object_ids,
            "diagram_partition.boundary_object_ids",
            min_items=1,
            max_items=MAX_PARTITION_BOUNDARIES,
        )
        require_unique(
            boundaries, "diagram_partition.boundary_object_ids"
        )
        object.__setattr__(self, "boundary_object_ids", boundaries)
        if not isinstance(self.equal, bool):
            raise ContractError("diagram_partition.equal must be a boolean")
        if self.numerator is not None:
            require_int(
                self.numerator,
                "diagram_partition.numerator",
                min_value=0,
                max_value=100,
            )
        if self.denominator is not None:
            require_int(
                self.denominator,
                "diagram_partition.denominator",
                min_value=1,
                max_value=100,
            )
        segments = require_id_tuple(
            self.highlighted_segment_object_ids,
            "diagram_partition.highlighted_segment_object_ids",
            max_items=MAX_PARTITION_BOUNDARIES,
        )
        require_unique(
            segments, "diagram_partition.highlighted_segment_object_ids"
        )
        object.__setattr__(
            self, "highlighted_segment_object_ids", segments
        )

    @classmethod
    def from_dict(cls, data: Any) -> "DiagramPartition":
        mapping = require_keys(
            data,
            allowed={
                "partition_id",
                "container_object_id",
                "expected_count",
                "boundary_object_ids",
                "equal",
                "numerator",
                "denominator",
                "highlighted_segment_object_ids",
            },
            required={
                "partition_id",
                "container_object_id",
                "expected_count",
                "boundary_object_ids",
            },
            field="diagram_partition",
        )
        boundaries = ensure_sequence(
            mapping["boundary_object_ids"],
            "diagram_partition.boundary_object_ids",
        )
        equal = mapping.get("equal", True)
        if not isinstance(equal, bool):
            raise ContractError("diagram_partition.equal must be a boolean")
        return cls(
            partition_id=require_id(
                mapping["partition_id"], "diagram_partition.partition_id"
            ),
            container_object_id=require_id(
                mapping["container_object_id"],
                "diagram_partition.container_object_id",
            ),
            expected_count=require_int(
                mapping["expected_count"],
                "diagram_partition.expected_count",
                min_value=2,
                max_value=100,
            ),
            boundary_object_ids=require_id_tuple(
                boundaries,
                "diagram_partition.boundary_object_ids",
                min_items=1,
                max_items=MAX_PARTITION_BOUNDARIES,
            ),
            equal=equal,
            numerator=(
                require_int(
                    mapping["numerator"],
                    "diagram_partition.numerator",
                    min_value=0,
                    max_value=100,
                )
                if mapping.get("numerator") is not None
                else None
            ),
            denominator=(
                require_int(
                    mapping["denominator"],
                    "diagram_partition.denominator",
                    min_value=1,
                    max_value=100,
                )
                if mapping.get("denominator") is not None
                else None
            ),
            highlighted_segment_object_ids=require_id_tuple(
                ensure_sequence(
                    mapping.get("highlighted_segment_object_ids", []),
                    "diagram_partition.highlighted_segment_object_ids",
                ),
                "diagram_partition.highlighted_segment_object_ids",
                max_items=MAX_PARTITION_BOUNDARIES,
            ),
        )


@dataclass(frozen=True, slots=True)
class DiagramLabel(ContractModel):
    label_id: str
    text: str
    target_object_id: str
    position: DiagramLabelPosition = DiagramLabelPosition.ABOVE
    required: bool = True
    priority: int = 50
    purpose: str = ""

    def __post_init__(self) -> None:
        require_id(self.label_id, "diagram_label.label_id")
        require_text(self.text, "diagram_label.text", max_length=300)
        require_id(
            self.target_object_id, "diagram_label.target_object_id"
        )
        if not isinstance(self.position, DiagramLabelPosition):
            object.__setattr__(
                self,
                "position",
                require_enum(
                    self.position,
                    DiagramLabelPosition,
                    "diagram_label.position",
                ),
            )
        if not isinstance(self.required, bool):
            raise ContractError("diagram_label.required must be a boolean")
        require_int(
            self.priority, "diagram_label.priority", min_value=0, max_value=100
        )
        require_text(
            self.purpose,
            "diagram_label.purpose",
            max_length=200,
            allow_empty=True,
        )

    @classmethod
    def from_dict(cls, data: Any) -> "DiagramLabel":
        mapping = require_keys(
            data,
            allowed={
                "label_id",
                "text",
                "target_object_id",
                "position",
                "required",
                "priority",
                "purpose",
            },
            required={"label_id", "text", "target_object_id"},
            field="diagram_label",
        )
        required = mapping.get("required", True)
        if not isinstance(required, bool):
            raise ContractError("diagram_label.required must be a boolean")
        return cls(
            label_id=require_id(mapping["label_id"], "diagram_label.label_id"),
            text=require_text(
                mapping["text"], "diagram_label.text", max_length=300
            ),
            target_object_id=require_id(
                mapping["target_object_id"],
                "diagram_label.target_object_id",
            ),
            position=require_enum(
                mapping.get("position", DiagramLabelPosition.ABOVE.value),
                DiagramLabelPosition,
                "diagram_label.position",
            ),
            required=required,
            priority=require_int(
                mapping.get("priority", 50),
                "diagram_label.priority",
                min_value=0,
                max_value=100,
            ),
            purpose=require_text(
                mapping.get("purpose", ""),
                "diagram_label.purpose",
                max_length=200,
                allow_empty=True,
            ),
        )


@dataclass(frozen=True, slots=True)
class DiagramHighlight(ContractModel):
    highlight_id: str
    target_object_id: str
    style: HighlightStyle | None = None
    target_role: DiagramObjectRole | None = None
    purpose: str = ""
    instructional: bool = True
    allow_construction: bool = False
    allow_redundant_style: bool = False
    priority: int = 50

    def __post_init__(self) -> None:
        require_id(self.highlight_id, "diagram_highlight.highlight_id")
        require_id(
            self.target_object_id, "diagram_highlight.target_object_id"
        )
        if self.style is not None and not isinstance(self.style, HighlightStyle):
            object.__setattr__(
                self,
                "style",
                require_enum(
                    self.style, HighlightStyle, "diagram_highlight.style"
                ),
            )
        if self.target_role is not None and not isinstance(
            self.target_role, DiagramObjectRole
        ):
            object.__setattr__(
                self,
                "target_role",
                require_enum(
                    self.target_role,
                    DiagramObjectRole,
                    "diagram_highlight.target_role",
                ),
            )
        require_text(
            self.purpose,
            "diagram_highlight.purpose",
            max_length=200,
            allow_empty=True,
        )
        for field_name, value in (
            ("instructional", self.instructional),
            ("allow_construction", self.allow_construction),
            ("allow_redundant_style", self.allow_redundant_style),
        ):
            if not isinstance(value, bool):
                raise ContractError(
                    f"diagram_highlight.{field_name} must be a boolean"
                )
        require_int(
            self.priority,
            "diagram_highlight.priority",
            min_value=0,
            max_value=100,
        )

    @classmethod
    def from_dict(cls, data: Any) -> "DiagramHighlight":
        mapping = require_keys(
            data,
            allowed={
                "highlight_id",
                "target_object_id",
                "style",
                "target_role",
                "purpose",
                "instructional",
                "allow_construction",
                "allow_redundant_style",
                "priority",
            },
            required={"highlight_id", "target_object_id"},
            field="diagram_highlight",
        )
        for field_name in (
            "instructional",
            "allow_construction",
            "allow_redundant_style",
        ):
            if not isinstance(mapping.get(field_name, True), bool):
                raise ContractError(
                    f"diagram_highlight.{field_name} must be a boolean"
                )
        return cls(
            highlight_id=require_id(
                mapping["highlight_id"], "diagram_highlight.highlight_id"
            ),
            target_object_id=require_id(
                mapping["target_object_id"],
                "diagram_highlight.target_object_id",
            ),
            style=(
                require_enum(
                    mapping["style"], HighlightStyle, "diagram_highlight.style"
                )
                if mapping.get("style") is not None
                else None
            ),
            target_role=(
                require_enum(
                    mapping["target_role"],
                    DiagramObjectRole,
                    "diagram_highlight.target_role",
                )
                if mapping.get("target_role") is not None
                else None
            ),
            purpose=require_text(
                mapping.get("purpose", ""),
                "diagram_highlight.purpose",
                max_length=200,
                allow_empty=True,
            ),
            instructional=mapping.get("instructional", True),
            allow_construction=mapping.get("allow_construction", False),
            allow_redundant_style=mapping.get("allow_redundant_style", False),
            priority=require_int(
                mapping.get("priority", 50),
                "diagram_highlight.priority",
                min_value=0,
                max_value=100,
            ),
        )


@dataclass(frozen=True, slots=True)
class DiagramIntent(ContractModel):
    diagram_id: str
    diagram_type: DiagramType
    purpose: str
    region_id: str
    segment_id: str
    objects: tuple[DiagramObject, ...]
    relationships: tuple[DiagramRelationship, ...] = ()
    partitions: tuple[DiagramPartition, ...] = ()
    labels: tuple[DiagramLabel, ...] = ()
    highlights: tuple[DiagramHighlight, ...] = ()
    invariants: tuple[DiagramInvariant, ...] = ()
    source_concept: str = ""
    start_object_id: str | None = None
    terminal_object_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        require_id(self.diagram_id, "diagram.diagram_id")
        if not isinstance(self.diagram_type, DiagramType):
            object.__setattr__(
                self,
                "diagram_type",
                require_enum(
                    self.diagram_type, DiagramType, "diagram.diagram_type"
                ),
            )
        require_text(self.purpose, "diagram.purpose", max_length=500)
        require_id(self.region_id, "diagram.region_id")
        require_id(self.segment_id, "diagram.segment_id")
        require_text(
            self.source_concept,
            "diagram.source_concept",
            max_length=300,
            allow_empty=True,
        )
        if self.start_object_id is not None:
            require_id(self.start_object_id, "diagram.start_object_id")
        terminals = require_id_tuple(
            self.terminal_object_ids,
            "diagram.terminal_object_ids",
            max_items=10,
        )
        require_unique(terminals, "diagram.terminal_object_ids")
        object.__setattr__(self, "terminal_object_ids", terminals)

        objects = ensure_sequence(self.objects, "diagram.objects")
        if not objects:
            raise ContractError("diagram.objects must contain at least one object")
        if len(objects) > MAX_DIAGRAM_OBJECTS:
            raise ContractError(
                f"diagram.objects must contain at most {MAX_DIAGRAM_OBJECTS} objects"
            )
        if not all(isinstance(item, DiagramObject) for item in objects):
            raise ContractError("diagram.objects must contain DiagramObject values")
        object.__setattr__(self, "objects", tuple(objects))
        require_unique(
            [item.object_id for item in self.objects], "diagram.objects.object_id"
        )

        for name, values, limit, value_type in (
            (
                "relationships",
                self.relationships,
                MAX_DIAGRAM_RELATIONSHIPS,
                DiagramRelationship,
            ),
            ("partitions", self.partitions, MAX_DIAGRAM_PARTITIONS, DiagramPartition),
            ("labels", self.labels, MAX_DIAGRAM_LABELS, DiagramLabel),
            ("highlights", self.highlights, MAX_DIAGRAM_HIGHLIGHTS, DiagramHighlight),
            ("invariants", self.invariants, MAX_DIAGRAM_INVARIANTS, DiagramInvariant),
        ):
            items = ensure_sequence(values, f"diagram.{name}")
            if len(items) > limit:
                raise ContractError(
                    f"diagram.{name} must contain at most {limit} items"
                )
            if not all(isinstance(item, value_type) for item in items):
                raise ContractError(
                    f"diagram.{name} must contain {value_type.__name__} values"
                )
            object.__setattr__(self, name, tuple(items))

        require_unique(
            [item.relationship_id for item in self.relationships],
            "diagram.relationships.relationship_id",
        )
        require_unique(
            [item.partition_id for item in self.partitions],
            "diagram.partitions.partition_id",
        )
        require_unique(
            [item.label_id for item in self.labels],
            "diagram.labels.label_id",
        )
        require_unique(
            [item.highlight_id for item in self.highlights],
            "diagram.highlights.highlight_id",
        )

    @classmethod
    def from_dict(cls, data: Any) -> "DiagramIntent":
        mapping = require_keys(
            data,
            allowed={
                "diagram_id",
                "diagram_type",
                "purpose",
                "region_id",
                "segment_id",
                "objects",
                "relationships",
                "partitions",
                "labels",
                "highlights",
                "invariants",
                "source_concept",
                "start_object_id",
                "terminal_object_ids",
            },
            required={
                "diagram_id",
                "diagram_type",
                "purpose",
                "region_id",
                "segment_id",
                "objects",
            },
            field="diagram",
        )
        objects = ensure_sequence(mapping["objects"], "diagram.objects")
        relationship_items = ensure_sequence(
            mapping.get("relationships", []), "diagram.relationships"
        )
        partition_items = ensure_sequence(
            mapping.get("partitions", []), "diagram.partitions"
        )
        label_items = ensure_sequence(mapping.get("labels", []), "diagram.labels")
        highlight_items = ensure_sequence(
            mapping.get("highlights", []), "diagram.highlights"
        )
        invariant_items = ensure_sequence(
            mapping.get("invariants", []), "diagram.invariants"
        )
        return cls(
            diagram_id=require_id(mapping["diagram_id"], "diagram.diagram_id"),
            diagram_type=require_enum(
                mapping["diagram_type"], DiagramType, "diagram.diagram_type"
            ),
            purpose=require_text(
                mapping["purpose"], "diagram.purpose", max_length=500
            ),
            region_id=require_id(mapping["region_id"], "diagram.region_id"),
            segment_id=require_id(mapping["segment_id"], "diagram.segment_id"),
            objects=tuple(DiagramObject.from_dict(item) for item in objects),
            relationships=tuple(
                DiagramRelationship.from_dict(item)
                for item in relationship_items
            ),
            partitions=tuple(
                DiagramPartition.from_dict(item) for item in partition_items
            ),
            labels=tuple(DiagramLabel.from_dict(item) for item in label_items),
            highlights=tuple(
                DiagramHighlight.from_dict(item) for item in highlight_items
            ),
            invariants=tuple(
                require_enum(item, DiagramInvariant, "diagram.invariants")
                for item in invariant_items
            ),
            source_concept=require_text(
                mapping.get("source_concept", ""),
                "diagram.source_concept",
                max_length=300,
                allow_empty=True,
            ),
            start_object_id=(
                require_id(
                    mapping["start_object_id"],
                    "diagram.start_object_id",
                )
                if mapping.get("start_object_id") is not None
                else None
            ),
            terminal_object_ids=require_id_tuple(
                ensure_sequence(
                    mapping.get("terminal_object_ids", []),
                    "diagram.terminal_object_ids",
                ),
                "diagram.terminal_object_ids",
                max_items=10,
            ),
        )


def diagram_intents_from_sequence(value: Any) -> tuple[DiagramIntent, ...]:
    items = ensure_sequence(value, "whiteboard.diagrams")
    if len(items) > MAX_DIAGRAM_INTENTS:
        raise ContractError(
            f"whiteboard.diagrams must contain at most {MAX_DIAGRAM_INTENTS} diagrams"
        )
    diagrams = tuple(DiagramIntent.from_dict(item) for item in items)
    require_unique(
        [diagram.diagram_id for diagram in diagrams], "whiteboard.diagrams.diagram_id"
    )
    return diagrams


__all__ = [
    "DiagramHighlight",
    "DiagramIntent",
    "DiagramInvariant",
    "DiagramLabel",
    "DiagramLabelPosition",
    "DiagramObject",
    "DiagramObjectRole",
    "DiagramPartition",
    "DiagramRelationship",
    "DiagramRelationshipKind",
    "DiagramType",
    "MAX_DIAGRAM_HIGHLIGHTS",
    "MAX_DIAGRAM_INTENTS",
    "MAX_DIAGRAM_INVARIANTS",
    "MAX_DIAGRAM_LABELS",
    "MAX_DIAGRAM_OBJECTS",
    "MAX_DIAGRAM_PARTITIONS",
    "MAX_DIAGRAM_RELATIONSHIPS",
    "MAX_OBJECT_ACTIONS",
    "MAX_PARTITION_BOUNDARIES",
    "diagram_intents_from_sequence",
]
