"""Deterministic validation of semantic diagram declarations and safe layout.

Responsibility: check that declared diagram objects, relationships, partitions,
labels, and highlights actually exist in the drawing plan and satisfy the
requested geometry; also enforce the shared safe-area contract for opt-in plans.
Workflow: called by whiteboard semantic validation before scene packaging.
Inputs: a ``WhiteboardPlan`` with optional ``diagrams`` and ``layout_contract``.
Outputs: typed ``DiagramFinding`` values grouped in a ``DiagramReport``.
Interacts with: ``whiteboard.diagram_intent``, ``whiteboard.layout_contract``,
``agents.scene_planning.validation``, and the runtime adapter.

No missing drawing action is fabricated. Legacy plans without semantic metadata
remain valid; they receive non-blocking layout warnings where appropriate.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, TYPE_CHECKING

from .board_layout import BoardRegionKind
from .diagram_intent import (
    DiagramIntent,
    DiagramInvariant,
    DiagramLabelPosition,
    DiagramObject,
    DiagramObjectRole,
    DiagramPartition,
    DiagramRelationshipKind,
    DiagramType,
)
from .drawing_instructions import DrawingAction, DrawingActionType
from .highlighting import HighlightStyle
from .layout_contract import (
    CAPTION_BAND_BOTTOM,
    CAPTION_BAND_TOP,
    SAFE_BOTTOM,
    SAFE_LEFT,
    SAFE_RIGHT,
    SAFE_TOP,
    TITLE_BAND_BOTTOM,
)
from .text_metrics import text_fits_region

if TYPE_CHECKING:
    from .plan import WhiteboardPlan

_EPSILON = 1e-6
_POINT_TOLERANCE = 0.025
_ANGLE_TOLERANCE = 0.15


@dataclass(frozen=True, slots=True)
class DiagramFinding:
    severity: str  # "error" | "warning"
    code: str
    message: str
    path: str | None = None


@dataclass(frozen=True, slots=True)
class DiagramReport:
    findings: tuple[DiagramFinding, ...] = ()

    @property
    def errors(self) -> tuple[DiagramFinding, ...]:
        return tuple(item for item in self.findings if item.severity == "error")

    @property
    def warnings(self) -> tuple[DiagramFinding, ...]:
        return tuple(item for item in self.findings if item.severity == "warning")

    @property
    def is_valid(self) -> bool:
        return not self.errors


def _error(code: str, message: str, path: str | None = None) -> DiagramFinding:
    return DiagramFinding("error", code, message, path)


def _warning(code: str, message: str, path: str | None = None) -> DiagramFinding:
    return DiagramFinding("warning", code, message, path)


def _report(findings: Iterable[DiagramFinding]) -> DiagramReport:
    return DiagramReport(tuple(findings))


def _action_map(plan: "WhiteboardPlan") -> dict[str, DrawingAction]:
    return {action.action_id: action for action in plan.drawing.actions}


def _object_action(
    object_value: DiagramObject, actions: dict[str, DrawingAction]
) -> DrawingAction | None:
    return actions.get(object_value.action_ids[0])


def _object_actions(
    object_value: DiagramObject, actions: dict[str, DrawingAction]
) -> tuple[DrawingAction, ...]:
    return tuple(
        action
        for action_id in object_value.action_ids
        if (action := actions.get(action_id)) is not None
    )


def _is_write(action: DrawingAction) -> bool:
    return action.action_type in {
        DrawingActionType.WRITE_TEXT,
        DrawingActionType.WRITE_EQUATION,
    }


def _quality_policy_active(plan: "WhiteboardPlan") -> bool:
    return bool(
        plan.layout_contract is not None
        and plan.layout_contract.quality_policy_active
    )


def _is_construction_object(
    diagram: DiagramIntent, object_value: DiagramObject
) -> bool:
    if object_value.role in {
        DiagramObjectRole.DIAMETER,
        DiagramObjectRole.PARTITION_BOUNDARY,
        DiagramObjectRole.AXIS,
    }:
        return True
    if diagram.diagram_type is DiagramType.CIRCLE_PARTITION and (
        object_value.role is DiagramObjectRole.LINE
    ):
        return True
    if diagram.diagram_type is DiagramType.FRACTION_BAR and (
        object_value.role is DiagramObjectRole.LINE
    ):
        return True
    return False


def _points(action: DrawingAction) -> tuple[tuple[float, float], ...]:
    return tuple((point.x, point.y) for point in action.points)


def _bbox(action: DrawingAction) -> tuple[float, float, float, float] | None:
    points = _points(action)
    if not points:
        return None
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return (min(xs), min(ys), max(xs), max(ys))


def _object_bbox(
    object_value: DiagramObject, actions: dict[str, DrawingAction]
) -> tuple[float, float, float, float] | None:
    boxes = [
        box
        for action in _object_actions(object_value, actions)
        if (box := _bbox(action)) is not None
    ]
    if not boxes:
        return None
    return (
        min(box[0] for box in boxes),
        min(box[1] for box in boxes),
        max(box[2] for box in boxes),
        max(box[3] for box in boxes),
    )


def _inside_box(
    point: tuple[float, float],
    box: tuple[float, float, float, float],
    *,
    tolerance: float = _POINT_TOLERANCE,
) -> bool:
    return (
        box[0] - tolerance <= point[0] <= box[2] + tolerance
        and box[1] - tolerance <= point[1] <= box[3] + tolerance
    )


def _circle_geometry(
    action: DrawingAction,
) -> tuple[float, float, float, float] | None:
    """Return (center_x, center_y, radius_x, radius_y) for a circle action."""
    points = _points(action)
    if len(points) != 2:
        return None
    (x0, y0), (x1, y1) = points
    width = abs(x1 - x0)
    height = abs(y1 - y0)
    if width <= _EPSILON or height <= _EPSILON:
        return None
    return (
        (x0 + x1) / 2.0,
        (y0 + y1) / 2.0,
        width / 2.0,
        height / 2.0,
    )


def _on_circle(
    point: tuple[float, float],
    center_x: float,
    center_y: float,
    radius_x: float,
    radius_y: float,
    *,
    tolerance: float,
) -> bool:
    if radius_x <= 0 or radius_y <= 0:
        return False
    normalized = math.sqrt(
        ((point[0] - center_x) / radius_x) ** 2
        + ((point[1] - center_y) / radius_y) ** 2
    )
    return abs(normalized - 1.0) <= tolerance


def _object_by_id(
    diagram: DiagramIntent, object_id: str
) -> DiagramObject | None:
    return next(
        (item for item in diagram.objects if item.object_id == object_id), None
    )


def _label_texts(
    diagram: DiagramIntent,
    target: DiagramObject,
    plan: "WhiteboardPlan",
) -> set[str]:
    texts: set[str] = set()
    for action in _object_actions(target, _action_map(plan)):
        if action.label:
            texts.add(" ".join(action.label.casefold().split()))
    for action in plan.drawing.actions:
        if (
            action.action_type is DrawingActionType.WRITE_TEXT
            and action.region_id == diagram.region_id
            and action.text
        ):
            texts.add(" ".join(action.text.casefold().split()))
    return texts


def _label_findings(
    plan: "WhiteboardPlan", diagram: DiagramIntent
) -> list[DiagramFinding]:
    findings: list[DiagramFinding] = []
    seen_labels: set[tuple[str, str]] = set()
    policy = _quality_policy_active(plan)
    for label in diagram.labels:
        key = (
            " ".join(label.text.casefold().split()),
            label.target_object_id,
        )
        if key in seen_labels:
            findings.append(
                _error(
                    "diagram.duplicate_label",
                    f"label {label.text!r} is declared more than once for object "
                    f"'{label.target_object_id}'",
                    "whiteboard.diagrams.labels",
                )
                if policy
                else _warning(
                    "diagram.duplicate_label",
                    f"label {label.text!r} is declared more than once for object "
                    f"'{label.target_object_id}'",
                    "whiteboard.diagrams.labels",
                )
            )
        seen_labels.add(key)
        target = _object_by_id(diagram, label.target_object_id)
        if target is None:
            findings.append(
                _error(
                    "diagram.label_unknown_target",
                    f"label '{label.label_id}' targets unknown object "
                    f"'{label.target_object_id}'",
                    "whiteboard.diagrams.labels",
                )
            )
            continue
        expected = " ".join(label.text.casefold().split())
        if expected in _label_texts(diagram, target, plan):
            continue
        wrong_target = None
        for other in diagram.objects:
            if other.object_id == target.object_id:
                continue
            if expected in _label_texts(diagram, other, plan):
                wrong_target = other.object_id
                break
        if wrong_target is not None:
            findings.append(
                _error(
                    "diagram.label_wrong_object",
                    f"label '{label.label_id}' ({label.text!r}) is attached to "
                    f"object '{wrong_target}' instead of '{target.object_id}'",
                    "whiteboard.diagrams.labels",
                )
            )
        elif label.required:
            findings.append(
                _error(
                    "diagram.missing_label",
                    f"required label {label.text!r} was not found on object "
                    f"'{target.object_id}' or in diagram region "
                    f"'{diagram.region_id}'",
                    "whiteboard.diagrams.labels",
                )
            )
        else:
            findings.append(
                _warning(
                    "diagram.optional_label_missing",
                    f"optional label {label.text!r} is absent",
                    "whiteboard.diagrams.labels",
                )
            )
    return findings


def _highlight_findings(
    plan: "WhiteboardPlan", diagram: DiagramIntent
) -> list[DiagramFinding]:
    findings: list[DiagramFinding] = []
    policy = _quality_policy_active(plan)
    seen_targets: set[str] = set()
    for declaration in diagram.highlights:
        target = _object_by_id(diagram, declaration.target_object_id)
        if target is None:
            findings.append(
                _error(
                    "diagram.highlight_unknown_target",
                    f"highlight '{declaration.highlight_id}' targets unknown "
                    f"object '{declaration.target_object_id}'",
                    "whiteboard.diagrams.highlights",
                )
            )
            continue
        if (
            declaration.target_role is not None
            and declaration.target_role is not target.role
        ):
            findings.append(
                _error(
                    "diagram.highlight_role_mismatch",
                    f"highlight '{declaration.highlight_id}' declares role "
                    f"'{declaration.target_role.value}' but object "
                    f"'{target.object_id}' is '{target.role.value}'",
                    "whiteboard.diagrams.highlights",
                )
            )
        if target.object_id in seen_targets:
            findings.append(
                _error(
                    "diagram.duplicate_highlight",
                    f"object '{target.object_id}' has more than one declared "
                    "highlight",
                    "whiteboard.diagrams.highlights",
                )
                if policy
                else _warning(
                    "diagram.duplicate_highlight",
                    f"object '{target.object_id}' has more than one declared "
                    "highlight",
                    "whiteboard.diagrams.highlights",
                )
            )
        seen_targets.add(target.object_id)

        construction = (
            not declaration.instructional
            or _is_construction_object(diagram, target)
        )
        if construction and not declaration.allow_construction:
            findings.append(
                _error(
                    "diagram.construction_highlight",
                    f"highlight '{declaration.highlight_id}' targets construction "
                    f"object '{target.object_id}' ({target.role.value}); set "
                    "allow_construction=true only when the construction line is "
                    "itself the intended teaching object",
                    "whiteboard.diagrams.highlights",
                )
                if policy
                else _warning(
                    "diagram.construction_highlight",
                    f"highlight '{declaration.highlight_id}' targets construction "
                    f"object '{target.object_id}' ({target.role.value}); legacy "
                    "policy allows it but the result may be visually noisy",
                    "whiteboard.diagrams.highlights",
                )
            )
        if (
            target.role is DiagramObjectRole.CIRCLE
            and declaration.style is HighlightStyle.CIRCLE
            and not declaration.allow_redundant_style
        ):
            findings.append(
                _error(
                    "diagram.redundant_circle_highlight",
                    f"highlight '{declaration.highlight_id}' draws a circle outline "
                    "over a circle object; use marker for a filled teaching region "
                    "or set allow_redundant_style=true",
                    "whiteboard.diagrams.highlights",
                )
                if policy
                else _warning(
                    "diagram.redundant_circle_highlight",
                    f"highlight '{declaration.highlight_id}' draws a circle outline "
                    "over a circle object and may create a double ring",
                    "whiteboard.diagrams.highlights",
                )
            )
        for label in diagram.labels:
            if (
                label.target_object_id == target.object_id
                and label.position is DiagramLabelPosition.INSIDE
                and declaration.style in {HighlightStyle.MARKER, HighlightStyle.BOX}
            ):
                findings.append(
                    _warning(
                        "diagram.highlight_may_obscure_label",
                        f"highlight '{declaration.highlight_id}' may cover inside "
                        f"label '{label.label_id}' on object '{target.object_id}'",
                        "whiteboard.diagrams.highlights",
                    )
                )
        matching = [
            cue
            for cue in plan.highlights.cues
            if cue.target_action_id in target.action_ids
            and (
                declaration.style is None
                or cue.style.value == declaration.style.value
            )
        ]
        if not matching:
            findings.append(
                _error(
                    "diagram.missing_highlight",
                    f"declared highlight '{declaration.highlight_id}' has no cue "
                    f"targeting object '{target.object_id}'",
                    "whiteboard.diagrams.highlights",
                )
            )
    # Duplicate runtime cues on the same action/style are visually redundant.
    cue_keys: dict[tuple[str, str], str] = {}
    for cue in plan.highlights.cues:
        key = (cue.target_action_id, cue.style.value)
        if key in cue_keys:
            findings.append(
                _error(
                    "diagram.duplicate_highlight_cue",
                    f"highlights '{cue_keys[key]}' and '{cue.highlight_id}' use "
                    f"the same style on action '{cue.target_action_id}'",
                    "whiteboard.highlights.cues",
                )
                if policy
                else _warning(
                    "diagram.duplicate_highlight_cue",
                    f"highlights '{cue_keys[key]}' and '{cue.highlight_id}' use "
                    f"the same style on action '{cue.target_action_id}'",
                    "whiteboard.highlights.cues",
                )
            )
        else:
            cue_keys[key] = cue.highlight_id
    return findings


def _circle_partition_findings(
    plan: "WhiteboardPlan",
    diagram: DiagramIntent,
    partition: DiagramPartition,
) -> list[DiagramFinding]:
    findings: list[DiagramFinding] = []
    actions = _action_map(plan)
    container = _object_by_id(diagram, partition.container_object_id)
    if container is None or container.role is not DiagramObjectRole.CIRCLE:
        findings.append(
            _error(
                "diagram.partition_container_invalid",
                f"partition '{partition.partition_id}' container must be a "
                "declared circle object",
                "whiteboard.diagrams.partitions",
            )
        )
        return findings
    container_actions = _object_actions(container, actions)
    if len(container_actions) != 1 or (
        container_actions[0].action_type is not DrawingActionType.DRAW_CIRCLE
    ):
        findings.append(
            _error(
                "diagram.circle_action_invalid",
                f"circle object '{container.object_id}' must reference exactly "
                "one draw_circle action",
                "whiteboard.diagrams.objects",
            )
        )
        return findings
    circle = _circle_geometry(container_actions[0])
    if circle is None:
        findings.append(
            _error(
                "diagram.circle_geometry_invalid",
                f"circle object '{container.object_id}' has degenerate geometry",
                "whiteboard.diagrams.objects",
            )
        )
        return findings
    center_x, center_y, radius_x, radius_y = circle
    if abs(radius_x - radius_y) > 0.05:
        findings.append(
            _error(
                "diagram.circle_not_square",
                f"circle object '{container.object_id}' must use an equal "
                "normalized width and height bounding box",
                "whiteboard.diagrams.objects",
            )
        )
    radius = max(radius_x, radius_y)
    tolerance = max(0.02, radius * 0.08)

    if partition.expected_count % 2 != 0:
        findings.append(
            _error(
                "diagram.circle_partition_count_unsupported",
                "circle partition counts must be even because boundaries are "
                "diameters through the center",
                "whiteboard.diagrams.partitions",
            )
        )
    expected_diameters = partition.expected_count // 2
    if len(partition.boundary_object_ids) != expected_diameters:
        findings.append(
            _error(
                "diagram.circle_boundary_count",
                f"a {partition.expected_count}-sector circle requires "
                f"{expected_diameters} diameter(s), got "
                f"{len(partition.boundary_object_ids)}",
                "whiteboard.diagrams.partitions",
            )
        )

    angles: list[float] = []
    for object_id in partition.boundary_object_ids:
        boundary = _object_by_id(diagram, object_id)
        if boundary is None:
            findings.append(
                _error(
                    "diagram.unknown_partition_boundary",
                    f"partition boundary '{object_id}' is not declared",
                    "whiteboard.diagrams.partitions",
                )
            )
            continue
        boundary_actions = _object_actions(boundary, actions)
        if len(boundary_actions) != 1 or boundary_actions[0].action_type not in {
            DrawingActionType.DRAW_LINE,
            DrawingActionType.DRAW_ARROW,
        }:
            findings.append(
                _error(
                    "diagram.diameter_action_invalid",
                    f"boundary '{object_id}' must reference one line action",
                    "whiteboard.diagrams.objects",
                )
            )
            continue
        line = boundary_actions[0]
        points = _points(line)
        if len(points) != 2:
            continue
        start, end = points
        if not (
            _on_circle(
                start, center_x, center_y, radius_x, radius_y, tolerance=tolerance
            )
            and _on_circle(
                end, center_x, center_y, radius_x, radius_y, tolerance=tolerance
            )
        ):
            findings.append(
                _error(
                    "diagram.diameter_endpoint_off_circle",
                    f"diameter '{object_id}' endpoints must lie on the circle "
                    f"boundary of '{container.object_id}'",
                    "whiteboard.diagrams.partitions",
                )
            )
        midpoint = ((start[0] + end[0]) / 2.0, (start[1] + end[1]) / 2.0)
        if not _inside_box(
            midpoint,
            (center_x, center_y, center_x, center_y),
            tolerance=max(0.02, radius * 0.1),
        ):
            findings.append(
                _error(
                    "diagram.diameter_missing_center",
                    f"diameter '{object_id}' must pass through the circle center",
                    "whiteboard.diagrams.partitions",
                )
            )
        angle = math.atan2(end[1] - start[1], end[0] - start[0]) % math.pi
        angles.append(angle)

    if partition.equal and angles:
        ordered = sorted(angles)
        gaps = [
            (right - left) % math.pi
            for left, right in zip(ordered, ordered[1:] + [ordered[0] + math.pi])
        ]
        expected_gap = math.pi / len(angles)
        if any(abs(gap - expected_gap) > _ANGLE_TOLERANCE for gap in gaps):
            findings.append(
                _error(
                    "diagram.circle_unequal_sectors",
                    "declared equal circle sectors require evenly spaced "
                    "diameters",
                    "whiteboard.diagrams.partitions",
                )
            )
        if (
            max(angles) - min(angles) < 1e-6
            and len(angles) > 1
        ):
            findings.append(
                _error(
                    "diagram.circle_duplicate_diameters",
                    "declared circle boundaries do not have distinct angles",
                    "whiteboard.diagrams.partitions",
                )
            )
    if DiagramInvariant.PERPENDICULAR_DIAMETERS in diagram.invariants:
        vectors = []
        for object_id in partition.boundary_object_ids:
            boundary = _object_by_id(diagram, object_id)
            if boundary is None:
                continue
            line = _object_action(boundary, actions)
            if line is None or len(line.points) != 2:
                continue
            vectors.append(
                (
                    line.points[1].x - line.points[0].x,
                    line.points[1].y - line.points[0].y,
                )
            )
        for first, second in zip(vectors, vectors[1:]):
            norm_first = math.hypot(*first)
            norm_second = math.hypot(*second)
            if norm_first <= 0 or norm_second <= 0:
                continue
            dot = abs(first[0] * second[0] + first[1] * second[1]) / (
                norm_first * norm_second
            )
            if dot > 0.12:
                findings.append(
                    _error(
                        "diagram.diameters_not_perpendicular",
                        "declared perpendicular diameters are not perpendicular",
                        "whiteboard.diagrams.invariants",
                    )
                )
    return findings


def _fraction_bar_findings(
    plan: "WhiteboardPlan",
    diagram: DiagramIntent,
    partition: DiagramPartition,
) -> list[DiagramFinding]:
    findings: list[DiagramFinding] = []
    actions = _action_map(plan)
    container = _object_by_id(diagram, partition.container_object_id)
    if container is None or container.role not in {
        DiagramObjectRole.BAR,
        DiagramObjectRole.RECTANGLE,
    }:
        findings.append(
            _error(
                "diagram.bar_container_invalid",
                f"partition '{partition.partition_id}' container must be a bar",
                "whiteboard.diagrams.partitions",
            )
        )
        return findings
    bar_actions = _object_actions(container, actions)
    if len(bar_actions) != 1 or (
        bar_actions[0].action_type is not DrawingActionType.DRAW_RECTANGLE
    ):
        findings.append(
            _error(
                "diagram.bar_action_invalid",
                f"bar object '{container.object_id}' must reference exactly one "
                "draw_rectangle action",
                "whiteboard.diagrams.objects",
            )
        )
        return findings
    bar = _bbox(bar_actions[0])
    if bar is None:
        findings.append(
            _error(
                "diagram.bar_geometry_invalid",
                f"bar object '{container.object_id}' has no geometry",
                "whiteboard.diagrams.objects",
            )
        )
        return findings
    left, top, right, bottom = bar
    width = right - left
    height = bottom - top
    if width <= _EPSILON or height <= _EPSILON:
        findings.append(
            _error(
                "diagram.bar_geometry_invalid",
                f"bar object '{container.object_id}' has zero area",
                "whiteboard.diagrams.objects",
            )
        )
        return findings
    expected_boundaries = partition.expected_count - 1
    if len(partition.boundary_object_ids) != expected_boundaries:
        findings.append(
            _error(
                "diagram.bar_boundary_count",
                f"a {partition.expected_count}-part bar requires "
                f"{expected_boundaries} boundary line(s), got "
                f"{len(partition.boundary_object_ids)}",
                "whiteboard.diagrams.partitions",
            )
        )
    positions: list[float] = []
    for object_id in partition.boundary_object_ids:
        boundary = _object_by_id(diagram, object_id)
        if boundary is None:
            findings.append(
                _error(
                    "diagram.unknown_partition_boundary",
                    f"partition boundary '{object_id}' is not declared",
                    "whiteboard.diagrams.partitions",
                )
            )
            continue
        line = _object_action(boundary, actions)
        if line is None or line.action_type is not DrawingActionType.DRAW_LINE:
            findings.append(
                _error(
                    "diagram.bar_boundary_action_invalid",
                    f"boundary '{object_id}' must reference one draw_line action",
                    "whiteboard.diagrams.objects",
                )
            )
            continue
        points = _points(line)
        if len(points) != 2:
            continue
        (x0, y0), (x1, y1) = points
        tolerance = max(0.012, width * 0.05)
        if abs(x1 - x0) <= tolerance and (
            left - tolerance <= x0 <= right + tolerance
        ) and (
            abs(y0 - top) <= max(0.02, height * 0.15)
            and abs(y1 - bottom) <= max(0.02, height * 0.15)
        ):
            positions.append(x0)
        elif abs(y1 - y0) <= tolerance and (
            top - tolerance <= y0 <= bottom + tolerance
        ) and (
            abs(x0 - left) <= max(0.02, width * 0.15)
            and abs(x1 - right) <= max(0.02, width * 0.15)
        ):
            positions.append(y0)
        else:
            findings.append(
                _error(
                    "diagram.bar_boundary_off_bar",
                    f"boundary '{object_id}' must span the full bar and stay "
                    "inside its bounds",
                    "whiteboard.diagrams.partitions",
                )
            )
    if partition.equal and len(positions) == expected_boundaries:
        ordered = sorted(positions)
        expected = [
            left + width * index / partition.expected_count
            for index in range(1, partition.expected_count)
        ]
        tolerance = max(0.012, width * 0.08)
        if any(
            abs(actual - wanted) > tolerance
            for actual, wanted in zip(ordered, expected)
        ):
            findings.append(
                _error(
                    "diagram.bar_unequal_partitions",
                    "declared equal fraction-bar boundaries are not evenly "
                    "distributed",
                    "whiteboard.diagrams.partitions",
                )
            )
    if not diagram.labels:
        findings.append(
            _error(
                "diagram.bar_missing_labels",
                "fraction-bar diagrams must declare their required labels",
                "whiteboard.diagrams.labels",
            )
        )

    numerator = partition.numerator
    denominator = partition.denominator
    if (numerator is None) != (denominator is None):
        findings.append(
            _error(
                "diagram.fraction_incomplete",
                "fraction numerator and denominator must be declared together",
                "whiteboard.diagrams.partitions",
            )
        )
    if denominator is not None and denominator != partition.expected_count:
        findings.append(
            _error(
                "diagram.fraction_denominator_mismatch",
                f"declared denominator {denominator} does not match the "
                f"{partition.expected_count} equal parts",
                "whiteboard.diagrams.partitions",
            )
        )
    if numerator is not None and denominator is not None:
        if numerator > denominator:
            findings.append(
                _error(
                    "diagram.fraction_numerator_invalid",
                    f"numerator {numerator} exceeds denominator {denominator}",
                    "whiteboard.diagrams.partitions",
                )
            )
        expected_label = f"{numerator}/{denominator}"
        normalized_labels = {
            " ".join(label.text.casefold().split()) for label in diagram.labels
        }
        if expected_label not in normalized_labels:
            findings.append(
                _error(
                    "diagram.fraction_label_mismatch",
                    f"fraction diagram must declare the label "
                    f"{expected_label!r}; declared labels were "
                    f"{sorted(normalized_labels)}",
                    "whiteboard.diagrams.labels",
                )
            )
        segment_ids = partition.highlighted_segment_object_ids
        if len(segment_ids) != numerator:
            findings.append(
                _error(
                    "diagram.fraction_highlight_count",
                    f"fraction {numerator}/{denominator} requires "
                    f"{numerator} highlighted segment(s), got "
                    f"{len(segment_ids)}",
                    "whiteboard.diagrams.partitions",
                )
            )
        cell_width = width / partition.expected_count
        used_cells: set[int] = set()
        for segment_id in segment_ids:
            segment = _object_by_id(diagram, segment_id)
            if segment is None:
                findings.append(
                    _error(
                        "diagram.unknown_fraction_segment",
                        f"highlighted segment '{segment_id}' is not declared",
                        "whiteboard.diagrams.partitions",
                    )
                )
                continue
            if segment.role is not DiagramObjectRole.SEGMENT:
                findings.append(
                    _error(
                        "diagram.fraction_segment_role",
                        f"segment '{segment_id}' must use role 'segment'",
                        "whiteboard.diagrams.objects",
                    )
                )
            segment_actions = _object_actions(segment, actions)
            if len(segment_actions) != 1 or segment_actions[0].action_type not in {
                DrawingActionType.DRAW_RECTANGLE,
                DrawingActionType.DRAW_PATH,
            }:
                findings.append(
                    _error(
                        "diagram.fraction_segment_action",
                        f"segment '{segment_id}' must reference one rectangle or "
                        "path action",
                        "whiteboard.diagrams.objects",
                    )
                )
                continue
            segment_box = _bbox(segment_actions[0])
            if segment_box is None:
                continue
            left_seg, top_seg, right_seg, bottom_seg = segment_box
            if not (
                left - 0.01 <= left_seg
                and right_seg <= right + 0.01
                and top - 0.01 <= top_seg
                and bottom_seg <= bottom + 0.01
            ):
                findings.append(
                    _error(
                        "diagram.fraction_segment_outside_bar",
                        f"segment '{segment_id}' is not inside the bar",
                        "whiteboard.diagrams.partitions",
                    )
                )
            center_x = (left_seg + right_seg) / 2.0
            index = max(
                0,
                min(
                    partition.expected_count - 1,
                    int((center_x - left) / max(cell_width, 1e-6)),
                ),
            )
            if index in used_cells:
                findings.append(
                    _error(
                        "diagram.fraction_segment_overlap",
                        f"segment '{segment_id}' duplicates highlighted cell {index}",
                        "whiteboard.diagrams.partitions",
                    )
                )
            used_cells.add(index)
            if abs((right_seg - left_seg) - cell_width) > max(0.02, width * 0.08):
                findings.append(
                    _error(
                        "diagram.fraction_segment_width",
                        f"segment '{segment_id}' width does not match one "
                        f"of {partition.expected_count} equal cells",
                        "whiteboard.diagrams.partitions",
                    )
                )
            cue_exists = any(
                cue.target_action_id in segment.action_ids
                for cue in plan.highlights.cues
            )
            if not cue_exists:
                findings.append(
                    _error(
                        "diagram.fraction_segment_highlight_missing",
                        f"highlighted segment '{segment_id}' has no runtime "
                        "highlight cue",
                        "whiteboard.diagrams.partitions",
                    )
                )
    return findings


def _object_type_findings(
    diagram: DiagramIntent,
    object_value: DiagramObject,
    actions: dict[str, DrawingAction],
) -> list[DiagramFinding]:
    findings: list[DiagramFinding] = []
    resolved = _object_actions(object_value, actions)
    missing = set(object_value.action_ids) - set(actions)
    if missing:
        findings.append(
            _error(
                "diagram.unknown_object_action",
                f"object '{object_value.object_id}' references unknown action_id(s): "
                + ", ".join(sorted(missing)),
                "whiteboard.diagrams.objects",
            )
        )
    if not resolved:
        return findings
    if object_value.role is DiagramObjectRole.CIRCLE:
        if len(resolved) != 1 or resolved[0].action_type is not DrawingActionType.DRAW_CIRCLE:
            findings.append(
                _error(
                    "diagram.circle_object_invalid",
                    f"circle object '{object_value.object_id}' must reference one "
                    "draw_circle action",
                    "whiteboard.diagrams.objects",
                )
            )
    elif object_value.role in {
        DiagramObjectRole.BAR,
        DiagramObjectRole.RECTANGLE,
    }:
        if len(resolved) != 1 or resolved[0].action_type is not DrawingActionType.DRAW_RECTANGLE:
            findings.append(
                _error(
                    "diagram.rectangle_object_invalid",
                    f"object '{object_value.object_id}' must reference one "
                    "draw_rectangle action",
                    "whiteboard.diagrams.objects",
                )
            )
    elif object_value.role in {
        DiagramObjectRole.LINE,
        DiagramObjectRole.DIAMETER,
        DiagramObjectRole.PARTITION_BOUNDARY,
        DiagramObjectRole.AXIS,
    }:
        if any(
            action.action_type
            not in {DrawingActionType.DRAW_LINE, DrawingActionType.DRAW_ARROW}
            for action in resolved
        ):
            findings.append(
                _error(
                    "diagram.line_object_invalid",
                    f"object '{object_value.object_id}' must reference line actions",
                    "whiteboard.diagrams.objects",
                )
            )
    elif object_value.role is DiagramObjectRole.SEGMENT:
        if any(
            action.action_type
            not in {DrawingActionType.DRAW_RECTANGLE, DrawingActionType.DRAW_PATH}
            for action in resolved
        ):
            findings.append(
                _error(
                    "diagram.segment_object_invalid",
                    f"segment object '{object_value.object_id}' must reference a "
                    "rectangle or path action",
                    "whiteboard.diagrams.objects",
                )
            )
    elif object_value.role is DiagramObjectRole.EDGE:
        if any(
            action.action_type is not DrawingActionType.DRAW_ARROW
            for action in resolved
        ):
            findings.append(
                _error(
                    "diagram.edge_object_invalid",
                    f"edge object '{object_value.object_id}' must reference "
                    "draw_arrow actions",
                    "whiteboard.diagrams.objects",
                )
            )
    elif object_value.role is DiagramObjectRole.NODE:
        allowed = {
            DrawingActionType.DRAW_RECTANGLE,
            DrawingActionType.DRAW_CIRCLE,
            DrawingActionType.WRITE_TEXT,
        }
        if any(action.action_type not in allowed for action in resolved):
            findings.append(
                _error(
                    "diagram.node_object_invalid",
                    f"node object '{object_value.object_id}' must reference a "
                    "rectangle, circle, or text action",
                    "whiteboard.diagrams.objects",
                )
            )
    elif object_value.role is DiagramObjectRole.POINT:
        if any(
            action.action_type
            in {DrawingActionType.WRITE_TEXT, DrawingActionType.WRITE_EQUATION}
            for action in resolved
        ):
            findings.append(
                _error(
                    "diagram.point_object_invalid",
                    f"point object '{object_value.object_id}' needs drawn geometry",
                    "whiteboard.diagrams.objects",
                )
            )
    return findings


def _relationship_findings(
    diagram: DiagramIntent, plan: "WhiteboardPlan"
) -> list[DiagramFinding]:
    findings: list[DiagramFinding] = []
    actions = _action_map(plan)
    object_ids = {item.object_id for item in diagram.objects}
    for relationship in diagram.relationships:
        if relationship.source_object_id not in object_ids:
            findings.append(
                _error(
                    "diagram.unknown_relationship_source",
                    f"relationship '{relationship.relationship_id}' has unknown "
                    f"source object '{relationship.source_object_id}'",
                    "whiteboard.diagrams.relationships",
                )
            )
            continue
        if relationship.target_object_id not in object_ids:
            findings.append(
                _error(
                    "diagram.unknown_relationship_target",
                    f"relationship '{relationship.relationship_id}' has unknown "
                    f"target object '{relationship.target_object_id}'",
                    "whiteboard.diagrams.relationships",
                )
            )
            continue
        if relationship.via_object_id is not None and relationship.via_object_id not in object_ids:
            findings.append(
                _error(
                    "diagram.unknown_relationship_via",
                    f"relationship '{relationship.relationship_id}' has unknown "
                    f"via object '{relationship.via_object_id}'",
                    "whiteboard.diagrams.relationships",
                )
            )
            continue
        source = _object_by_id(diagram, relationship.source_object_id)
        target = _object_by_id(diagram, relationship.target_object_id)
        if source is None or target is None:
            continue

        if relationship.kind is DiagramRelationshipKind.PERPENDICULAR:
            if not _objects_perpendicular(source, target, actions):
                findings.append(
                    _error(
                        "diagram.objects_not_perpendicular",
                        f"objects '{source.object_id}' and '{target.object_id}' "
                        "are not perpendicular",
                        "whiteboard.diagrams.relationships",
                    )
                )
        elif relationship.kind is DiagramRelationshipKind.PARALLEL:
            if not _objects_parallel(source, target, actions):
                findings.append(
                    _error(
                        "diagram.objects_not_parallel",
                        f"objects '{source.object_id}' and '{target.object_id}' "
                        "are not parallel",
                        "whiteboard.diagrams.relationships",
                    )
                )
        elif relationship.kind is DiagramRelationshipKind.SHARED_ENDPOINT:
            if not _objects_share_endpoint(source, target, actions):
                findings.append(
                    _error(
                        "diagram.objects_no_shared_endpoint",
                        f"objects '{source.object_id}' and '{target.object_id}' "
                        "do not share an endpoint",
                        "whiteboard.diagrams.relationships",
                    )
                )
        elif relationship.kind is DiagramRelationshipKind.DIRECTED_EDGE:
            edge = (
                _object_by_id(diagram, relationship.via_object_id)
                if relationship.via_object_id is not None
                else None
            )
            candidate_edges = (
                [edge]
                if edge is not None
                else [
                    item
                    for item in diagram.objects
                    if item.role is DiagramObjectRole.EDGE
                ]
            )
            if not _find_directed_edge(
                source, target, candidate_edges, actions
            ):
                findings.append(
                    _error(
                        "diagram.directed_edge_missing",
                        f"no directed arrow connects '{source.object_id}' to "
                        f"'{target.object_id}'",
                        "whiteboard.diagrams.relationships",
                    )
                )
    return findings


def _line_vector(
    object_value: DiagramObject, actions: dict[str, DrawingAction]
) -> tuple[float, float] | None:
    for action in _object_actions(object_value, actions):
        points = _points(action)
        if len(points) == 2 and not _is_write(action):
            return (points[1][0] - points[0][0], points[1][1] - points[0][1])
    return None


def _objects_perpendicular(
    first: DiagramObject,
    second: DiagramObject,
    actions: dict[str, DrawingAction],
) -> bool:
    a = _line_vector(first, actions)
    b = _line_vector(second, actions)
    if a is None or b is None:
        return False
    norm_a = math.hypot(*a)
    norm_b = math.hypot(*b)
    if norm_a <= 0 or norm_b <= 0:
        return False
    return abs(a[0] * b[0] + a[1] * b[1]) / (norm_a * norm_b) <= 0.12


def _objects_parallel(
    first: DiagramObject,
    second: DiagramObject,
    actions: dict[str, DrawingAction],
) -> bool:
    a = _line_vector(first, actions)
    b = _line_vector(second, actions)
    if a is None or b is None:
        return False
    norm_a = math.hypot(*a)
    norm_b = math.hypot(*b)
    if norm_a <= 0 or norm_b <= 0:
        return False
    return abs(a[0] * b[1] - a[1] * b[0]) / (norm_a * norm_b) <= 0.12


def _endpoints(
    object_value: DiagramObject, actions: dict[str, DrawingAction]
) -> tuple[tuple[float, float], ...]:
    return tuple(
        point
        for action in _object_actions(object_value, actions)
        for point in _points(action)
    )


def _objects_share_endpoint(
    first: DiagramObject,
    second: DiagramObject,
    actions: dict[str, DrawingAction],
) -> bool:
    first_points = _endpoints(first, actions)
    second_points = _endpoints(second, actions)
    return any(
        math.dist(point_a, point_b) <= _POINT_TOLERANCE
        for point_a in first_points
        for point_b in second_points
    )


def _find_directed_edge(
    source: DiagramObject,
    target: DiagramObject,
    candidates: list[DiagramObject],
    actions: dict[str, DrawingAction],
) -> bool:
    source_box = _object_bbox(source, actions)
    target_box = _object_bbox(target, actions)
    for edge in candidates:
        for action in _object_actions(edge, actions):
            if action.action_type is not DrawingActionType.DRAW_ARROW:
                continue
            points = _points(action)
            if len(points) != 2:
                continue
            if source_box is not None and not _inside_box(points[0], source_box):
                continue
            if target_box is not None and not _inside_box(points[1], target_box):
                continue
            return True
    return False


def _diagram_type_findings(
    plan: "WhiteboardPlan", diagram: DiagramIntent
) -> list[DiagramFinding]:
    findings: list[DiagramFinding] = []
    actions = _action_map(plan)
    roles = [item.role for item in diagram.objects]
    if diagram.diagram_type is DiagramType.CIRCLE_PARTITION:
        if not diagram.labels:
            findings.append(
                _error(
                    "diagram.circle_missing_labels",
                    "circle partition diagrams must declare at least one label "
                    "for policy 1.1+",
                    "whiteboard.diagrams.labels",
                )
                if _quality_policy_active(plan)
                else _warning(
                    "diagram.circle_missing_labels",
                    "circle partition diagrams should declare at least one label",
                    "whiteboard.diagrams.labels",
                )
            )
        if roles.count(DiagramObjectRole.CIRCLE) != 1:
            findings.append(
                _error(
                    "diagram.circle_required",
                    "circle_partition diagrams require exactly one circle object",
                    "whiteboard.diagrams.objects",
                )
            )
        if not diagram.partitions:
            findings.append(
                _error(
                    "diagram.partition_missing",
                    "circle_partition diagrams require a partition declaration",
                    "whiteboard.diagrams.partitions",
                )
            )
    elif diagram.diagram_type is DiagramType.FRACTION_BAR:
        if DiagramObjectRole.BAR not in roles:
            findings.append(
                _error(
                    "diagram.bar_required",
                    "fraction_bar diagrams require a bar object",
                    "whiteboard.diagrams.objects",
                )
            )
        if not diagram.partitions:
            findings.append(
                _error(
                    "diagram.partition_missing",
                    "fraction_bar diagrams require a partition declaration",
                    "whiteboard.diagrams.partitions",
                )
            )
    elif diagram.diagram_type is DiagramType.FLOWCHART:
        if roles.count(DiagramObjectRole.NODE) < 2:
            findings.append(
                _error(
                    "diagram.flowchart_nodes",
                    "flowcharts require at least two node objects",
                    "whiteboard.diagrams.objects",
                )
            )
        if roles.count(DiagramObjectRole.EDGE) < 1:
            findings.append(
                _error(
                    "diagram.flowchart_edges",
                    "flowcharts require at least one directed edge object",
                    "whiteboard.diagrams.objects",
                )
            )
        if not any(
            item.kind is DiagramRelationshipKind.DIRECTED_EDGE
            for item in diagram.relationships
        ):
            findings.append(
                _error(
                    "diagram.flowchart_directions",
                    "flowcharts require declared directed_edge relationships",
                    "whiteboard.diagrams.relationships",
                )
            )
        if diagram.start_object_id is not None:
            start = _object_by_id(diagram, diagram.start_object_id)
            if start is None or start.role is not DiagramObjectRole.NODE:
                findings.append(
                    _error(
                        "diagram.flowchart_start_invalid",
                        f"start object '{diagram.start_object_id}' must be a node",
                        "whiteboard.diagrams.start_object_id",
                    )
                )
        for terminal_id in diagram.terminal_object_ids:
            terminal = _object_by_id(diagram, terminal_id)
            if terminal is None or terminal.role is not DiagramObjectRole.NODE:
                findings.append(
                    _error(
                        "diagram.flowchart_terminal_invalid",
                        f"terminal object '{terminal_id}' must be a node",
                        "whiteboard.diagrams.terminal_object_ids",
                    )
                )
        edge_ids = {
            item.object_id
            for item in diagram.objects
            if item.role is DiagramObjectRole.EDGE
        }
        used_edges = {
            item.via_object_id
            for item in diagram.relationships
            if item.kind is DiagramRelationshipKind.DIRECTED_EDGE
            and item.via_object_id is not None
        }
        dangling = sorted(edge_ids - used_edges)
        if dangling:
            findings.append(
                _error(
                    "diagram.dangling_edges",
                    "edge object(s) are not used by a directed relationship: "
                    + ", ".join(dangling),
                    "whiteboard.diagrams.relationships",
                )
            )
        if diagram.start_object_id is not None and diagram.terminal_object_ids:
            adjacency: dict[str, set[str]] = {}
            for relationship in diagram.relationships:
                if relationship.kind is DiagramRelationshipKind.DIRECTED_EDGE:
                    adjacency.setdefault(
                        relationship.source_object_id, set()
                    ).add(relationship.target_object_id)
            reachable = {diagram.start_object_id}
            frontier = [diagram.start_object_id]
            while frontier:
                current = frontier.pop()
                for nxt in adjacency.get(current, ()):
                    if nxt not in reachable:
                        reachable.add(nxt)
                        frontier.append(nxt)
            unreachable = sorted(set(diagram.terminal_object_ids) - reachable)
            if unreachable:
                findings.append(
                    _error(
                        "diagram.terminal_unreachable",
                        "terminal node(s) are not reachable from the start node: "
                        + ", ".join(unreachable),
                        "whiteboard.diagrams.relationships",
                    )
                )
    elif diagram.diagram_type is DiagramType.COORDINATE_GRAPH:
        if roles.count(DiagramObjectRole.AXIS) < 2:
            findings.append(
                _error(
                    "diagram.graph_axes",
                    "coordinate graphs require at least two axis objects",
                    "whiteboard.diagrams.objects",
                )
            )
        if not any(
            role in {DiagramObjectRole.POINT, DiagramObjectRole.CURVE}
            for role in roles
        ):
            findings.append(
                _error(
                    "diagram.graph_content",
                    "coordinate graphs require a declared point or curve",
                    "whiteboard.diagrams.objects",
                )
            )
        if not diagram.labels:
            findings.append(
                _warning(
                    "diagram.graph_labels_missing",
                    "coordinate graphs should declare axis and point labels",
                    "whiteboard.diagrams.labels",
                )
            )
        if DiagramInvariant.AXIS_LABELS in diagram.invariants:
            axis_ids = {
                item.object_id
                for item in diagram.objects
                if item.role is DiagramObjectRole.AXIS
            }
            labelled_axes = {
                label.target_object_id
                for label in diagram.labels
                if label.target_object_id in axis_ids
            }
            if len(labelled_axes) < 2:
                findings.append(
                    _error(
                        "diagram.graph_axis_labels",
                        "axis_labels invariant requires a declared label for at "
                        "least two axes",
                        "whiteboard.diagrams.labels",
                    )
                )
        for point in (
            item
            for item in diagram.objects
            if item.role is DiagramObjectRole.POINT
        ):
            if point.plot_x is None or point.plot_y is None:
                findings.append(
                    _warning(
                        "diagram.graph_point_coordinates_missing",
                        f"point '{point.object_id}' does not declare normalized "
                        "plot_x/plot_y coordinates",
                        "whiteboard.diagrams.objects",
                    )
                )
                continue
            point_box = _object_bbox(point, actions)
            if point_box is None:
                continue
            center = (
                (point_box[0] + point_box[2]) / 2.0,
                (point_box[1] + point_box[3]) / 2.0,
            )
            if (
                abs(center[0] - point.plot_x) > 0.04
                or abs(center[1] - point.plot_y) > 0.04
            ):
                findings.append(
                    _error(
                        "diagram.graph_point_coordinate_mismatch",
                        f"point '{point.object_id}' is drawn at "
                        f"({center[0]:.3f}, {center[1]:.3f}) but declares "
                        f"({point.plot_x:.3f}, {point.plot_y:.3f})",
                        "whiteboard.diagrams.objects",
                    )
                )

    # Every semantic object action must live in the declared diagram region.
    for object_value in diagram.objects:
        for action in _object_actions(object_value, actions):
            if action.region_id != diagram.region_id:
                findings.append(
                    _error(
                        "diagram.object_outside_region",
                        f"object '{object_value.object_id}' action "
                        f"'{action.action_id}' is in region "
                        f"'{action.region_id}', not '{diagram.region_id}'",
                        "whiteboard.diagrams.objects",
                    )
                )
    return findings


def _diagram_findings(
    plan: "WhiteboardPlan", diagram: DiagramIntent
) -> list[DiagramFinding]:
    findings: list[DiagramFinding] = []
    if diagram.region_id not in plan.layout.region_ids:
        findings.append(
            _error(
                "diagram.unknown_region",
                f"diagram '{diagram.diagram_id}' references unknown region "
                f"'{diagram.region_id}'",
                "whiteboard.diagrams.region_id",
            )
        )
        return findings
    actions = _action_map(plan)
    object_ids = {item.object_id for item in diagram.objects}
    for object_value in diagram.objects:
        findings.extend(_object_type_findings(diagram, object_value, actions))
    for partition in diagram.partitions:
        if partition.container_object_id not in object_ids:
            findings.append(
                _error(
                    "diagram.unknown_partition_container",
                    f"partition '{partition.partition_id}' container "
                    f"'{partition.container_object_id}' is not declared",
                    "whiteboard.diagrams.partitions",
                )
            )
            continue
        if diagram.diagram_type is DiagramType.CIRCLE_PARTITION:
            findings.extend(
                _circle_partition_findings(plan, diagram, partition)
            )
        elif diagram.diagram_type is DiagramType.FRACTION_BAR:
            findings.extend(
                _fraction_bar_findings(plan, diagram, partition)
            )
    findings.extend(_relationship_findings(diagram, plan))
    findings.extend(_label_findings(plan, diagram))
    findings.extend(_highlight_findings(plan, diagram))
    findings.extend(_diagram_type_findings(plan, diagram))

    bound_actions = {
        action_id
        for object_value in diagram.objects
        for action_id in object_value.action_ids
    }
    for action in plan.drawing.actions:
        if (
            action.region_id == diagram.region_id
            and not _is_write(action)
            and action.action_id not in bound_actions
        ):
            findings.append(
                _warning(
                    "diagram.unbound_action",
                    f"geometry action '{action.action_id}' in diagram region "
                    f"'{diagram.region_id}' is not bound to a declared object",
                    "whiteboard.diagrams.objects",
                )
            )
    return findings


def _action_region_bounds(
    plan: "WhiteboardPlan",
) -> list[DiagramFinding]:
    findings: list[DiagramFinding] = []
    strict = plan.layout_contract is not None
    region_map = {region.region_id: region for region in plan.layout.regions}
    for action in plan.drawing.actions:
        region = region_map.get(action.region_id)
        if region is None:
            findings.append(
                _error(
                    "diagram.unknown_action_region",
                    f"action '{action.action_id}' references unknown region "
                    f"'{action.region_id}'",
                    "whiteboard.drawing.actions",
                )
            )
            continue
        if _is_write(action):
            code = action.action_type is DrawingActionType.WRITE_EQUATION
            if action.text:
                fits, metrics = text_fits_region(
                    action.text,
                    region.width,
                    region.height,
                    code=code,
                )
                if not fits:
                    finding = (
                        _error(
                            "layout.text_overflow",
                            f"text action '{action.action_id}' does not fit in "
                            f"region '{region.region_id}' without shrinking or "
                            "truncation",
                            "whiteboard.layout.actions",
                        )
                        if strict
                        else _warning(
                            "layout.text_overflow",
                            f"text action '{action.action_id}' may overflow region "
                            f"'{region.region_id}'",
                            "whiteboard.layout.actions",
                        )
                    )
                    findings.append(finding)
            continue
        for point in action.points:
            if not (
                region.x - 0.002 <= point.x <= region.x + region.width + 0.002
                and region.y - 0.002 <= point.y <= region.y + region.height + 0.002
            ):
                findings.append(
                    _error(
                        "layout.action_outside_region",
                        f"geometry action '{action.action_id}' has point "
                        f"({point.x:.3f}, {point.y:.3f}) outside region "
                        f"'{region.region_id}'",
                        "whiteboard.layout.actions",
                    )
                )
                break
    return findings


def _diagram_region_collisions(plan: "WhiteboardPlan") -> list[DiagramFinding]:
    findings: list[DiagramFinding] = []
    diagram_regions = {
        diagram.region_id for diagram in plan.diagrams
    }
    ordered = [
        region
        for region in plan.layout.regions
        if region.region_id in diagram_regions
    ]
    for index, region in enumerate(ordered):
        for other in ordered[index + 1:]:
            if region.overlaps(other):
                findings.append(
                    _error(
                        "diagram.region_collision",
                        f"diagram regions '{region.region_id}' and "
                        f"'{other.region_id}' overlap",
                        "whiteboard.layout.regions",
                    )
                )
    return findings


def validate_diagram_intents(plan: "WhiteboardPlan") -> DiagramReport:
    """Validate all semantic diagram declarations against drawing actions."""
    findings: list[DiagramFinding] = []
    strict = plan.layout_contract is not None
    geometry_actions = [
        action
        for action in plan.drawing.actions
        if not _is_write(action)
        and action.action_type is not DrawingActionType.ERASE
    ]
    if strict and geometry_actions and not plan.diagrams:
        findings.append(
            _error(
                "diagram.semantic_metadata_required",
                "plans with layout_contract and geometry must declare at least "
                "one semantic diagram",
                "whiteboard.diagrams",
            )
        )
    findings.extend(_action_region_bounds(plan))
    if not plan.diagrams:
        if geometry_actions:
            findings.append(
                _warning(
                    "diagram.legacy_geometry_without_intent",
                    "legacy plan contains geometry without semantic diagram "
                    "metadata; completeness cannot be proven",
                    "whiteboard.diagrams",
                )
            )
        return _report(findings)
    for diagram in plan.diagrams:
        findings.extend(_diagram_findings(plan, diagram))
    findings.extend(_diagram_region_collisions(plan))
    return _report(findings)


def validate_layout_contract(plan: "WhiteboardPlan") -> DiagramReport:
    """Check opt-in strict safe-area rules; warn about legacy unsafe regions."""
    findings: list[DiagramFinding] = []
    strict = plan.layout_contract is not None
    if strict:
        for first, second in plan.layout.overlapping_pairs():
            findings.append(
                _error(
                    "layout.region_collision",
                    f"board regions '{first}' and '{second}' overlap",
                    "whiteboard.layout.regions",
                )
            )
    for region in plan.layout.regions:
        region_bottom = region.y + region.height
        if region.kind is BoardRegionKind.TITLE:
            if strict and region_bottom > TITLE_BAND_BOTTOM + 0.001:
                findings.append(
                    _error(
                        "layout.title_region_too_tall",
                        f"title region '{region.region_id}' extends below "
                        f"y={TITLE_BAND_BOTTOM}",
                        "whiteboard.layout.regions",
                    )
                )
            continue
        if strict:
            if region.x < SAFE_LEFT - _EPSILON or (
                region.x + region.width > SAFE_RIGHT + _EPSILON
            ):
                findings.append(
                    _error(
                        "layout.region_outside_safe_x",
                        f"region '{region.region_id}' leaves the horizontal "
                        f"safe area [{SAFE_LEFT}, {SAFE_RIGHT}]",
                        "whiteboard.layout.regions",
                    )
                )
            if region.y < SAFE_TOP - _EPSILON:
                findings.append(
                    _error(
                        "layout.region_above_safe_area",
                        f"region '{region.region_id}' starts above y={SAFE_TOP}",
                        "whiteboard.layout.regions",
                    )
                )
            if region_bottom > SAFE_BOTTOM + 0.001:
                findings.append(
                    _error(
                        "layout.region_in_reserved_band",
                        f"region '{region.region_id}' ends at y={region_bottom:.3f}, "
                        f"below the safe bottom y={SAFE_BOTTOM:.2f}; the bottom "
                        "band is reserved for the assembly overlay",
                        "whiteboard.layout.regions",
                    )
                )
            if region.kind is BoardRegionKind.CAPTION and (
                region.y < CAPTION_BAND_TOP - _EPSILON
                or region_bottom > CAPTION_BAND_BOTTOM + 0.001
            ):
                findings.append(
                    _warning(
                        "layout.caption_outside_caption_band",
                        f"caption region '{region.region_id}' should fit in "
                        f"y [{CAPTION_BAND_TOP}, {CAPTION_BAND_BOTTOM}]",
                        "whiteboard.layout.regions",
                    )
                )
        elif region_bottom > SAFE_BOTTOM + 0.001:
            findings.append(
                _warning(
                    "layout.legacy_region_in_reserved_band",
                    f"legacy region '{region.region_id}' ends at "
                    f"y={region_bottom:.3f}, inside the reserved bottom band; "
                    "the renderer may lift its text and overlap geometry. Add a "
                    "layout_contract and keep content above y=0.84.",
                    "whiteboard.layout.regions",
                )
            )

    for action in plan.drawing.actions:
        if _is_write(action):
            continue
        for point in action.points:
            if strict:
                if not (
                    SAFE_LEFT - _EPSILON <= point.x <= SAFE_RIGHT + _EPSILON
                    and SAFE_TOP - _EPSILON <= point.y <= SAFE_BOTTOM + 0.001
                ):
                    findings.append(
                        _error(
                            "layout.geometry_outside_safe_area",
                            f"action '{action.action_id}' point "
                            f"({point.x:.3f}, {point.y:.3f}) leaves the safe "
                            "area",
                            "whiteboard.layout.actions",
                        )
                    )
            elif point.y > SAFE_BOTTOM + 0.001:
                findings.append(
                    _warning(
                        "layout.legacy_geometry_in_reserved_band",
                        f"legacy action '{action.action_id}' point y="
                        f"{point.y:.3f} is inside the reserved bottom band",
                        "whiteboard.layout.actions",
                    )
                )
    return _report(findings)


__all__ = [
    "DiagramFinding",
    "DiagramReport",
    "validate_diagram_intents",
    "validate_layout_contract",
]
