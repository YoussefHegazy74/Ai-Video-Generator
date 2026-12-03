"""JSON Schema for structured Example & Visual Agent output.

Responsibility: provide a provider-facing JSON Schema that matches the validated
``VisualPlan`` contract, including synchronized Key Idea explanation cards.
Workflow: included in every ``LLMRequest`` and used by provider adapters that
support structured output.
Inputs: visual-plan enum definitions and runtime limits from the model layer.
Outputs: a schema dictionary for visual-plan responses.
Interacts with: ``prompts.py``, ``visual_design_agent.py``, and the LLM provider
adapter.
"""

from __future__ import annotations

from typing import Any

from ...models.visual_plan import (
    MAX_EXPLANATION_CARDS,
    MAX_EXPLANATION_DEFINITION_LENGTH,
    MAX_EXPLANATION_EXAMPLE_LENGTH,
    MAX_EXPLANATION_FORMULA_LENGTH,
    MAX_EXPLANATION_RELATIONSHIP_LENGTH,
    MAX_EXPLANATION_SEGMENTS,
    MAX_EXPLANATION_TAKEAWAY_LENGTH,
    MAX_EXPLANATION_TITLE_LENGTH,
    MAX_EXPLANATION_WHY_LENGTH,
    MAX_HOW_IT_WORKS_STEP_LENGTH,
    MAX_HOW_IT_WORKS_STEPS,
    MAX_KEY_TERMS,
    MAX_KEY_TERM_LENGTH,
    MAX_VISUAL_ACCESSIBILITY_NOTES,
    MAX_VISUAL_ACCESSIBILITY_NOTE_LENGTH,
    MAX_VISUAL_DESCRIPTION_LENGTH,
    MAX_VISUAL_EXACT_TEXT_LENGTH,
    MIN_HOW_IT_WORKS_STEPS,
    VISUAL_PLAN_SCHEMA_VERSION,
    VisualKind,
    VisualPurpose,
)

_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$"
_ID = {
    "type": "string",
    "minLength": 1,
    "maxLength": 128,
    "pattern": _ID_PATTERN,
    "not": {"pattern": r"[\r\n]"},
}
_TEXT = {
    "type": "string",
    "minLength": 1,
    "pattern": r"\S",
}


VISUAL_PLAN_OUTPUT_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "VisualPlan",
    "type": "object",
    "additionalProperties": False,
    "required": ["scene_id", "items", "explanations"],
    "properties": {
        "schema_version": {
            "type": "string",
            "enum": [VISUAL_PLAN_SCHEMA_VERSION],
        },
        "scene_id": _ID,
        "items": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["visual_id", "purpose", "kind", "description"],
                "properties": {
                    "visual_id": _ID,
                    "purpose": {
                        "type": "string",
                        "enum": [item.value for item in VisualPurpose],
                    },
                    "kind": {
                        "type": "string",
                        "enum": [item.value for item in VisualKind],
                    },
                    "description": {
                        **_TEXT,
                        "maxLength": MAX_VISUAL_DESCRIPTION_LENGTH,
                    },
                    "segment_ids": {
                        "type": "array",
                        "uniqueItems": True,
                        "items": _ID,
                    },
                    "key_point_ids": {
                        "type": "array",
                        "uniqueItems": True,
                        "items": _ID,
                    },
                    "source_ids": {
                        "type": "array",
                        "uniqueItems": True,
                        "items": _ID,
                    },
                    "exact_text": {
                        "type": "array",
                        "items": {
                            **_TEXT,
                            "maxLength": MAX_VISUAL_EXACT_TEXT_LENGTH,
                        },
                    },
                    "accessibility_notes": {
                        "type": "array",
                        "maxItems": MAX_VISUAL_ACCESSIBILITY_NOTES,
                        "items": {
                            **_TEXT,
                            "maxLength": MAX_VISUAL_ACCESSIBILITY_NOTE_LENGTH,
                        },
                    },
                },
            },
        },
        "explanations": {
            "type": "array",
            "minItems": 1,
            "maxItems": MAX_EXPLANATION_CARDS,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "explanation_id",
                    "segment_ids",
                    "title",
                    "definition",
                    "how_it_works",
                    "takeaway",
                ],
                "properties": {
                    "explanation_id": _ID,
                    "segment_ids": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": MAX_EXPLANATION_SEGMENTS,
                        "uniqueItems": True,
                        "items": _ID,
                    },
                    "title": {
                        **_TEXT,
                        "maxLength": MAX_EXPLANATION_TITLE_LENGTH,
                    },
                    "definition": {
                        **_TEXT,
                        "maxLength": MAX_EXPLANATION_DEFINITION_LENGTH,
                    },
                    "how_it_works": {
                        "type": "array",
                        "minItems": MIN_HOW_IT_WORKS_STEPS,
                        "maxItems": MAX_HOW_IT_WORKS_STEPS,
                        "items": {
                            **_TEXT,
                            "maxLength": MAX_HOW_IT_WORKS_STEP_LENGTH,
                        },
                    },
                    "takeaway": {
                        **_TEXT,
                        "maxLength": MAX_EXPLANATION_TAKEAWAY_LENGTH,
                    },
                    "key_terms": {
                        "type": "array",
                        "maxItems": MAX_KEY_TERMS,
                        "items": {
                            **_TEXT,
                            "maxLength": MAX_KEY_TERM_LENGTH,
                        },
                    },
                    "relationship": {
                        **_TEXT,
                        "maxLength": MAX_EXPLANATION_RELATIONSHIP_LENGTH,
                    },
                    "formula": {
                        **_TEXT,
                        "maxLength": MAX_EXPLANATION_FORMULA_LENGTH,
                    },
                    "example": {
                        **_TEXT,
                        "maxLength": MAX_EXPLANATION_EXAMPLE_LENGTH,
                    },
                    "why_it_matters": {
                        **_TEXT,
                        "maxLength": MAX_EXPLANATION_WHY_LENGTH,
                    },
                },
            },
        },
    },
}


__all__ = ["VISUAL_PLAN_OUTPUT_SCHEMA"]
