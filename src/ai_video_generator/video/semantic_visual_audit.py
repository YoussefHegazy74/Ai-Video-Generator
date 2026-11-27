"""Per-concept semantic visual audit.

Checks the objects and relationships that make each composition explain its
concept, using stable action-ID signatures rather than translated labels. This
works for English and Arabic and catches wrong composition dispatch, missing
required objects, broken relationships, and unsupported concepts.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

from ai_video_generator.video.concept_registry import concept_by_id
from ai_video_generator.video.generation_contract import SceneSpec

_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)


@dataclass(frozen=True, slots=True)
class SemanticExpectation:
    concept_id: str
    # Each inner tuple is a set of acceptable action-ID fragments. All groups
    # are required.
    required_objects: tuple[tuple[str, ...], ...]
    # Each pair is two required object groups that must co-occur.
    required_relationships: tuple[
        tuple[tuple[str, ...], tuple[str, ...]], ...
    ]


@dataclass(slots=True)
class ConceptSemanticRow:
    scene_id: str
    event_id: str
    concept_id: str
    composition: str
    family: str
    supported: bool
    objects_present: list[str] = field(default_factory=list)
    objects_missing: list[str] = field(default_factory=list)
    relationships_present: list[str] = field(default_factory=list)
    relationships_missing: list[str] = field(default_factory=list)
    relevance: float = 0.0
    issues: list[str] = field(default_factory=list)


@dataclass(slots=True)
class SemanticVisualReport:
    rows: list[ConceptSemanticRow] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "summary": {
                "events": len(self.rows),
                "passed": sum(1 for row in self.rows if not row.issues),
                "failed": sum(1 for row in self.rows if row.issues),
                "minimum_relevance": min(
                    (row.relevance for row in self.rows), default=0.0
                ),
            },
            "rows": [
                {
                    "scene_id": row.scene_id,
                    "event_id": row.event_id,
                    "concept_id": row.concept_id,
                    "composition": row.composition,
                    "family": row.family,
                    "supported": row.supported,
                    "objects_present": row.objects_present,
                    "objects_missing": row.objects_missing,
                    "relationships_present": row.relationships_present,
                    "relationships_missing": row.relationships_missing,
                    "relevance": row.relevance,
                    "issues": row.issues,
                }
                for row in self.rows
            ],
            "errors": self.errors,
            "warnings": self.warnings,
        }

    def to_markdown(self) -> str:
        data = self.to_dict()
        lines = [
            "# Semantic Visual Audit",
            "",
            f"**Status:** {'PASS' if data['passed'] else 'FAIL'}",
            "",
            "| Concept | Composition | Required objects | Missing objects | Relationships | Relevance | Status |",
            "| --- | --- | --- | --- | --- | ---: | --- |",
        ]
        for row in self.rows:
            status = "PASS" if not row.issues else "FAIL"
            lines.append(
                f"| {row.concept_id} | {row.composition} | "
                f"{', '.join(row.objects_present) or '—'} | "
                f"{', '.join(row.objects_missing) or '—'} | "
                f"{', '.join(row.relationships_present) or '—'} | "
                f"{row.relevance:.2f} | {status} |"
            )
        if data["errors"]:
            lines.extend(["", "## Errors", "", *[f"- {x}" for x in data["errors"]]])
        if data["warnings"]:
            lines.extend(
                ["", "## Warnings", "", *[f"- {x}" for x in data["warnings"]]]
            )
        return "\n".join(lines) + "\n"


EXPECTATIONS: tuple[SemanticExpectation, ...] = (
    SemanticExpectation(
        "dataset",
        (("table",), ("sample-row",), ("label-col",), ("sample-tag",), ("label-tag",)),
        (
            (("sample-row",), ("label-col",)),
            (("sample-row",), ("sample-tag",)),
            (("label-col",), ("label-tag",)),
        ),
    ),
    SemanticExpectation(
        "data_collection",
        (("dc-src",), ("dc-flow",), ("dc-table",), ("dc-note",)),
        (
            (("dc-src",), ("dc-flow",)),
            (("dc-flow",), ("dc-table",)),
            (("dc-table",), ("dc-note",)),
        ),
    ),
    SemanticExpectation(
        "data_preprocessing",
        (("pp-r",), ("pp-c",), ("pp-op",), ("pp-note",)),
        (
            (("pp-r",), ("pp-c",)),
            (("pp-op",), ("pp-c",)),
            (("pp-c",), ("pp-note",)),
        ),
    ),
    SemanticExpectation(
        "leakage",
        (("lk-stage",), ("lk-test",), ("lk-leak",), ("lk-fix",)),
        (
            (("lk-test",), ("lk-leak",)),
            (("lk-leak",), ("lk-fix",)),
        ),
    ),
    SemanticExpectation(
        "linear_regression",
        (("rg-p",), ("rg-fit",), ("rg-res",), ("rg-new",)),
        (
            (("rg-p",), ("rg-fit",)),
            (("rg-res",), ("rg-fit",)),
            (("rg-fit",), ("rg-new",)),
        ),
    ),
    SemanticExpectation(
        "classification",
        (
            ("cl-a", "cl-price-band"),
            ("cl-b", "cl-price-axis"),
            ("cl-boundary", "cl-price-dot"),
            ("cl-new", "cl-class-card"),
        ),
        (
            (("cl-a", "cl-price-band"), ("cl-boundary", "cl-price-dot")),
            (("cl-b", "cl-price-axis"), ("cl-boundary", "cl-price-dot")),
            (("cl-new", "cl-class-card"), ("cl-boundary", "cl-price-dot")),
        ),
    ),
    SemanticExpectation(
        "neural_network",
        (("pn-band",), ("pn-edge",), ("pn-forward",), ("pn-weight",)),
        (
            (("pn-band",), ("pn-edge",)),
            (("pn-edge",), ("pn-forward",)),
            (("pn-forward",), ("pn-weight",)),
        ),
    ),
    SemanticExpectation(
        "training",
        (("tl-node",), ("tl-arrow",), ("tl-center",)),
        (
            (("tl-node",), ("tl-arrow",)),
            (("tl-arrow",), ("tl-center",)),
        ),
    ),
    SemanticExpectation(
        "gradient_descent",
        (("gd-curve",), ("gd-step",), ("gd-arr",), ("gd-min",)),
        (
            (("gd-curve",), ("gd-step",)),
            (("gd-step",), ("gd-arr",)),
            (("gd-step",), ("gd-min",)),
        ),
    ),
    SemanticExpectation(
        "overfitting",
        (("pl-under",), ("pl-good",), ("pl-over",), ("pl-note",)),
        (
            (("pl-under",), ("pl-good",)),
            (("pl-good",), ("pl-over",)),
            (("pl-over",), ("pl-note",)),
        ),
    ),
    SemanticExpectation(
        "precision_recall",
        (
            ("pr-tp",),
            ("pr-fp",),
            ("pr-fn",),
            ("pr-tn",),
            ("pr-precision",),
            ("pr-recall",),
            ("pr-accuracy",),
        ),
        (
            (("pr-tp",), ("pr-precision",)),
            (("pr-tp",), ("pr-recall",)),
            (("pr-accuracy",), ("pr-precision", "pr-recall")),
        ),
    ),
    SemanticExpectation(
        "calibration",
        (("cal-xaxis",), ("cal-yaxis",), ("cal-bar",), ("cal-point",), ("cal-perfect",)),
        (
            (("cal-bar",), ("cal-point",)),
            (("cal-point",), ("cal-perfect",)),
        ),
    ),
    SemanticExpectation(
        "clustering",
        (("cu-p",), ("cu-c",), ("cu-l",), ("cu-note",)),
        (
            (("cu-p",), ("cu-c",)),
            (("cu-c",), ("cu-l",)),
        ),
    ),
    SemanticExpectation(
        "deployment",
        (("dp-users",), ("dp-api",), ("dp-model",), ("dp-pred",), ("dp-monitor",), ("dp-retrain",)),
        (
            (("dp-users",), ("dp-api",)),
            (("dp-api",), ("dp-model",)),
            (("dp-model",), ("dp-pred",)),
            (("dp-monitor",), ("dp-retrain",)),
        ),
    ),
)

_EXPECTATION_BY_ID = {
    expectation.concept_id: expectation for expectation in EXPECTATIONS
}


def _words(text: str) -> set[str]:
    return {
        token.casefold()
        for token in _WORD_RE.findall(text or "")
        if len(token) > 2
    }


def _object_present(alternatives: tuple[str, ...], action_ids: list[str]) -> bool:
    return any(
        any(fragment in action_id for fragment in alternatives)
        for action_id in action_ids
    )


def evaluate_semantic_visuals(scenes: Iterable[SceneSpec]) -> SemanticVisualReport:
    report = SemanticVisualReport()
    for scene in scenes:
        actions = {action.action_id: action for action in scene.visual.drawing_actions}
        for event in scene.visual.story_events:
            concept_id = event.concept_id or "unknown"
            definition = concept_by_id(concept_id)
            expectation = _EXPECTATION_BY_ID.get(concept_id)
            referenced = [
                actions[action_id]
                for action_id in event.action_ids
                if action_id in actions
            ]
            action_ids = [action.action_id.casefold() for action in referenced]
            composition = event.objective.split(" visual:", 1)[0].strip()
            family = event.composition_family or "unknown"
            supported = bool(
                definition
                and not event.unsupported_concept
                and concept_id != "unsupported_concept"
                and expectation is not None
            )
            row = ConceptSemanticRow(
                scene_id=scene.scene_id,
                event_id=event.event_id,
                concept_id=concept_id,
                composition=composition,
                family=family,
                supported=supported,
            )
            if not supported:
                row.issues.append(
                    "unsupported or ambiguous concept: no reliable semantic plan"
                )
                report.errors.append(
                    f"{scene.scene_id}/{event.event_id}: unsupported concept {concept_id!r}"
                )
                report.rows.append(row)
                continue
            if definition is not None:
                if composition != definition.composition:
                    row.issues.append(
                        f"composition {composition!r} does not match registry "
                        f"{definition.composition!r}"
                    )
                if family != definition.family:
                    row.issues.append(
                        f"family {family!r} does not match registry {definition.family!r}"
                    )
            for alternatives in expectation.required_objects:
                label = "/".join(alternatives)
                if _object_present(alternatives, action_ids):
                    row.objects_present.append(label)
                else:
                    row.objects_missing.append(label)
            for left, right in expectation.required_relationships:
                left_label = "/".join(left)
                right_label = "/".join(right)
                if _object_present(left, action_ids) and _object_present(
                    right, action_ids
                ):
                    row.relationships_present.append(f"{left_label}→{right_label}")
                else:
                    row.relationships_missing.append(f"{left_label}→{right_label}")
            focus = next(
                (
                    action
                    for action in referenced
                    if action.semantic_role == "focus_statement"
                ),
                None,
            )
            focus_words = _words(focus.text or "")
            narration_words = _words(event.narration_excerpt)
            row.relevance = round(
                len(focus_words & narration_words) / max(1, len(focus_words)), 3
            )
            if row.objects_missing:
                row.issues.append(
                    "missing required visual objects: "
                    + ", ".join(row.objects_missing)
                )
            if row.relationships_missing:
                row.issues.append(
                    "missing required visual relationships: "
                    + ", ".join(row.relationships_missing)
                )
            if row.relevance < 0.50:
                row.issues.append(
                    f"focus/narration relevance is {row.relevance:.2f} (minimum 0.50)"
                )
            if row.issues:
                report.errors.extend(
                    f"{scene.scene_id}/{event.event_id} ({concept_id}): {issue}"
                    for issue in row.issues
                )
            report.rows.append(row)
    return report


__all__ = [
    "ConceptSemanticRow",
    "EXPECTATIONS",
    "SemanticExpectation",
    "SemanticVisualReport",
    "evaluate_semantic_visuals",
]
