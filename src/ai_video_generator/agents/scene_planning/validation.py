"""Semantic validation for scene-planning inputs and outputs.

Responsibility: enforce cross-object invariants that cannot be expressed by a
single dataclass: source fidelity, narration-to-whiteboard anchoring, continuity,
and practical timing checks.
Workflow: called by each agent after parsing structured output and available to
the future scene-validation/orchestration layer.
Inputs: ``ScenePlanningInput``, ``SceneScript``, ``WhiteboardPlan``, and an
optional previous ``WhiteboardPlan``.
Outputs: ``ValidationReport`` objects with errors and warnings.
Interacts with: both agents, the model/whiteboard contracts, and downstream
validation. Text and code accuracy beyond source-ID grounding is intentionally
left for a future semantic or human review.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable

from ...core.languages import normalize_language, script_words_per_second
from ...models.base import ContractError, ContractModel, require_enum, require_text
from ...models.scene import ScenePlanningInput, SceneScript
from ...whiteboard.diagram_validation import (
    validate_diagram_intents,
    validate_layout_contract,
)
from ...whiteboard.drawing_instructions import DrawingActionType
from ...whiteboard.handwriting_plan import HandwritingMode
from ...whiteboard.plan import WhiteboardPlan
from ...whiteboard.visual_continuity import ContinuityMode


class IssueSeverity(str, Enum):
    """Severity of a validation finding."""

    ERROR = "error"
    WARNING = "warning"


def narration_word_limit(planning_input: ScenePlanningInput) -> int:
    """Return the allowed narration word count for the scene language."""
    rate = script_words_per_second("ar-EG")
    budget = max(12, int(round(planning_input.target_duration_seconds * rate)))
    return budget + max(2, int(round(budget * 0.05)))


@dataclass(frozen=True, slots=True)
class ValidationIssue(ContractModel):
    """One actionable validation finding."""

    severity: IssueSeverity
    code: str
    message: str
    path: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.severity, IssueSeverity):
            object.__setattr__(
                self,
                "severity",
                require_enum(self.severity, IssueSeverity, "issue.severity"),
            )
        require_text(self.code, "issue.code", max_length=100)
        require_text(self.message, "issue.message", max_length=2_000)
        if self.path is not None:
            require_text(self.path, "issue.path", max_length=300)


@dataclass(frozen=True, slots=True)
class ValidationReport(ContractModel):
    """Collection of validation findings."""

    issues: tuple[ValidationIssue, ...] = ()

    def __post_init__(self) -> None:
        if not all(isinstance(issue, ValidationIssue) for issue in self.issues):
            raise ContractError("report.issues must contain ValidationIssue objects")
        object.__setattr__(self, "issues", tuple(self.issues))

    @property
    def errors(self) -> tuple[ValidationIssue, ...]:
        return tuple(
            issue for issue in self.issues if issue.severity is IssueSeverity.ERROR
        )

    @property
    def warnings(self) -> tuple[ValidationIssue, ...]:
        return tuple(
            issue for issue in self.issues if issue.severity is IssueSeverity.WARNING
        )

    @property
    def is_valid(self) -> bool:
        return not self.errors

    @property
    def summary(self) -> str:
        if not self.issues:
            return "validation passed with no findings"
        return (
            f"{len(self.errors)} error(s), {len(self.warnings)} warning(s): "
            + "; ".join(issue.message for issue in self.issues)
        )


def _error(code: str, message: str, path: str | None = None) -> ValidationIssue:
    return ValidationIssue(
        severity=IssueSeverity.ERROR, code=code, message=message, path=path
    )


def _warning(code: str, message: str, path: str | None = None) -> ValidationIssue:
    return ValidationIssue(
        severity=IssueSeverity.WARNING, code=code, message=message, path=path
    )


def _report(issues: Iterable[ValidationIssue]) -> ValidationReport:
    return ValidationReport(issues=tuple(issues))


def validate_planning_input(planning_input: ScenePlanningInput) -> ValidationReport:
    """Validate the scene scope before any provider call."""
    if not isinstance(planning_input, ScenePlanningInput):
        return _report([_error("input.type", "planning input has an invalid type")])
    issues: list[ValidationIssue] = []
    if not planning_input.scene.source_excerpts:
        issues.append(
            _error("input.no_sources", "scene has no source excerpts", "scene.source_excerpts")
        )
    if planning_input.target_duration_seconds <= 0:
        issues.append(
            _error(
                "input.invalid_duration",
                "scene target duration must be positive",
                "scene.target_duration_seconds",
            )
        )
    return _report(issues)


def validate_script(
    script: SceneScript,
    planning_input: ScenePlanningInput,
) -> ValidationReport:
    """Validate a script against its scene scope and source excerpts."""
    issues: list[ValidationIssue] = []
    if not isinstance(script, SceneScript):
        return _report([_error("script.type", "script has an invalid type")])
    if not isinstance(planning_input, ScenePlanningInput):
        return _report([_error("input.type", "planning input has an invalid type")])

    if script.scene_id != planning_input.scene.scene_id:
        issues.append(
            _error(
                "script.scene_id_mismatch",
                f"script scene_id '{script.scene_id}' does not match input scene_id "
                f"'{planning_input.scene.scene_id}'",
                "script.scene_id",
            )
        )

    allowed_sources = set(planning_input.allowed_source_ids)
    key_point_ids = {point.key_point_id for point in script.key_points}
    used_points: set[str] = set()
    seen_segments: dict[str, str] = {}
    for segment in script.segments:
        unknown_points = set(segment.key_point_ids) - key_point_ids
        if unknown_points:
            issues.append(
                _error(
                    "script.unknown_key_points",
                    f"segment '{segment.segment_id}' references unknown key point(s): "
                    + ", ".join(sorted(unknown_points)),
                    "script.segments",
                )
            )
        used_points.update(segment.key_point_ids)
        normalized = " ".join(segment.text.casefold().split())
        if normalized in seen_segments:
            issues.append(
                _warning(
                    "script.repeated_segment",
                    f"segments '{seen_segments[normalized]}' and "
                    f"'{segment.segment_id}' repeat the same narration",
                    "script.segments",
                )
            )
        else:
            seen_segments[normalized] = segment.segment_id
        if len(segment.text.split()) < 3:
            issues.append(
                _warning(
                    "script.short_segment",
                    f"segment '{segment.segment_id}' has fewer than 3 words; verify "
                    "that it is a complete teaching statement",
                    "script.segments",
                )
            )
    unused_points = key_point_ids - used_points
    if unused_points:
        issues.append(
            _warning(
                "script.unused_key_points",
                "key point(s) are not used by any narration segment: "
                + ", ".join(sorted(unused_points)),
                "script.key_points",
            )
        )
    for point in script.key_points:
        unknown = set(point.source_ids) - allowed_sources
        if unknown:
            issues.append(
                _error(
                    "script.unknown_source_ids",
                    f"key point '{point.key_point_id}' cites source_id(s) not "
                    f"provided in the scene: {', '.join(sorted(unknown))}",
                    "script.key_points",
                )
            )

    if script.estimated_duration_seconds <= 0:
        issues.append(
            _error(
                "script.invalid_duration",
                "script must have a positive estimated duration",
                "script.segments",
            )
        )
    else:
        target = planning_input.target_duration_seconds
        tolerance = max(2.0, target * 0.25)
        if abs(script.estimated_duration_seconds - target) > tolerance:
            issues.append(
                _warning(
                    "script.duration_deviation",
                    f"script duration {script.estimated_duration_seconds:.1f}s differs "
                    f"from scene target {target:.1f}s by more than {tolerance:.1f}s",
                    "script.segments",
                )
            )
        words_per_minute = script.word_count / (
            script.estimated_duration_seconds / 60.0
        )
        if words_per_minute < 70 or words_per_minute > 220:
            issues.append(
                _warning(
                    "script.pacing_outlier",
                    f"narration pace is approximately {words_per_minute:.0f} words per "
                    "minute; verify the estimated segment durations",
                    "script.segments",
                )
            )

        if normalize_language(planning_input.preferences.language) == "ar-EG":
            # Arabic Edge TTS measures near 1.5 words/s including sentence
            # pauses. Budget deterministically so the measured audio, not the
            # model's optimistic duration estimate, determines chapter length.
            allowed = narration_word_limit(planning_input)
            if script.word_count > allowed:
                issues.append(
                    _warning(
                        "script.word_budget_exceeded",
                        f"Egyptian Arabic narration has {script.word_count} words; "
                        f"the maximum for a {target:.1f}s scene is {allowed} "
                        f"words at {script_words_per_second('ar-EG'):.2f} words/s. "
                        "Shorten the narration while preserving every key point "
                        "and worked step.",
                        "script.segments",
                    )
                )
            minimum = max(12, int(round(allowed * 0.8)))
            if script.word_count < minimum:
                issues.append(
                    _warning(
                        "script.under_budget",
                        f"Egyptian Arabic narration has only {script.word_count} "
                        f"words; a {target:.1f}s scene needs at least {minimum} "
                        "words. Add a genuine explanation, derivation step, or "
                        "worked example. Never repeat text or add filler.",
                        "script.segments",
                    )
                )

    configured_language = planning_input.preferences.language.strip().casefold()
    script_language = script.language.strip().casefold()
    if (
        configured_language
        and script_language
        and configured_language != script_language
        and configured_language not in script_language
        and script_language not in configured_language
    ):
        issues.append(
            _warning(
                "script.language_mismatch",
                f"script language '{script.language}' may not match configured "
                f"language '{planning_input.preferences.language}'",
                "script.language",
            )
        )

    from .naturalness import narration_naturalness_issues

    # Naturalness applies to what the learner hears, not to a canonical text
    # that may deliberately preserve English terms for the whiteboard.
    for code, message in narration_naturalness_issues(
        script.spoken_narration,
        normalize_language(planning_input.preferences.language),
    ):
        issues.append(_warning(code, message, "script.segments"))

    spoken = script.spoken_narration.casefold()
    canonical = script.narration.casefold()
    for segment in script.segments:
        for hint in segment.pause_hints:
            if (
                hint.after_text.casefold() not in spoken
                and hint.after_text.casefold() not in canonical
            ):
                issues.append(
                    _warning(
                        "script.pause_hint_not_found",
                        f"pause hint after '{hint.after_text}' does not occur in "
                        f"segment '{segment.segment_id}'",
                        "script.segments.pause_hints",
                    )
                )
        for term in segment.emphasis_hints:
            if (
                term.casefold() not in spoken
                and term.casefold() not in canonical
            ):
                issues.append(
                    _warning(
                        "script.emphasis_hint_not_found",
                        f"emphasis hint '{term}' does not occur in segment "
                        f"'{segment.segment_id}'",
                        "script.segments.emphasis_hints",
                    )
                )
        for hint in segment.pronunciation_hints:
            if (
                hint.term.casefold() not in spoken
                and hint.term.casefold() not in canonical
                and hint.term.casefold() not in (hint.spoken or "").casefold()
            ):
                issues.append(
                    _warning(
                        "script.pronunciation_hint_not_found",
                        f"pronunciation term '{hint.term}' does not occur in "
                        f"segment '{segment.segment_id}'",
                        "script.segments.pronunciation_hints",
                    )
                )

    return _report(issues)


def _continuity_issues(
    plan: WhiteboardPlan, previous_plan: WhiteboardPlan | None
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    continuity = plan.continuity
    if previous_plan is None:
        if continuity.mode is not ContinuityMode.FRESH_BOARD:
            issues.append(
                _error(
                    "whiteboard.continuity_without_previous",
                    "a scene without a previous plan must use fresh_board continuity",
                    "whiteboard.continuity.mode",
                )
            )
        if continuity.carry_over_action_ids:
            issues.append(
                _error(
                    "whiteboard.carry_over_without_previous",
                    "no actions can be carried over without a previous plan",
                    "whiteboard.continuity.carry_over_action_ids",
                )
            )
        if continuity.clear_region_ids:
            issues.append(
                _error(
                    "whiteboard.clear_without_previous",
                    "no regions can be cleared without a previous plan",
                    "whiteboard.continuity.clear_region_ids",
                )
            )
        return issues

    if not isinstance(previous_plan, WhiteboardPlan):
        return [
            _error(
                "whiteboard.previous_type",
                "previous_plan must be a WhiteboardPlan or None",
                "whiteboard.previous_plan",
            )
        ]

    if previous_plan.scene_id == plan.scene_id:
        issues.append(
            _warning(
                "whiteboard.previous_scene_same_id",
                "previous plan has the same scene_id as the current plan",
                "whiteboard.previous_plan",
            )
        )

    unknown_carry = set(continuity.carry_over_action_ids) - set(
        previous_plan.drawing.action_ids
    )
    if unknown_carry:
        issues.append(
            _error(
                "whiteboard.unknown_carry_over",
                "carry-over actions are not present in the previous plan: "
                + ", ".join(sorted(unknown_carry)),
                "whiteboard.continuity.carry_over_action_ids",
            )
        )
    unknown_clear = set(continuity.clear_region_ids) - set(
        previous_plan.layout.region_ids
    )
    if unknown_clear:
        issues.append(
            _error(
                "whiteboard.unknown_clear_region",
                "cleared regions are not present in the previous plan: "
                + ", ".join(sorted(unknown_clear)),
                "whiteboard.continuity.clear_region_ids",
            )
        )

    previous_actions = {
        action.action_id: action for action in previous_plan.drawing.actions
    }
    cleared_regions = set(continuity.clear_region_ids)
    for action_id in continuity.carry_over_action_ids:
        action = previous_actions.get(action_id)
        if action is None:
            continue
        if action.action_type is DrawingActionType.ERASE:
            issues.append(
                _error(
                    "whiteboard.carry_over_erase",
                    f"erase action '{action_id}' cannot be carried into the next "
                    "scene because it has no persistent board element",
                    "whiteboard.continuity.carry_over_action_ids",
                )
            )
        if action.region_id in cleared_regions:
            issues.append(
                _error(
                    "whiteboard.carry_over_cleared_region",
                    f"carry-over action '{action_id}' belongs to region "
                    f"'{action.region_id}', which is also cleared",
                    "whiteboard.continuity.carry_over_action_ids",
                )
            )
    return issues


def validate_whiteboard(
    plan: WhiteboardPlan,
    script: SceneScript,
    planning_input: ScenePlanningInput,
    previous_plan: WhiteboardPlan | None = None,
) -> ValidationReport:
    """Validate visual direction against the script, inputs, and continuity."""
    issues: list[ValidationIssue] = []
    if not isinstance(plan, WhiteboardPlan):
        return _report([_error("whiteboard.type", "whiteboard plan has an invalid type")])
    if not isinstance(script, SceneScript):
        return _report([_error("script.type", "script has an invalid type")])
    if not isinstance(planning_input, ScenePlanningInput):
        return _report([_error("input.type", "planning input has an invalid type")])

    if script.scene_id != planning_input.scene.scene_id:
        issues.append(
            _error(
                "whiteboard.script_scene_mismatch",
                "script scene_id does not match the planning input",
                "script.scene_id",
            )
        )
    if plan.scene_id != script.scene_id:
        issues.append(
            _error(
                "whiteboard.scene_id_mismatch",
                f"whiteboard scene_id '{plan.scene_id}' does not match script "
                f"scene_id '{script.scene_id}'",
                "whiteboard.scene_id",
            )
        )

    segment_order = {
        segment.segment_id: index for index, segment in enumerate(script.segments)
    }
    segment_ids = set(segment_order)
    for action in plan.drawing.actions:
        if action.segment_id not in segment_ids:
            issues.append(
                _error(
                    "whiteboard.unknown_segment",
                    f"drawing action '{action.action_id}' references unknown "
                    f"narration segment_id '{action.segment_id}'",
                    "whiteboard.drawing.actions",
                )
            )
    for cue in plan.highlights.cues:
        if cue.segment_id not in segment_ids:
            issues.append(
                _error(
                    "whiteboard.highlight_unknown_segment",
                    f"highlight '{cue.highlight_id}' references unknown narration "
                    f"segment_id '{cue.segment_id}'",
                    "whiteboard.highlights.cues",
                )
            )

    for region_a, region_b in plan.layout.overlapping_pairs():
        issues.append(
            _warning(
                "whiteboard.overlapping_regions",
                f"board regions '{region_a}' and '{region_b}' overlap",
                "whiteboard.layout.regions",
            )
        )

    for cue in plan.handwriting.cues:
        try:
            action = plan.drawing.action_by_id(cue.action_id)
        except ContractError:
            issues.append(
                _error(
                    "whiteboard.unknown_handwriting_action",
                    f"handwriting cue '{cue.cue_id}' references unknown action_id "
                    f"'{cue.action_id}'",
                    "whiteboard.handwriting.cues",
                )
            )
            continue
        if action.action_type is DrawingActionType.WRITE_EQUATION:
            if cue.mode is not HandwritingMode.EQUATION:
                issues.append(
                    _error(
                        "whiteboard.handwriting_mode_mismatch",
                        f"handwriting cue '{cue.cue_id}' must use equation mode",
                        "whiteboard.handwriting.cues",
                    )
                )
        elif action.action_type is DrawingActionType.WRITE_TEXT:
            if cue.mode is HandwritingMode.EQUATION:
                issues.append(
                    _error(
                        "whiteboard.handwriting_mode_mismatch",
                        f"handwriting cue '{cue.cue_id}' cannot use equation mode",
                        "whiteboard.handwriting.cues",
                    )
                )
        else:
            issues.append(
                _error(
                    "whiteboard.handwriting_non_write",
                    f"handwriting cue '{cue.cue_id}' references non-write action "
                    f"'{action.action_id}'",
                    "whiteboard.handwriting.cues",
                )
            )

    for cue in plan.highlights.cues:
        if cue.target_action_id not in plan.drawing.action_ids:
            issues.append(
                _error(
                    "whiteboard.unknown_highlight_target",
                    f"highlight '{cue.highlight_id}' targets unknown action_id "
                    f"'{cue.target_action_id}'",
                    "whiteboard.highlights.cues",
                )
            )
            continue
        target = plan.drawing.action_by_id(cue.target_action_id)
        if target.action_type is DrawingActionType.ERASE:
            issues.append(
                _error(
                    "whiteboard.highlight_erase_target",
                    f"highlight '{cue.highlight_id}' targets erase action "
                    f"'{target.action_id}', which leaves no persistent element",
                    "whiteboard.highlights.cues",
                )
            )
        target_order = segment_order.get(target.segment_id)
        cue_order = segment_order.get(cue.segment_id)
        if (
            target_order is not None
            and cue_order is not None
            and cue_order < target_order
        ):
            issues.append(
                _error(
                    "whiteboard.highlight_before_target",
                    f"highlight '{cue.highlight_id}' is anchored to segment "
                    f"'{cue.segment_id}' before its target action "
                    f"'{target.action_id}' in segment '{target.segment_id}'",
                    "whiteboard.highlights.cues",
                )
            )

    issues.extend(_continuity_issues(plan, previous_plan))

    anchored_segments = set(plan.segment_anchors)
    for segment_id in sorted(segment_ids - anchored_segments):
        issues.append(
            _warning(
                "whiteboard.segment_without_visual",
                f"narration segment '{segment_id}' has no drawing or highlight anchor",
                "whiteboard.drawing.actions",
            )
        )

    if len(plan.drawing.actions) > 50:
        issues.append(
            _warning(
                "whiteboard.action_count",
                "whiteboard plan has more than 50 drawing actions; verify readability "
                "and pacing",
                "whiteboard.drawing.actions",
            )
        )
    for action in plan.drawing.actions:
        if action.action_type in {
            DrawingActionType.WRITE_TEXT,
            DrawingActionType.WRITE_EQUATION,
        } and action.text is not None and len(action.text) > 160:
            issues.append(
                _warning(
                    "whiteboard.long_written_text",
                    f"write action '{action.action_id}' contains more than 160 "
                    "characters; split it into progressive steps",
                    "whiteboard.drawing.actions",
                )
            )

    for report in (
        validate_diagram_intents(plan),
        validate_layout_contract(plan),
    ):
        for finding in report.findings:
            if finding.severity == "error":
                issues.append(
                    _error(finding.code, finding.message, finding.path)
                )
            else:
                issues.append(
                    _warning(finding.code, finding.message, finding.path)
                )

    issues.extend(_geometry_issues(plan, script))

    return _report(issues)


def _geometry_issues(plan, script) -> list:
    """Deterministic checks for renderable, spatially valid geometry."""
    issues: list = []
    epsilon = 1e-6
    region_tolerance = 1e-3
    circle_centers: list[tuple[float, float, float, str]] = []

    def point_distance(a, b) -> float:
        return ((a.x - b.x) ** 2 + (a.y - b.y) ** 2) ** 0.5

    for action in plan.drawing.actions:
        action_type = action.action_type
        points = action.points
        if action_type in {
            DrawingActionType.DRAW_LINE,
            DrawingActionType.DRAW_ARROW,
        }:
            if point_distance(points[0], points[1]) <= epsilon:
                issues.append(
                    _error(
                        "whiteboard.degenerate_line",
                        f"drawing action '{action.action_id}' has zero-length "
                        "endpoints",
                        "whiteboard.drawing.actions",
                    )
                )
        elif action_type is DrawingActionType.DRAW_RECTANGLE:
            width = abs(points[0].x - points[1].x)
            height = abs(points[0].y - points[1].y)
            if width <= epsilon or height <= epsilon:
                issues.append(
                    _error(
                        "whiteboard.degenerate_rectangle",
                        f"drawing action '{action.action_id}' has a zero-area "
                        "rectangle; provide two opposite corners with distinct "
                        "x and y coordinates",
                        "whiteboard.drawing.actions",
                    )
                )
        elif action_type is DrawingActionType.DRAW_CIRCLE:
            width = abs(points[0].x - points[1].x)
            height = abs(points[0].y - points[1].y)
            if width <= epsilon and height <= epsilon:
                issues.append(
                    _error(
                        "whiteboard.degenerate_circle",
                        f"drawing action '{action.action_id}' has identical "
                        "circle points; provide a bounding box or center plus "
                        "radius point",
                        "whiteboard.drawing.actions",
                    )
                )
            elif width <= epsilon or height <= epsilon:
                radius = point_distance(points[0], points[1])
                circle_centers.append(
                    (points[0].x, points[0].y, radius, action.action_id)
                )
            else:
                radius = max(width, height) / 2.0
                circle_centers.append(
                    (
                        (points[0].x + points[1].x) / 2.0,
                        (points[0].y + points[1].y) / 2.0,
                        radius,
                        action.action_id,
                    )
                )
        elif action_type in {DrawingActionType.DRAW_PATH, DrawingActionType.ERASE}:
            total = sum(
                point_distance(first, second)
                for first, second in zip(points, points[1:])
            )
            if total <= epsilon:
                issues.append(
                    _error(
                        "whiteboard.degenerate_path",
                        f"drawing action '{action.action_id}' has zero-length "
                        "path points",
                        "whiteboard.drawing.actions",
                    )
                )

        region = next(
            (
                candidate
                for candidate in plan.layout.regions
                if candidate.region_id == action.region_id
            ),
            None,
        )
        if region is not None:
            outside = [
                point
                for point in points
                if not (
                    region.x - region_tolerance
                    <= point.x
                    <= region.x + region.width + region_tolerance
                    and region.y - region_tolerance
                    <= point.y
                    <= region.y + region.height + region_tolerance
                )
            ]
            if outside:
                issues.append(
                    _error(
                        "whiteboard.point_outside_region",
                        f"drawing action '{action.action_id}' has "
                        f"{len(outside)} point(s) outside region "
                        f"'{region.region_id}'",
                        "whiteboard.drawing.actions",
                    )
                )

    for center_x, center_y, radius, circle_id in circle_centers:
        for action in plan.drawing.actions:
            if action.action_type is DrawingActionType.DRAW_CIRCLE:
                width = abs(action.points[0].x - action.points[1].x)
                height = abs(action.points[0].y - action.points[1].y)
                if (
                    width > epsilon
                    and height > epsilon
                    and abs(width - height) > 0.05
                ):
                    issues.append(
                        _warning(
                            "whiteboard.circle_nonuniform_box",
                            f"circle '{action.action_id}' uses a non-square "
                            "normalized bounding box and may render as an ellipse; "
                            "use equal normalized width and height for a circle",
                            "whiteboard.drawing.actions",
                        )
                    )
        for action in plan.drawing.actions:
            if action.action_type not in {
                DrawingActionType.DRAW_LINE,
                DrawingActionType.DRAW_ARROW,
            }:
                continue
            start, end = action.points
            start_near_center = (
                (start.x - center_x) ** 2 + (start.y - center_y) ** 2
            ) ** 0.5 <= max(0.01, radius * 0.1)
            if not start_near_center:
                continue
            end_distance = (
                (end.x - center_x) ** 2 + (end.y - center_y) ** 2
            ) ** 0.5
            if end_distance > radius * 1.05:
                issues.append(
                    _warning(
                        "whiteboard.line_outside_circle",
                        f"line '{action.action_id}' starts at the center of "
                        f"circle '{circle_id}' but ends outside its radius; "
                        "the diagram may be visually inconsistent",
                        "whiteboard.drawing.actions",
                    )
                )

    # Fraction/quarter completeness: a circle plus radial dividers should have
    # enough boundary lines for an explicitly narrated number of equal parts.
    narration = " ".join(
        [script.narration] + [
            action.text or "" for action in plan.drawing.actions
        ]
    ).lower()
    fraction_words = {
        "four equal parts": 4,
        "four equal slices": 4,
        "quarter": 4,
        "fourths": 4,
        "three equal parts": 3,
        "thirds": 3,
        "two equal parts": 2,
        "halves": 2,
    }
    expected_parts = next(
        (parts for phrase, parts in fraction_words.items() if phrase in narration),
        None,
    )
    if expected_parts is not None and circle_centers and not plan.diagrams:
        radial_endpoints = 0
        for action in plan.drawing.actions:
            if action.action_type not in {
                DrawingActionType.DRAW_LINE,
                DrawingActionType.DRAW_ARROW,
            }:
                continue
            for point in action.points:
                for center_x, center_y, radius, _circle_id in circle_centers:
                    distance = (
                        (point.x - center_x) ** 2 + (point.y - center_y) ** 2
                    ) ** 0.5
                    if abs(distance - radius) <= max(0.015, radius * 0.08):
                        radial_endpoints += 1
                        break
        if radial_endpoints < expected_parts:
            issues.append(
                _warning(
                    "whiteboard.incomplete_fraction_diagram",
                    f"narration/actions describe {expected_parts} equal parts but "
                    f"only {radial_endpoints} radial boundary endpoint(s) were "
                    "found on the circle",
                    "whiteboard.drawing.actions",
                )
            )

    return issues


__all__ = [
    "IssueSeverity",
    "ValidationIssue",
    "ValidationReport",
    "validate_planning_input",
    "validate_script",
    "validate_whiteboard",
]
