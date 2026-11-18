"""Explicit, reviewable source-figure usage decisions.

Responsibility: turn grounded figure associations into explicit render/review
decisions instead of letting a renderer display every extracted image.
Workflow: after ``associate_figures`` and lesson planning, before scene
adaptation; user-review overrides are merged here.
Inputs: ``FigureAssociation`` records and optional reviewed decisions.
Outputs: immutable ``FigureUsageDecision`` records with reasons.
Interacts with: PDF workflow, web figure-review API, and scene figure attachment.

Conservative defaults are intentional:
- confirmed associations may display the source figure;
- probable associations are preserved for review, not rendered;
- unmapped figures are ignored;
- an override that renders a probable/unmapped figure must be explicitly
  reviewed by a user.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from .figure_mapping import FigureAssociation

FIGURE_USAGE_VALUES = frozenset(
    {
        "display_source_figure",
        "source_with_explanation",
        "explain_with_generated_diagram",
        "preserve_for_review",
        "ignore",
    }
)
FIGURE_LAYOUT_VALUES = frozenset(
    {"auto", "full_width", "source_with_caption", "side_by_side", "highlight"}
)
_RENDER_USAGES = frozenset({"display_source_figure", "source_with_explanation"})


class FigureDecisionError(ValueError):
    """A figure usage decision is invalid or unauthorized."""


@dataclass(frozen=True, slots=True)
class FigureUsageDecision:
    figure_id: str
    usage: str
    layout: str = "auto"
    reviewed: bool = False
    reason: str = ""
    scene_id: str | None = None
    highlight_box: tuple[float, float, float, float] | None = None

    def __post_init__(self) -> None:
        if not str(self.figure_id or "").strip():
            raise FigureDecisionError("figure_id must not be blank")
        if self.usage not in FIGURE_USAGE_VALUES:
            raise FigureDecisionError(
                "usage must be one of: " + ", ".join(sorted(FIGURE_USAGE_VALUES))
            )
        if self.layout not in FIGURE_LAYOUT_VALUES:
            raise FigureDecisionError(
                "layout must be one of: " + ", ".join(sorted(FIGURE_LAYOUT_VALUES))
            )
        if self.scene_id is not None and not str(self.scene_id).strip():
            raise FigureDecisionError("scene_id must not be blank when supplied")
        if self.highlight_box is not None:
            if len(self.highlight_box) != 4:
                raise FigureDecisionError("highlight_box must contain four values")
            x, y, width, height = (float(value) for value in self.highlight_box)
            if x < 0 or y < 0 or width <= 0 or height <= 0:
                raise FigureDecisionError("highlight_box values must be positive")
            if x + width > 1.000001 or y + height > 1.000001:
                raise FigureDecisionError("highlight_box must stay inside the image")
            object.__setattr__(self, "highlight_box", (x, y, width, height))

    @property
    def renders_source(self) -> bool:
        return self.usage in _RENDER_USAGES

    def to_dict(self) -> dict[str, Any]:
        return {
            "figure_id": self.figure_id,
            "usage": self.usage,
            "layout": self.layout,
            "reviewed": self.reviewed,
            "reason": self.reason,
            "scene_id": self.scene_id,
            "highlight_box": list(self.highlight_box) if self.highlight_box else None,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "FigureUsageDecision":
        if not isinstance(data, Mapping):
            raise FigureDecisionError("figure decision must be an object")
        box = data.get("highlight_box")
        if isinstance(box, list):
            box = tuple(box)
        return cls(
            figure_id=str(data.get("figure_id") or "").strip(),
            usage=str(data.get("usage") or "").strip(),
            layout=str(data.get("layout") or "auto").strip(),
            reviewed=bool(data.get("reviewed", False)),
            reason=str(data.get("reason") or "").strip()[:600],
            scene_id=(
                str(data.get("scene_id")).strip()
                if data.get("scene_id") not in {None, ""}
                else None
            ),
            highlight_box=box,
        )


def _default_decision(association: FigureAssociation) -> FigureUsageDecision:
    if association.status == "confirmed" and association.scene_ids:
        return FigureUsageDecision(
            figure_id=association.figure_id,
            usage="display_source_figure",
            layout="auto",
            reviewed=False,
            reason=(
                "Automatic: the extractor confirmed the caption/reference and a "
                "lesson scene cites the containing excerpt."
            ),
        )
    if association.status == "confirmed":
        return FigureUsageDecision(
            figure_id=association.figure_id,
            usage="preserve_for_review",
            reviewed=False,
            reason=(
                "Confirmed figure has no lesson scene citing its source excerpt; "
                "kept available for review instead of forcing it into a scene."
            ),
        )
    if association.status == "probable":
        return FigureUsageDecision(
            figure_id=association.figure_id,
            usage="preserve_for_review",
            reviewed=False,
            reason=(
                "Probable association only; source figures require explicit review "
                "before they are rendered."
            ),
        )
    return FigureUsageDecision(
        figure_id=association.figure_id,
        usage="ignore",
        reviewed=False,
        reason="Unmapped figure is not used as educational content.",
    )


def build_figure_decisions(
    associations: Iterable[FigureAssociation],
    overrides: Iterable[FigureUsageDecision | Mapping[str, Any]] = (),
) -> tuple[FigureUsageDecision, ...]:
    """Merge automatic decisions with explicit, reviewed user overrides.

    Rendering a probable or unmapped association is refused unless the override
    is marked reviewed. Invalid or unknown figure IDs are rejected so a stale
    review cannot silently affect a different extraction.
    """
    association_list = list(associations)
    by_id = {item.figure_id: item for item in association_list}
    if len(by_id) != len(association_list):
        raise FigureDecisionError("duplicate figure associations")
    normalized: dict[str, FigureUsageDecision] = {}
    for raw in overrides:
        decision = (
            raw
            if isinstance(raw, FigureUsageDecision)
            else FigureUsageDecision.from_dict(raw)
        )
        if decision.figure_id not in by_id:
            raise FigureDecisionError(
                f"figure decision references unknown figure {decision.figure_id!r}"
            )
        normalized[decision.figure_id] = decision

    decisions: list[FigureUsageDecision] = []
    for association in association_list:
        decision = normalized.get(association.figure_id)
        if decision is None:
            decisions.append(_default_decision(association))
            continue
        if decision.renders_source:
            if (
                association.status != "confirmed"
                and not decision.reviewed
            ):
                raise FigureDecisionError(
                    f"figure {association.figure_id!r} has a "
                    f"{association.status} association and cannot be rendered "
                    "without explicit review"
                )
            if association.status == "unmapped" and not decision.reviewed:
                raise FigureDecisionError(
                    f"unmapped figure {association.figure_id!r} cannot be rendered"
                )
        decisions.append(decision)
    return tuple(decisions)


__all__ = [
    "FIGURE_LAYOUT_VALUES",
    "FIGURE_USAGE_VALUES",
    "FigureDecisionError",
    "FigureUsageDecision",
    "build_figure_decisions",
]
