"""Visual coverage evaluation for narration-linked storyboards.

The evaluator has two layers:

* Plan analysis inspects ``StoryEvent`` timing, action density, relevance,
  repetition, key-concept representation, and label readability.
* Optional frame analysis samples the rendered video and measures how much of
  the visual panel contains meaningful ink, catching genuinely blank or static
  stretches that a plan cannot reveal.

Both layers emit timestamped findings so a failure can be traced to a scene and
a moment in the narration.
"""

from __future__ import annotations

import json
import math
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

from .generation_contract import (
    DrawingActionSpec,
    SceneSet,
    SceneSpec,
    StoryEvent,
)

RUNTIME_SCENE_KEYS = (
    "status",
    "media",
    "generation",
    "validation",
    "failure",
    "retry",
    "created_at",
    "updated_at",
)


@dataclass(frozen=True, slots=True)
class CoverageThresholds:
    """Practical thresholds for a long-form educational lesson."""

    min_meaningful_coverage: float = 0.85
    max_average_update_gap: float = 28.0
    max_update_gap: float = 55.0
    max_blank_interval: float = 6.0
    max_low_info_ratio: float = 0.06
    min_key_concept_coverage: float = 0.80
    min_relevance_ratio: float = 0.90
    max_repetition_ratio: float = 0.15
    max_duplicate_signature_ratio: float = 0.55
    min_event_seconds: float = 1.5
    frame_sample_fps: float = 0.2
    frame_panel: tuple[float, float, float, float] = (0.50, 0.18, 0.96, 0.84)
    frame_blank_ink: float = 0.012
    frame_low_ink: float = 0.035
    frame_blank_edges: float = 0.0025
    frame_static_seconds: float = 45.0


@dataclass(slots=True)
class CoverageFinding:
    code: str
    severity: str
    message: str
    scene_id: str | None = None
    start_seconds: float | None = None
    end_seconds: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "scene_id": self.scene_id,
            "start_seconds": self.start_seconds,
            "end_seconds": self.end_seconds,
        }

    def timestamp(self) -> str:
        if self.start_seconds is None:
            return ""
        end = (
            f"-{self.end_seconds:.1f}s"
            if self.end_seconds is not None
            else ""
        )
        return f" @ {self.start_seconds:.1f}s{end}"


@dataclass(slots=True)
class VisualCoverageReport:
    thresholds: CoverageThresholds
    metrics: dict[str, Any] = field(default_factory=dict)
    findings: list[CoverageFinding] = field(default_factory=list)
    scene_metrics: list[dict[str, Any]] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not any(
            finding.severity in {"error", "critical"}
            for finding in self.findings
        )

    def add(self, finding: CoverageFinding) -> None:
        self.findings.append(finding)

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "thresholds": {
                field_name: getattr(self.thresholds, field_name)
                for field_name in self.thresholds.__slots__
            },
            "metrics": self.metrics,
            "findings": [finding.to_dict() for finding in self.findings],
            "scene_metrics": self.scene_metrics,
        }

    def to_markdown(self) -> str:
        lines = [
            "# Visual Coverage Report",
            "",
            f"**Status:** {'PASS' if self.passed else 'FAIL'}",
            "",
            "## Metrics",
            "",
        ]
        for key, value in self.metrics.items():
            if isinstance(value, float):
                lines.append(f"- `{key}`: {value:.3f}")
            else:
                lines.append(f"- `{key}`: {value}")
        lines.extend(["", "## Findings", ""])
        if not self.findings:
            lines.append("No findings.")
        else:
            for finding in self.findings:
                lines.append(
                    f"- **{finding.severity}** `{finding.code}`"
                    f"{finding.timestamp()}: {finding.message}"
                )
        lines.extend(["", "## Scenes", ""])
        for scene in self.scene_metrics:
            lines.append(
                f"- `{scene['scene_id']}`: "
                f"coverage={scene['meaningful_coverage']:.3f}, "
                f"events={scene['events']}, "
                f"avg_update_gap={scene['average_update_gap']:.1f}s, "
                f"max_gap={scene['max_update_gap']:.1f}s"
            )
        return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Semantic vocabulary
# ---------------------------------------------------------------------------

_CONCEPTS: dict[str, tuple[str, ...]] = {
    "machine learning": ("machine learning", "ml", "تعلم الآلة", "تعلّم الآلة"),
    "artificial intelligence": ("artificial intelligence", "ai", "الذكاء الاصطناعي"),
    "dataset": ("dataset", "data set", "بيانات", "داتا"),
    "features": ("feature", "features", "ميزة", "ميزات"),
    "labels": ("label", "labels", "تسمية", "تسميات"),
    "supervised learning": ("supervised", "مراقب"),
    "unsupervised learning": ("unsupervised", "غير مراقب"),
    "regression": ("regression", "انحدار"),
    "classification": ("classification", "تصنيف"),
    "clustering": ("clustering", "cluster", "تجميع"),
    "training": ("training", "train", "تدريب"),
    "loss": ("loss", "خسارة"),
    "overfitting": ("overfitting", "overfit", "إفراط"),
    "underfitting": ("underfitting", "underfit", "تقصير"),
    "evaluation": ("evaluation", "evaluate", "تقييم"),
    "accuracy": ("accuracy", "دقة"),
    "precision": ("precision", "استدعاء دقيق"),
    "recall": ("recall", "استدعاء"),
    "confusion matrix": ("confusion matrix", "مصفوفة الارتباك"),
    "leakage": ("leakage", "leak", "تسريب"),
    "deployment": ("deployment", "deploy", "production", "نشر", "الإنتاج"),
    "monitoring": ("monitoring", "monitor", "drift", "مراقبة"),
    "recommendation": ("recommend", "recommender", "توصية"),
    "neural network": ("neural network", "neural networks", "شبكة عصبية"),
    "cross-validation": ("cross-validation", "cross validation", "فولد"),
}

_CONCEPT_FAMILIES: dict[str, set[str]] = {
    "machine learning": {"concept", "illustration", "workflow", "comparison", "chart", "summary"},
    "artificial intelligence": {"concept", "illustration", "workflow", "comparison", "summary"},
    "dataset": {"concept", "illustration", "chart"},
    "features": {"concept", "illustration", "chart"},
    "labels": {"concept", "illustration", "chart"},
    "supervised learning": {"comparison", "concept", "workflow", "illustration"},
    "unsupervised learning": {"comparison", "concept", "illustration", "workflow"},
    "regression": {"chart", "comparison", "concept", "illustration"},
    "classification": {"comparison", "concept", "illustration"},
    "clustering": {"illustration", "chart", "concept"},
    "training": {"workflow", "chart", "concept", "illustration"},
    "loss": {"chart", "workflow", "concept"},
    "overfitting": {"chart", "comparison"},
    "underfitting": {"chart", "comparison"},
    "evaluation": {"chart", "workflow", "concept", "illustration"},
    "accuracy": {"chart", "concept"},
    "precision": {"chart", "concept"},
    "recall": {"chart", "concept"},
    "confusion matrix": {"chart"},
    "leakage": {"emphasis", "workflow", "concept"},
    "deployment": {"workflow", "chart", "concept"},
    "monitoring": {"workflow", "chart"},
    "recommendation": {"illustration", "concept"},
    "neural network": {"illustration", "concept", "workflow", "emphasis", "chart"},
    "cross-validation": {"chart", "workflow", "concept"},
}

_COMPATIBLE_TYPES: dict[str, set[str]] = {
    "concept": {"concept", "emphasis", "summary"},
    "illustration": {"illustration", "concept", "emphasis"},
    "comparison": {"comparison", "illustration"},
    "chart": {"chart", "concept"},
    "workflow": {"workflow", "concept", "comparison"},
    "code": {"code", "concept"},
    "emphasis": {"emphasis", "concept"},
    "summary": {"summary", "concept"},
}


def _word_match(text: str, term: str) -> bool:
    lowered = text.casefold()
    needle = term.casefold()
    if not needle:
        return False
    if not needle.isascii() or any("\u0600" <= char <= "\u06ff" for char in needle):
        return needle in lowered
    pattern = rf"(?<![A-Za-z0-9]){re.escape(needle)}(?![A-Za-z0-9])"
    return re.search(pattern, lowered) is not None


def _has_any(text: str, terms: Iterable[str]) -> bool:
    return any(_word_match(text, term) for term in terms)


def expected_visual_type(text: str) -> str:
    """Independent semantic expectation used to audit the planner."""
    lowered = f" {text.casefold()} "
    if _has_any(
        text,
        ("python", "scikit", "sklearn", "dataframe", "fit(", "predict(", "kmeans"),
    ):
        return "code"
    if _has_any(
        text,
        ("confusion matrix", "precision", "recall", "accuracy", "metric", "mae", "rmse", "mse"),
    ):
        return "chart"
    if _has_any(
        text,
        ("overfitting", "underfitting", "training curve", "validation loss", "learning rate", "loss surface"),
    ):
        return "chart"
    if _has_any(
        text,
        ("deploy", "deployment", "production", "monitor", "drift", "retrain", "rollback", "workflow", "pipeline"),
    ):
        return "workflow"
    if _has_any(
        text,
        ("gradient descent", "forward pass", "backprop", "training loop", "optimizer", "mini-batch"),
    ):
        return "workflow"
    if _has_any(
        text,
        ("compare", "comparison", "versus", " vs ", "difference between", "traditional programming"),
    ):
        return "comparison"
    if _has_any(text, ("spam", "house", "price", "neural network", "cluster", "recommend")):
        return "illustration"
    if _has_any(text, ("misconception", "leakage", "warning", "shortcut")):
        return "emphasis"
    if _has_any(text, ("summary", "recap", "in short")):
        return "summary"
    return "concept"


def expected_visual_types(text: str) -> set[str]:
    """Return every visual family that could reasonably explain the text."""
    types: set[str] = {"concept"}
    if _has_any(text, ("python", "scikit", "sklearn", "dataframe", "fit(", "fit ", "fits ", "predict(", "kmeans")):
        types.update({"code", "workflow"})
    if _has_any(
        text,
        (
            "confusion matrix",
            "precision",
            "recall",
            "accuracy",
            "metric",
            "mae",
            "rmse",
            "mse",
            "loss",
            "curve",
            "overfitting",
            "underfitting",
            "capacity",
            "memorize",
            "bias-variance",
            "cross-validation",
            "fold",
        ),
    ):
        types.update({"chart", "comparison", "workflow"})
    if _has_any(
        text,
        (
            "deploy",
            "deployment",
            "production",
            "monitor",
            "drift",
            "retrain",
            "rollback",
            "workflow",
            "pipeline",
            "gradient descent",
            "forward pass",
            "backprop",
            "training loop",
            "optimizer",
            "optimiser",
            "mini-batch",
            "split",
            "deployment",
            "monitoring",
            "production",
            "الإنتاج",
            "مراقبة",
            "النشر",
            "training set",
            "validation set",
            "test set",
        ),
    ):
        types.update({"workflow", "chart", "code"})
    if _has_any(
        text,
        ("compare", "comparison", "versus", " vs ", "difference between", "traditional programming"),
    ) or (_has_any(text, ("supervised",)) and _has_any(text, ("unsupervised",))):
        types.update({"comparison", "illustration", "workflow"})
    if _has_any(
        text,
        (
            "spam",
            "house",
            "price",
            "neural network",
            "cluster",
            "clustering",
            "recommend",
            "recommender",
            "email",
            "weights",
            "bias",
            "activation function",
            "neuron",
            "بيت",
            "سعر",
            "توصية",
            "تجميع",
        ),
    ):
        types.update({"illustration", "comparison", "workflow"})
    if _has_any(
        text,
        (
            "supervised",
            "classification",
            "regression",
            "reinforcement",
        ),
    ):
        types.update({"comparison", "workflow", "concept", "illustration"})
    if _has_any(
        text,
        (
            "unsupervised",
            "reinforcement",
            "semi-supervised",
            "self-supervised",
            "reward",
            "agent",
            "تقصير",
            "غير مراقب",
        ),
    ):
        types.update({"comparison", "illustration", "workflow", "concept"})
    if _has_any(text, ("generalization", "generalisation", "التعميم", "shortcut")):
        types.update({"chart", "comparison", "concept", "emphasis"})
    if _has_any(text, ("misconception", "leakage", "warning", "shortcut")):
        types.update({"emphasis", "chart", "workflow"})
    if _has_any(text, ("summary", "recap", "in short")):
        types.update({"summary"})
    return types


# ---------------------------------------------------------------------------
# Plan analysis
# ---------------------------------------------------------------------------


def load_scene_set(path: str | Path) -> SceneSet:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    for scene in payload.get("scenes") or []:
        for key in RUNTIME_SCENE_KEYS:
            scene.pop(key, None)
    return SceneSet.model_validate(payload)


def _scene_event_signature(
    event: StoryEvent, actions_by_id: dict[str, DrawingActionSpec]
) -> tuple[Any, ...]:
    parts: list[Any] = [event.visual_type]
    for action_id in event.action_ids:
        action = actions_by_id.get(action_id)
        if action is None or action_id.endswith("-bg"):
            continue
        points = tuple(
            (round(point.x, 3), round(point.y, 3))
            for point in action.points
        )
        parts.append(
            (
                action.action_type,
                (action.label or "").casefold(),
                points,
            )
        )
    return tuple(parts)


def _action_label_text(actions: Sequence[DrawingActionSpec]) -> str:
    return " ".join(
        filter(
            None,
            (
                action.label or ""
                for action in actions
            ),
        )
    )


def _event_text(event: StoryEvent, actions: Sequence[DrawingActionSpec]) -> str:
    return " ".join(
        (
            event.objective,
            event.narration_excerpt,
            " ".join(event.key_terms),
            _action_label_text(actions),
        )
    )


def _event_meaningful(
    event: StoryEvent, actions: Sequence[DrawingActionSpec], thresholds: CoverageThresholds
) -> bool:
    if event.end_seconds - event.start_seconds < thresholds.min_event_seconds:
        return False
    geometry = [
        action
        for action in actions
        if action.action_type not in {"write_text", "write_equation"}
    ]
    labels = [action.label for action in actions if action.label]
    if event.visual_type in {
        "illustration",
        "workflow",
        "comparison",
        "chart",
        "code",
    }:
        return bool(geometry or labels)
    return len(geometry) >= 2 and bool(labels or geometry)


def _concept_represented(
    concept: str,
    matchers: Sequence[str],
    scene: SceneSpec,
    events: Sequence[StoryEvent],
    actions_by_id: dict[str, DrawingActionSpec],
) -> bool:
    families = _CONCEPT_FAMILIES.get(concept, {"concept"})
    for event in events:
        actions = [
            actions_by_id[action_id]
            for action_id in event.action_ids
            if action_id in actions_by_id
        ]
        text = _event_text(event, actions)
        if not _has_any(text, matchers):
            continue
        if event.visual_type in families:
            return True
    return False


def _label_findings(
    scene: SceneSpec,
    actions: Sequence[DrawingActionSpec],
    report: VisualCoverageReport,
) -> None:
    labeled: list[DrawingActionSpec] = []
    for action in actions:
        if not action.label or action.action_type in {"write_text", "write_equation"}:
            continue
        labeled.append(action)
        if len(action.points) < 2 or action.action_type != "draw_rectangle":
            continue
        xs = [point.x for point in action.points]
        ys = [point.y for point in action.points]
        width = max(xs) - min(xs)
        height = max(ys) - min(ys)
        if height < 0.025:
            report.add(
                CoverageFinding(
                    code="label_box_too_short",
                    severity="warning",
                    message=(
                        f"Label {action.label!r} sits in a box only "
                        f"{height:.3f} of the canvas high."
                    ),
                    scene_id=scene.scene_id,
                    start_seconds=round(
                        action.start_fraction * scene.target_duration_seconds, 3
                    ),
                    end_seconds=round(
                        action.end_fraction * scene.target_duration_seconds, 3
                    ),
                )
            )
        if len(action.label) > 22 and width < 0.14:
            report.add(
                CoverageFinding(
                    code="label_too_long_for_box",
                    severity="warning",
                    message=(
                        f"Label {action.label!r} is {len(action.label)} characters "
                        f"wide in a box {width:.3f} of the canvas wide."
                    ),
                    scene_id=scene.scene_id,
                    start_seconds=round(
                        action.start_fraction * scene.target_duration_seconds, 3
                    ),
                    end_seconds=round(
                        action.end_fraction * scene.target_duration_seconds, 3
                    ),
                )
            )
    for index, left in enumerate(labeled):
        for right in labeled[index + 1 :]:
            if left.label == right.label:
                continue
            if len(left.points) < 2 or len(right.points) < 2:
                continue
            if (
                left.end_fraction <= right.start_fraction
                or right.end_fraction <= left.start_fraction
            ):
                continue
            lx = sorted(point.x for point in left.points)
            ly = sorted(point.y for point in left.points)
            rx = sorted(point.x for point in right.points)
            ry = sorted(point.y for point in right.points)
            overlap_x = max(0.0, min(lx[-1], rx[-1]) - max(lx[0], rx[0]))
            overlap_y = max(0.0, min(ly[-1], ry[-1]) - max(ly[0], ry[0]))
            intersection = overlap_x * overlap_y
            smaller = min(
                (lx[-1] - lx[0]) * (ly[-1] - ly[0]),
                (rx[-1] - rx[0]) * (ry[-1] - ry[0]),
            )
            if smaller <= 0 or intersection / smaller < 0.72:
                continue
            report.add(
                CoverageFinding(
                    code="overlapping_labels",
                    severity="warning",
                    message=(
                        f"Labels {left.label!r} and {right.label!r} occupy the "
                        "same diagram area."
                    ),
                    scene_id=scene.scene_id,
                    start_seconds=round(
                        min(left.start_fraction, right.start_fraction)
                        * scene.target_duration_seconds,
                        3,
                    ),
                    end_seconds=round(
                        max(left.end_fraction, right.end_fraction)
                        * scene.target_duration_seconds,
                        3,
                    ),
                )
            )


def evaluate_scene_set(
    scene_set: SceneSet,
    thresholds: CoverageThresholds | None = None,
) -> VisualCoverageReport:
    thresholds = thresholds or CoverageThresholds()
    report = VisualCoverageReport(thresholds=thresholds)

    total_seconds = 0.0
    meaningful_seconds = 0.0
    low_info_seconds = 0.0
    blank_seconds = 0.0
    update_gaps: list[float] = []
    event_count = 0
    relevant_count = 0
    signatures: dict[tuple[Any, ...], int] = {}
    repeated_events = 0
    concept_total = 0
    concept_represented = 0
    missing_concepts: list[str] = []

    for scene in scene_set.ordered_scenes:
        duration = float(scene.target_duration_seconds)
        total_seconds += duration
        events = sorted(scene.visual.story_events, key=lambda item: item.start_seconds)
        actions_by_id = {
            action.action_id: action for action in scene.visual.drawing_actions
        }
        scene_meaningful = 0.0
        scene_low_info = 0.0
        scene_relevant = 0
        previous_end = 0.0
        previous_signature: tuple[Any, ...] | None = None
        scene_updates: list[float] = []

        if not events:
            blank_seconds += duration
            report.add(
                CoverageFinding(
                    code="missing_story_events",
                    severity="error",
                    message="Scene has no narration-linked story events.",
                    scene_id=scene.scene_id,
                    start_seconds=0.0,
                    end_seconds=duration,
                )
            )

        for event in events:
            event_count += 1
            if event.start_seconds - previous_end > 1.0:
                gap = event.start_seconds - previous_end
                blank_seconds += gap
                report.add(
                    CoverageFinding(
                        code="uncovered_narration_gap",
                        severity="error" if gap > thresholds.max_blank_interval else "warning",
                        message=f"{gap:.1f}s of narration has no visual event.",
                        scene_id=scene.scene_id,
                        start_seconds=round(previous_end, 3),
                        end_seconds=round(event.start_seconds, 3),
                    )
                )
            previous_end = max(previous_end, event.end_seconds)
            if event.start_fraction < 0 or event.end_fraction > 1.000001:
                report.add(
                    CoverageFinding(
                        code="event_outside_scene",
                        severity="error",
                        message="Story event fraction lies outside [0, 1].",
                        scene_id=scene.scene_id,
                        start_seconds=event.start_seconds,
                        end_seconds=event.end_seconds,
                    )
                )
            actions = [
                actions_by_id[action_id]
                for action_id in event.action_ids
                if action_id in actions_by_id
            ]
            meaningful = _event_meaningful(event, actions, thresholds)
            event_seconds = max(0.0, event.end_seconds - event.start_seconds)
            if meaningful:
                meaningful_seconds += event_seconds
                scene_meaningful += event_seconds
            else:
                low_info_seconds += event_seconds
                scene_low_info += event_seconds
                report.add(
                    CoverageFinding(
                        code="low_information_event",
                        severity="warning",
                        message=(
                            f"{event.visual_type} event has only text or too few "
                            "visual elements to count as meaningful coverage."
                        ),
                        scene_id=scene.scene_id,
                        start_seconds=event.start_seconds,
                        end_seconds=event.end_seconds,
                    )
                )
            expected_types = expected_visual_types(event.narration_excerpt)
            relevant = any(
                event.visual_type in _COMPATIBLE_TYPES.get(expected, {expected})
                for expected in expected_types
            )
            expected = expected_visual_type(event.narration_excerpt)
            if relevant:
                relevant_count += 1
                scene_relevant += 1
            else:
                report.add(
                    CoverageFinding(
                        code="narration_visual_mismatch",
                        severity="warning",
                        message=(
                            f"Event is {event.visual_type!r} but narration implies "
                            f"{expected!r}: {event.narration_excerpt[:120]!r}"
                        ),
                        scene_id=scene.scene_id,
                        start_seconds=event.start_seconds,
                        end_seconds=event.end_seconds,
                    )
                )
            signature = _scene_event_signature(event, actions_by_id)
            signatures[signature] = signatures.get(signature, 0) + 1
            scene_updates.append(event.start_seconds)
            if signature == previous_signature:
                repeated_events += 1
            previous_signature = signature
        if previous_end < duration - 1.0:
            gap = duration - previous_end
            blank_seconds += gap
            report.add(
                CoverageFinding(
                    code="uncovered_scene_tail",
                    severity="error" if gap > thresholds.max_blank_interval else "warning",
                    message=f"{gap:.1f}s at the end of the scene has no visual event.",
                    scene_id=scene.scene_id,
                    start_seconds=round(previous_end, 3),
                    end_seconds=round(duration, 3),
                )
            )

        # Update gaps include the start and end of the scene.
        points = [0.0, *sorted(scene_updates), duration]
        gaps = [
            max(0.0, right - left)
            for left, right in zip(points, points[1:])
        ]
        update_gaps.extend(gaps)
        scene_max_gap = max(gaps) if gaps else duration
        scene_avg_gap = (
            sum(gaps) / len(gaps) if gaps else duration
        )
        if scene_max_gap > thresholds.max_update_gap:
            report.add(
                CoverageFinding(
                    code="long_visual_hold",
                    severity="warning",
                    message=(
                        f"Longest interval without a meaningful visual update is "
                        f"{scene_max_gap:.1f}s."
                    ),
                    scene_id=scene.scene_id,
                )
            )

        narration = " ".join(
            [
                scene.narration,
                *[segment.text for segment in scene.narration_segments],
            ]
        )
        for concept, matchers in _CONCEPTS.items():
            if not _has_any(narration, matchers):
                continue
            concept_total += 1
            if _concept_represented(
                concept, matchers, scene, events, actions_by_id
            ):
                concept_represented += 1
            else:
                missing_concepts.append(f"{scene.scene_id}:{concept}")
                report.add(
                    CoverageFinding(
                        code="missing_key_concept",
                        severity="warning",
                        message=(
                            f"Key concept {concept!r} is narrated but has no "
                            "matching visual."
                        ),
                        scene_id=scene.scene_id,
                    )
                )

        _label_findings(scene, scene.visual.drawing_actions, report)

        report.scene_metrics.append(
            {
                "scene_id": scene.scene_id,
                "duration_seconds": round(duration, 3),
                "events": len(events),
                "meaningful_coverage": round(
                    scene_meaningful / duration if duration else 0.0, 4
                ),
                "low_information_seconds": round(scene_low_info, 3),
                "average_update_gap": round(scene_avg_gap, 3),
                "max_update_gap": round(scene_max_gap, 3),
                "relevance_ratio": round(
                    scene_relevant / len(events) if events else 0.0, 4
                ),
            }
        )

    duplicate_events = sum(
        count - 1 for count in signatures.values() if count > 1
    )
    average_update_gap = (
        sum(update_gaps) / len(update_gaps) if update_gaps else total_seconds
    )
    max_update_gap = max(update_gaps) if update_gaps else total_seconds
    metrics = {
        "total_seconds": round(total_seconds, 3),
        "event_count": event_count,
        "meaningful_coverage": round(
            meaningful_seconds / total_seconds if total_seconds else 0.0, 4
        ),
        "low_information_ratio": round(
            low_info_seconds / total_seconds if total_seconds else 0.0, 4
        ),
        "uncovered_seconds": round(blank_seconds, 3),
        "average_update_gap": round(average_update_gap, 3),
        "max_update_gap": round(max_update_gap, 3),
        "relevance_ratio": round(
            relevant_count / event_count if event_count else 0.0, 4
        ),
        "repetition_ratio": round(
            repeated_events / event_count if event_count else 0.0, 4
        ),
        "duplicate_signature_ratio": round(
            duplicate_events / event_count if event_count else 0.0, 4
        ),
        "repeated_consecutive_events": repeated_events,
        "key_concept_coverage": round(
            concept_represented / concept_total if concept_total else 1.0, 4
        ),
        "key_concepts_total": concept_total,
        "missing_key_concepts": missing_concepts,
    }
    report.metrics = metrics

    if metrics["meaningful_coverage"] < thresholds.min_meaningful_coverage:
        report.add(
            CoverageFinding(
                code="insufficient_visual_coverage",
                severity="error",
                message=(
                    f"Meaningful visual coverage is "
                    f"{metrics['meaningful_coverage']:.1%}; requires "
                    f"{thresholds.min_meaningful_coverage:.0%}."
                ),
            )
        )
    if metrics["average_update_gap"] > thresholds.max_average_update_gap:
        report.add(
            CoverageFinding(
                code="average_update_gap_too_long",
                severity="error",
                message=(
                    f"Average visual update gap is "
                    f"{metrics['average_update_gap']:.1f}s; limit is "
                    f"{thresholds.max_average_update_gap:.1f}s."
                ),
            )
        )
    if metrics["max_update_gap"] > thresholds.max_update_gap:
        report.add(
            CoverageFinding(
                code="max_update_gap_too_long",
                severity="error",
                message=(
                    f"Maximum visual update gap is "
                    f"{metrics['max_update_gap']:.1f}s; limit is "
                    f"{thresholds.max_update_gap:.1f}s."
                ),
            )
        )
    if metrics["low_information_ratio"] > thresholds.max_low_info_ratio:
        report.add(
            CoverageFinding(
                code="low_information_ratio_too_high",
                severity="error",
                message=(
                    f"Low-information time is "
                    f"{metrics['low_information_ratio']:.1%}; limit is "
                    f"{thresholds.max_low_info_ratio:.0%}."
                ),
            )
        )
    if metrics["key_concept_coverage"] < thresholds.min_key_concept_coverage:
        report.add(
            CoverageFinding(
                code="key_concept_coverage_too_low",
                severity="error",
                message=(
                    f"Only {metrics['key_concept_coverage']:.1%} of key concepts "
                    "have a matching visual."
                ),
            )
        )
    if metrics["relevance_ratio"] < thresholds.min_relevance_ratio:
        report.add(
            CoverageFinding(
                code="relevance_ratio_too_low",
                severity="error",
                message=(
                    f"Only {metrics['relevance_ratio']:.1%} of events visually "
                    "match their narration."
                ),
            )
        )
    if metrics["repetition_ratio"] > thresholds.max_repetition_ratio:
        report.add(
            CoverageFinding(
                code="consecutive_visual_repetition",
                severity="warning",
                message=(
                    f"Consecutive duplicate visuals account for "
                    f"{metrics['repetition_ratio']:.1%} of events; limit is "
                    f"{thresholds.max_repetition_ratio:.0%}."
                ),
            )
        )
    if (
        metrics["duplicate_signature_ratio"]
        > thresholds.max_duplicate_signature_ratio
    ):
        report.add(
            CoverageFinding(
                code="visual_repetition_too_high",
                severity="error",
                message=(
                    f"Repeated visual signatures account for "
                    f"{metrics['duplicate_signature_ratio']:.1%} of events; "
                    f"limit is {thresholds.max_duplicate_signature_ratio:.0%}."
                ),
            )
        )
    return report


# ---------------------------------------------------------------------------
# Rendered-frame analysis
# ---------------------------------------------------------------------------


def _panel_bounds(
    width: int, height: int, panel: tuple[float, float, float, float]
) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = panel
    return (
        max(0, int(x0 * width)),
        max(0, int(y0 * height)),
        min(width, int(x1 * width)),
        min(height, int(y1 * height)),
    )


def frame_visual_stats(
    pixels: bytes,
    width: int,
    height: int,
    panel: tuple[float, float, float, float] = (0.50, 0.18, 0.96, 0.84),
) -> dict[str, float]:
    """Measure ink and edges inside the visual panel of one RGB frame."""
    x0, y0, x1, y1 = _panel_bounds(width, height, panel)
    if x1 <= x0 or y1 <= y0:
        return {"ink_fraction": 0.0, "edge_density": 0.0, "unique_colors": 0.0}

    def pixel(x: int, y: int) -> tuple[int, int, int]:
        offset = (y * width + x) * 3
        return (pixels[offset], pixels[offset + 1], pixels[offset + 2])

    background = pixel(min(width - 1, x1 + 2), min(height - 1, y1 + 2))
    ink = 0
    edges = 0
    colors: set[tuple[int, int, int]] = set()
    total = 0
    previous_row: list[tuple[int, int, int]] = []
    for y in range(y0, y1):
        row: list[tuple[int, int, int]] = []
        for x in range(x0, x1):
            color = pixel(x, y)
            row.append(color)
            colors.add(color)
            total += 1
            if sum(abs(color[i] - background[i]) for i in range(3)) > 36:
                ink += 1
            if previous_row and x > x0:
                previous = previous_row[x - x0 - 1]
                if sum(abs(color[i] - previous[i]) for i in range(3)) > 80:
                    edges += 1
        previous_row = row
    return {
        "ink_fraction": ink / max(1, total),
        "edge_density": edges / max(1, total),
        "unique_colors": float(min(len(colors), 4096)),
    }


def _run_findings(
    scene_id: str | None,
    states: Sequence[str],
    sample_fps: float,
    color: str,
    report: VisualCoverageReport,
    *,
    max_blank_seconds: float = 6.0,
) -> list[tuple[float, float]]:
    findings: list[tuple[float, float]] = []
    start: int | None = None
    for index, state in enumerate(states + ["ok"]):
        if state == color and start is None:
            start = index
        elif state != color and start is not None:
            begin_seconds = start / sample_fps
            end_seconds = index / sample_fps
            findings.append((begin_seconds, end_seconds))
            duration = end_seconds - begin_seconds
            report.add(
                CoverageFinding(
                    code="blank_screen_interval" if color == "blank" else "low_information_frames",
                    severity=(
                        "error"
                        if color == "blank" and duration > max_blank_seconds
                        else "warning"
                    ),
                    message=(
                        f"Rendered frames are {color} for "
                        f"{duration:.1f}s."
                    ),
                    scene_id=scene_id,
                    start_seconds=round(begin_seconds, 3),
                    end_seconds=round(end_seconds, 3),
                )
            )
            start = None
    return findings


def analyze_video_frames(
    video_path: str | Path,
    report: VisualCoverageReport | None = None,
    thresholds: CoverageThresholds | None = None,
) -> VisualCoverageReport:
    """Sample a rendered video and detect blank, low-ink, and static stretches."""
    thresholds = thresholds or CoverageThresholds()
    report = report or VisualCoverageReport(thresholds=thresholds)
    frame_width, frame_height = 240, 135
    fps = max(0.05, thresholds.frame_sample_fps)
    command = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        str(video_path),
        "-vf",
        f"fps={fps},scale={frame_width}:{frame_height}",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-",
    ]
    frame_bytes = frame_width * frame_height * 3
    states: list[str] = []
    ink_values: list[float] = []
    previous: bytes | None = None
    static_run = 0
    static_seconds: list[tuple[float, float]] = []
    longest_static = 0.0
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert process.stdout is not None
    try:
        while True:
            chunk = process.stdout.read(frame_bytes)
            if len(chunk) < frame_bytes:
                break
            stats = frame_visual_stats(
                chunk,
                frame_width,
                frame_height,
                thresholds.frame_panel,
            )
            ink_values.append(stats["ink_fraction"])
            if (
                stats["ink_fraction"] < thresholds.frame_blank_ink
                and stats["edge_density"] < thresholds.frame_blank_edges
            ):
                states.append("blank")
            elif stats["ink_fraction"] < thresholds.frame_low_ink:
                states.append("low")
            else:
                states.append("ok")
            if previous == chunk:
                static_run += 1
            else:
                if static_run:
                    begin = (len(states) - static_run - 1) / fps
                    end = (len(states) - 1) / fps
                    if end - begin >= thresholds.frame_static_seconds:
                        static_seconds.append((begin, end))
                        longest_static = max(longest_static, end - begin)
                static_run = 0
                previous = chunk
    finally:
        process.stdout.close()
        stderr = process.stderr.read().decode("utf-8", "replace") if process.stderr else ""
        process.wait()
    if static_run:
        begin = (len(states) - static_run) / fps
        end = len(states) / fps
        if end - begin >= thresholds.frame_static_seconds:
            static_seconds.append((begin, end))
            longest_static = max(longest_static, end - begin)
    blank_runs = _run_findings(
        None,
        states,
        fps,
        "blank",
        report,
        max_blank_seconds=thresholds.max_blank_interval,
    )
    low_runs = _run_findings(None, states, fps, "low", report)
    for begin, end in static_seconds:
        report.add(
            CoverageFinding(
                code="static_visual_interval",
                severity="warning",
                message=(
                    f"Rendered frames are pixel-identical for {end - begin:.1f}s."
                ),
                start_seconds=round(begin, 3),
                end_seconds=round(end, 3),
            )
        )
    total = len(states)
    # Isolated low/blank samples at 0.2 fps usually represent a short reveal
    # transition, not a sustained empty screen. Only runs of two or more
    # samples (about ten seconds) count against the coverage threshold.
    def sustained_frames(target: str) -> int:
        count = 0
        run = 0
        for state in states + ["ok"]:
            if state == target:
                run += 1
            else:
                if run >= 2:
                    count += run
                run = 0
        return count

    blank_frames = sustained_frames("blank")
    low_frames = sustained_frames("low")
    report.metrics.update(
        {
            "frame_sample_fps": fps,
            "frames_sampled": total,
            "blank_frame_ratio": round(blank_frames / total if total else 0.0, 4),
            "raw_blank_frame_ratio": round(
                sum(1 for state in states if state == "blank") / total
                if total
                else 0.0,
                4,
            ),
            "low_information_frame_ratio": round(
                low_frames / total if total else 0.0, 4
            ),
            "raw_low_information_frame_ratio": round(
                sum(1 for state in states if state == "low") / total
                if total
                else 0.0,
                4,
            ),
            "longest_static_seconds": round(longest_static, 3),
            "mean_panel_ink": round(
                sum(ink_values) / len(ink_values) if ink_values else 0.0, 4
            ),
            "blank_intervals": blank_runs,
            "low_information_intervals": low_runs,
            "static_intervals": static_seconds,
            "ffmpeg_stderr": stderr[-2000:] if stderr else "",
        }
    )
    if blank_runs and max(end - begin for begin, end in blank_runs) > thresholds.max_blank_interval:
        report.add(
            CoverageFinding(
                code="blank_interval_too_long",
                severity="error",
                message="At least one rendered blank interval exceeds the limit.",
            )
        )
    if total and low_frames / total > thresholds.max_low_info_ratio:
        report.add(
            CoverageFinding(
                code="low_information_frames_too_common",
                severity="error",
                message=(
                    f"{low_frames / total:.1%} of sampled frames are low-information; "
                    f"limit is {thresholds.max_low_info_ratio:.0%}."
                ),
            )
        )
    return report


__all__ = [
    "CoverageFinding",
    "CoverageThresholds",
    "VisualCoverageReport",
    "analyze_video_frames",
    "evaluate_scene_set",
    "expected_visual_type",
    "frame_visual_stats",
    "load_scene_set",
]
