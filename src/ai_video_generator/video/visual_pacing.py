"""Narration-aware pacing checks for concept visuals.

The checks deliberately separate *primitive action density* from *semantic
group density*. A table can draw forty cell rectangles while introducing only a
few ideas; counting every rectangle would punish legitimate structure. The
gated metric groups actions by their stable prefix (for example ``pp-r`` or
``pn-edge-a``) and asks how often a new semantic group appears.

Thresholds are project design heuristics, not universal laws. They are recorded
in ``THRESHOLD_RATIONALE`` so a report can explain why a value was chosen.
"""

from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field
from typing import Iterable

from ai_video_generator.video.generation_contract import (
    DrawingActionSpec,
    SceneSpec,
)


@dataclass(frozen=True, slots=True)
class PacingThresholds:
    min_event_seconds: float = 12.0
    min_reveal_seconds: float = 8.0
    min_hold_seconds: float = 2.0
    min_hold_ratio: float = 0.08
    max_group_density: float = 1.2
    max_primitive_density: float = 4.0
    max_transitions_per_minute: float = 3.5
    max_late_action_count: int = 0
    min_semantic_relevance: float = 0.40
    min_major_visual_actions: int = 5


THRESHOLD_RATIONALE: dict[str, str] = {
    "min_event_seconds": (
        "Three spoken teaching beats need at least four seconds each; shorter "
        "events do not leave room for definition, mechanism, and takeaway."
    ),
    "min_reveal_seconds": (
        "A major diagram should be built across at least two narration beats, "
        "not flashed into existence in one beat."
    ),
    "min_hold_seconds": (
        "Two seconds is a practical minimum to scan a completed diagram, read "
        "its labels, and connect it to the spoken takeaway."
    ),
    "min_hold_ratio": (
        "An eight-percent proportional hold keeps longer diagrams from getting "
        "less comprehension time than short ones."
    ),
    "max_group_density": (
        "At most one new semantic group every 0.83 seconds; this is a coarse "
        "attention-switching budget, not a perceptual law."
    ),
    "max_primitive_density": (
        "A sanity ceiling for pathological reveal rates; related cells and "
        "edges are allowed to appear in groups."
    ),
    "max_transitions_per_minute": (
        "A 14-concept lesson runs about 4-4.5 minutes after dead air is removed, "
        "so 13 boundaries naturally average 3.0-3.3 per minute. The limit is "
        "3.5/min, about one concept every 17 seconds; the earlier 3.0 limit "
        "assumed the legacy 3-second holds and penalized continuity repair."
    ),
    "max_late_action_count": (
        "No new visual object should appear in the final comprehension hold."
    ),
    "min_semantic_relevance": (
        "The focus title should share at least two meaningful terms with the "
        "narrated beat; below that it is decoration rather than support."
    ),
}

_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)
_TRAILING_DIGITS_RE = re.compile(r"\d+$")


@dataclass(slots=True)
class EventPacing:
    scene_id: str
    event_id: str
    concept_id: str
    composition: str
    start_seconds: float
    end_seconds: float
    duration_seconds: float
    reveal_start_seconds: float
    reveal_end_seconds: float
    reveal_seconds: float
    hold_seconds: float
    hold_ratio: float
    visual_action_count: int
    semantic_group_count: int
    primitive_density: float
    group_density: float
    late_action_count: int
    semantic_relevance: float
    supported: bool
    major: bool
    issues: list[str] = field(default_factory=list)


@dataclass(slots=True)
class PacingReport:
    rows: list[EventPacing] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    transitions: int = 0
    unnecessary_transitions: int = 0
    total_seconds: float = 0.0
    text_summary: dict = field(default_factory=dict)
    thresholds: PacingThresholds = field(default_factory=PacingThresholds)

    @property
    def passed(self) -> bool:
        return not self.errors

    def _summary(self) -> dict:
        major = [row for row in self.rows if row.major]
        durations = [row.duration_seconds for row in self.rows]
        holds = [row.hold_seconds for row in major]
        reveals = [row.reveal_seconds for row in major]
        minutes = max(1e-9, self.total_seconds / 60.0)
        return {
            "events": len(self.rows),
            "major_diagrams": len(major),
            "average_composition_seconds": round(
                statistics.fmean(durations), 2
            )
            if durations
            else 0.0,
            "median_composition_seconds": round(
                statistics.median(durations), 2
            )
            if durations
            else 0.0,
            "average_reveal_seconds": round(statistics.fmean(reveals), 2)
            if reveals
            else 0.0,
            "average_completed_hold_seconds": round(statistics.fmean(holds), 2)
            if holds
            else 0.0,
            "minimum_completed_hold_seconds": round(min(holds), 2)
            if holds
            else 0.0,
            "held_long_enough_ratio": round(
                sum(
                    1
                    for row in major
                    if row.hold_seconds
                    >= max(
                        self.thresholds.min_hold_seconds,
                        self.thresholds.min_hold_ratio * row.duration_seconds,
                    )
                )
                / max(1, len(major)),
                3,
            ),
            "average_group_density": round(
                statistics.fmean([row.group_density for row in major]), 3
            )
            if major
            else 0.0,
            "average_semantic_relevance": round(
                statistics.fmean([row.semantic_relevance for row in major]), 3
            )
            if major
            else 0.0,
            "late_actions": sum(row.late_action_count for row in self.rows),
            "active_reveal_actions": sum(
                row.visual_action_count - row.late_action_count for row in self.rows
            ),
            "transitions": self.transitions,
            "unnecessary_transitions": self.unnecessary_transitions,
            "transitions_per_minute": round(self.transitions / minutes, 2),
            "text": dict(self.text_summary),
        }

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "summary": self._summary(),
            "thresholds": {
                "values": {
                    "min_event_seconds": self.thresholds.min_event_seconds,
                    "min_reveal_seconds": self.thresholds.min_reveal_seconds,
                    "min_hold_seconds": self.thresholds.min_hold_seconds,
                    "min_hold_ratio": self.thresholds.min_hold_ratio,
                    "max_group_density": self.thresholds.max_group_density,
                    "max_primitive_density": self.thresholds.max_primitive_density,
                    "max_transitions_per_minute": self.thresholds.max_transitions_per_minute,
                    "max_late_action_count": self.thresholds.max_late_action_count,
                    "min_semantic_relevance": self.thresholds.min_semantic_relevance,
                    "min_major_visual_actions": self.thresholds.min_major_visual_actions,
                },
                "rationale": THRESHOLD_RATIONALE,
            },
            "rows": [
                {
                    **{
                        key: getattr(row, key)
                        for key in (
                            "scene_id",
                            "event_id",
                            "concept_id",
                            "composition",
                            "start_seconds",
                            "end_seconds",
                            "duration_seconds",
                            "reveal_start_seconds",
                            "reveal_end_seconds",
                            "reveal_seconds",
                            "hold_seconds",
                            "hold_ratio",
                            "visual_action_count",
                            "semantic_group_count",
                            "primitive_density",
                            "group_density",
                            "late_action_count",
                            "semantic_relevance",
                            "supported",
                            "major",
                        )
                    },
                    "issues": list(row.issues),
                }
                for row in self.rows
            ],
            "errors": list(self.errors),
            "warnings": list(self.warnings),
        }

    def to_markdown(self) -> str:
        data = self.to_dict()
        summary = data["summary"]
        lines = [
            "# Visual Pacing Report",
            "",
            f"**Status:** {'PASS' if data['passed'] else 'FAIL'}",
            "",
            "## Summary",
            "",
            f"- Events: {summary['events']}",
            f"- Major diagrams: {summary['major_diagrams']}",
            f"- Average composition: {summary['average_composition_seconds']} s",
            f"- Median composition: {summary['median_composition_seconds']} s",
            f"- Average reveal: {summary['average_reveal_seconds']} s",
            f"- Average completed hold: "
            f"{summary['average_completed_hold_seconds']} s",
            f"- Minimum completed hold: "
            f"{summary['minimum_completed_hold_seconds']} s",
            f"- Major diagrams held long enough: "
            f"{summary['held_long_enough_ratio']:.0%}",
            f"- Average semantic group density: "
            f"{summary['average_group_density']} groups/s",
            f"- Average narration/visual relevance: "
            f"{summary['average_semantic_relevance']}",
            f"- Visual actions during narration: "
            f"{summary['active_reveal_actions']}",
            f"- Late visual actions during the hold: {summary['late_actions']}",
            f"- Composition transitions: {summary['transitions']} "
            f"({summary['transitions_per_minute']}/min)",
            f"- Unnecessary transitions: "
            f"{summary['unnecessary_transitions']}",
        ]
        text = summary["text"]
        if text:
            lines.extend(
                [
                    f"- Text records: {text.get('records', 0)}",
                    f"- Missing labels: {text.get('missing_labels', 0)}",
                    f"- Ellipses: {text.get('ellipsis', 0)}",
                    f"- Out of canvas: {text.get('out_of_canvas', 0)}",
                    f"- Overlapping labels: {text.get('overlapping_label_pairs', 0)}",
                    f"- Minimum font size: {text.get('min_font_size', 'n/a')}",
                ]
            )
        lines.extend(
            [
                "",
                "## Per-event pacing",
                "",
                "| # | Concept | Composition | Duration | Reveal | Hold | "
                "Group density | Relevance | Status |",
                "| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |",
            ]
        )
        for index, row in enumerate(self.rows, start=1):
            status = "FAIL" if row.issues else "PASS"
            lines.append(
                f"| {index} | {row.concept_id} | {row.composition} | "
                f"{row.duration_seconds:.2f} s | {row.reveal_seconds:.2f} s | "
                f"{row.hold_seconds:.2f} s | {row.group_density:.2f}/s | "
                f"{row.semantic_relevance:.2f} | {status} |"
            )
        if data["errors"]:
            lines.extend(["", "## Errors", "", *[f"- {x}" for x in data["errors"]]])
        if data["warnings"]:
            lines.extend(
                ["", "## Warnings", "", *[f"- {x}" for x in data["warnings"]]]
            )
        lines.extend(["", "## Threshold rationale", ""])
        for name, reason in THRESHOLD_RATIONALE.items():
            value = data["thresholds"]["values"].get(name)
            lines.append(f"- **{name} = {value}:** {reason}")
        return "\n".join(lines) + "\n"


def _words(text: str) -> set[str]:
    return {
        token.casefold()
        for token in _WORD_RE.findall(text or "")
        if len(token) > 2
    }


def _group_id(action_id: str) -> str:
    suffix = action_id.rsplit("-", 1)[-1]
    suffix = _TRAILING_DIGITS_RE.sub("", suffix)
    # Some action ids end in a lettered group plus digits, e.g. pn-edge-a00.
    return _TRAILING_DIGITS_RE.sub("", suffix)


def _action_seconds(
    action: DrawingActionSpec,
    *,
    event_start_fraction: float,
    event_end_fraction: float,
    event_start_seconds: float,
    event_duration_seconds: float,
) -> tuple[float, float]:
    fraction_span = max(1e-9, event_end_fraction - event_start_fraction)
    start_ratio = (action.start_fraction - event_start_fraction) / fraction_span
    end_ratio = (action.end_fraction - event_start_fraction) / fraction_span
    start = event_start_seconds + start_ratio * event_duration_seconds
    end = event_start_seconds + end_ratio * event_duration_seconds
    return (
        max(event_start_seconds, min(event_start_seconds + event_duration_seconds, start)),
        max(event_start_seconds, min(event_start_seconds + event_duration_seconds, end)),
    )


def evaluate_visual_pacing(
    scenes: Iterable[SceneSpec],
    *,
    text_records_by_scene: dict[str, list[dict]] | None = None,
    thresholds: PacingThresholds | None = None,
) -> PacingReport:
    thresholds = thresholds or PacingThresholds()
    report = PacingReport(thresholds=thresholds)
    scene_list = list(scenes)
    report.total_seconds = sum(
        float(scene.target_duration_seconds or 0.0) for scene in scene_list
    )

    previous_composition: str | None = None
    previous_concept: str | None = None
    text_records: list[dict] = []
    for scene in scene_list:
        actions = {action.action_id: action for action in scene.visual.drawing_actions}
        for event in scene.visual.story_events:
            referenced = [
                actions[action_id]
                for action_id in event.action_ids
                if action_id in actions
            ]
            visual_actions = [
                action
                for action in referenced
                if action.action_type not in {"write_text", "write_equation"}
            ]
            duration = max(0.0, event.end_seconds - event.start_seconds)
            timed = [
                (
                    *_action_seconds(
                        action,
                        event_start_fraction=event.start_fraction,
                        event_end_fraction=event.end_fraction,
                        event_start_seconds=event.start_seconds,
                        event_duration_seconds=duration,
                    ),
                    action,
                )
                for action in visual_actions
            ]
            reveal_start = min((start for start, _, _ in timed), default=event.start_seconds)
            reveal_end = max((end for _, end, _ in timed), default=event.start_seconds)
            reveal_seconds = max(0.0, reveal_end - reveal_start)
            hold = max(0.0, event.end_seconds - reveal_end)
            semantic_groups = {_group_id(action.action_id) for action in visual_actions}
            primitive_density = (
                len(visual_actions) / reveal_seconds if reveal_seconds > 0 else 0.0
            )
            group_density = (
                len(semantic_groups) / reveal_seconds if reveal_seconds > 0 else 0.0
            )
            late_window = max(1.5, thresholds.min_hold_ratio * duration)
            late_actions = sum(
                1 for start, _, _ in timed if start > event.end_seconds - late_window
            )
            focus = next(
                (
                    action
                    for action in referenced
                    if action.semantic_role == "focus_statement"
                ),
                None,
            )
            if focus is None:
                focus = next(
                    (
                        action
                        for action in referenced
                        if action.action_type in {"write_text", "write_equation"}
                    ),
                    None,
                )
            focus_words = _words(focus.text or "") if focus is not None else set()
            narration_words = _words(event.narration_excerpt)
            relevance = (
                len(focus_words & narration_words) / max(1, len(focus_words))
                if focus_words
                else 0.0
            )
            supported = not event.unsupported_concept and event.concept_id not in {
                None,
                "",
                "unsupported_concept",
            }
            major = (
                supported
                and duration >= thresholds.min_event_seconds
                and len(visual_actions) >= thresholds.min_major_visual_actions
            )
            issues: list[str] = []
            if major:
                if duration < thresholds.min_event_seconds:
                    issues.append(
                        f"event is {duration:.2f}s, below "
                        f"{thresholds.min_event_seconds:.2f}s"
                    )
                if reveal_seconds < thresholds.min_reveal_seconds:
                    issues.append(
                        f"reveal is {reveal_seconds:.2f}s, below "
                        f"{thresholds.min_reveal_seconds:.2f}s"
                    )
                required_hold = max(
                    thresholds.min_hold_seconds,
                    thresholds.min_hold_ratio * duration,
                )
                if hold < required_hold:
                    issues.append(
                        f"hold is {hold:.2f}s, below required {required_hold:.2f}s"
                    )
                if group_density > thresholds.max_group_density:
                    issues.append(
                        f"semantic group density is {group_density:.2f}/s, above "
                        f"{thresholds.max_group_density:.2f}/s"
                    )
                if primitive_density > thresholds.max_primitive_density:
                    issues.append(
                        f"primitive density is {primitive_density:.2f}/s, above "
                        f"{thresholds.max_primitive_density:.2f}/s"
                    )
                if late_actions > thresholds.max_late_action_count:
                    issues.append(
                        f"{late_actions} visual action(s) start during the hold"
                    )
                if relevance < thresholds.min_semantic_relevance:
                    issues.append(
                        f"focus/narration relevance is {relevance:.2f}, below "
                        f"{thresholds.min_semantic_relevance:.2f}"
                    )
            row = EventPacing(
                scene_id=scene.scene_id,
                event_id=event.event_id,
                concept_id=event.concept_id or "unknown",
                composition=event.objective.split(" visual:", 1)[0],
                start_seconds=round(event.start_seconds, 3),
                end_seconds=round(event.end_seconds, 3),
                duration_seconds=round(duration, 3),
                reveal_start_seconds=round(reveal_start, 3),
                reveal_end_seconds=round(reveal_end, 3),
                reveal_seconds=round(reveal_seconds, 3),
                hold_seconds=round(hold, 3),
                hold_ratio=round(hold / duration, 4) if duration else 0.0,
                visual_action_count=len(visual_actions),
                semantic_group_count=len(semantic_groups),
                primitive_density=round(primitive_density, 3),
                group_density=round(group_density, 3),
                late_action_count=late_actions,
                semantic_relevance=round(relevance, 3),
                supported=supported,
                major=major,
                issues=issues,
            )
            report.rows.append(row)
            if issues:
                report.errors.extend(
                    f"{scene.scene_id}/{event.event_id} ({row.concept_id}): {issue}"
                    for issue in issues
                )
            if not supported:
                report.errors.append(
                    f"{scene.scene_id}/{event.event_id}: unsupported concept "
                    f"{row.concept_id!r} has no validated composition"
                )
            if previous_composition is not None and row.composition != previous_composition:
                report.transitions += 1
                if previous_concept == row.concept_id:
                    report.unnecessary_transitions += 1
            previous_composition = row.composition
            previous_concept = row.concept_id
        if text_records_by_scene and scene.scene_id in text_records_by_scene:
            text_records.extend(text_records_by_scene[scene.scene_id])

    if report.total_seconds > 0:
        transitions_per_minute = report.transitions / (report.total_seconds / 60.0)
        if transitions_per_minute > thresholds.max_transitions_per_minute:
            report.errors.append(
                f"composition transitions are {transitions_per_minute:.2f}/min, "
                f"above {thresholds.max_transitions_per_minute:.2f}/min"
            )

    if text_records:
        def _flag(record: dict, key: str) -> bool:
            return bool(record.get(key))

        report.text_summary = {
            "records": len(text_records),
            "missing_labels": sum(
                1 for record in text_records if _flag(record, "missing_label")
            ),
            "ellipsis": sum(1 for record in text_records if _flag(record, "ellipsis")),
            "out_of_canvas": sum(
                1 for record in text_records if _flag(record, "out_of_canvas")
            ),
            "overlapping_label_pairs": sum(
                int(record.get("overlapping_label_pairs") or 0)
                for record in text_records
            ),
            "min_font_size": min(
                (
                    int(record.get("font_size") or 0)
                    for record in text_records
                    if record.get("font_size")
                ),
                default=0,
            ),
        }
        for key in ("missing_labels", "ellipsis", "out_of_canvas"):
            if report.text_summary[key]:
                report.errors.append(
                    f"text audit found {report.text_summary[key]} {key.replace('_', ' ')}"
                )
        if report.text_summary["overlapping_label_pairs"]:
            report.errors.append(
                "text audit found overlapping label pairs"
            )

    return report


__all__ = [
    "EventPacing",
    "PacingReport",
    "PacingThresholds",
    "THRESHOLD_RATIONALE",
    "evaluate_visual_pacing",
]
