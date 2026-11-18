"""Versioned educational benchmark case contracts and loader.

A benchmark case is a curated, source-grounded expectation set: objectives,
essential concepts, required facts, deterministic math checks, worked-example
answers, diagram expectations, progression, source provenance, and known failure
cases. Generated artifacts are evaluated against these expectations, never used
to invent them.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

BENCHMARK_SCHEMA_VERSION = "1.0"
SUPPORTED_BENCHMARK_VERSIONS = frozenset({"1.0.0"})


class BenchmarkError(ValueError):
    pass


def _text(value: Any, field_name: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise BenchmarkError(f"{field_name} must be a string")
    if not allow_empty and not value.strip():
        raise BenchmarkError(f"{field_name} must not be blank")
    return value


def _text_list(value: Any, field_name: str, *, required: bool = False) -> tuple[str, ...]:
    if value is None and not required:
        return ()
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise BenchmarkError(f"{field_name} must be a list of strings")
    normalized = tuple(item.strip() for item in value if item.strip())
    if required and not normalized:
        raise BenchmarkError(f"{field_name} must not be empty")
    return normalized


def _dict_list(value: Any, field_name: str) -> tuple[dict[str, Any], ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or not all(isinstance(item, Mapping) for item in value):
        raise BenchmarkError(f"{field_name} must be a list of objects")
    return tuple(dict(item) for item in value)


@dataclass(frozen=True, slots=True)
class SourceExcerptSpec:
    source_id: str
    text: str
    page_number: int = 1
    section_title: str | None = None

    def __post_init__(self) -> None:
        _text(self.source_id, "source_excerpt.source_id")
        _text(self.text, "source_excerpt.text")
        if not isinstance(self.page_number, int) or self.page_number < 1:
            raise BenchmarkError("source_excerpt.page_number must be >= 1")
        if self.section_title is not None:
            _text(self.section_title, "source_excerpt.section_title")

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "page_number": self.page_number,
            "section_title": self.section_title,
            "text": self.text,
        }


@dataclass(frozen=True, slots=True)
class BenchmarkCase:
    case_id: str
    subject: str
    difficulty: str
    title: str
    source_kind: str
    source_text: str
    source_document_id: str
    source_pdf: str | None
    excerpts: tuple[SourceExcerptSpec, ...]
    expected_objectives: tuple[str, ...]
    essential_concepts: tuple[str, ...]
    required_facts: tuple[dict[str, Any], ...]
    required_formulas: tuple[dict[str, Any], ...]
    math_checks: tuple[dict[str, Any], ...]
    worked_examples: tuple[dict[str, Any], ...]
    expected_diagrams: tuple[dict[str, Any], ...]
    expected_scene_progression: tuple[str, ...]
    expected_source_ids: tuple[str, ...]
    acceptable_generated_additions: tuple[str, ...]
    known_failure_cases: tuple[str, ...]
    forbidden_claims: tuple[dict[str, Any], ...]
    media: dict[str, Any] | None = None
    default_workflow: str | None = None
    notes: str = ""

    @property
    def source_by_id(self) -> dict[str, SourceExcerptSpec]:
        return {item.source_id: item for item in self.excerpts}

    def canonical_hash(self) -> str:
        payload = self.to_dict()
        payload.pop("default_workflow", None)
        encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "subject": self.subject,
            "difficulty": self.difficulty,
            "title": self.title,
            "source": {
                "kind": self.source_kind,
                "document_id": self.source_document_id,
                "text": self.source_text,
                "pdf_path": self.source_pdf,
                "excerpts": [item.to_dict() for item in self.excerpts],
            },
            "expected_objectives": list(self.expected_objectives),
            "essential_concepts": list(self.essential_concepts),
            "required_facts": list(self.required_facts),
            "required_formulas": list(self.required_formulas),
            "math_checks": list(self.math_checks),
            "worked_examples": list(self.worked_examples),
            "expected_diagrams": list(self.expected_diagrams),
            "expected_scene_progression": list(self.expected_scene_progression),
            "expected_source_ids": list(self.expected_source_ids),
            "acceptable_generated_additions": list(self.acceptable_generated_additions),
            "known_failure_cases": list(self.known_failure_cases),
            "forbidden_claims": list(self.forbidden_claims),
            "media": self.media,
            "notes": self.notes,
            "default_workflow": self.default_workflow,
        }


@dataclass(frozen=True, slots=True)
class BenchmarkSuite:
    benchmark_version: str
    suite_id: str
    title: str
    description: str
    cases: tuple[BenchmarkCase, ...]
    schema_version: str = BENCHMARK_SCHEMA_VERSION

    def case_by_id(self, case_id: str) -> BenchmarkCase:
        for case in self.cases:
            if case.case_id == case_id:
                return case
        raise BenchmarkError(f"unknown benchmark case: {case_id}")

    def selected(self, case_ids: Iterable[str] | None) -> tuple[BenchmarkCase, ...]:
        if not case_ids:
            return self.cases
        requested = tuple(case_ids)
        missing = sorted(set(requested) - {item.case_id for item in self.cases})
        if missing:
            raise BenchmarkError("unknown case(s): " + ", ".join(missing))
        return tuple(
            case for case in self.cases if case.case_id in set(requested)
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "benchmark_version": self.benchmark_version,
            "suite_id": self.suite_id,
            "title": self.title,
            "description": self.description,
            "cases": [case.to_dict() for case in self.cases],
        }


def _case_from_dict(raw: Mapping[str, Any]) -> BenchmarkCase:
    if not isinstance(raw, Mapping):
        raise BenchmarkError("benchmark case must be an object")
    case_id = _text(raw.get("case_id"), "case.case_id")
    source = raw.get("source") or {}
    if not isinstance(source, Mapping):
        raise BenchmarkError(f"case {case_id}: source must be an object")
    kind = _text(source.get("kind") or "text", "source.kind")
    if kind not in {"text", "pdf", "mixed"}:
        raise BenchmarkError(f"case {case_id}: unsupported source kind {kind!r}")
    document_id = _text(
        source.get("document_id") or case_id,
        "source.document_id",
    )
    excerpts = tuple(
        SourceExcerptSpec(
            source_id=_text(item.get("source_id"), "excerpt.source_id"),
            text=_text(item.get("text"), "excerpt.text"),
            page_number=int(item.get("page_number") or 1),
            section_title=(
                _text(item["section_title"], "excerpt.section_title")
                if item.get("section_title")
                else None
            ),
        )
        for item in (source.get("excerpts") or [])
        if isinstance(item, Mapping)
    )
    if not excerpts:
        raise BenchmarkError(f"case {case_id}: at least one source excerpt is required")
    ids = [item.source_id for item in excerpts]
    if len(ids) != len(set(ids)):
        raise BenchmarkError(f"case {case_id}: duplicate source_id values")
    expected_source_ids = _text_list(
        raw.get("expected_source_ids"), "expected_source_ids"
    ) or tuple(ids)
    unknown = set(expected_source_ids) - set(ids)
    if unknown:
        raise BenchmarkError(
            f"case {case_id}: expected_source_ids not in excerpts: "
            + ", ".join(sorted(unknown))
        )
    required_facts = _dict_list(raw.get("required_facts"), "required_facts")
    for fact in required_facts:
        _text(fact.get("fact_id") or fact.get("text"), "required_fact.id")
        _text(fact.get("text"), "required_fact.text")
        source_id = fact.get("source_id")
        if source_id is not None and source_id not in set(ids):
            raise BenchmarkError(
                f"case {case_id}: required fact cites unknown source {source_id!r}"
            )
    media = raw.get("media")
    if media is not None and not isinstance(media, Mapping):
        raise BenchmarkError(f"case {case_id}: media must be an object")
    return BenchmarkCase(
        case_id=case_id,
        subject=_text(raw.get("subject"), "case.subject"),
        difficulty=_text(raw.get("difficulty"), "case.difficulty"),
        title=_text(raw.get("title"), "case.title"),
        source_kind=kind,
        source_text=_text(source.get("text") or "", "source.text", allow_empty=True),
        source_document_id=document_id,
        source_pdf=(
            _text(source["pdf_path"], "source.pdf_path")
            if source.get("pdf_path")
            else None
        ),
        excerpts=excerpts,
        expected_objectives=_text_list(
            raw.get("expected_objectives"), "expected_objectives", required=True
        ),
        essential_concepts=_text_list(
            raw.get("essential_concepts"), "essential_concepts", required=True
        ),
        required_facts=required_facts,
        required_formulas=_dict_list(raw.get("required_formulas"), "required_formulas"),
        math_checks=_dict_list(raw.get("math_checks"), "math_checks"),
        worked_examples=_dict_list(raw.get("worked_examples"), "worked_examples"),
        expected_diagrams=_dict_list(
            raw.get("expected_diagrams"), "expected_diagrams"
        ),
        expected_scene_progression=_text_list(
            raw.get("expected_scene_progression"),
            "expected_scene_progression",
            required=True,
        ),
        expected_source_ids=expected_source_ids,
        acceptable_generated_additions=_text_list(
            raw.get("acceptable_generated_additions"),
            "acceptable_generated_additions",
        ),
        known_failure_cases=_text_list(
            raw.get("known_failure_cases"), "known_failure_cases"
        ),
        forbidden_claims=_dict_list(raw.get("forbidden_claims"), "forbidden_claims"),
        media=dict(media) if media is not None else None,
        default_workflow=(
            str(raw["default_workflow"]) if raw.get("default_workflow") else None
        ),
        notes=str(raw.get("notes") or ""),
    )


def load_benchmark_suite(path: Path | str) -> BenchmarkSuite:
    source = Path(path).expanduser()
    if source.is_dir():
        source = source / "cases.json"
    if not source.is_file():
        raise BenchmarkError(f"benchmark suite does not exist: {source}")
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except Exception as exc:
        raise BenchmarkError(f"benchmark suite is not readable JSON: {source}") from exc
    if not isinstance(payload, Mapping):
        raise BenchmarkError("benchmark suite must be an object")
    schema_version = str(payload.get("schema_version") or "")
    if schema_version != BENCHMARK_SCHEMA_VERSION:
        raise BenchmarkError(
            f"unsupported benchmark schema_version {schema_version!r}"
        )
    version = str(payload.get("benchmark_version") or "")
    if version not in SUPPORTED_BENCHMARK_VERSIONS:
        raise BenchmarkError(f"unsupported benchmark_version {version!r}")
    raw_cases = payload.get("cases")
    if not isinstance(raw_cases, list) or not raw_cases:
        raise BenchmarkError("benchmark suite must contain at least one case")
    cases = tuple(_case_from_dict(item) for item in raw_cases)
    ids = [case.case_id for case in cases]
    if len(ids) != len(set(ids)):
        raise BenchmarkError("benchmark case IDs must be unique")
    return BenchmarkSuite(
        benchmark_version=version,
        suite_id=_text(payload.get("suite_id"), "suite_id"),
        title=_text(payload.get("title"), "title"),
        description=_text(payload.get("description") or "", "description", allow_empty=True),
        cases=cases,
    )


def default_benchmark_dir() -> Path:
    return Path(__file__).resolve().parents[3] / "benchmarks" / "educational" / "v1"


__all__ = [
    "BENCHMARK_SCHEMA_VERSION",
    "SUPPORTED_BENCHMARK_VERSIONS",
    "BenchmarkCase",
    "BenchmarkError",
    "BenchmarkSuite",
    "SourceExcerptSpec",
    "default_benchmark_dir",
    "load_benchmark_suite",
]
