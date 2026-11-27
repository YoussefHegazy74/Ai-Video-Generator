"""Semantic composition diversity checks.

This evaluator compares *structure*, not labels or colours. Two unrelated
concepts that share the same geometry signature are flagged even if their text
differs. Related concepts are allowed to share a composition family when the
family is educationally appropriate (for example precision and recall).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Iterable

from ai_video_generator.video.generation_contract import SceneSpec


@dataclass(slots=True)
class DiversityReport:
    rows: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "rows": self.rows,
            "errors": self.errors,
            "warnings": self.warnings,
            "summary": {
                "events": len(self.rows),
                "unique_concepts": len({row["concept_id"] for row in self.rows}),
                "unique_compositions": len({row["composition"] for row in self.rows}),
                "unique_structures": len({row["structure"] for row in self.rows}),
                "unsupported": sum(1 for row in self.rows if row["unsupported"]),
                "shared_structures": sum(1 for row in self.rows if row["repetition_warning"]),
            },
        }

    def to_markdown(self) -> str:
        data = self.to_dict()
        lines = [
            "# Concept Visual Diversity Report",
            "",
            f"**Status:** {'PASS' if data['passed'] else 'FAIL'}",
            "",
            "| Narration concept | Composition | Visual objects | Relevance | Repetition |",
            "| --- | --- | --- | ---: | --- |",
        ]
        for row in self.rows:
            lines.append(
                f"| {row['concept_label']} | {row['composition']} | "
                f"{row['objects']} | {row['relevance']:.2f} | "
                f"{row['repetition_warning'] or 'none'} |"
            )
        if data["warnings"]:
            lines.extend(["", "## Warnings", "", *[f"- {x}" for x in data["warnings"]]])
        if data["errors"]:
            lines.extend(["", "## Errors", "", *[f"- {x}" for x in data["errors"]]])
        return "\n".join(lines) + "\n"


def _words(text: str) -> set[str]:
    cleaned = "".join(char if char.isalnum() else " " for char in text.casefold())
    return {token for token in cleaned.split() if len(token) > 2}


def _structure(scene: SceneSpec, action_ids: Iterable[str]) -> str:
    actions = {action.action_id: action for action in scene.visual.drawing_actions}
    parts = []
    for action_id in action_ids:
        action = actions.get(action_id)
        if action is None or action.action_type in {"write_text", "write_equation"}:
            continue
        points = tuple((round(p.x, 2), round(p.y, 2)) for p in action.points)
        parts.append(f"{action.action_type}:{points}")
    return "|".join(parts)


def evaluate_visual_diversity(scenes: Iterable[SceneSpec]) -> DiversityReport:
    report = DiversityReport()
    structures: dict[str, list[dict]] = defaultdict(list)
    for scene in scenes:
        actions = {action.action_id: action for action in scene.visual.drawing_actions}
        for event in scene.visual.story_events:
            concept_id = event.concept_id or "unclassified"
            concept_label = event.concept or concept_id
            family = event.composition_family or "unknown"
            supported = not event.unsupported_concept and concept_id != "unsupported_concept"
            referenced = [actions[item] for item in event.action_ids if item in actions]
            object_types = Counter(
                action.action_type
                for action in referenced
                if action.action_type not in {"write_text", "write_equation"}
            )
            labels = [
                action.label
                for action in referenced
                if action.label
            ]
            focus = next(
                (
                    action
                    for action in referenced
                    if action.semantic_role == "focus_statement"
                ),
                None,
            )
            relevance = 0.0
            if focus is not None:
                focus_words = _words(focus.text or "")
                event_words = _words(
                    f"{event.narration_excerpt} {event.concept or ''} {' '.join(event.relationships)}"
                )
                relevance = len(focus_words & event_words) / max(1, len(focus_words))
            structure = _structure(scene, event.action_ids)
            row = {
                "scene_id": scene.scene_id,
                "event_id": event.event_id,
                "concept_id": concept_id,
                "concept_label": concept_label,
                "family": family,
                "composition": event.objective.split(" visual:", 1)[0],
                "objects": ", ".join(
                    f"{name}×{count}" for name, count in sorted(object_types.items())
                ),
                "labels": labels[:8],
                "structure": structure,
                "relevance": round(relevance, 3),
                "supported": supported,
                "unsupported": not supported,
                "start_seconds": event.start_seconds,
                "end_seconds": event.end_seconds,
                "repetition_warning": None,
            }
            report.rows.append(row)
            structures[structure].append(row)
            if not supported:
                report.errors.append(
                    f"{scene.scene_id}/{event.event_id}: unsupported concept "
                    f"{concept_label!r} was rendered with an explicit unsupported card"
                )
    for structure, rows in structures.items():
        concept_ids = {row["concept_id"] for row in rows}
        families = {row["family"] for row in rows}
        if len(concept_ids) > 1 and len(families) > 1:
            for row in rows:
                row["repetition_warning"] = (
                    f"same structure reused by {len(concept_ids)} unrelated concepts"
                )
            report.errors.append(
                f"shared structure across unrelated concepts: {sorted(concept_ids)}"
            )
    return report


__all__ = ["DiversityReport", "evaluate_visual_diversity"]
