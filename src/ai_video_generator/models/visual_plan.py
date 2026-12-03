"""Provider-neutral visual-plan and explanation-panel contracts for one scene.

Responsibility: describe the teaching visuals, examples, analogies, diagrams,
and the synchronized Key Idea explanation cards a scene needs, together with
stable references to the script, key points, and source excerpts that justify
them.
Workflow: produced by the Example & Visual Agent and consumed by the Scene
Packager and renderer alongside the script and whiteboard plan.
Inputs: stable visual identifiers, visual purpose and kind, learner-facing
descriptions, per-segment explanation cards, and references to existing scene
contracts.
Outputs: immutable ``VisualPlan``, ``VisualItem``, and ``ExplanationCard``
objects with stable JSON serialization.
Interacts with: ``models.scene``, ``models.source``, ``models.lesson_plan``, the
whiteboard contracts, and downstream packaging.

Ownership boundaries: this module describes *what* should be shown and explained,
not *how* to draw or render it. It contains no board coordinates, drawing
primitives, timestamps, provider prompts, generated asset URLs, or rendering
instructions. The Whiteboard Director owns layout and spatial execution; the
Scene Packager owns provider-neutral composition; the renderer owns execution.

External asset storage and retrieval do not exist in the current architecture.
Visual items therefore describe intent and required on-screen text only; they do
not carry asset identifiers or URLs.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from .base import (
    ContractError,
    ContractModel,
    ensure_sequence,
    optional_text,
    require_enum,
    require_id,
    require_id_tuple,
    require_keys,
    require_text,
    require_text_tuple,
    require_unique,
)

# 1.0 remains the wire version so accepted v2 artifacts still load. Policy 3.0.0
# adds the optional ``explanations`` field without breaking older plans.
VISUAL_PLAN_SCHEMA_VERSION = "1.0"

SUPPORTED_VISUAL_PLAN_SCHEMA_VERSIONS = frozenset({VISUAL_PLAN_SCHEMA_VERSION})

MAX_VISUAL_DESCRIPTION_LENGTH = 2_000
MAX_VISUAL_EXACT_TEXT_LENGTH = 2_000
MAX_VISUAL_ACCESSIBILITY_NOTES = 20
MAX_VISUAL_ACCESSIBILITY_NOTE_LENGTH = 1_000

MAX_EXPLANATION_CARDS = 12
MAX_EXPLANATION_SEGMENTS = 3
MAX_EXPLANATION_TITLE_LENGTH = 160
MAX_EXPLANATION_DEFINITION_LENGTH = 700
MAX_HOW_IT_WORKS_STEPS = 5
MIN_HOW_IT_WORKS_STEPS = 2
MAX_HOW_IT_WORKS_STEP_LENGTH = 320
MAX_KEY_TERMS = 6
MAX_KEY_TERM_LENGTH = 220
MAX_EXPLANATION_RELATIONSHIP_LENGTH = 500
MAX_EXPLANATION_FORMULA_LENGTH = 300
MAX_EXPLANATION_EXAMPLE_LENGTH = 600
MAX_EXPLANATION_TAKEAWAY_LENGTH = 400
MAX_EXPLANATION_WHY_LENGTH = 500


class VisualPurpose(str, Enum):
    """Pedagogical reason for showing a visual."""

    EXPLAIN_CONCEPT = "explain_concept"
    ILLUSTRATE_EXAMPLE = "illustrate_example"
    SHOW_PROCESS = "show_process"
    COMPARE_ALTERNATIVES = "compare_alternatives"
    SUMMARIZE_KEY_IDEA = "summarize_key_idea"


class VisualKind(str, Enum):
    """Category of teaching visual requested for a scene."""

    DIAGRAM = "diagram"
    REAL_WORLD_EXAMPLE = "real_world_example"
    ANALOGY = "analogy"
    ILLUSTRATION = "illustration"
    CHART = "chart"
    OTHER = "other"


def _unique_id_tuple(value: Any, field: str) -> tuple[str, ...]:
    """Validate an optional identifier sequence without normalizing it."""
    identifiers = require_id_tuple(value, field)
    require_unique(identifiers, field)
    return identifiers


@dataclass(frozen=True, slots=True)
class ExplanationCard(ContractModel):
    """A synchronized, learner-facing Key Idea panel entry.

    ``segment_ids`` ties the card to the narration time range. The renderer
    shows the card whose segments include the active narration segment, so the
    panel never describes a concept before or after the narrator does.
    """

    explanation_id: str
    segment_ids: tuple[str, ...]
    title: str
    definition: str
    how_it_works: tuple[str, ...]
    takeaway: str
    key_terms: tuple[str, ...] = ()
    relationship: str | None = None
    formula: str | None = None
    example: str | None = None
    why_it_matters: str | None = None

    def __post_init__(self) -> None:
        require_id(self.explanation_id, "explanation.explanation_id")
        segments = require_id_tuple(
            self.segment_ids,
            "explanation.segment_ids",
            min_items=1,
            max_items=MAX_EXPLANATION_SEGMENTS,
        )
        require_unique(segments, "explanation.segment_ids")
        object.__setattr__(self, "segment_ids", segments)
        require_text(
            self.title,
            "explanation.title",
            max_length=MAX_EXPLANATION_TITLE_LENGTH,
        )
        require_text(
            self.definition,
            "explanation.definition",
            max_length=MAX_EXPLANATION_DEFINITION_LENGTH,
        )
        steps = require_text_tuple(
            self.how_it_works,
            "explanation.how_it_works",
            min_items=MIN_HOW_IT_WORKS_STEPS,
            max_items=MAX_HOW_IT_WORKS_STEPS,
            max_length=MAX_HOW_IT_WORKS_STEP_LENGTH,
        )
        object.__setattr__(self, "how_it_works", steps)
        terms = require_text_tuple(
            self.key_terms,
            "explanation.key_terms",
            max_items=MAX_KEY_TERMS,
            max_length=MAX_KEY_TERM_LENGTH,
        )
        object.__setattr__(self, "key_terms", terms)
        require_text(
            self.takeaway,
            "explanation.takeaway",
            max_length=MAX_EXPLANATION_TAKEAWAY_LENGTH,
        )
        optional_text(
            self.relationship,
            "explanation.relationship",
            max_length=MAX_EXPLANATION_RELATIONSHIP_LENGTH,
        )
        optional_text(
            self.formula,
            "explanation.formula",
            max_length=MAX_EXPLANATION_FORMULA_LENGTH,
        )
        optional_text(
            self.example,
            "explanation.example",
            max_length=MAX_EXPLANATION_EXAMPLE_LENGTH,
        )
        optional_text(
            self.why_it_matters,
            "explanation.why_it_matters",
            max_length=MAX_EXPLANATION_WHY_LENGTH,
        )

    @classmethod
    def from_dict(cls, data: Any) -> "ExplanationCard":
        mapping = require_keys(
            data,
            allowed={
                "explanation_id",
                "segment_ids",
                "title",
                "definition",
                "how_it_works",
                "takeaway",
                "key_terms",
                "relationship",
                "formula",
                "example",
                "why_it_matters",
            },
            required={
                "explanation_id",
                "segment_ids",
                "title",
                "definition",
                "how_it_works",
                "takeaway",
            },
            field="explanation",
        )
        return cls(
            explanation_id=require_id(
                mapping["explanation_id"], "explanation.explanation_id"
            ),
            segment_ids=require_id_tuple(
                mapping["segment_ids"],
                "explanation.segment_ids",
                min_items=1,
                max_items=MAX_EXPLANATION_SEGMENTS,
            ),
            title=require_text(
                mapping["title"],
                "explanation.title",
                max_length=MAX_EXPLANATION_TITLE_LENGTH,
            ),
            definition=require_text(
                mapping["definition"],
                "explanation.definition",
                max_length=MAX_EXPLANATION_DEFINITION_LENGTH,
            ),
            how_it_works=require_text_tuple(
                mapping["how_it_works"],
                "explanation.how_it_works",
                min_items=MIN_HOW_IT_WORKS_STEPS,
                max_items=MAX_HOW_IT_WORKS_STEPS,
                max_length=MAX_HOW_IT_WORKS_STEP_LENGTH,
            ),
            takeaway=require_text(
                mapping["takeaway"],
                "explanation.takeaway",
                max_length=MAX_EXPLANATION_TAKEAWAY_LENGTH,
            ),
            key_terms=require_text_tuple(
                mapping.get("key_terms", []),
                "explanation.key_terms",
                max_items=MAX_KEY_TERMS,
                max_length=MAX_KEY_TERM_LENGTH,
            ),
            relationship=optional_text(
                mapping.get("relationship"),
                "explanation.relationship",
                max_length=MAX_EXPLANATION_RELATIONSHIP_LENGTH,
            ),
            formula=optional_text(
                mapping.get("formula"),
                "explanation.formula",
                max_length=MAX_EXPLANATION_FORMULA_LENGTH,
            ),
            example=optional_text(
                mapping.get("example"),
                "explanation.example",
                max_length=MAX_EXPLANATION_EXAMPLE_LENGTH,
            ),
            why_it_matters=optional_text(
                mapping.get("why_it_matters"),
                "explanation.why_it_matters",
                max_length=MAX_EXPLANATION_WHY_LENGTH,
            ),
        )


@dataclass(frozen=True, slots=True)
class VisualItem(ContractModel):
    """One ordered teaching-visual request within a scene.

    Only ``visual_id``, ``purpose``, ``kind``, and ``description`` are required.
    References to narration segments, key points, and source excerpts are
    optional because a visual may span the whole scene or be self-explanatory.
    ``exact_text`` preserves labels, formulas, and code exactly as supplied; the
    contract never normalizes that text.
    """

    visual_id: str
    purpose: VisualPurpose
    kind: VisualKind
    description: str
    segment_ids: tuple[str, ...] = ()
    key_point_ids: tuple[str, ...] = ()
    source_ids: tuple[str, ...] = ()
    exact_text: tuple[str, ...] = ()
    accessibility_notes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        require_id(self.visual_id, "visual_item.visual_id")
        if not isinstance(self.purpose, VisualPurpose):
            object.__setattr__(
                self,
                "purpose",
                require_enum(
                    self.purpose, VisualPurpose, "visual_item.purpose"
                ),
            )
        if not isinstance(self.kind, VisualKind):
            object.__setattr__(
                self,
                "kind",
                require_enum(self.kind, VisualKind, "visual_item.kind"),
            )
        require_text(
            self.description,
            "visual_item.description",
            max_length=MAX_VISUAL_DESCRIPTION_LENGTH,
        )
        object.__setattr__(
            self,
            "segment_ids",
            _unique_id_tuple(self.segment_ids, "visual_item.segment_ids"),
        )
        object.__setattr__(
            self,
            "key_point_ids",
            _unique_id_tuple(self.key_point_ids, "visual_item.key_point_ids"),
        )
        object.__setattr__(
            self,
            "source_ids",
            _unique_id_tuple(self.source_ids, "visual_item.source_ids"),
        )
        object.__setattr__(
            self,
            "exact_text",
            require_text_tuple(
                self.exact_text,
                "visual_item.exact_text",
                max_length=MAX_VISUAL_EXACT_TEXT_LENGTH,
            ),
        )
        object.__setattr__(
            self,
            "accessibility_notes",
            require_text_tuple(
                self.accessibility_notes,
                "visual_item.accessibility_notes",
                max_items=MAX_VISUAL_ACCESSIBILITY_NOTES,
                max_length=MAX_VISUAL_ACCESSIBILITY_NOTE_LENGTH,
            ),
        )

    @classmethod
    def from_dict(cls, data: Any) -> "VisualItem":
        mapping = require_keys(
            data,
            allowed={
                "visual_id",
                "purpose",
                "kind",
                "description",
                "segment_ids",
                "key_point_ids",
                "source_ids",
                "exact_text",
                "accessibility_notes",
            },
            required={"visual_id", "purpose", "kind", "description"},
            field="visual_item",
        )
        return cls(
            visual_id=require_id(
                mapping["visual_id"], "visual_item.visual_id"
            ),
            purpose=require_enum(
                mapping["purpose"], VisualPurpose, "visual_item.purpose"
            ),
            kind=require_enum(
                mapping["kind"], VisualKind, "visual_item.kind"
            ),
            description=require_text(
                mapping["description"],
                "visual_item.description",
                max_length=MAX_VISUAL_DESCRIPTION_LENGTH,
            ),
            segment_ids=_unique_id_tuple(
                mapping.get("segment_ids", []), "visual_item.segment_ids"
            ),
            key_point_ids=_unique_id_tuple(
                mapping.get("key_point_ids", []),
                "visual_item.key_point_ids",
            ),
            source_ids=_unique_id_tuple(
                mapping.get("source_ids", []), "visual_item.source_ids"
            ),
            exact_text=require_text_tuple(
                mapping.get("exact_text", []),
                "visual_item.exact_text",
                max_length=MAX_VISUAL_EXACT_TEXT_LENGTH,
            ),
            accessibility_notes=require_text_tuple(
                mapping.get("accessibility_notes", []),
                "visual_item.accessibility_notes",
                max_items=MAX_VISUAL_ACCESSIBILITY_NOTES,
                max_length=MAX_VISUAL_ACCESSIBILITY_NOTE_LENGTH,
            ),
        )


@dataclass(frozen=True, slots=True)
class VisualPlan(ContractModel):
    """Ordered teaching-visual plan and explanation cards for one scene.

    ``items`` may be empty when narration and the whiteboard already carry the
    teaching visuals; this mirrors the optional highlight and handwriting plans.
    ``explanations`` is optional at the contract level for backward compatibility
    with earlier lessons, but policy 3.0.0 requires coverage of every narration
    segment in newly generated lessons.
    """

    scene_id: str
    items: tuple[VisualItem, ...]
    explanations: tuple[ExplanationCard, ...] = ()
    schema_version: str = VISUAL_PLAN_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version not in SUPPORTED_VISUAL_PLAN_SCHEMA_VERSIONS:
            raise ContractError(
                "visual_plan.schema_version must be one of: "
                + ", ".join(sorted(SUPPORTED_VISUAL_PLAN_SCHEMA_VERSIONS))
            )
        require_id(self.scene_id, "visual_plan.scene_id")

        items = ensure_sequence(self.items, "visual_plan.items")
        if not all(isinstance(item, VisualItem) for item in items):
            raise ContractError(
                "visual_plan.items must contain VisualItem objects"
            )
        object.__setattr__(self, "items", tuple(items))
        require_unique(
            [item.visual_id for item in self.items],
            "visual_plan.items.visual_id",
        )

        explanations = ensure_sequence(
            self.explanations, "visual_plan.explanations"
        )
        if not all(
            isinstance(card, ExplanationCard) for card in explanations
        ):
            raise ContractError(
                "visual_plan.explanations must contain ExplanationCard objects"
            )
        if len(explanations) > MAX_EXPLANATION_CARDS:
            raise ContractError(
                "visual_plan.explanations must contain at most "
                f"{MAX_EXPLANATION_CARDS} cards"
            )
        object.__setattr__(self, "explanations", tuple(explanations))
        require_unique(
            [card.explanation_id for card in self.explanations],
            "visual_plan.explanations.explanation_id",
        )

    @classmethod
    def from_dict(cls, data: Any) -> "VisualPlan":
        mapping = require_keys(
            data,
            allowed={"scene_id", "items", "explanations", "schema_version"},
            required={"scene_id", "items"},
            field="visual_plan",
        )
        item_data = ensure_sequence(mapping["items"], "visual_plan.items")
        explanation_data = ensure_sequence(
            mapping.get("explanations", []), "visual_plan.explanations"
        )
        return cls(
            scene_id=require_id(mapping["scene_id"], "visual_plan.scene_id"),
            items=tuple(VisualItem.from_dict(item) for item in item_data),
            explanations=tuple(
                ExplanationCard.from_dict(card) for card in explanation_data
            ),
            schema_version=require_text(
                mapping.get("schema_version", VISUAL_PLAN_SCHEMA_VERSION),
                "visual_plan.schema_version",
                max_length=32,
            ),
        )


__all__ = [
    "ExplanationCard",
    "MAX_EXPLANATION_CARDS",
    "MAX_EXPLANATION_DEFINITION_LENGTH",
    "MAX_EXPLANATION_EXAMPLE_LENGTH",
    "MAX_EXPLANATION_FORMULA_LENGTH",
    "MAX_EXPLANATION_RELATIONSHIP_LENGTH",
    "MAX_EXPLANATION_SEGMENTS",
    "MAX_EXPLANATION_TAKEAWAY_LENGTH",
    "MAX_EXPLANATION_TITLE_LENGTH",
    "MAX_EXPLANATION_WHY_LENGTH",
    "MAX_HOW_IT_WORKS_STEP_LENGTH",
    "MAX_HOW_IT_WORKS_STEPS",
    "MAX_KEY_TERMS",
    "MAX_KEY_TERM_LENGTH",
    "MAX_VISUAL_ACCESSIBILITY_NOTES",
    "MAX_VISUAL_ACCESSIBILITY_NOTE_LENGTH",
    "MAX_VISUAL_DESCRIPTION_LENGTH",
    "MAX_VISUAL_EXACT_TEXT_LENGTH",
    "MIN_HOW_IT_WORKS_STEPS",
    "SUPPORTED_VISUAL_PLAN_SCHEMA_VERSIONS",
    "VISUAL_PLAN_SCHEMA_VERSION",
    "VisualItem",
    "VisualKind",
    "VisualPlan",
    "VisualPurpose",
]
