"""Deterministic semantic, temporal, composition, and motion QA.

This evaluator is intentionally separate from visual coverage. It works on the
professional StoryEvent/action contract and on the provider's text audit, not on
keywords alone. It is used for professional-v3 preflight and production
evidence; legacy plans are not required to carry the new metadata.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Iterable, Sequence

from ai_video_generator.video.generation_contract import SceneSpec, StoryEvent


def _words(value: str) -> set[str]:
    return {
        token
        for token in (
            "".join(char if char.isalnum() else " " for char in value.casefold()).split()
        )
        if len(token) > 2
    }


def _action_text(action) -> str:
    return " ".join(
        item for item in (action.text, action.label, action.explanation) if item
    )


@dataclass(slots=True)
class ProfessionalQuality:
    scenes: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict:
        all_events = [event for scene in self.scenes for event in scene["events"]]
        action_count = sum(scene["action_count"] for scene in self.scenes)
        return {
            "passed": self.passed,
            "warnings": self.warnings,
            "errors": self.errors,
            "scenes": self.scenes,
            "summary": {
                "scenes": len(self.scenes),
                "events": len(all_events),
                "actions": action_count,
                "semantic_metadata_ratio": (
                    sum(1 for event in all_events if event["semantic_metadata"])
                    / max(1, len(all_events))
                ),
                "derived_focus_ratio": (
                    sum(1 for event in all_events if event["focus_derived"])
                    / max(1, len(all_events))
                ),
                "max_focus_lag_seconds": max(
                    (event["focus_lag_seconds"] or 0) for event in all_events
                )
                if all_events
                else 0,
                "min_hold_seconds": min(
                    (event["hold_seconds"] for event in all_events), default=0
                ),
                "motion_kinds": dict(
                    Counter(
                        motion
                        for scene in self.scenes
                        for motion, count in scene["motion_kinds"].items()
                        for _ in range(count)
                    )
                ),
                "composition_kinds": dict(
                    Counter(
                        event["composition"] for event in all_events
                    )
                ),
                "text_records": sum(scene["text_records"] for scene in self.scenes),
                "missing_labels": sum(scene["missing_labels"] for scene in self.scenes),
                "ellipsis": sum(scene["ellipsis"] for scene in self.scenes),
                "out_of_canvas": sum(scene["out_of_canvas"] for scene in self.scenes),
                "overlapping_label_pairs": sum(
                    scene["overlapping_label_pairs"] for scene in self.scenes
                ),
            },
        }

    def to_markdown(self) -> str:
        data = self.to_dict()
        summary = data["summary"]
        lines = [
            "# Professional Visual Quality Audit",
            "",
            f"**Status:** {'PASS' if data['passed'] else 'FAIL'}",
            "",
            "## Summary",
            "",
            "| Metric | Value |",
            "| --- | ---: |",
            f"| Scenes | {summary['scenes']} |",
            f"| StoryEvents | {summary['events']} |",
            f"| Actions | {summary['actions']} |",
            f"| Semantic metadata coverage | {summary['semantic_metadata_ratio']:.1%} |",
            f"| Focus derived from narration | {summary['derived_focus_ratio']:.1%} |",
            f"| Maximum focus lag | {summary['max_focus_lag_seconds']:.3f} s |",
            f"| Minimum post-reveal hold | {summary['min_hold_seconds']:.3f} s |",
            f"| Text/label records | {summary['text_records']} |",
            f"| Missing labels | {summary['missing_labels']} |",
            f"| Ellipses | {summary['ellipsis']} |",
            f"| Out-of-canvas boxes | {summary['out_of_canvas']} |",
            f"| Overlapping label pairs | {summary['overlapping_label_pairs']} |",
            "",
            "## Motion primitives",
            "",
            "| Motion | Actions |",
            "| --- | ---: |",
            *[f"| {name} | {count} |" for name, count in sorted(summary["motion_kinds"].items())],
            "",
            "## Composition coverage",
            "",
            "| Composition | Events |",
            "| --- | ---: |",
            *[
                f"| {name} | {count} |"
                for name, count in sorted(summary["composition_kinds"].items())
            ],
        ]
        if data["warnings"]:
            lines.extend(["", "## Warnings", "", *[f"- {item}" for item in data["warnings"]]])
        if data["errors"]:
            lines.extend(["", "## Errors", "", *[f"- {item}" for item in data["errors"]]])
        return "\n".join(lines) + "\n"


def evaluate_professional_scene(
    scene: SceneSpec,
    *,
    text_records: Sequence[dict] | None = None,
) -> tuple[dict, list[str], list[str]]:
    warnings: list[str] = []
    errors: list[str] = []
    actions = {action.action_id: action for action in scene.visual.drawing_actions}
    events_out: list[dict] = []
    motion_counts = Counter(action.motion for action in actions.values())

    for event in scene.visual.story_events:
        referenced = [actions[item] for item in event.action_ids if item in actions]
        focus = next(
            (action for action in referenced if action.semantic_role == "focus_statement"),
            None,
        )
        normalized_focus = "".join(
            char for char in (focus.text or "").casefold() if char.isalnum() or char == " "
        )
        normalized_excerpt = "".join(
            char
            for char in event.narration_excerpt.casefold()
            if char.isalnum() or char == " "
        )
        focus_derived = bool(
            normalized_focus and normalized_focus in normalized_excerpt
        )
        focus_lag = (
            focus.start_fraction * scene.target_duration_seconds - event.start_seconds
            if focus is not None
            else None
        )
        max_end_fraction = max(
            (action.end_fraction for action in referenced), default=event.start_fraction
        )
        hold = (event.end_fraction - max_end_fraction) * scene.target_duration_seconds
        semantic_metadata = bool(
            event.concept and event.relationships and event.expected_understanding
        )
        composition = event.objective.split(" visual:", 1)[0].strip()
        event_words = _words(
            f"{event.narration_excerpt} {event.concept or ''} {' '.join(event.relationships)}"
        )
        represented = 0
        for action in referenced:
            if action.action_type not in {"write_text", "write_equation"}:
                text = _action_text(action)
                if text and (_words(text) & event_words):
                    represented += 1
        if focus is None:
            warnings.append(f"{scene.scene_id}/{event.event_id}: missing focus statement")
        elif not focus_derived:
            errors.append(
                f"{scene.scene_id}/{event.event_id}: focus text is not derived from narration"
            )
        if focus_lag is not None and focus_lag > 1.5:
            warnings.append(
                f"{scene.scene_id}/{event.event_id}: focus starts {focus_lag:.2f}s after beat"
            )
        if hold < 0.35:
            warnings.append(
                f"{scene.scene_id}/{event.event_id}: only {hold:.2f}s post-reveal hold"
            )
        if not semantic_metadata:
            warnings.append(
                f"{scene.scene_id}/{event.event_id}: missing structured teaching semantics"
            )
        for action in referenced:
            if (
                action.start_fraction < event.start_fraction - 0.03
                or action.end_fraction > event.end_fraction + 0.03
            ):
                errors.append(
                    f"{scene.scene_id}/{event.event_id}: action {action.action_id} "
                    "falls outside its StoryEvent window"
                )
            if action.action_type not in {"write_text", "write_equation"} and action.motion not in {
                "draw",
                "fade",
                "slide_up",
                "scale_in",
                "grow_up",
                "grow_right",
                "none",
            }:
                errors.append(f"unknown motion primitive on {action.action_id}")
        events_out.append(
            {
                "event_id": event.event_id,
                "composition": composition,
                "visual_type": event.visual_type,
                "concept": event.concept,
                "relationships": list(event.relationships),
                "expected_understanding": event.expected_understanding,
                "semantic_metadata": semantic_metadata,
                "focus_derived": focus_derived,
                "focus_lag_seconds": round(focus_lag, 3) if focus_lag is not None else None,
                "hold_seconds": round(hold, 3),
                "action_count": len(referenced),
                "grounded_action_labels": represented,
            }
        )

    labels = [record for record in (text_records or []) if record.get("kind") == "label"]
    missing_labels = sum(1 for record in labels if not record.get("fits"))
    ellipsis = sum(
        1
        for record in (text_records or [])
        if "…" in str(record.get("text") or record.get("label") or "")
    )
    out_of_canvas = 0
    for record in text_records or []:
        bbox = record.get("bbox")
        if bbox and (
            bbox[0] < -1 or bbox[1] < -1 or bbox[2] > 1921 or bbox[3] > 1081
        ):
            out_of_canvas += 1
    overlapping = 0
    # Labels rendered in different sampled beats can share the same coordinates
    # (the same composition template repeated later). Only labels visible in the
    # same beat can collide.
    grouped_labels: dict[object, list[dict]] = {}
    for record in labels:
        grouped_labels.setdefault(record.get("sample_progress"), []).append(record)
    for group in grouped_labels.values():
        for index, first in enumerate(group):
            box_a = first.get("bbox")
            if not box_a:
                continue
            for second in group[index + 1 :]:
                box_b = second.get("bbox")
                if not box_b:
                    continue
                overlap_w = max(0.0, min(box_a[2], box_b[2]) - max(box_a[0], box_b[0]))
                overlap_h = max(0.0, min(box_a[3], box_b[3]) - max(box_a[1], box_b[1]))
                area_a = max(1.0, (box_a[2] - box_a[0]) * (box_a[3] - box_a[1]))
                area_b = max(1.0, (box_b[2] - box_b[0]) * (box_b[3] - box_b[1]))
                overlap_area = overlap_w * overlap_h
                # Nested label boxes are intentional in diagrams. Only count
                # partial collisions where neither contains the other.
                if (
                    overlap_area > 0.30 * min(area_a, area_b)
                    and overlap_area < 0.90 * min(area_a, area_b)
                ):
                    overlapping += 1
    if missing_labels:
        errors.append(f"{scene.scene_id}: {missing_labels} missing labels")
    if ellipsis:
        errors.append(f"{scene.scene_id}: {ellipsis} ellipsis text records")
    if out_of_canvas:
        errors.append(f"{scene.scene_id}: {out_of_canvas} out-of-canvas text boxes")
    if overlapping:
        warnings.append(
            f"{scene.scene_id}: {overlapping} overlapping label pairs detected"
        )
    return (
        {
            "scene_id": scene.scene_id,
            "action_count": len(actions),
            "events": events_out,
            "motion_kinds": dict(motion_counts),
            "text_records": len(text_records or []),
            "missing_labels": missing_labels,
            "ellipsis": ellipsis,
            "out_of_canvas": out_of_canvas,
            "overlapping_label_pairs": overlapping,
        },
        warnings,
        errors,
    )


def evaluate_professional_scenes(
    scenes: Iterable[SceneSpec],
    *,
    text_records_by_scene: dict[str, Sequence[dict]] | None = None,
) -> ProfessionalQuality:
    result = ProfessionalQuality()
    for scene in scenes:
        records = (text_records_by_scene or {}).get(scene.scene_id, [])
        data, warnings, errors = evaluate_professional_scene(
            scene, text_records=records
        )
        result.scenes.append(data)
        result.warnings.extend(f"{scene.scene_id}: {item}" for item in warnings)
        result.errors.extend(f"{scene.scene_id}: {item}" for item in errors)
    return result


__all__ = [
    "ProfessionalQuality",
    "evaluate_professional_scene",
    "evaluate_professional_scenes",
]
