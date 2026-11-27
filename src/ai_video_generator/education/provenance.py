"""Deterministic provenance classification for generated educational content.

Responsibility: label narration statements and visible diagram values as
``source_supported``, ``derived_explanation``, ``illustrative_example``, or
``unsupported`` using the actual source excerpts that were supplied to the
planning agents.
Workflow: the semantic whiteboard compiler uses the classifier to mark invented
diagram values, the planning-artifact writer persists a provenance report, and
the educational evaluator re-checks the same rules against persisted evidence.
Inputs: source excerpt records, narration text, visible board text, and cited
source IDs.
Outputs: immutable classification records plus a JSON-serializable report.
Interacts with: ``whiteboard.semantic_plan``, ``services.planning_artifacts``,
and ``education.validators``.

This module does not call an LLM and does not decide whether an illustrative
example is pedagogically good. It only records what the source does and does not
support. A statement is never upgraded to ``source_supported`` because a model
repeated it: generated narration is evidence of internal consistency, not of
source content.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

PROVENANCE_SCHEMA_VERSION = "1.0"
PROVENANCE_REPORT_NAME = "provenance.json"

SOURCE_SUPPORTED = "source_supported"
DERIVED_EXPLANATION = "derived_explanation"
ILLUSTRATIVE_EXAMPLE = "illustrative_example"
UNSUPPORTED = "unsupported"
CLASSIFICATIONS = (
    SOURCE_SUPPORTED,
    DERIVED_EXPLANATION,
    ILLUSTRATIVE_EXAMPLE,
    UNSUPPORTED,
)

_NUMBER_WORDS = {
    "zero": 0,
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
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}
_TENS = ("twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")
_ONES = (
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
)
_DENOMINATOR_WORDS = {
    "half": 2,
    "halves": 2,
    "third": 3,
    "thirds": 3,
    "quarter": 4,
    "quarters": 4,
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
    "eleventh": 11,
    "elevenths": 11,
    "twelfth": 12,
    "twelfths": 12,
    "twentieth": 20,
    "twentieths": 20,
}
_EXAMPLE_MARKERS = (
    "for example",
    "for instance",
    "e.g.",
    "an example",
    "example:",
    "suppose",
    "imagine",
    "consider",
    "مثال",
    "مثلا",
    "مثلاً",
    "على سبيل المثال",
    "افترض",
    "تخيل",
)
_OPERATOR_WORDS = (
    (re.compile(r"\bplus\b", re.IGNORECASE), "+"),
    (re.compile(r"\bminus\b", re.IGNORECASE), "-"),
    (re.compile(r"\btimes\b", re.IGNORECASE), "*"),
    (re.compile(r"\bmultiplied by\b", re.IGNORECASE), "*"),
    (re.compile(r"\bdivided by\b", re.IGNORECASE), "/"),
    (re.compile(r"\bequals?\b", re.IGNORECASE), "="),
    (re.compile(r"\bequal to\b", re.IGNORECASE), "="),
    (re.compile(r"\bsquared\b", re.IGNORECASE), "^2"),
    (re.compile(r"\bcubed\b", re.IGNORECASE), "^3"),
    (re.compile(r"\bsquare root of\b", re.IGNORECASE), "sqrt"),
)
_FRACTION_WORD = re.compile(
    r"\b(" + "|".join(_NUMBER_WORDS) + r")[\s-]+("
    + "|".join(_DENOMINATOR_WORDS)
    + r")\b",
    re.IGNORECASE,
)
_COMPOUND_NUMBER = re.compile(
    r"\b(" + "|".join(_TENS) + r")[\s-]+(" + "|".join(_ONES) + r")\b",
    re.IGNORECASE,
)
_NUMBER_TOKEN = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?:/\d+)?(?![\w.])")
_FRACTION_TOKEN = re.compile(r"(?<![\w.])(\d+)\s*/\s*(\d+)(?![\w.])")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
_CLAUSE_SPLIT = re.compile(r",\s+and\s+|\s+and\s+", re.IGNORECASE)
_WORD_TOKEN = re.compile(r"[a-z]+|\d+(?:/\d+)?(?:\.\d+)?")
_COUNT_NOUNS = {
    "fraction",
    "fractions",
    "example",
    "examples",
    "step",
    "steps",
    "scene",
    "scenes",
}
_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "this",
    "to",
    "we",
    "with",
    "you",
    "your",
}


class ProvenanceError(ValueError):
    """Raised when provenance input is malformed."""


@dataclass(frozen=True, slots=True)
class SourceRecord:
    """One source excerpt available to a scene."""

    source_id: str
    text: str
    page_number: int | None = None
    section_title: str = ""

    def __post_init__(self) -> None:
        if not str(self.source_id).strip():
            raise ProvenanceError("source_id must not be blank")
        if not isinstance(self.text, str):
            raise ProvenanceError("source text must be a string")
        if self.page_number is not None and self.page_number < 1:
            raise ProvenanceError("source page_number must be positive")

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "page_number": self.page_number,
            "section_title": self.section_title,
        }


@dataclass(frozen=True, slots=True)
class ClassificationRecord:
    """One classified statement or diagram value."""

    text: str
    classification: str
    source_ids: tuple[str, ...] = ()
    page_numbers: tuple[int, ...] = ()
    reason: str = ""
    numeric_tokens: tuple[str, ...] = ()
    origin: str = "narration"

    def __post_init__(self) -> None:
        if self.classification not in CLASSIFICATIONS:
            raise ProvenanceError(
                f"unknown classification {self.classification!r}"
            )

    @property
    def is_supported(self) -> bool:
        return self.classification in {SOURCE_SUPPORTED, DERIVED_EXPLANATION}

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "classification": self.classification,
            "source_ids": list(self.source_ids),
            "page_numbers": list(self.page_numbers),
            "reason": self.reason,
            "numeric_tokens": list(self.numeric_tokens),
            "origin": self.origin,
        }


@dataclass(frozen=True, slots=True)
class SceneProvenance:
    scene_id: str
    sources: tuple[SourceRecord, ...] = ()
    statements: tuple[ClassificationRecord, ...] = ()
    diagram_values: tuple[ClassificationRecord, ...] = ()
    source_id_checks: tuple[dict[str, Any], ...] = ()
    notes: tuple[str, ...] = ()

    @property
    def summary(self) -> dict[str, int]:
        counts = {name: 0 for name in CLASSIFICATIONS}
        for record in (*self.statements, *self.diagram_values):
            counts[record.classification] = counts.get(record.classification, 0) + 1
        counts["source_id_errors"] = sum(
            1 for check in self.source_id_checks if not check.get("valid")
        )
        return counts

    def to_dict(self) -> dict[str, Any]:
        return {
            "scene_id": self.scene_id,
            "sources": [source.to_dict() for source in self.sources],
            "statements": [record.to_dict() for record in self.statements],
            "diagram_values": [record.to_dict() for record in self.diagram_values],
            "source_id_checks": list(self.source_id_checks),
            "notes": list(self.notes),
            "summary": self.summary,
        }


@dataclass(frozen=True, slots=True)
class ProvenanceReport:
    lesson_id: str
    scenes: tuple[SceneProvenance, ...]
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    schema_version: str = PROVENANCE_SCHEMA_VERSION

    @property
    def summary(self) -> dict[str, int]:
        totals = {name: 0 for name in CLASSIFICATIONS}
        totals["source_id_errors"] = 0
        for scene in self.scenes:
            for key, value in scene.summary.items():
                totals[key] = totals.get(key, 0) + value
        return totals

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "lesson_id": self.lesson_id,
            "created_at": self.created_at,
            "summary": self.summary,
            "scenes": [scene.to_dict() for scene in self.scenes],
        }


def _canonical_fraction(numerator: int, denominator: int) -> str:
    if denominator == 0:
        return f"{numerator}/{denominator}"
    value = Fraction(numerator, denominator)
    if value.denominator == 1:
        return str(value.numerator)
    return f"{value.numerator}/{value.denominator}"


def normalize_number_words(text: str) -> str:
    """Convert English number words to digits, leaving other words intact.

    This lets ``six by four`` and ``6 by 4`` compare equal without turning
    ``one half`` into a fraction token, which would hide the word ``half`` from
    concept and fact matching.
    """
    if not isinstance(text, str):
        raise ProvenanceError("text must be a string")

    def compound_replacement(match: re.Match[str]) -> str:
        return str(
            _NUMBER_WORDS[match.group(1).casefold()]
            + _NUMBER_WORDS[match.group(2).casefold()]
        )

    value = _COMPOUND_NUMBER.sub(compound_replacement, text)
    for word, number in _NUMBER_WORDS.items():
        value = re.sub(rf"\b{word}\b", str(number), value, flags=re.IGNORECASE)
    return value


def normalize_for_matching(text: str) -> str:
    """Normalize number words, fractions, and operator words deterministically."""
    if not isinstance(text, str):
        raise ProvenanceError("text must be a string")
    value = (
        text.replace("−", "-")
        .replace("–", "-")
        .replace("—", "-")
        .replace("×", "*")
        .replace("÷", "/")
        .replace("\u00a0", " ")
    )

    def fraction_replacement(match: re.Match[str]) -> str:
        numerator = _NUMBER_WORDS[match.group(1).casefold()]
        denominator = _DENOMINATOR_WORDS[match.group(2).casefold()]
        return _canonical_fraction(numerator, denominator)

    value = _FRACTION_WORD.sub(fraction_replacement, value)

    def compound_replacement(match: re.Match[str]) -> str:
        return str(
            _NUMBER_WORDS[match.group(1).casefold()]
            + _NUMBER_WORDS[match.group(2).casefold()]
        )

    value = _COMPOUND_NUMBER.sub(compound_replacement, value)
    for word, number in _NUMBER_WORDS.items():
        value = re.sub(rf"\b{word}\b", str(number), value, flags=re.IGNORECASE)
    for pattern, replacement in _OPERATOR_WORDS:
        value = pattern.sub(replacement, value)
    value = value.casefold()
    value = re.sub(r"[^a-z0-9/^+\-*=().\s]", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


def numeric_tokens(text: str) -> tuple[str, ...]:
    """Return canonical numeric tokens, including reduced fraction forms."""
    # Page and source-ID references are provenance metadata, not math claims.
    text = re.sub(
        r"\b(?:source|src|pages?)[-_ ]?\d+\b", " ", text, flags=re.IGNORECASE
    )
    normalized = normalize_for_matching(text)
    # Protect decimal points, then remove sentence punctuation so a fraction at
    # the end of a sentence is still recognised as one token.
    normalized = re.sub(
        r"(\d)\.(\d)", lambda match: match.group(1) + "\ue000" + match.group(2), normalized
    )
    normalized = re.sub(r"[.,;:!?]+", " ", normalized)
    normalized = normalized.replace("\uE000", ".")
    tokens: list[str] = []
    for match in _FRACTION_TOKEN.finditer(normalized):
        tokens.append(
            _canonical_fraction(int(match.group(1)), int(match.group(2)))
        )
    without_fractions = _FRACTION_TOKEN.sub(" ", normalized)
    tokens.extend(_NUMBER_TOKEN.findall(without_fractions))
    return tuple(dict.fromkeys(tokens))


def _content_tokens(text: str) -> set[str]:
    return {
        token
        for token in _WORD_TOKEN.findall(normalize_for_matching(text))
        if token not in _STOPWORDS
    }


def _compact(text: str) -> str:
    return re.sub(r"\s+", " ", normalize_for_matching(text)).strip()


def _contains(statement: str, source: str) -> bool:
    compact_statement = _compact(statement)
    compact_source = _compact(source)
    if not compact_statement or not compact_source:
        return False
    if compact_statement in compact_source:
        return True
    # A statement may quote one complete source sentence with attribution.
    for sentence in _SENTENCE_SPLIT.split(source):
        compact_sentence = _compact(sentence)
        if len(compact_sentence) >= 20 and compact_sentence in compact_statement:
            return True
    # Or it may quote a long source clause inside a longer sentence.
    for clause in re.split(r"[,.;:]\s*|\n", source):
        compact_clause = _compact(clause)
        if len(compact_clause) >= 20 and compact_clause in compact_statement:
            return True
    # A sentence may combine two source sentences with "and".
    clauses = [
        clause.strip(" ,.;:")
        for clause in _CLAUSE_SPLIT.split(statement)
        if clause.strip(" ,.;:")
    ]
    return len(clauses) > 1 and all(
        _compact(clause) in compact_source for clause in clauses
    )


def _overlap(statement: str, source: str) -> float:
    statement_tokens = _content_tokens(statement)
    if not statement_tokens:
        return 0.0
    return len(statement_tokens & _content_tokens(source)) / len(statement_tokens)


def _coerce_source(value: Any) -> SourceRecord:
    if isinstance(value, SourceRecord):
        return value
    if isinstance(value, Mapping):
        reference = value.get("reference")
        reference = reference if isinstance(reference, Mapping) else {}
        page = value.get("page_number", reference.get("page_number"))
        return SourceRecord(
            source_id=str(value.get("source_id") or ""),
            text=str(value.get("text") or ""),
            page_number=int(page) if page is not None else None,
            section_title=str(
                value.get("section_title") or reference.get("section_title") or ""
            ),
        )
    source_id = getattr(value, "source_id", None)
    text = getattr(value, "text", None)
    if source_id is None or text is None:
        raise ProvenanceError(
            "source must be a SourceRecord, a mapping, or an object with "
            "source_id/text attributes"
        )
    reference = getattr(value, "reference", None)
    page = getattr(reference, "page_number", None)
    section = getattr(reference, "section_title", None)
    return SourceRecord(
        source_id=str(source_id),
        text=str(text),
        page_number=int(page) if page is not None else None,
        section_title=str(section or ""),
    )


def _matching_sources(
    statement: str, sources: Sequence[SourceRecord]
) -> list[tuple[SourceRecord, float, bool]]:
    matches: list[tuple[SourceRecord, float, bool]] = []
    for source in sources:
        overlap = _overlap(statement, source.text)
        contained = _contains(statement, source.text)
        if contained or overlap >= 0.35:
            matches.append((source, overlap, contained))
    matches.sort(key=lambda item: (item[2], item[1]), reverse=True)
    return matches


def _record(
    text: str,
    classification: str,
    matches: Sequence[tuple[SourceRecord, float, bool]],
    *,
    reason: str,
    origin: str,
    numeric: tuple[str, ...] | None = None,
) -> ClassificationRecord:
    source_ids = tuple(
        dict.fromkeys(source.source_id for source, _, _ in matches)
    )
    pages = tuple(
        sorted(
            {
                source.page_number
                for source, _, _ in matches
                if source.page_number is not None
            }
        )
    )
    return ClassificationRecord(
        text=text,
        classification=classification,
        source_ids=source_ids,
        page_numbers=pages,
        reason=reason,
        numeric_tokens=numeric if numeric is not None else numeric_tokens(text),
        origin=origin,
    )


def _is_count_descriptor(text: str, token: str) -> bool:
    """Return True when a bare number is a count of objects, not a value.

    ``two fractions`` describes how many fractions are being discussed; it is
    not a mathematical claim about the value two. Fractions, decimals, and
    numbers followed by other words remain mathematical tokens.
    """
    if "/" in token or "." in token:
        return False
    normalized = normalize_for_matching(text)
    pattern = re.compile(rf"(?<![\w.]){re.escape(token)}\s+([a-z]+)")
    following = pattern.findall(normalized)
    return bool(following) and all(word in _COUNT_NOUNS for word in following)


def classify_statement(
    text: str,
    sources: Iterable[SourceRecord | Mapping[str, Any]],
    *,
    origin: str = "narration",
) -> ClassificationRecord:
    """Classify one narration statement against the supplied source excerpts."""
    if not isinstance(text, str) or not text.strip():
        raise ProvenanceError("statement text must not be blank")
    records = [_coerce_source(item) for item in sources]
    math_tokens = tuple(
        token for token in numeric_tokens(text) if not _is_count_descriptor(text, token)
    )
    if not records:
        return ClassificationRecord(
            text=text,
            classification=UNSUPPORTED,
            reason="No source excerpts were available for this scene.",
            numeric_tokens=math_tokens,
            origin=origin,
        )

    matches = _matching_sources(text, records)
    statement_numbers = set(math_tokens)
    source_numbers = {
        token for source in records for token in numeric_tokens(source.text)
    }
    missing_numbers = statement_numbers - source_numbers
    best_overlap = max((overlap for _, overlap, _ in matches), default=0.0)
    contained = any(flag for _, _, flag in matches)

    if contained and not missing_numbers:
        return _record(
            text,
            SOURCE_SUPPORTED,
            matches,
            reason="The statement is present in the cited source excerpt.",
            origin=origin,
            numeric=math_tokens,
        )
    if matches and best_overlap >= 0.5 and not missing_numbers:
        return _record(
            text,
            DERIVED_EXPLANATION,
            matches,
            reason=(
                "The statement paraphrases or combines source sentences without "
                "adding numbers that are absent from the source."
            ),
            origin=origin,
            numeric=math_tokens,
        )
    lowered = text.casefold()
    has_example_marker = any(marker in lowered for marker in _EXAMPLE_MARKERS)
    equation_consistent = _equation_is_consistent(text)
    if (
        matches
        and missing_numbers
        and (best_overlap >= 0.35 or has_example_marker)
        and not equation_consistent
        and not (
            "=" in text
            and math_tokens
            and not has_example_marker
        )
    ):
        return _record(
            text,
            ILLUSTRATIVE_EXAMPLE,
            matches,
            reason=(
                "The statement introduces numeric values that are not present in "
                "the cited source; it is treated as an illustrative example."
            ),
            origin=origin,
            numeric=math_tokens,
        )
    if has_example_marker:
        return _record(
            text,
            ILLUSTRATIVE_EXAMPLE,
            matches or [(source, 0.0, False) for source in records],
            reason=(
                "The statement explicitly introduces an example rather than "
                "restating a source fact; source IDs are cited for context."
            ),
            origin=origin,
            numeric=math_tokens,
        )
    if equation_consistent and math_tokens:
        references = list(matches)
        if not references:
            references = [
                (source, 0.0, False)
                for source in records
                if set(math_tokens) & set(numeric_tokens(source.text))
            ] or [(records[0], 0.0, False)]
        return _record(
            text,
            DERIVED_EXPLANATION,
            references,
            reason=(
                "The statement is a true arithmetic derivation using values "
                "from the cited source excerpt."
            ),
            origin=origin,
            numeric=math_tokens,
        )
    equal_values = {
        _fraction_value(token) for token in math_tokens
    }
    if (
        matches
        and math_tokens
        and len(equal_values) == 1
        and None not in equal_values
    ):
        return _record(
            text,
            DERIVED_EXPLANATION,
            matches,
            reason=(
                "The statement shows two equivalent representations of the "
                "same value."
            ),
            origin=origin,
            numeric=math_tokens,
        )
    return _record(
        text,
        UNSUPPORTED,
        matches[:1],
        reason=(
            "No cited source excerpt contains or closely paraphrases the "
            "statement."
        ),
        origin=origin,
        numeric=math_tokens,
    )


def _fraction_value(value: str) -> Fraction | None:
    try:
        return Fraction(value)
    except (ValueError, ZeroDivisionError):
        return None


def _derived_from_source_numbers(value: str, source_numbers: set[str]) -> bool:
    target = _fraction_value(value)
    if target is None:
        return False
    candidates = [
        _fraction_value(number)
        for number in sorted(source_numbers)
        if "/" in number or number.replace(".", "", 1).isdigit()
    ]
    values = [number for number in candidates if number is not None]
    for left in values:
        if left == target:
            return True
        for right in values:
            for result in (left + right, left - right, left * right):
                if result == target:
                    return True
            if right != 0 and left / right == target:
                return True
    return False


def _equation_is_consistent(value: str) -> bool:
    if "=" not in value:
        # Egyptian Arabic narration often spells equality and addition out.
        value = (
            value.replace("بيساوي", "=")
            .replace("يساوي", "=")
            .replace("تساوي", "=")
            .replace("زائد", "+")
            .replace("ناقص", "-")
        )
    if "=" not in value:
        return False
    numeric_sides: list[Fraction] = []
    for part in value.split("="):
        try:
            result = _evaluate_arithmetic(part)
        except (ValueError, ZeroDivisionError):
            return False
        if result is not None:
            numeric_sides.append(result)
    if len(numeric_sides) < 2:
        return False
    return all(item == numeric_sides[0] for item in numeric_sides[1:])


def _evaluate_arithmetic(expression: str) -> Fraction | None:
    """Evaluate a small arithmetic expression without arbitrary code."""
    normalized = normalize_for_matching(expression)
    normalized = normalized.replace("^", "**")
    if not re.fullmatch(r"[0-9+\-*/().\s]+", normalized):
        match = re.search(r"[0-9][0-9+\-*/().\s]*", normalized)
        if match is None:
            return None
        normalized = match.group(0).strip()
    normalized = normalized.rstrip(".,;:")
    try:
        import ast

        tree = ast.parse(normalized, mode="eval")
    except SyntaxError:
        return None

    def visit(node: Any) -> Fraction:
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return Fraction(str(node.value))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = visit(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp):
            left = visit(node.left)
            right = visit(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                return left / right
            if isinstance(node.op, ast.Pow):
                if right.denominator != 1 or abs(int(right)) > 8:
                    raise ValueError("unsupported exponent")
                return left ** int(right)
        raise ValueError("unsupported arithmetic")

    try:
        return visit(tree)
    except (ValueError, ZeroDivisionError):
        return None


def classify_diagram_value(
    value: str,
    sources: Iterable[SourceRecord | Mapping[str, Any]],
    *,
    context: str = "",
    presented_as_example: bool = False,
    origin: str = "diagram",
) -> ClassificationRecord:
    """Classify one visible diagram value or short label."""
    if not isinstance(value, str) or not value.strip():
        raise ProvenanceError("diagram value must not be blank")
    records = [_coerce_source(item) for item in sources]
    numbers = set(numeric_tokens(value))
    source_numbers = {
        token for source in records for token in numeric_tokens(source.text)
    }
    matches = _matching_sources(value, records)
    lowered = f"{value} {context}".casefold()
    has_example_marker = any(marker in lowered for marker in _EXAMPLE_MARKERS)

    if numbers and numbers <= source_numbers:
        return _record(
            value,
            SOURCE_SUPPORTED,
            matches,
            reason="Every numeric value in the diagram label is present in the source.",
            origin=origin,
        )
    if not numbers and matches:
        return _record(
            value,
            SOURCE_SUPPORTED,
            matches,
            reason="The label text is present in the cited source excerpt.",
            origin=origin,
        )
    derived = all(
        _derived_from_source_numbers(number, source_numbers) for number in numbers
    ) if numbers else False
    consistent = _equation_is_consistent(value)
    if derived or consistent:
        references = list(matches)
        if not references and records:
            references = [
                (source, 0.0, False)
                for source in records
                if numbers & set(numeric_tokens(source.text))
            ] or [(records[0], 0.0, False)]
        return _record(
            value,
            DERIVED_EXPLANATION,
            references,
            reason=(
                "The diagram value is arithmetically derived from numbers in the "
                "source excerpt."
            ),
            origin=origin,
        )
    if presented_as_example and records:
        return _record(
            value,
            ILLUSTRATIVE_EXAMPLE,
            matches or [(source, 0.0, False) for source in records],
            reason=(
                "The diagram value is not present in the cited source and is "
                "explicitly presented as an illustrative example."
            ),
            origin=origin,
        )
    if has_example_marker and records:
        return _record(
            value,
            ILLUSTRATIVE_EXAMPLE,
            matches or [(source, 0.0, False) for source in records],
            reason=(
                "The diagram value is explicitly presented as an example and is "
                "not present in the cited source."
            ),
            origin=origin,
        )
    return _record(
        value,
        UNSUPPORTED,
        matches[:1],
        reason=(
            "The diagram value is not present in, or derivable from, the cited "
            "source excerpt."
        ),
        origin=origin,
    )


def check_source_id(
    source_id: str,
    sources: Sequence[SourceRecord],
    *,
    cited_page: int | None = None,
    cited_section: str | None = None,
) -> dict[str, Any]:
    """Verify that a cited ID exists and, when supplied, its page/section agree."""
    match = next(
        (source for source in sources if source.source_id == source_id), None
    )
    if match is None:
        return {
            "source_id": source_id,
            "valid": False,
            "reason": "Source ID does not exist in the scene source excerpts.",
            "known_source_ids": sorted(source.source_id for source in sources),
        }
    problems: list[str] = []
    if cited_page is not None and match.page_number != cited_page:
        problems.append(
            f"page {cited_page} does not match excerpt page {match.page_number}"
        )
    if cited_section and match.section_title:
        if cited_section.casefold().strip() != match.section_title.casefold().strip():
            problems.append(
                f"section {cited_section!r} does not match excerpt section "
                f"{match.section_title!r}"
            )
    return {
        "source_id": source_id,
        "valid": not problems,
        "page_number": match.page_number,
        "section_title": match.section_title,
        "reason": "; ".join(problems) if problems else "Source ID resolved.",
    }


def _split_sentences(text: str) -> list[str]:
    return [
        sentence.strip()
        for sentence in _SENTENCE_SPLIT.split(text or "")
        if sentence.strip()
    ]


def _looks_like_diagram_value(text: str) -> bool:
    value = text.strip()
    if not value:
        return False
    if len(value) > 80:
        return False
    if "/" in value or "=" in value or "^" in value:
        return True
    if re.fullmatch(r"[\s\d.,()+\-*/^=]+", value):
        return True
    return False


def build_scene_provenance(
    *,
    scene_id: str,
    sources: Iterable[SourceRecord | Mapping[str, Any]],
    narration: str = "",
    visible_texts: Iterable[str] = (),
    cited_source_ids: Iterable[str] = (),
    notes: Iterable[str] = (),
) -> SceneProvenance:
    """Classify one scene's narration and visible board values."""
    records = [_coerce_source(item) for item in sources]
    statements = tuple(
        classify_statement(sentence, records)
        for sentence in _split_sentences(narration)
    )
    diagram_values: list[ClassificationRecord] = []
    seen: set[str] = set()
    visible = [
        text
        for text in visible_texts
        if isinstance(text, str) and text.strip()
    ]
    # A diagram label is presented in the context of the whole board. If the
    # board explicitly introduces an example, the label inherits that framing;
    # otherwise it is judged on its own numeric content.
    scene_context = " ".join([narration, *visible])
    for text in visible:
        key = " ".join(text.casefold().split())
        if key in seen:
            continue
        seen.add(key)
        if _looks_like_diagram_value(text):
            diagram_values.append(
                classify_diagram_value(text, records, context=scene_context)
            )
        # Long prose board text is covered by the existing concept and
        # forbidden-claim checks; classifying every heading here would add
        # noise without adding a numeric fidelity signal.
    source_id_checks = tuple(
        check_source_id(source_id, records)
        for source_id in dict.fromkeys(str(item) for item in cited_source_ids)
    )
    return SceneProvenance(
        scene_id=scene_id,
        sources=tuple(records),
        statements=statements,
        diagram_values=tuple(diagram_values),
        source_id_checks=source_id_checks,
        notes=tuple(str(note) for note in notes),
    )


def _source_records_from_excerpts(excerpts: Iterable[Any]) -> list[SourceRecord]:
    return [_coerce_source(excerpt) for excerpt in excerpts]


_AXIS_TICK_TEXT = re.compile(r"[+-]?\d+(?:\.\d+)?")
_AXIS_DIAGRAM_TYPES = frozenset({"number_line", "coordinate_graph"})
_AXIS_OBJECT_ROLES = frozenset({"axis", "line"})


def _enum_value(value: Any) -> str:
    return str(getattr(value, "value", value))


def _is_generated_axis_tick(diagram: Any, label: Any, objects: Mapping[str, Any]) -> bool:
    """Return True for numeric scale labels on an axis or number line.

    Axis ticks are layout scaffolding generated from a declared range, not
    independent educational claims. Plotted point labels, equations, and
    authored values remain in the provenance report.
    """
    if _enum_value(getattr(diagram, "diagram_type", "")) not in _AXIS_DIAGRAM_TYPES:
        return False
    target = objects.get(str(getattr(label, "target_object_id", "")))
    if target is None:
        return False
    if _enum_value(getattr(target, "role", "")) not in _AXIS_OBJECT_ROLES:
        return False
    text = str(getattr(label, "text", "")).strip()
    return bool(_AXIS_TICK_TEXT.fullmatch(text))


def _axis_tick_action_ids(whiteboard: Any) -> set[str]:
    """Collect drawing actions that implement generated axis ticks."""
    ticks: set[str] = set()
    for diagram in getattr(whiteboard, "diagrams", ()) or ():
        if _enum_value(getattr(diagram, "diagram_type", "")) not in _AXIS_DIAGRAM_TYPES:
            continue
        for item in getattr(diagram, "objects", ()) or ():
            if _enum_value(getattr(item, "role", "")) not in _AXIS_OBJECT_ROLES:
                continue
            ticks.update(
                str(action_id)
                for action_id in getattr(item, "action_ids", ()) or ()
            )
    return ticks


def _whiteboard_visible_texts(whiteboard: Any) -> list[str]:
    texts: list[str] = []
    tick_actions = _axis_tick_action_ids(whiteboard)
    drawing = getattr(whiteboard, "drawing", None)
    for action in getattr(drawing, "actions", ()) or ():
        if getattr(action, "text", None):
            texts.append(str(action.text))
        if (
            getattr(action, "label", None)
            and str(getattr(action, "action_id", "")) not in tick_actions
        ):
            texts.append(str(action.label))
    for diagram in getattr(whiteboard, "diagrams", ()) or ():
        objects = {
            str(getattr(item, "object_id", "")): item
            for item in getattr(diagram, "objects", ()) or ()
        }
        for label in getattr(diagram, "labels", ()) or ():
            if _is_generated_axis_tick(diagram, label, objects):
                continue
            texts.append(str(getattr(label, "text", label)))
    return texts


def build_provenance_report(
    lesson_plan: Any,
    packages: Iterable[Any],
) -> ProvenanceReport:
    """Build a report from a validated lesson plan and scene packages."""
    scenes: list[SceneProvenance] = []
    for package in packages:
        brief = next(
            (
                scene
                for scene in lesson_plan.scenes
                if scene.scene_id == package.scene_id
            ),
            None,
        )
        if brief is None:
            raise ProvenanceError(
                f"scene package {package.scene_id!r} has no lesson-plan scene"
            )
        sources = _source_records_from_excerpts(brief.source_excerpts)
        cited: list[str] = []
        for point in getattr(package.script, "key_points", ()) or ():
            cited.extend(str(item) for item in getattr(point, "source_ids", ()))
        scenes.append(
            build_scene_provenance(
                scene_id=package.scene_id,
                sources=sources,
                narration=getattr(package.script, "narration", ""),
                visible_texts=_whiteboard_visible_texts(package.whiteboard),
                cited_source_ids=cited,
            )
        )
    return ProvenanceReport(
        lesson_id=str(lesson_plan.lesson_id),
        scenes=tuple(scenes),
    )


def write_provenance_report(
    path: Path | str, report: ProvenanceReport
) -> dict[str, Any]:
    """Persist a report as stable JSON and return the serialized payload."""
    payload = report.to_dict()
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return payload


def report_digest(report: ProvenanceReport) -> str:
    encoded = json.dumps(
        report.to_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


__all__ = [
    "CLASSIFICATIONS",
    "DERIVED_EXPLANATION",
    "ILLUSTRATIVE_EXAMPLE",
    "PROVENANCE_REPORT_NAME",
    "PROVENANCE_SCHEMA_VERSION",
    "SOURCE_SUPPORTED",
    "UNSUPPORTED",
    "ClassificationRecord",
    "ProvenanceError",
    "ProvenanceReport",
    "SceneProvenance",
    "SourceRecord",
    "build_provenance_report",
    "build_scene_provenance",
    "check_source_id",
    "classify_diagram_value",
    "classify_statement",
    "normalize_for_matching",
    "numeric_tokens",
    "report_digest",
    "write_provenance_report",
]
