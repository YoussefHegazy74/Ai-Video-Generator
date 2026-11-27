"""Compact semantic whiteboard plan and deterministic compiler.

The model describes *what* to teach: ordered steps, formulas, semantic diagram
types, values, labels, points, and highlights. This module derives safe board
regions, drawing primitives, diagram intents, handwriting cues, and renderer
metadata deterministically. Legacy low-level ``WhiteboardPlan`` payloads remain
supported by the existing contract.
"""

from __future__ import annotations

import re
from enum import Enum
from typing import Any, Literal, Mapping

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..core.languages import normalize_language
from ..models.base import ContractError
from ..models.scene import SceneScript
from ..models.scene import ScenePlanningInput
from ..education.provenance import (
    ILLUSTRATIVE_EXAMPLE,
    UNSUPPORTED,
    ClassificationRecord,
    SourceRecord,
    classify_diagram_value,
)
from .layout_contract import SAFE_BOTTOM
from .plan import WhiteboardPlan
from .text_metrics import text_block_height

SEMANTIC_WHITEBOARD_SCHEMA_VERSION = "2.0"


class SemanticDiagramType(str, Enum):
    FRACTION_BAR = "fraction_bar"
    RECTANGLE = "rectangle"
    CIRCLE = "circle"
    COORDINATE_GRAPH = "coordinate_graph"
    NUMBER_LINE = "number_line"
    EQUATION_STEPS = "equation_steps"
    FLOWCHART = "flowchart"


class SemanticWhiteboardError(ValueError):
    pass


class SemanticStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step_id: str = Field(min_length=1, max_length=64)
    segment_id: str = Field(min_length=1, max_length=128)
    text: str | None = Field(default=None, max_length=300)
    expression: str | None = Field(default=None, max_length=300)
    diagram_id: str | None = Field(default=None, max_length=64)
    highlight: bool = False
    emphasis: bool = False
    language: Literal["auto", "en", "ar-EG", "math", "code", "mixed"] = "auto"
    direction: Literal["auto", "ltr", "rtl"] = "auto"
    alignment: Literal["auto", "left", "right", "center"] = "auto"
    semantic_role: str | None = Field(default=None, max_length=64)
    explanation: str | None = Field(default=None, max_length=600)

    @model_validator(mode="after")
    def _has_content(self) -> "SemanticStep":
        if not (self.text or self.expression or self.diagram_id):
            raise ValueError("semantic step must contain text, expression, or diagram_id")
        return self


class SemanticDiagram(BaseModel):
    model_config = ConfigDict(extra="forbid")

    diagram_id: str = Field(min_length=1, max_length=64)
    diagram_type: SemanticDiagramType
    purpose: str = Field(default="", max_length=500)
    segment_id: str = Field(min_length=1, max_length=128)
    labels: list[str] = Field(default_factory=list, max_length=20)
    data: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _fraction_bar_bounds(self) -> "SemanticDiagram":
        if self.diagram_type is not SemanticDiagramType.FRACTION_BAR:
            return self
        partitions = self.data.get("partitions")
        selected = self.data.get("selected_partitions")
        try:
            partitions_value = int(partitions)
            selected_value = int(selected)
        except (TypeError, ValueError):
            return self
        if selected_value < 0 or selected_value > partitions_value:
            raise ValueError(
                "fraction_bar.selected_partitions must be between 0 and "
                f"partitions (got selected_partitions={selected_value}, "
                f"partitions={partitions_value})"
            )
        return self


class SemanticWhiteboardPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["2.0"] = "2.0"
    scene_id: str = Field(min_length=1, max_length=64)
    objective: str = Field(default="", max_length=2_000)
    key_point: str = Field(default="", max_length=2_000)
    steps: list[SemanticStep] = Field(min_length=1, max_length=40)
    diagrams: list[SemanticDiagram] = Field(default_factory=list, max_length=4)

    @model_validator(mode="after")
    def _references(self) -> "SemanticWhiteboardPlan":
        step_ids = [step.step_id for step in self.steps]
        if len(step_ids) != len(set(step_ids)):
            raise ValueError("semantic step IDs must be unique")
        diagram_ids = [diagram.diagram_id for diagram in self.diagrams]
        if len(diagram_ids) != len(set(diagram_ids)):
            raise ValueError("semantic diagram IDs must be unique")
        for step in self.steps:
            if step.diagram_id and step.diagram_id not in set(diagram_ids):
                raise ValueError(
                    f"step {step.step_id!r} references unknown diagram {step.diagram_id!r}"
                )
        return self


def semantic_whiteboard_schema() -> dict[str, Any]:
    """Return a compact provider-facing schema without low-level geometry."""
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "SemanticWhiteboardPlan",
        "type": "object",
        "additionalProperties": False,
        "required": ["schema_version", "scene_id", "steps"],
        "properties": {
            "schema_version": {"type": "string", "enum": ["2.0"]},
            "scene_id": {"type": "string", "minLength": 1, "maxLength": 64},
            "objective": {"type": "string", "maxLength": 2000},
            "key_point": {"type": "string", "maxLength": 2000},
            "steps": {
                "type": "array",
                "minItems": 1,
                "maxItems": 40,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["step_id", "segment_id"],
                    "properties": {
                        "step_id": {"type": "string", "maxLength": 64},
                        "segment_id": {"type": "string", "maxLength": 128},
                        "text": {"type": "string", "maxLength": 300},
                        "expression": {"type": "string", "maxLength": 300},
                        "diagram_id": {"type": "string", "maxLength": 64},
                        "highlight": {"type": "boolean"},
                        "emphasis": {"type": "boolean"},
                        "language": {
                            "type": "string",
                            "enum": [
                                "auto",
                                "en",
                                "ar-EG",
                                "math",
                                "code",
                                "mixed",
                            ],
                        },
                        "direction": {
                            "type": "string",
                            "enum": ["auto", "ltr", "rtl"],
                        },
                        "alignment": {
                            "type": "string",
                            "enum": ["auto", "left", "right", "center"],
                        },
                        "semantic_role": {
                            "type": "string",
                            "maxLength": 64,
                        },
                        "explanation": {
                            "type": "string",
                            "maxLength": 600,
                        },
                    },
                },
            },
            "diagrams": {
                "type": "array",
                "maxItems": 4,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["diagram_id", "diagram_type", "segment_id"],
                    "properties": {
                        "diagram_id": {"type": "string", "maxLength": 64},
                        "diagram_type": {
                            "type": "string",
                            "enum": [item.value for item in SemanticDiagramType],
                        },
                        "purpose": {"type": "string", "maxLength": 500},
                        "segment_id": {"type": "string", "maxLength": 128},
                        "labels": {
                            "type": "array",
                            "maxItems": 20,
                            "items": {"type": "string", "maxLength": 200},
                        },
                        "data": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "partitions": {
                                    "type": "integer",
                                    "minimum": 2,
                                    "maximum": 20,
                                },
                                "selected_partitions": {
                                    "type": "integer",
                                    "minimum": 0,
                                    "maximum": 20,
                                },
                                "width": {"type": "number"},
                                "height": {"type": "number"},
                                "radius": {"type": "number"},
                                "x_min": {"type": "number"},
                                "x_max": {"type": "number"},
                                "y_min": {"type": "number"},
                                "y_max": {"type": "number"},
                                "points": {
                                    "type": "array",
                                    "maxItems": 50,
                                    "items": {
                                        "type": "object",
                                        "additionalProperties": False,
                                        "required": ["x", "y"],
                                        "properties": {
                                            "x": {"type": "number"},
                                            "y": {"type": "number"},
                                            "label": {"type": "string"},
                                        },
                                    },
                                },
                                "min": {"type": "number"},
                                "max": {"type": "number"},
                                "ticks": {
                                    "type": "integer",
                                    "minimum": 1,
                                    "maximum": 100,
                                },
                                "steps": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                },
                                "nodes": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "additionalProperties": False,
                                        "required": ["node_id"],
                                        "properties": {
                                            "node_id": {"type": "string"},
                                            "text": {"type": "string"},
                                        },
                                    },
                                },
                                "edges": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "additionalProperties": False,
                                        "required": ["from", "to"],
                                        "properties": {
                                            "from": {"type": "string"},
                                            "to": {"type": "string"},
                                        },
                                    },
                                },
                            },
                        },
                    },
                },
            },
        },
    }


_MISSING = object()


def _semantic_number(
    data: Mapping[str, Any],
    key: str,
    default: Any = _MISSING,
    *,
    label: str,
    integer: bool = False,
) -> float | int:
    """Read a numeric diagram value without letting provider shapes crash."""
    if key in data:
        value = data[key]
    elif default is not _MISSING:
        value = default
    else:
        raise SemanticWhiteboardError(f"{label}.{key} is required")
    kind = "an integer" if integer else "a number"
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SemanticWhiteboardError(f"{label}.{key} must be {kind}")
    if integer:
        if int(value) != value:
            raise SemanticWhiteboardError(f"{label}.{key} must be an integer")
        return int(value)
    return float(value)


_CONTENT_TOP = 0.17
_LAYOUT_GAP = 0.02
_MIN_DIAGRAM_HEIGHT = 0.16
_MAX_CONTENT_HEIGHT = 0.46

_NUMBER_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}
_DENOMINATOR_WORDS = {
    "half": 2,
    "halves": 2,
    "third": 3,
    "thirds": 3,
    "fourth": 4,
    "fourths": 4,
    "fifth": 5,
    "fifths": 5,
    "sixth": 6,
    "sixths": 6,
    "seventh": 7,
    "sevenths": 7,
    "eighth": 8,
    "eighths": 8,
    "ninth": 9,
    "ninths": 9,
    "tenth": 10,
    "tenths": 10,
}


def _number_word(value: int) -> str:
    for word, number in _NUMBER_WORDS.items():
        if number == value:
            return word
    return str(value)


def _replace_number_words(value: int) -> str:
    return _number_word(value)


def _extract_fraction_formula(text: str) -> str | None:
    """Extract a simple like-denominator addition stated in narration.

    This reformats a relationship already spoken in the lesson; it never invents
    a new equation. Both symbolic and common number-word forms are supported.
    """
    text = _normalize_math_text(text)
    symbolic = re.search(
        r"(?<!\d)(\d+)\s*/\s*(\d+)\s*\+\s*(\d+)\s*/\s*(\d+)\s*=\s*"
        r"(\d+)\s*/\s*(\d+)(?!\d)",
        text,
    )
    if symbolic:
        a, d1, b, d2, c, d3 = (int(item) for item in symbolic.groups())
        if d1 == d2 == d3:
            return f"{a}/{d1} + {b}/{d2} = {c}/{d3}"
    word = re.search(
        r"\b(" + "|".join(_NUMBER_WORDS) + r")\s+("
        + "|".join(_DENOMINATOR_WORDS)
        + r")\s+plus\s+("
        + "|".join(_NUMBER_WORDS)
        + r")\s+("
        + "|".join(_DENOMINATOR_WORDS)
        + r")\s+equals\s+("
        + "|".join(_NUMBER_WORDS)
        + r")\s+("
        + "|".join(_DENOMINATOR_WORDS)
        + r")\b",
        text.casefold(),
    )
    if word:
        a = _NUMBER_WORDS.get(word.group(1))
        d1 = _DENOMINATOR_WORDS.get(word.group(2))
        b = _NUMBER_WORDS.get(word.group(3))
        d2 = _DENOMINATOR_WORDS.get(word.group(4))
        c = _NUMBER_WORDS.get(word.group(5))
        d3 = _DENOMINATOR_WORDS.get(word.group(6))
        if None not in (a, d1, b, d2, c, d3) and d1 == d2 == d3:
            return f"{a}/{d1} + {b}/{d2} = {c}/{d3}"
    return None


def _local(area: tuple[float, float, float, float], x: float, y: float) -> tuple[float, float]:
    x0, y0, x1, y1 = area
    return (x0 + (x1 - x0) * x, y0 + (y1 - y0) * y)


def _diagram_areas(
    count: int,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
) -> list[tuple[float, float, float, float]]:
    """Allocate non-overlapping diagram rectangles inside one safe area."""
    if count < 1:
        return []
    if count > 4:
        raise SemanticWhiteboardError(
            "at most four diagrams can be laid out in one scene"
        )
    width = x1 - x0
    height = y1 - y0
    if count == 1:
        return [(x0, y0, x1, y1)]
    if count == 2:
        row_height = (height - _LAYOUT_GAP) / 2
        if row_height < _MIN_DIAGRAM_HEIGHT:
            raise SemanticWhiteboardError(
                "insufficient scene space for two diagrams"
            )
        return [
            (x0, y0, x1, y0 + row_height),
            (x0, y0 + row_height + _LAYOUT_GAP, x1, y1),
        ]
    gap_x = 0.03
    column_width = (width - gap_x) / 2
    row_height = (height - _LAYOUT_GAP) / 2
    if column_width < 0.18 or row_height < _MIN_DIAGRAM_HEIGHT:
        raise SemanticWhiteboardError(
            "insufficient scene space for multiple diagrams"
        )
    areas: list[tuple[float, float, float, float]] = []
    for index in range(count):
        row = index // 2
        column = index % 2
        left = x0 + column * (column_width + gap_x)
        top = y0 + row * (row_height + _LAYOUT_GAP)
        areas.append((left, top, left + column_width, top + row_height))
    return areas


_LATEX_FRACTION_RE = re.compile(
    r"\\(?:d|t)?frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}"
)
_LATEX_TEXT_RE = re.compile(
    r"\\(?:text|mathrm|mathbf|operatorname)\s*\{([^{}]*)\}"
)
_LATEX_SQRT_RE = re.compile(r"\\sqrt\s*\{([^{}]*)\}")
_SUPERSCRIPT_MAP = {"²": "^2", "³": "^3"}


def _normalize_math_text(text: str) -> str:
    """Convert simple provider LaTeX into readable plain-text math."""
    value = text or ""
    # Unwrap inline text wrappers first: ``\frac{\text{a}}{\text{b}}`` has
    # nested braces, so the fraction pattern cannot match it directly.
    previous = None
    while value != previous:
        previous = value
        value = _LATEX_TEXT_RE.sub(r"\1", value)
    value = _LATEX_FRACTION_RE.sub(r"\1/\2", value)
    value = _LATEX_SQRT_RE.sub(r"sqrt(\1)", value)
    for superscript, replacement in _SUPERSCRIPT_MAP.items():
        value = value.replace(superscript, replacement)
    value = (
        value.replace(r"\(", "")
        .replace(r"\)", "")
        .replace(r"\[", "")
        .replace(r"\]", "")
        .replace("$", "")
        .replace(r"\times", "×")
        .replace(r"\div", "÷")
        .replace(r"\cdot", "·")
    )
    return " ".join(value.split())


def _rewrite_intent_refs(
    value: Any,
    object_mapping: Mapping[str, str],
    action_mapping: Mapping[str, str],
) -> Any:
    """Rewrite *_object_id / *_action_id references recursively."""
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, item in value.items():
            if isinstance(item, str) and key.endswith("_object_id"):
                result[key] = object_mapping.get(item, item)
            elif isinstance(item, list) and key.endswith("_object_ids"):
                result[key] = [
                    object_mapping.get(str(entry), entry) for entry in item
                ]
            elif isinstance(item, str) and key.endswith("_action_id"):
                result[key] = action_mapping.get(item, item)
            elif isinstance(item, list) and key.endswith("_action_ids"):
                result[key] = [
                    action_mapping.get(str(entry), entry) for entry in item
                ]
            else:
                result[key] = _rewrite_intent_refs(
                    item, object_mapping, action_mapping
                )
        return result
    if isinstance(value, list):
        return [
            _rewrite_intent_refs(item, object_mapping, action_mapping)
            for item in value
        ]
    return value


def _uniquify_diagram_action_ids(
    new_actions: list[dict[str, Any]],
    new_diagrams: list[dict[str, Any]],
    used_ids: set[str],
    used_object_ids: set[str],
    diagram_id: str,
) -> None:
    """Rename colliding diagram actions/objects and rewrite their references.

    Diagram compilers use short stable prefixes (``bar1``, ``segment1``). Two
    diagrams of the same type in one scene would otherwise produce duplicate
    action and object IDs and be rejected by the whiteboard contract. Only
    collisions are renamed, so single-diagram plans keep their established IDs.
    """
    base = re.sub(r"[^A-Za-z0-9_-]+", "-", diagram_id).strip("-") or "diagram"

    def unique(prefix: str, old: str, used: set[str]) -> str:
        candidate = f"{prefix}-{old}"
        suffix = 2
        while candidate in used:
            candidate = f"{prefix}-{old}-{suffix}"
            suffix += 1
        used.add(candidate)
        return candidate

    action_mapping: dict[str, str] = {}
    for action in new_actions:
        old_id = str(action["action_id"])
        if old_id in used_ids:
            action["action_id"] = unique(base, old_id, used_ids)
            action_mapping[old_id] = str(action["action_id"])
        else:
            used_ids.add(old_id)
    object_mapping: dict[str, str] = {}
    for intent in new_diagrams:
        for item in intent.get("objects") or []:
            if not isinstance(item, dict):
                continue
            old_object_id = str(item.get("object_id") or "")
            if not old_object_id:
                continue
            if old_object_id in used_object_ids:
                item["object_id"] = unique(base, old_object_id, used_object_ids)
                object_mapping[old_object_id] = str(item["object_id"])
            else:
                used_object_ids.add(old_object_id)
            item["action_ids"] = [
                action_mapping.get(str(action_id), action_id)
                for action_id in item.get("action_ids") or []
            ]
        for label in intent.get("labels") or []:
            if isinstance(label, dict):
                target = str(label.get("target_object_id") or "")
                label["target_object_id"] = object_mapping.get(target, target)
        for key in ("start_object_id", "terminal_object_ids"):
            value = intent.get(key)
            if isinstance(value, str):
                intent[key] = object_mapping.get(value, value)
            elif isinstance(value, list):
                intent[key] = [
                    object_mapping.get(str(item), item) for item in value
                ]
    for index, intent in enumerate(new_diagrams):
        new_diagrams[index] = _rewrite_intent_refs(
            intent, object_mapping, action_mapping
        )


def _merge_split_equations(steps: list[SemanticStep]) -> list[SemanticStep]:
    """Join a bare expression to its immediately following evaluation.

    Providers sometimes emit ``3^2 + 4^2`` and ``9 + 16 = 25`` as two steps.
    When both sides are mathematically equivalent, one complete equality is
    clearer on the board and avoids a split formula. The merge only runs inside
    one narration segment and only when the arithmetic is verified.
    """
    from ..education.mathcheck import evaluate_expression

    merged: list[SemanticStep] = []
    index = 0
    while index < len(steps):
        current = steps[index]
        following = steps[index + 1] if index + 1 < len(steps) else None
        if (
            following is not None
            and current.segment_id == following.segment_id
            and current.expression
            and following.expression
            and "=" not in current.expression
            and "=" in following.expression
        ):
            left, _, right = _normalize_math_text(
                following.expression
            ).partition("=")
            bare = _normalize_math_text(current.expression)
            try:
                left_value = evaluate_expression(left.strip())
                equivalent = left_value == evaluate_expression(bare)
                numeric_result = (
                    bool(right.strip())
                    and evaluate_expression(right.strip()) == left_value
                )
            except Exception:
                equivalent = False
                numeric_result = False
            if equivalent and numeric_result:
                merged.append(
                    current.model_copy(
                        update={
                            "expression": f"{bare} = {right.strip()}",
                            "text": None,
                        }
                    )
                )
                index += 2
                continue
        merged.append(current)
        index += 1
    return merged


def _display_text(text: str, *, max_chars: int = 90) -> str:
    """Keep the first teaching sentence; narration remains authoritative."""
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_chars:
        return cleaned
    quoted = re.search(r"['\"“](.{20,120}?)['\"”]", cleaned)
    if quoted and len(quoted.group(1)) <= max_chars:
        return quoted.group(1).strip()
    sentence = re.split(r"(?<=[.!?])\s+", cleaned, maxsplit=1)[0].strip()
    if sentence and len(sentence) <= max_chars + 20:
        return sentence
    clause = re.split(r",\s*", cleaned, maxsplit=1)[0].strip()
    if 20 <= len(clause) <= max_chars:
        return clause
    clipped = cleaned[:max_chars].rsplit(" ", 1)[0].rstrip(" ,;:")
    return clipped + "…" if clipped else cleaned[:max_chars]


def _content_height(
    items: list[tuple[str, bool]],
    *,
    width_fraction: float = 0.9,
    max_height: float = _MAX_CONTENT_HEIGHT,
) -> float:
    if not items:
        return 0.0
    height = (
        sum(
            text_block_height(text, width_fraction, code=code)
            for text, code in items
        )
        + 0.02
    )
    if height > max_height:
        raise SemanticWhiteboardError(
            "insufficient scene space for the requested explanation text"
        )
    return height


def _ids(prefix: str, index: int) -> str:
    return f"{prefix}{index}"


def _region(kind: str, region_id: str, x: float, y: float, width: float, height: float) -> dict[str, Any]:
    return {
        "region_id": region_id,
        "kind": kind,
        "x": x,
        "y": y,
        "width": width,
        "height": height,
        "label": None,
    }


def _action(
    action_id: str,
    action_type: str,
    order: int,
    segment_id: str,
    *,
    region_id: str = "content",
    text: str | None = None,
    points: list[tuple[float, float]] | None = None,
    label: str | None = None,
    color: str = "black",
    language: str = "auto",
    direction: str = "auto",
    alignment: str = "auto",
    semantic_role: str | None = None,
    explanation: str | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "action_id": action_id,
        "action_type": action_type,
        "segment_id": segment_id,
        "region_id": region_id,
        "order": order,
        "text": text,
        "points": [
            {"x": round(float(x), 6), "y": round(float(y), 6)}
            for x, y in (points or [])
        ],
        "label": label,
        "duration_seconds": None,
        "stroke_width": 2 if points else None,
        "color": color,
        "language": language,
        "direction": direction,
        "alignment": alignment,
        "semantic_role": semantic_role,
        "explanation": explanation,
    }
    return result


def _diagram_action_ids(prefix: str, count: int) -> list[str]:
    return [f"{prefix}{index}" for index in range(1, count + 1)]


def _compile_fraction_bar(
    diagram: SemanticDiagram,
    *,
    segment_id: str,
    start_order: int,
    area: tuple[float, float, float, float],
    region_id: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    data = diagram.data
    partitions = _semantic_number(
        data, "partitions", 5, label="fraction_bar", integer=True
    )
    selected = _semantic_number(
        data, "selected_partitions", 1, label="fraction_bar", integer=True
    )
    if partitions < 2 or partitions > 20:
        raise SemanticWhiteboardError("fraction_bar.partitions must be between 2 and 20")
    if selected < 0 or selected > partitions:
        raise SemanticWhiteboardError(
            "fraction_bar.selected_partitions must be between 0 and partitions"
        )
    fraction_label = f"{selected}/{partitions}"
    x0, y0 = _local(area, 0.06, 0.22)
    x1, y1 = _local(area, 0.94, 0.60)
    actions: list[dict[str, Any]] = []
    objects: list[dict[str, Any]] = []
    bar_id = _ids("bar", 1)
    actions.append(
        _action(
            bar_id,
            "draw_rectangle",
            start_order,
            segment_id,
            region_id=region_id,
            points=[(x0, y0), (x1, y1)],
            label=fraction_label,
        )
    )
    objects.append({"object_id": bar_id, "role": "bar", "action_ids": [bar_id]})
    boundaries: list[str] = []
    for index in range(1, partitions):
        action_id = _ids("boundary", index)
        x = x0 + (x1 - x0) * index / partitions
        actions.append(
            _action(
                action_id,
                "draw_line",
                start_order + len(actions),
                segment_id,
                region_id=region_id,
                points=[(x, y0), (x, y1)],
            )
        )
        boundaries.append(action_id)
        objects.append(
            {
                "object_id": action_id,
                "role": "partition_boundary",
                "action_ids": [action_id],
            }
        )
    segments: list[str] = []
    for index in range(partitions):
        action_id = _ids("segment", index + 1)
        left = x0 + (x1 - x0) * index / partitions
        right = x0 + (x1 - x0) * (index + 1) / partitions
        actions.append(
            _action(
                action_id,
                "draw_rectangle",
                start_order + len(actions),
                segment_id,
                region_id=region_id,
                points=[(left, y0), (right, y1)],
            )
        )
        segments.append(action_id)
        objects.append(
            {"object_id": action_id, "role": "segment", "action_ids": [action_id]}
        )
    labels_payload = [
        {
            "label_id": "fraction-label",
            "text": fraction_label,
            "target_object_id": bar_id,
            "position": "below",
            "required": True,
            "purpose": "fraction label",
        }
    ]
    intent = {
        "diagram_id": diagram.diagram_id,
        "diagram_type": "fraction_bar",
        "purpose": diagram.purpose or "Show equal parts of a whole.",
        "region_id": region_id,
        "segment_id": segment_id,
        "objects": objects,
        "partitions": [
            {
                "partition_id": "partition-1",
                "container_object_id": bar_id,
                "expected_count": partitions,
                "boundary_object_ids": boundaries,
                "equal": True,
                "numerator": selected,
                "denominator": partitions,
                "highlighted_segment_object_ids": segments[:selected],
            }
        ],
        "labels": labels_payload,
        "highlights": [
            {
                "highlight_id": f"highlight-{index}",
                "target_object_id": segment,
                "style": "marker",
                "instructional": True,
            }
            for index, segment in enumerate(segments[:selected], start=1)
        ],
        "invariants": ["equal_partitions"],
    }
    return actions, [intent], start_order + len(actions)


def _compile_rectangle(
    diagram: SemanticDiagram,
    *,
    segment_id: str,
    start_order: int,
    area: tuple[float, float, float, float],
    region_id: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    data = diagram.data
    width = _semantic_number(data, "width", 6, label="rectangle")
    height = _semantic_number(data, "height", 4, label="rectangle")
    if width <= 0 or height <= 0:
        raise SemanticWhiteboardError("rectangle dimensions must be positive")
    x0, y0 = _local(area, 0.16, 0.20)
    x1, y1 = _local(area, 0.84, 0.62)
    label = diagram.labels[0] if diagram.labels else f"{width:g} by {height:g}"
    actions = [
        _action(
            "rect1",
            "draw_rectangle",
            start_order,
            diagram.segment_id,
            region_id=region_id,
            points=[(x0, y0), (x1, y1)],
            label=label,
        )
    ]
    label_payload = [
        {
            "label_id": "rect-label",
            "text": label,
            "target_object_id": "rect1",
            "position": "inside",
            "required": True,
        }
    ]
    intent = {
        "diagram_id": diagram.diagram_id,
        "diagram_type": "geometry",
        "purpose": diagram.purpose or "Show a rectangle.",
        "region_id": region_id,
        "segment_id": diagram.segment_id,
        "objects": [{"object_id": "rect1", "role": "rectangle", "action_ids": ["rect1"]}],
        "labels": label_payload,
        "invariants": [],
    }
    return actions, [intent], start_order + len(actions)


def _compile_circle(
    diagram: SemanticDiagram,
    *,
    segment_id: str,
    start_order: int,
    area: tuple[float, float, float, float],
    region_id: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    label = diagram.labels[0] if diagram.labels else "circle"
    center = _local(area, 0.5, 0.42)
    edge = _local(area, 0.78, 0.42)
    actions = [
        _action(
            "circle1",
            "draw_circle",
            start_order,
            diagram.segment_id,
            region_id=region_id,
            points=[center, edge],
            label=label,
        )
    ]
    label_payload = [
        {
            "label_id": "circle-label",
            "text": label,
            "target_object_id": "circle1",
            "position": "below",
            "required": True,
        }
    ]
    intent = {
        "diagram_id": diagram.diagram_id,
        "diagram_type": "geometry",
        "purpose": diagram.purpose or "Show a circle.",
        "region_id": region_id,
        "segment_id": diagram.segment_id,
        "objects": [{"object_id": "circle1", "role": "circle", "action_ids": ["circle1"]}],
        "labels": label_payload,
        "invariants": [],
    }
    return actions, [intent], start_order + len(actions)


def _compile_graph(
    diagram: SemanticDiagram,
    *,
    segment_id: str,
    start_order: int,
    area: tuple[float, float, float, float],
    region_id: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    data = diagram.data
    x_min = _semantic_number(data, "x_min", 0, label="coordinate_graph")
    x_max = _semantic_number(data, "x_max", 10, label="coordinate_graph")
    y_min = _semantic_number(data, "y_min", 0, label="coordinate_graph")
    y_max = _semantic_number(data, "y_max", 10, label="coordinate_graph")
    if not (x_max > x_min and y_max > y_min):
        raise SemanticWhiteboardError("coordinate graph bounds must increase")
    points = data.get("points") or []
    if not isinstance(points, list):
        raise SemanticWhiteboardError("coordinate_graph.points must be a list")
    graph_left, graph_bottom = _local(area, 0.14, 0.74)
    graph_right, graph_top = _local(area, 0.90, 0.18)
    actions = [
        _action("x-axis", "draw_line", start_order, diagram.segment_id, region_id=region_id, points=[(graph_left, graph_bottom), (graph_right, graph_bottom)], label="x"),
        _action("y-axis", "draw_line", start_order + 1, diagram.segment_id, region_id=region_id, points=[(graph_left, graph_bottom), (graph_left, graph_top)], label="y"),
    ]
    objects = [
        {"object_id": "x-axis", "role": "axis", "action_ids": ["x-axis"]},
        {"object_id": "y-axis", "role": "axis", "action_ids": ["y-axis"]},
    ]
    labels_payload = [
        {"label_id": "x-label", "text": "x", "target_object_id": "x-axis", "position": "right"},
        {"label_id": "y-label", "text": "y", "target_object_id": "y-axis", "position": "above"},
    ]
    for index, point in enumerate(points, start=1):
        if not isinstance(point, Mapping):
            raise SemanticWhiteboardError("each coordinate point must be an object")
        point_label = f"coordinate_graph.points[{index}]"
        x_value = _semantic_number(point, "x", label=point_label)
        y_value = _semantic_number(point, "y", label=point_label)
        if not (x_min <= x_value <= x_max and y_min <= y_value <= y_max):
            raise SemanticWhiteboardError(
                f"point ({x_value:g}, {y_value:g}) lies outside graph bounds"
            )
        px = graph_left + (x_value - x_min) / (x_max - x_min) * (graph_right - graph_left)
        py = graph_bottom - (y_value - y_min) / (y_max - y_min) * (graph_bottom - graph_top)
        action_id = f"point{index}"
        actions.append(
            _action(
                action_id,
                "draw_circle",
                start_order + len(actions),
                diagram.segment_id,
                region_id=region_id,
                points=[(px - 0.008, py - 0.008), (px + 0.008, py + 0.008)],
                label=str(point.get("label") or f"({x_value:g},{y_value:g})"),
            )
        )
        objects.append(
            {
                "object_id": action_id,
                "role": "point",
                "action_ids": [action_id],
                "plot_x": round(px, 6),
                "plot_y": round(py, 6),
            }
        )
        label_text = str(point.get("label") or f"({x_value:g},{y_value:g})")
        label_id = f"point-label{index}"
        labels_payload.append(
            {"label_id": label_id, "text": label_text, "target_object_id": action_id, "position": "above"}
        )
    intent = {
        "diagram_id": diagram.diagram_id,
        "diagram_type": "coordinate_graph",
        "purpose": diagram.purpose or "Plot coordinate points.",
        "region_id": region_id,
        "segment_id": diagram.segment_id,
        "objects": objects,
        "labels": labels_payload,
        "invariants": ["axis_labels"],
    }
    return actions, [intent], start_order + len(actions)


def _compile_number_line(
    diagram: SemanticDiagram,
    *,
    segment_id: str,
    start_order: int,
    area: tuple[float, float, float, float],
    region_id: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    data = diagram.data
    minimum = _semantic_number(data, "min", 0, label="number_line")
    maximum = _semantic_number(data, "max", 10, label="number_line")
    if maximum <= minimum:
        raise SemanticWhiteboardError("number_line bounds must increase")
    left, y = _local(area, 0.08, 0.50)
    right, _ = _local(area, 0.92, 0.50)
    tick_half = max(0.004, (area[3] - area[1]) * 0.035)
    actions = [
        _action(
            "line1",
            "draw_line",
            start_order,
            diagram.segment_id,
            region_id=region_id,
            points=[(left, y), (right, y)],
        )
    ]
    labels_payload = []
    objects: list[dict[str, Any]] = [
        {"object_id": "line1", "role": "line", "action_ids": ["line1"]}
    ]
    ticks = _semantic_number(
        data, "ticks", 5, label="number_line", integer=True
    )
    if ticks < 1 or ticks > 100:
        raise SemanticWhiteboardError("number_line.ticks must be between 1 and 100")
    for index in range(ticks + 1):
        x = left + (right - left) * index / ticks
        tick_id = f"tick{index}"
        value = minimum + (maximum - minimum) * index / ticks
        label = f"{value:g}"
        actions.append(
            _action(
                tick_id,
                "draw_line",
                start_order + len(actions),
                diagram.segment_id,
                region_id=region_id,
                points=[(x, y - tick_half), (x, y + tick_half)],
                label=label,
            )
        )
        objects.append(
            {"object_id": tick_id, "role": "line", "action_ids": [tick_id]}
        )
        labels_payload.append(
            {
                "label_id": f"tick-label{index}",
                "text": label,
                "target_object_id": tick_id,
                "position": "below",
                "required": True,
            }
        )
    intent = {
        "diagram_id": diagram.diagram_id,
        "diagram_type": "number_line",
        "purpose": diagram.purpose or "Mark values on a number line.",
        "region_id": region_id,
        "segment_id": diagram.segment_id,
        "objects": objects,
        "labels": labels_payload,
    }
    return actions, [intent], start_order + len(actions)


def _compile_flowchart(
    diagram: SemanticDiagram,
    *,
    segment_id: str,
    start_order: int,
    area: tuple[float, float, float, float],
    region_id: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    data = diagram.data
    nodes = data.get("nodes") or []
    edges = data.get("edges") or []
    if not isinstance(nodes, list) or not nodes:
        raise SemanticWhiteboardError("flowchart.nodes must not be empty")
    actions: list[dict[str, Any]] = []
    objects: list[dict[str, Any]] = []
    labels: list[dict[str, Any]] = []
    node_ids: dict[str, str] = {}
    count = max(1, len(nodes))
    gap = 0.03
    row_height = min(0.22, (0.88 - (count - 1) * gap) / count)
    for index, node in enumerate(nodes, start=1):
        if not isinstance(node, Mapping) or not node.get("node_id"):
            raise SemanticWhiteboardError("flowchart nodes require node_id")
        node_id = str(node["node_id"])
        action_id = f"node{index}"
        node_ids[node_id] = action_id
        top = 0.04 + (index - 1) * (row_height + gap)
        x0, y0 = _local(area, 0.06, top)
        x1, y1 = _local(area, 0.94, top + row_height)
        actions.append(
            _action(
                action_id,
                "draw_rectangle",
                start_order + len(actions),
                diagram.segment_id,
                region_id=region_id,
                points=[(x0, y0), (x1, y1)],
                label=str(node.get("text") or node_id),
            )
        )
        objects.append({"object_id": action_id, "role": "node", "action_ids": [action_id]})
        labels.append(
            {
                "label_id": f"label{index}",
                "text": str(node.get("text") or node_id),
                "target_object_id": action_id,
                "position": "inside",
                "required": True,
            }
        )
    relationships = []
    for index, edge in enumerate(edges, start=1):
        if not isinstance(edge, Mapping):
            continue
        source = node_ids.get(str(edge.get("from")))
        target = node_ids.get(str(edge.get("to")))
        if not source or not target:
            raise SemanticWhiteboardError("flowchart edge references unknown node")
        action_id = f"edge{index}"
        source_index = list(node_ids).index(str(edge.get("from")))
        target_index = list(node_ids).index(str(edge.get("to")))
        start_pt = _local(
            area, 0.50, 0.04 + source_index * (row_height + gap) + row_height
        )
        end_pt = _local(
            area, 0.50, 0.04 + target_index * (row_height + gap)
        )
        actions.append(
            _action(
                action_id,
                "draw_arrow",
                start_order + len(actions),
                diagram.segment_id,
                region_id=region_id,
                points=[start_pt, end_pt],
            )
        )
        objects.append({"object_id": action_id, "role": "edge", "action_ids": [action_id]})
        relationships.append(
            {
                "relationship_id": f"relationship{index}",
                "kind": "directed_edge",
                "source_object_id": source,
                "target_object_id": target,
                "via_object_id": action_id,
            }
        )
    intent = {
        "diagram_id": diagram.diagram_id,
        "diagram_type": "flowchart",
        "purpose": diagram.purpose or "Show a process.",
        "region_id": region_id,
        "segment_id": diagram.segment_id,
        "objects": objects,
        "labels": labels,
        "relationships": relationships,
        "invariants": ["connected_nodes"],
    }
    return actions, [intent], start_order + len(actions)


def compile_semantic_whiteboard(
    semantic: SemanticWhiteboardPlan,
    *,
    script: SceneScript,
    planning_input: ScenePlanningInput,
) -> WhiteboardPlan:
    """Compile semantic steps and diagrams into the existing runtime contract."""
    if semantic.scene_id != script.scene_id:
        raise SemanticWhiteboardError("semantic scene_id does not match the script")
    segment_ids = {segment.segment_id for segment in script.segments}
    steps = _merge_split_equations(list(semantic.steps))
    for step in steps:
        if step.segment_id not in segment_ids:
            raise SemanticWhiteboardError(
                f"semantic step references unknown segment {step.segment_id!r}"
            )

    content_steps: list[tuple[SemanticStep, str, bool, bool]] = []
    text_items: list[tuple[str, bool]] = []
    seen_content: set[str] = set()
    for step in steps:
        if not (step.text or step.expression):
            content_steps.append((step, "", False, False))
            continue
        shown = _normalize_math_text(step.expression or step.text or "")
        if not step.expression:
            shown = _display_text(shown)
        key = " ".join(shown.casefold().split())
        emit_text = bool(key) and key not in seen_content
        if emit_text:
            seen_content.add(key)
            text_items.append((shown, bool(step.expression)))
        content_steps.append((step, shown, bool(step.expression), emit_text))

    has_equation = any("=" in text for text, _ in text_items)
    formula = _extract_fraction_formula(script.narration)
    derived_formula = formula if formula and not has_equation else None
    if derived_formula:
        text_items.append((derived_formula, True))

    caption_texts: list[tuple[str, str]] = []
    source_records = [
        SourceRecord(
            source_id=excerpt.source_id,
            text=excerpt.text,
            page_number=excerpt.reference.page_number,
            section_title=excerpt.reference.section_title or "",
        )
        for excerpt in planning_input.source_excerpts
    ]
    diagram_provenance: dict[str, ClassificationRecord] = {}
    provenance_notes: list[str] = []
    seen_partitions: set[int] = set()
    for diagram in semantic.diagrams:
        if diagram.diagram_type is not SemanticDiagramType.FRACTION_BAR:
            continue
        try:
            partitions = _semantic_number(
                diagram.data, "partitions", 5,
                label="fraction_bar", integer=True,
            )
            selected = _semantic_number(
                diagram.data, "selected_partitions", 1,
                label="fraction_bar", integer=True,
            )
        except SemanticWhiteboardError:
            # The diagram compiler reports the actionable validation error.
            continue
        fraction_label = f"{selected}/{partitions}"
        if selected < 0 or selected > partitions:
            raise SemanticWhiteboardError(
                "fraction_bar.selected_partitions must be between 0 and "
                f"partitions (got selected_partitions={selected}, "
                f"partitions={partitions})"
            )
        record = classify_diagram_value(
            fraction_label,
            source_records,
            context=script.narration,
            presented_as_example=True,
        )
        diagram_provenance[diagram.diagram_id] = record
        is_example = record.classification in {ILLUSTRATIVE_EXAMPLE, UNSUPPORTED}
        added_example_caption = False
        arabic_captions = (
            normalize_language(planning_input.preferences.language) == "ar-EG"
        )
        equal_parts_marker = (
            "أجزاء متساوية" if arabic_captions else "equal parts"
        )
        if equal_parts_marker not in script.narration.casefold():
            if partitions not in seen_partitions:
                seen_partitions.add(partitions)
                if arabic_captions:
                    parts_caption = (
                        f"الكل متقسم لـ {partitions} أجزاء متساوية"
                    )
                else:
                    parts_caption = (
                        f"the whole is divided into {_number_word(partitions)} "
                        "equal parts"
                    )
                if is_example:
                    caption_texts.append(
                        (
                            (
                                f"مثلاً، {parts_caption}، و{fraction_label} مظلل."
                                if arabic_captions
                                else f"For example, {parts_caption}, and "
                                f"{fraction_label} is shaded."
                            ),
                            diagram.segment_id,
                        )
                    )
                    added_example_caption = True
                else:
                    caption_texts.append(
                        (
                            (
                                f"{parts_caption}."
                                if arabic_captions
                                else f"The whole is divided into "
                                f"{_number_word(partitions)} equal parts."
                            ),
                            diagram.segment_id,
                        )
                    )
        if is_example:
            if not added_example_caption:
                caption_texts.append(
                    (
                        (
                            f"مثلاً، {fraction_label}."
                            if arabic_captions
                            else f"For example, {fraction_label}."
                        ),
                        diagram.segment_id,
                    )
                )
            provenance_notes.append(
                "Provenance: "
                f"{record.classification} {fraction_label} - {record.reason} "
                "Source IDs: "
                + (", ".join(record.source_ids) if record.source_ids else "none")
                + "."
            )
    text_items.extend((caption, False) for caption, _ in caption_texts)

    diagram_count = len(semantic.diagrams)
    if diagram_count:
        if diagram_count <= 2:
            content_region = (0.04, _CONTENT_TOP, 0.55, 0.65)
            diagram_bounds = (0.60, _CONTENT_TOP, 0.96, SAFE_BOTTOM)
            _content_height(
                text_items, width_fraction=0.55, max_height=0.65
            )
        else:
            content_height = max(
                0.18,
                _content_height(text_items, width_fraction=0.92),
            )
            content_region = (0.04, _CONTENT_TOP, 0.92, content_height)
            diagram_bounds = (
                0.04,
                _CONTENT_TOP + content_height + _LAYOUT_GAP,
                0.96,
                SAFE_BOTTOM,
            )
        areas = _diagram_areas(
            diagram_count,
            diagram_bounds[0],
            diagram_bounds[1],
            diagram_bounds[2],
            diagram_bounds[3],
        )
    else:
        content_height = max(
            0.18,
            _content_height(text_items, width_fraction=0.92, max_height=0.65),
        )
        content_region = (0.04, _CONTENT_TOP, 0.92, content_height)
        areas = []

    regions = [
        _region("title", "title", 0.05, 0.02, 0.9, 0.1),
        _region(
            "content",
            "content",
            content_region[0],
            content_region[1],
            content_region[2],
            content_region[3],
        ),
    ]
    for index, area in enumerate(areas, start=1):
        regions.append(
            _region(
                "diagram",
                f"diagram-{index}",
                area[0],
                area[1],
                area[2] - area[0],
                area[3] - area[1],
            )
        )

    layout = {"regions": regions}
    actions: list[dict[str, Any]] = []
    diagrams: list[dict[str, Any]] = []
    handwriting: list[dict[str, Any]] = []
    highlights: list[dict[str, Any]] = []
    diagram_by_id = {item.diagram_id: item for item in semantic.diagrams}
    diagram_index = {
        item.diagram_id: index
        for index, item in enumerate(semantic.diagrams)
    }
    order = 1
    emitted_diagrams: set[str] = set()

    def emit_diagram(diagram: SemanticDiagram) -> None:
        nonlocal order
        index = diagram_index[diagram.diagram_id]
        region_id = f"diagram-{index + 1}"
        area = areas[index]
        if diagram.diagram_type is SemanticDiagramType.EQUATION_STEPS:
            steps = diagram.data.get("steps") or []
            if not isinstance(steps, list) or not steps:
                raise SemanticWhiteboardError("equation_steps requires steps")
            for value in steps:
                equation_action = _action(
                    f"eq{order}",
                    "write_equation",
                    order,
                    diagram.segment_id,
                    region_id=region_id,
                    text=str(value),
                )
                actions.append(equation_action)
                handwriting.append(
                    {
                        "cue_id": f"hw{order}",
                        "action_id": equation_action["action_id"],
                        "mode": "equation",
                        "order": order,
                        "reveal_duration_seconds": 0.8,
                    }
                )
                order += 1
            return
        compiler = {
            SemanticDiagramType.FRACTION_BAR: _compile_fraction_bar,
            SemanticDiagramType.RECTANGLE: _compile_rectangle,
            SemanticDiagramType.CIRCLE: _compile_circle,
            SemanticDiagramType.COORDINATE_GRAPH: _compile_graph,
            SemanticDiagramType.NUMBER_LINE: _compile_number_line,
            SemanticDiagramType.FLOWCHART: _compile_flowchart,
        }.get(diagram.diagram_type)
        if compiler is None:
            raise SemanticWhiteboardError(
                f"unsupported semantic diagram type {diagram.diagram_type.value!r}"
            )
        new_actions, new_diagrams, order = compiler(
            diagram,
            segment_id=diagram.segment_id,
            start_order=order,
            area=area,
            region_id=region_id,
        )
        _uniquify_diagram_action_ids(
            new_actions,
            new_diagrams,
            {str(action["action_id"]) for action in actions},
            {
                str(item.get("object_id"))
                for intent in diagrams
                for item in intent.get("objects") or []
                if isinstance(item, dict)
            },
            diagram.diagram_id,
        )
        actions.extend(new_actions)
        diagrams.extend(new_diagrams)
        record = diagram_provenance.get(diagram.diagram_id)
        if record is not None and record.classification in {
            ILLUSTRATIVE_EXAMPLE,
            UNSUPPORTED,
        }:
            for intent in new_diagrams:
                purpose = str(intent.get("purpose") or "").strip()
                intent["purpose"] = (
                    f"{purpose} (illustrative example)"
                    if purpose
                    else "Illustrative example."
                )

    for step, shown, is_equation, emit_text in content_steps:
        if emit_text:
            action_id = f"step{order}"
            action_type = "write_equation" if is_equation else "write_text"
            actions.append(
                _action(
                    action_id,
                    action_type,
                    order,
                    step.segment_id,
                    region_id="content",
                    text=shown,
                    language=step.language,
                    direction=step.direction,
                    alignment=step.alignment,
                    semantic_role=step.semantic_role,
                    explanation=step.explanation,
                )
            )
            handwriting.append(
                {
                    "cue_id": f"hw{order}",
                    "action_id": action_id,
                    "mode": "equation" if is_equation else "handwrite",
                    "order": order,
                    "reveal_duration_seconds": 0.8,
                }
            )
            if step.highlight:
                highlights.append(
                    {
                        "highlight_id": f"hl{order}",
                        "target_action_id": action_id,
                        "segment_id": step.segment_id,
                        "style": "marker",
                        "order": order,
                        "color": "yellow",
                        "duration_seconds": 0.6,
                    }
                )
            order += 1
        if step.diagram_id and step.diagram_id not in emitted_diagrams:
            emit_diagram(diagram_by_id[step.diagram_id])
            emitted_diagrams.add(step.diagram_id)

    if derived_formula:
        formula_segment = next(
            (
                segment
                for segment in script.segments
                if "plus" in segment.text.casefold()
                or "=" in segment.text
            ),
            script.segments[-1],
        )
        action = _action(
            f"formula{order}",
            "write_equation",
            order,
            formula_segment.segment_id,
            region_id="content",
            text=derived_formula,
        )
        actions.append(action)
        handwriting.append(
            {
                "cue_id": f"hw{order}",
                "action_id": action["action_id"],
                "mode": "equation",
                "order": order,
                "reveal_duration_seconds": 0.8,
            }
        )
        order += 1

    for caption, caption_segment in caption_texts:
        actions.append(
            _action(
                f"caption{order}",
                "write_text",
                order,
                caption_segment,
                region_id="content",
                text=caption,
            )
        )
        handwriting.append(
            {
                "cue_id": f"hw{order}",
                "action_id": f"caption{order}",
                "mode": "handwrite",
                "order": order,
                "reveal_duration_seconds": 0.8,
            }
        )
        order += 1

    for diagram in semantic.diagrams:
        if diagram.diagram_id in emitted_diagrams:
            continue
        emit_diagram(diagram)
        emitted_diagrams.add(diagram.diagram_id)

    if not actions:
        raise SemanticWhiteboardError("semantic plan produced no drawing actions")

    highlight_index = len(highlights) + 1
    for intent in diagrams:
        objects_by_id = {
            str(item.get("object_id")): item
            for item in intent.get("objects") or []
            if isinstance(item, dict)
        }
        for declaration in intent.get("highlights") or []:
            if not isinstance(declaration, dict):
                continue
            target_id = str(declaration.get("target_object_id") or "")
            target = objects_by_id.get(target_id)
            if not target:
                continue
            for action_id in target.get("action_ids") or []:
                highlights.append(
                    {
                        "highlight_id": _ids("diagram-highlight", highlight_index),
                        "target_action_id": str(action_id),
                        "segment_id": intent.get("segment_id"),
                        "style": declaration.get("style") or "marker",
                        "order": highlight_index,
                        "color": "yellow",
                        "duration_seconds": 0.6,
                    }
                )
                highlight_index += 1

    payload = {
        "scene_id": semantic.scene_id,
        "layout": layout,
        "layout_contract": {"version": "1.1"},
        "drawing": {"actions": actions},
        "handwriting": {"cues": handwriting},
        "highlights": {"cues": highlights},
        "continuity": {
            "mode": "fresh_board",
            "carry_over_action_ids": [],
            "clear_region_ids": [],
            "notes": [],
        },
        "diagrams": diagrams,
        "presentation_notes": [
            semantic.objective or planning_input.scene.objective,
            "Compiled from semantic whiteboard plan 2.0.",
            *provenance_notes,
        ],
    }
    try:
        return WhiteboardPlan.from_dict(payload)
    except ContractError as exc:
        raise SemanticWhiteboardError(str(exc)) from exc


__all__ = [
    "SEMANTIC_WHITEBOARD_SCHEMA_VERSION",
    "SemanticDiagram",
    "SemanticDiagramType",
    "SemanticStep",
    "SemanticWhiteboardError",
    "SemanticWhiteboardPlan",
    "compile_semantic_whiteboard",
    "semantic_whiteboard_schema",
]
