"""Deterministic educational-quality validators for benchmark evidence.

The evaluator reports separate dimensions and keeps hard failures visible. It
does not compute one opaque score, does not treat LLM agreement as factual proof,
and does not claim that automated checks demonstrate student learning.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping

from .benchmark import BenchmarkCase
from .evidence import BenchmarkEvidence
from .mathcheck import evaluate_expression, evaluate_math_check
from .provenance import (
    DERIVED_EXPLANATION,
    ILLUSTRATIVE_EXAMPLE,
    PROVENANCE_REPORT_NAME,
    SOURCE_SUPPORTED,
    UNSUPPORTED,
    SourceRecord,
    build_scene_provenance,
    normalize_number_words,
)
from .video_eval import VideoEvaluation, evaluate_final_video

_WORD_RE = re.compile(r"[A-Za-z0-9\u0600-\u06FF]+(?:/[A-Za-z0-9]+)?")
_EQUATION_RE = re.compile(
    r"(?<![\w.])([0-9][0-9\s+\-*/().^]*?)\s*=\s*([0-9][0-9\s+\-*/().^]*)(?![\w.])"
)
_STOPWORDS = {
    "the",
    "and",
    "or",
    "a",
    "an",
    "of",
    "to",
    "in",
    "on",
    "for",
    "with",
    "that",
    "this",
    "is",
    "are",
    "as",
    "by",
    "from",
    "be",
    "using",
    "use",
    "explain",
    "identify",
    "compute",
    "state",
    "name",
    "recognize",
    "convert",
    "solve",
    "verify",
    "interpret",
    "trace",
    "describe",
    "what",
    "how",
}


def _tokens(text: str) -> set[str]:
    return {
        token.casefold()
        for token in _WORD_RE.findall(text or "")
        if token.casefold() not in _STOPWORDS
    }


def _normalized(text: str) -> str:
    return " ".join(
        (text or "")
        .replace("−", "-")
        .replace("×", "*")
        .replace("÷", "/")
        .casefold()
        .split()
    )


def _term_present(text: str, term: str) -> bool:
    normalized_text = normalize_number_words(_normalized(text))
    for alternative in str(term).split("|"):
        normalized_term = normalize_number_words(_normalized(alternative))
        if normalized_term and normalized_term in normalized_text:
            return True
    return False


def _term_ratio(text: str, terms: Iterable[str]) -> float:
    values = [term for term in terms if str(term).strip()]
    if not values:
        return 1.0
    return sum(1 for term in values if _term_present(text, str(term))) / len(values)


def _token_ratio(text: str, terms: Iterable[str]) -> float:
    wanted = _tokens(" ".join(str(term) for term in terms))
    if not wanted:
        return 1.0
    return len(wanted & _tokens(text)) / len(wanted)


def _number_tokens(value: Any) -> list[str]:
    if value is None:
        return []
    text = str(value).replace("−", "-").replace(" ", "")
    return [token for token in re.findall(r"\d+(?:\.\d+)?(?:/\d+)?", text)]


def _formula_present(text: str, formula: str) -> bool:
    if _term_present(text, formula):
        return True
    # Accept line-broken formulas after whitespace normalization.
    compact_text = re.sub(
        r"\s+", "", normalize_number_words(_normalized(text))
    )
    compact_formula = re.sub(
        r"\s+", "", normalize_number_words(_normalized(formula))
    )
    return bool(compact_formula) and compact_formula in compact_text


def _math_expression(value: str) -> str:
    cleaned = value.replace("−", "-").replace("×", "*").replace("÷", "/")
    cleaned = re.sub(r"(\d)\s*\(", r"\1*(", cleaned)
    return cleaned.strip()


@dataclass(frozen=True, slots=True)
class CheckResult:
    check_id: str
    dimension: str
    status: str  # pass | warning | fail | needs_review | not_applicable
    severity: str  # info | warning | error | critical
    message: str
    evidence: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "check_id": self.check_id,
            "dimension": self.dimension,
            "status": self.status,
            "severity": self.severity,
            "message": self.message,
            "evidence": self.evidence,
        }


@dataclass(slots=True)
class DimensionResult:
    name: str
    checks: tuple[CheckResult, ...]
    summary: str = ""

    @property
    def status(self) -> str:
        if any(check.status == "fail" for check in self.checks):
            return "fail"
        if any(check.status == "needs_review" for check in self.checks):
            return "needs_review"
        if any(check.status == "warning" for check in self.checks):
            return "warning"
        if self.checks and any(check.status == "pass" for check in self.checks):
            return "pass"
        return "not_applicable"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "summary": self.summary,
            "checks": [check.to_dict() for check in self.checks],
        }


@dataclass(slots=True)
class CaseEvaluation:
    case_id: str
    benchmark_version: str
    input_hash: str
    mode: str
    dimensions: tuple[DimensionResult, ...]
    overall: str
    failed_checks: tuple[CheckResult, ...]
    warnings: tuple[CheckResult, ...]
    needs_review: tuple[CheckResult, ...]
    human_review_questions: tuple[str, ...] = ()
    video: VideoEvaluation | None = None
    evidence_summary: dict[str, Any] = field(default_factory=dict)
    limitations: tuple[str, ...] = ()
    metrics: dict[str, Any] = field(default_factory=dict)
    started_at: str | None = None
    finished_at: str | None = None
    provider: str | None = None
    model: str | None = None
    prompt_versions: dict[str, str] = field(default_factory=dict)
    schema_versions: dict[str, str] = field(default_factory=dict)
    cache_status: str | None = None

    @property
    def critical_failures(self) -> tuple[CheckResult, ...]:
        return tuple(
            check for check in self.failed_checks if check.severity == "critical"
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "benchmark_version": self.benchmark_version,
            "input_hash": self.input_hash,
            "mode": self.mode,
            "overall": self.overall,
            "dimensions": [item.to_dict() for item in self.dimensions],
            "failed_checks": [item.to_dict() for item in self.failed_checks],
            "critical_failures": [item.to_dict() for item in self.critical_failures],
            "warnings": [item.to_dict() for item in self.warnings],
            "needs_review": [item.to_dict() for item in self.needs_review],
            "human_review_questions": list(self.human_review_questions),
            "video": self.video.to_dict() if self.video else None,
            "evidence_summary": self.evidence_summary,
            "limitations": list(self.limitations),
            "metrics": self.metrics,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "provider": self.provider,
            "model": self.model,
            "prompt_versions": self.prompt_versions,
            "schema_versions": self.schema_versions,
            "cache_status": self.cache_status,
        }


def _check(
    check_id: str,
    dimension: str,
    status: str,
    severity: str,
    message: str,
    **evidence: Any,
) -> CheckResult:
    return CheckResult(check_id, dimension, status, severity, message, evidence)


def _dimension(name: str, checks: list[CheckResult]) -> DimensionResult:
    failed = [check for check in checks if check.status == "fail"]
    reviewed = [check for check in checks if check.status == "needs_review"]
    warned = [check for check in checks if check.status == "warning"]
    if failed:
        summary = f"{len(failed)} failure(s), {len(reviewed)} review item(s)"
    elif reviewed:
        summary = f"{len(reviewed)} item(s) require human review"
    elif warned:
        summary = f"{len(warned)} warning(s)"
    elif checks:
        summary = "automated checks passed"
    else:
        summary = "not applicable"
    return DimensionResult(name=name, checks=tuple(checks), summary=summary)


def _all_text(evidence: BenchmarkEvidence) -> str:
    return evidence.all_text


def _source_text(case: BenchmarkCase) -> str:
    return "\n".join(
        [case.source_text, *(excerpt.text for excerpt in case.excerpts)]
    )


def _fact_support(
    fact: Mapping[str, Any], source_text: str, output_text: str
) -> tuple[bool, float, float]:
    keywords = [
        str(item).strip()
        for item in fact.get("keywords") or []
        if str(item).strip()
    ]
    if not keywords:
        return False, 0.0, 0.0
    source_ratio = _term_ratio(source_text, keywords)
    output_ratio = _term_ratio(output_text, keywords)
    return source_ratio >= 0.6, source_ratio, output_ratio


def _subject_accuracy(case: BenchmarkCase, evidence: BenchmarkEvidence) -> DimensionResult:
    checks: list[CheckResult] = []
    output = _all_text(evidence)
    source = _source_text(case)
    for spec in case.math_checks:
        outcome = evaluate_math_check(spec)
        if outcome.status == "fail":
            checks.append(
                _check(
                    f"math.{outcome.check_id}",
                    "subject_accuracy",
                    "fail",
                    "critical",
                    outcome.message,
                    expected=outcome.expected,
                    observed=outcome.observed,
                    details=outcome.details,
                )
            )
        elif outcome.status == "needs_review":
            checks.append(
                _check(
                    f"math.{outcome.check_id}",
                    "subject_accuracy",
                    "needs_review",
                    "warning",
                    outcome.message,
                    expected=outcome.expected,
                    observed=outcome.observed,
                    details=outcome.details,
                )
            )
        else:
            checks.append(
                _check(
                    f"math.{outcome.check_id}",
                    "subject_accuracy",
                    "pass",
                    "info",
                    outcome.message,
                    expected=outcome.expected,
                    observed=outcome.observed,
                )
            )

    for fact in case.required_facts:
        fact_id = str(fact.get("fact_id") or fact.get("text"))
        text = str(fact.get("text") or "")
        source_supported, source_ratio, output_ratio = _fact_support(
            fact, source, output
        )
        if not source_supported:
            checks.append(
                _check(
                    f"fact.{fact_id}.source",
                    "subject_accuracy",
                    "needs_review",
                    "warning",
                    f"Benchmark fact {fact_id!r} is not clearly supported by its "
                    "declared source excerpt.",
                    fact=text,
                    source_support_ratio=source_ratio,
                )
            )
            continue
        if output_ratio >= 0.6:
            checks.append(
                _check(
                    f"fact.{fact_id}",
                    "subject_accuracy",
                    "pass",
                    "info",
                    f"Required fact {fact_id!r} appears in generated content.",
                    fact=text,
                    source_support_ratio=source_ratio,
                    output_support_ratio=output_ratio,
                )
            )
        elif output_ratio > 0:
            checks.append(
                _check(
                    f"fact.{fact_id}",
                    "subject_accuracy",
                    "warning",
                    "warning",
                    f"Required fact {fact_id!r} is only partially represented.",
                    fact=text,
                    output_support_ratio=output_ratio,
                )
            )
        else:
            checks.append(
                _check(
                    f"fact.{fact_id}",
                    "subject_accuracy",
                    "fail",
                    "error",
                    f"Required fact {fact_id!r} is missing from narration and visible "
                    "content.",
                    fact=text,
                    output_support_ratio=output_ratio,
                )
            )

    for formula in case.required_formulas:
        formula_id = str(formula.get("formula_id") or formula.get("formula"))
        value = str(formula.get("formula") or "")
        if formula.get("visual_required", True):
            if not _formula_present(evidence.visible_text, value):
                checks.append(
                    _check(
                        f"formula.{formula_id}.visual",
                        "subject_accuracy",
                        "fail",
                        "error",
                        f"Required formula {formula_id!r} is not visible.",
                        formula=value,
                    )
                )
            else:
                checks.append(
                    _check(
                        f"formula.{formula_id}.visual",
                        "subject_accuracy",
                        "pass",
                        "info",
                        f"Required formula {formula_id!r} is visible.",
                        formula=value,
                    )
                )
        if formula.get("narration_required", False):
            if _formula_present(evidence.narration, value):
                checks.append(
                    _check(
                        f"formula.{formula_id}.narration",
                        "subject_accuracy",
                        "pass",
                        "info",
                        f"Required formula {formula_id!r} appears in narration.",
                        formula=value,
                    )
                )
            else:
                checks.append(
                    _check(
                        f"formula.{formula_id}.narration",
                        "subject_accuracy",
                        "warning",
                        "warning",
                        f"Formula {formula_id!r} is not spoken verbatim; verify that the "
                        "narration expresses the same relationship.",
                        formula=value,
                    )
                )

    for claim in case.forbidden_claims:
        claim_id = str(claim.get("claim_id") or "forbidden")
        keywords = [str(item) for item in claim.get("keywords") or []]
        matched = [keyword for keyword in keywords if _term_present(output, keyword)]
        if matched:
            checks.append(
                _check(
                    f"claim.{claim_id}",
                    "subject_accuracy",
                    "fail",
                    "critical",
                    f"Forbidden or incorrect claim {claim_id!r} appears in the output.",
                    matched_keywords=matched,
                )
            )

    contradictions = _contradictory_equalities(output)
    if contradictions:
        checks.append(
            _check(
                "math.contradictory_equalities",
                "subject_accuracy",
                "fail",
                "critical",
                "One or more displayed/simple arithmetic equalities are false.",
                contradictions=contradictions,
            )
        )
    elif output:
        checks.append(
            _check(
                "math.contradictory_equalities",
                "subject_accuracy",
                "pass",
                "info",
                "No false evaluable arithmetic equality was found.",
            )
        )
    return _dimension("subject_accuracy", checks)


def _contradictory_equalities(text: str) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    for match in _EQUATION_RE.finditer(text):
        left, right = match.group(1), match.group(2)
        if not left.strip() or not right.strip():
            continue
        # Do not treat the "3 = 11" fragment of "2*x + 3 = 11" as a
        # standalone arithmetic equality.
        prefix = text[max(0, match.start() - 3):match.start()]
        normalized_prefix = prefix.replace("×", "*").replace("÷", "/")
        if left.strip().isdigit() and any(
            op in normalized_prefix for op in "+-*/"
        ):
            continue
        if match.end() < len(text) and text[match.end()] == "%":
            continue
        try:
            left_value = evaluate_expression(_math_expression(left))
            right_value = evaluate_expression(_math_expression(right))
        except Exception:
            continue
        if left_value != right_value:
            results.append(
                {
                    "expression": match.group(0).strip(),
                    "left": str(left_value),
                    "right": str(right_value),
                }
            )
    return results


def _actual_source_excerpts(evidence: BenchmarkEvidence) -> dict[str, dict[str, Any]]:
    """Collect actual source excerpts keyed by their real ingestion IDs."""
    records: dict[str, dict[str, Any]] = {}
    plans: list[Mapping[str, Any]] = []
    if evidence.lesson_plan:
        plans.append(evidence.lesson_plan)
    plans.extend(evidence.planning_results)
    for plan in plans:
        scenes = plan.get("scenes")
        if scenes is None:
            scenes = [plan.get("scene") or {}]
        for scene in scenes or []:
            if not isinstance(scene, Mapping):
                continue
            for excerpt in scene.get("source_excerpts") or []:
                if not isinstance(excerpt, Mapping):
                    continue
                source_id = str(excerpt.get("source_id") or "")
                reference = excerpt.get("reference") or {}
                if not source_id or not isinstance(reference, Mapping):
                    continue
                records[source_id] = {
                    "page_number": reference.get("page_number"),
                    "section_title": reference.get("section_title") or "",
                    "text": excerpt.get("text") or "",
                }
    return records


def _resolve_source_id_alias(
    case: BenchmarkCase,
    evidence: BenchmarkEvidence,
    expected_id: str,
    used_ids: set[str],
) -> str | None:
    """Resolve a benchmark source ID through page/section provenance.

    Authored benchmark fixtures use stable IDs such as ``src-frac-1`` while PDF
    ingestion derives page IDs such as ``src-p1``. The alias is accepted only
    when the page number matches and the section labels are equivalent; the
    actual ID must also survive into the generated scenes.
    """
    expected = next(
        (excerpt for excerpt in case.excerpts if excerpt.source_id == expected_id),
        None,
    )
    if expected is None:
        return None
    records = _actual_source_excerpts(evidence)
    expected_section = _normalized(expected.section_title)
    expected_tokens = _tokens(expected.section_title)
    for source_id, record in records.items():
        if source_id not in used_ids:
            continue
        if record["page_number"] != expected.page_number:
            continue
        actual_section = _normalized(str(record["section_title"]))
        actual_tokens = _tokens(str(record["section_title"]))
        if actual_section == expected_section:
            return source_id
        if expected_tokens and actual_tokens:
            overlap = len(expected_tokens & actual_tokens) / len(expected_tokens)
            if overlap >= 0.5:
                return source_id
    return None


def _scene_source_records(
    evidence: BenchmarkEvidence,
) -> dict[str, tuple[SourceRecord, ...]]:
    """Collect source excerpts per scene from the persisted planning artifacts."""
    collected: dict[str, dict[str, SourceRecord]] = {}
    plans: list[Mapping[str, Any]] = []
    if evidence.lesson_plan:
        plans.append(evidence.lesson_plan)
    plans.extend(evidence.planning_results)
    for plan in plans:
        scenes = plan.get("scenes")
        if scenes is None:
            scenes = [plan.get("scene") or {}]
        for scene in scenes or []:
            if not isinstance(scene, Mapping):
                continue
            scene_id = str(scene.get("scene_id") or "")
            if not scene_id:
                continue
            for excerpt in scene.get("source_excerpts") or []:
                if not isinstance(excerpt, Mapping):
                    continue
                reference = excerpt.get("reference")
                reference = reference if isinstance(reference, Mapping) else {}
                source_id = str(excerpt.get("source_id") or "")
                if not source_id:
                    continue
                page = reference.get("page_number")
                try:
                    page_number = int(page) if page is not None else None
                except (TypeError, ValueError):
                    page_number = None
                collected.setdefault(scene_id, {})[source_id] = SourceRecord(
                    source_id=source_id,
                    text=str(excerpt.get("text") or ""),
                    page_number=page_number,
                    section_title=str(reference.get("section_title") or ""),
                )
    return {
        scene_id: tuple(records.values())
        for scene_id, records in collected.items()
    }


def _provenance_checks(evidence: BenchmarkEvidence) -> list[CheckResult]:
    """Classify narration and diagram values without treating model output as source."""
    scene_sources = _scene_source_records(evidence)
    if not scene_sources or not evidence.scenes:
        return []

    checks: list[CheckResult] = []
    statement_failures: list[dict[str, Any]] = []
    statement_warnings: list[dict[str, Any]] = []
    value_failures: list[dict[str, Any]] = []
    missing_references: list[dict[str, Any]] = []
    id_failures: list[dict[str, Any]] = []
    totals = {
        SOURCE_SUPPORTED: 0,
        DERIVED_EXPLANATION: 0,
        ILLUSTRATIVE_EXAMPLE: 0,
        UNSUPPORTED: 0,
    }

    for scene in evidence.scenes:
        sources = scene_sources.get(scene.scene_id)
        if not sources:
            statement_warnings.append(
                {
                    "scene_id": scene.scene_id,
                    "reason": "No source excerpts are attached to this scene.",
                }
            )
            continue
        result = build_scene_provenance(
            scene_id=scene.scene_id,
            sources=sources,
            narration=scene.narration,
            visible_texts=scene.visible_texts,
            cited_source_ids=scene.source_ids,
        )
        for key in totals:
            totals[key] += result.summary.get(key, 0)
        for record in result.statements:
            if record.classification == UNSUPPORTED:
                entry = {
                    "scene_id": scene.scene_id,
                    "text": record.text,
                    "reason": record.reason,
                    "numeric_tokens": list(record.numeric_tokens),
                }
                if record.numeric_tokens:
                    statement_failures.append(entry)
                else:
                    statement_warnings.append(entry)
            elif (
                record.classification in {DERIVED_EXPLANATION, ILLUSTRATIVE_EXAMPLE}
                and not record.source_ids
            ):
                missing_references.append(
                    {
                        "scene_id": scene.scene_id,
                        "text": record.text,
                        "classification": record.classification,
                    }
                )
        for record in result.diagram_values:
            if record.classification == UNSUPPORTED:
                value_failures.append(
                    {
                        "scene_id": scene.scene_id,
                        "text": record.text,
                        "reason": record.reason,
                        "numeric_tokens": list(record.numeric_tokens),
                    }
                )
            elif (
                record.classification in {DERIVED_EXPLANATION, ILLUSTRATIVE_EXAMPLE}
                and not record.source_ids
            ):
                missing_references.append(
                    {
                        "scene_id": scene.scene_id,
                        "text": record.text,
                        "classification": record.classification,
                        "origin": "diagram",
                    }
                )
        id_failures.extend(
            {
                "scene_id": scene.scene_id,
                **check,
            }
            for check in result.source_id_checks
            if not check.get("valid")
        )

    if statement_failures:
        checks.append(
            _check(
                "source.provenance.statements",
                "source_fidelity",
                "fail",
                "error",
                "Narration contains numeric statements that the cited source "
                "excerpts do not support and that are not marked as examples.",
                classification_counts=totals,
                failures=statement_failures[:20],
            )
        )
    elif statement_warnings:
        checks.append(
            _check(
                "source.provenance.statements",
                "source_fidelity",
                "warning",
                "warning",
                "Some narration statements are not closely grounded in the cited "
                "source and contain no numeric claim; human review is required.",
                classification_counts=totals,
                warnings=statement_warnings[:20],
            )
        )
    else:
        checks.append(
            _check(
                "source.provenance.statements",
                "source_fidelity",
                "pass",
                "info",
                "Every narration statement is source-supported, derived from the "
                "source, or explicitly marked as an example.",
                classification_counts=totals,
            )
        )

    if value_failures:
        checks.append(
            _check(
                "source.provenance.diagram_values",
                "source_fidelity",
                "fail",
                "error",
                "Visible diagram values are absent from the cited source and are "
                "not presented as illustrative examples.",
                failures=value_failures[:20],
            )
        )
    else:
        checks.append(
            _check(
                "source.provenance.diagram_values",
                "source_fidelity",
                "pass",
                "info",
                "Every visible diagram value is source-supported, derived, or "
                "marked as an illustrative example.",
            )
        )

    if missing_references:
        checks.append(
            _check(
                "source.provenance.references",
                "source_fidelity",
                "fail",
                "error",
                "Derived or illustrative content is missing source references.",
                missing=missing_references[:20],
            )
        )
    else:
        checks.append(
            _check(
                "source.provenance.references",
                "source_fidelity",
                "pass",
                "info",
                "Derived and illustrative content keeps source references.",
            )
        )

    if id_failures:
        checks.append(
            _check(
                "source.provenance.source_ids",
                "source_fidelity",
                "fail",
                "error",
                "Cited source IDs do not resolve to the scene source excerpts.",
                failures=id_failures[:20],
            )
        )
    else:
        checks.append(
            _check(
                "source.provenance.source_ids",
                "source_fidelity",
                "pass",
                "info",
                "Every cited source ID resolves to a scene source excerpt.",
            )
        )

    report_path = None
    if evidence.workflow_dir is not None:
        for candidate in (
            evidence.workflow_dir / "planning" / PROVENANCE_REPORT_NAME,
            evidence.workflow_dir / PROVENANCE_REPORT_NAME,
        ):
            if candidate.is_file():
                report_path = candidate
                break
    if report_path is not None:
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            checks.append(
                _check(
                    "source.provenance.report",
                    "source_fidelity",
                    "warning",
                    "warning",
                    "The provenance report exists but is not readable JSON.",
                    path=str(report_path),
                    error=str(exc),
                )
            )
        else:
            report_summary = report.get("summary") or {}
            mismatches = {
                key: {"report": report_summary.get(key), "recomputed": totals.get(key)}
                for key in totals
                if report_summary.get(key) != totals.get(key)
            }
            if report.get("schema_version") != "1.0" or mismatches:
                checks.append(
                    _check(
                        "source.provenance.report",
                        "source_fidelity",
                        "warning",
                        "warning",
                        "The provenance report does not match the persisted "
                        "artifacts; the recomputed classification is authoritative.",
                        path=str(report_path),
                        mismatches=mismatches,
                    )
                )
            else:
                checks.append(
                    _check(
                        "source.provenance.report",
                        "source_fidelity",
                        "pass",
                        "info",
                        "The persisted provenance report matches the recomputed "
                        "classification.",
                        path=str(report_path),
                    )
                )
    else:
        checks.append(
            _check(
                "source.provenance.report",
                "source_fidelity",
                "needs_review",
                "warning",
                "No provenance report artifact was found; classification was "
                "recomputed from the persisted planning artifacts.",
            )
        )
    return checks


def _source_fidelity(case: BenchmarkCase, evidence: BenchmarkEvidence) -> DimensionResult:
    checks: list[CheckResult] = []
    source = _source_text(case)
    output = _all_text(evidence)
    for concept in case.essential_concepts:
        source_ratio = _token_ratio(source, [concept])
        output_ratio = _token_ratio(output, [concept])
        if source_ratio == 0:
            checks.append(
                _check(
                    f"concept.{concept}.source",
                    "source_fidelity",
                    "needs_review",
                    "warning",
                    f"Essential concept {concept!r} is not explicit in the source.",
                )
            )
        if output_ratio == 0:
            checks.append(
                _check(
                    f"concept.{concept}",
                    "source_fidelity",
                    "fail",
                    "error",
                    f"Essential concept {concept!r} is missing from the generated lesson.",
                )
            )
        elif output_ratio < 0.75:
            checks.append(
                _check(
                    f"concept.{concept}",
                    "source_fidelity",
                    "warning",
                    "warning",
                    f"Essential concept {concept!r} is only partially represented.",
                    token_coverage=output_ratio,
                )
            )
        else:
            checks.append(
                _check(
                    f"concept.{concept}",
                    "source_fidelity",
                    "pass",
                    "info",
                    f"Essential concept {concept!r} is preserved.",
                    token_coverage=output_ratio,
                )
            )
    if evidence.planning_results or evidence.lesson_plan:
        used_ids: set[str] = set()
        for scene in evidence.scenes:
            used_ids.update(scene.source_ids)
        aliases: dict[str, str] = {}
        missing: list[str] = []
        for expected_id in case.expected_source_ids:
            if expected_id in used_ids:
                continue
            resolved = _resolve_source_id_alias(
                case, evidence, expected_id, used_ids
            )
            if resolved is None:
                missing.append(expected_id)
            else:
                aliases[expected_id] = resolved
        if missing:
            checks.append(
                _check(
                    "source.provenance",
                    "source_fidelity",
                    "fail",
                    "error",
                    "Expected source IDs do not survive into the lesson artifacts.",
                    missing_source_ids=sorted(missing),
                    used_source_ids=sorted(used_ids),
                    resolved_source_aliases=aliases,
                )
            )
        else:
            checks.append(
                _check(
                    "source.provenance",
                    "source_fidelity",
                    "pass",
                    "info",
                    "Expected source provenance survives into the lesson artifacts.",
                    used_source_ids=sorted(used_ids),
                    resolved_source_aliases=aliases,
                )
            )
    else:
        checks.append(
            _check(
                "source.provenance",
                "source_fidelity",
                "needs_review",
                "warning",
                "Planning artifacts are unavailable; source-ID survival into scripts "
                "and scenes cannot be verified.",
            )
        )
    if case.source_pdf:
        path = Path(case.source_pdf)
        if not path.is_absolute():
            path = Path.cwd() / path
        if not path.is_file():
            checks.append(
                _check(
                    "source.pdf",
                    "source_fidelity",
                    "fail",
                    "error",
                    "Benchmark source PDF is missing.",
                    path=str(path),
                )
            )
        else:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            checks.append(
                _check(
                    "source.pdf",
                    "source_fidelity",
                    "pass",
                    "info",
                    "Benchmark source PDF exists.",
                    path=str(path),
                    sha256=digest,
                )
            )
    for claim in case.forbidden_claims:
        keywords = [str(item) for item in claim.get("keywords") or []]
        if any(_term_present(output, keyword) for keyword in keywords):
            checks.append(
                _check(
                    f"source.forbidden.{claim.get('claim_id', 'claim')}",
                    "source_fidelity",
                    "fail",
                    "critical",
                    "Unsupported or forbidden claim is present in the generated lesson.",
                    keywords=keywords,
                )
            )
    checks.extend(_provenance_checks(evidence))
    return _dimension("source_fidelity", checks)


def _objective_terms(objective: str) -> set[str]:
    return _tokens(objective)


def _objective_coverage(
    case: BenchmarkCase, evidence: BenchmarkEvidence
) -> DimensionResult:
    checks: list[CheckResult] = []
    objectives = list(case.expected_objectives)
    if evidence.lesson_plan is not None and not evidence.lesson_objectives:
        checks.append(
            _check(
                "objective.declared",
                "objective_coverage",
                "fail",
                "error",
                "The lesson plan declares no learning objectives.",
            )
        )
    for objective in objectives:
        terms = _objective_terms(objective)
        mappings: list[dict[str, Any]] = []
        taught: list[str] = []
        for scene in evidence.scenes:
            declared = any(
                _normalized(objective) == _normalized(item)
                for item in scene.covered_objectives
            )
            scene_terms = _tokens(
                " ".join(
                    [
                        scene.title,
                        scene.objective,
                        " ".join(scene.topics),
                        scene.narration,
                        " ".join(scene.visible_texts),
                    ]
                )
            )
            ratio = len(terms & scene_terms) / max(1, len(terms))
            if declared or ratio >= 0.34:
                mappings.append(
                    {
                        "scene_id": scene.scene_id,
                        "explicit": declared,
                        "token_coverage": round(ratio, 3),
                    }
                )
                narration_terms = _tokens(
                    scene.narration + " " + " ".join(scene.visible_texts)
                )
                if (terms & narration_terms) or (
                    declared and len(scene.narration.split()) >= 5
                ):
                    taught.append(scene.scene_id)
        if not mappings:
            checks.append(
                _check(
                    f"objective.{hashlib.sha1(objective.encode()).hexdigest()[:8]}",
                    "objective_coverage",
                    "fail",
                    "error",
                    "A declared learning objective is not mapped to any scene.",
                    objective=objective,
                )
            )
        elif not taught:
            checks.append(
                _check(
                    f"objective.{hashlib.sha1(objective.encode()).hexdigest()[:8]}",
                    "objective_coverage",
                    "fail",
                    "error",
                    "An objective is mapped to a scene but not taught in narration or "
                    "visible content.",
                    objective=objective,
                    mappings=mappings,
                )
            )
        else:
            checks.append(
                _check(
                    f"objective.{hashlib.sha1(objective.encode()).hexdigest()[:8]}",
                    "objective_coverage",
                    "pass",
                    "info",
                    "Learning objective is mapped to taught scene evidence.",
                    objective=objective,
                    mappings=mappings,
                )
            )
    plan_objectives = evidence.lesson_objectives
    extra = [objective for objective in plan_objectives if objective not in objectives]
    if extra:
        checks.append(
            _check(
                "objective.plan_extra",
                "objective_coverage",
                "warning",
                "warning",
                "Lesson plan declares objectives not listed in the benchmark case.",
                objectives=extra,
            )
        )
    if not evidence.scenes:
        checks.append(
            _check(
                "objective.evidence",
                "objective_coverage",
                "not_applicable",
                "info",
                "No scene evidence is available for objective coverage.",
            )
        )
    return _dimension("objective_coverage", checks)


def _explanation_quality(
    case: BenchmarkCase, evidence: BenchmarkEvidence
) -> DimensionResult:
    checks: list[CheckResult] = []
    output = _all_text(evidence)
    for example in case.worked_examples:
        example_id = str(example.get("example_id") or "worked-example")
        steps = example.get("steps") or []
        missing: list[str] = []
        for step in steps:
            if not isinstance(step, Mapping):
                continue
            candidates = [
                str(step.get("result") or ""),
                str(step.get("equation") or ""),
                str(step.get("expression") or ""),
            ]
            if not any(_formula_present(output, value) for value in candidates if value):
                missing.append(
                    str(step.get("step_id") or step.get("result") or step.get("equation"))
                )
        if missing:
            checks.append(
                _check(
                    f"explanation.{example_id}.steps",
                    "explanation_quality",
                    "fail",
                    "error",
                    "Worked-example steps are missing from narration or visible content.",
                    example_id=example_id,
                    missing_steps=missing,
                )
            )
        else:
            checks.append(
                _check(
                    f"explanation.{example_id}.steps",
                    "explanation_quality",
                    "pass",
                    "info",
                    "Worked-example steps appear in narration or visible content.",
                    example_id=example_id,
                )
            )
        final_answer = str(example.get("final_answer") or "")
        final_number_tokens = _number_tokens(final_answer)
        final_present = _formula_present(output, final_answer) or (
            bool(final_number_tokens)
            and all(_term_present(output, token) for token in final_number_tokens)
        )
        if final_answer and not final_present:
            checks.append(
                _check(
                    f"explanation.{example_id}.answer",
                    "explanation_quality",
                    "fail",
                    "error",
                    "Worked-example final answer is missing from the lesson.",
                    final_answer=final_answer,
                )
            )
    duplicate_narration = _duplicate_texts(
        [scene.narration for scene in evidence.scenes if scene.narration]
    )
    if duplicate_narration:
        checks.append(
            _check(
                "explanation.repetition",
                "explanation_quality",
                "warning",
                "warning",
                "Duplicate narration occurs across scenes.",
                duplicates=duplicate_narration,
            )
        )
    else:
        checks.append(
            _check(
                "explanation.repetition",
                "explanation_quality",
                "pass",
                "info",
                "No exact duplicate scene narration was found.",
            )
        )
    short_scenes = [
        scene.scene_id
        for scene in evidence.scenes
        if scene.narration and len(scene.narration.split()) < 5
    ]
    if short_scenes:
        checks.append(
            _check(
                "explanation.short_narration",
                "explanation_quality",
                "warning",
                "warning",
                "One or more scenes have very short narration.",
                scene_ids=short_scenes,
            )
        )
    overloaded = [
        scene.scene_id
        for scene in evidence.scenes
        if scene.target_duration_seconds
        and len(" ".join(scene.visible_texts)) / max(1.0, scene.target_duration_seconds)
        > 160
    ]
    if overloaded:
        checks.append(
            _check(
                "explanation.visual_overload",
                "explanation_quality",
                "warning",
                "warning",
                "Visible text density is high relative to scene duration.",
                scene_ids=overloaded,
            )
        )
    symbols = {
        token
        for formula in case.required_formulas
        for token in re.findall(r"\b[a-zA-Z]\b", str(formula.get("formula") or ""))
    }
    undefined_symbols = [
        symbol
        for symbol in sorted(symbols)
        if not _term_present(output, symbol)
        or not any(
            _term_present(output, marker)
            for marker in ("variable", "unknown", "let", "solve", "equals", "=")
        )
    ]
    if undefined_symbols:
        checks.append(
            _check(
                "explanation.symbols",
                "explanation_quality",
                "warning",
                "warning",
                "Formula symbols are not clearly introduced in the lesson.",
                symbols=undefined_symbols,
            )
        )
    else:
        checks.append(
            _check(
                "explanation.symbols",
                "explanation_quality",
                "pass",
                "info",
                "Required formula symbols appear with explanatory context.",
            )
        )
    if evidence.scenes:
        last = evidence.scenes[-1]
        final_answers = [
            str(example.get("final_answer") or "")
            for example in case.worked_examples
            if example.get("final_answer")
        ]
        concludes = any(
            marker in _normalized(last.narration + " " + " ".join(last.visible_texts))
            for marker in ("summary", "recap", "therefore", "so ", "in conclusion")
        ) or any(
            _formula_present(last.narration + " " + " ".join(last.visible_texts), answer)
            or (
                _number_tokens(answer)
                and all(
                    _term_present(
                        last.narration + " " + " ".join(last.visible_texts), token
                    )
                    for token in _number_tokens(answer)
                )
            )
            for answer in final_answers
        )
        if not concludes:
            checks.append(
                _check(
                    "explanation.conclusion",
                    "explanation_quality",
                    "warning",
                    "warning",
                    "Final scene does not explicitly reinforce or summarize the lesson.",
                    scene_id=last.scene_id,
                )
            )
    return _dimension("explanation_quality", checks)


def _duplicate_texts(values: Iterable[str]) -> list[str]:
    seen: dict[str, int] = {}
    for value in values:
        key = _normalized(value)
        if key:
            seen[key] = seen.get(key, 0) + 1
    return [value for value, count in seen.items() if count > 1]


def _visual_pedagogy(case: BenchmarkCase, evidence: BenchmarkEvidence) -> DimensionResult:
    checks: list[CheckResult] = []
    output = _all_text(evidence)
    for expectation in case.expected_diagrams:
        diagram_id = str(expectation.get("diagram_id") or "diagram")
        kind = str(expectation.get("kind") or "")
        labels = [str(item) for item in expectation.get("required_labels") or []]
        scene_match = None
        for scene in evidence.scenes:
            haystack = " ".join(
                [
                    scene.scene_id,
                    scene.title,
                    scene.objective,
                    *scene.visible_texts,
                    *[str(item.get("diagram_type") or "") for item in scene.diagrams],
                    *[
                        str(item.get("description") or "")
                        for item in (scene.visual.get("items") or [])
                        if isinstance(item, Mapping)
                    ],
                ]
            )
            if (
                _token_ratio(haystack, [kind]) > 0
                or any(_term_present(haystack, label) for label in labels)
                or ("source_figure" in kind and scene.source_figures)
            ):
                scene_match = scene
                break
        if kind == "source_figure":
            if any(scene.source_figures for scene in evidence.scenes):
                checks.append(
                    _check(
                        f"visual.{diagram_id}",
                        "visual_pedagogy",
                        "pass",
                        "info",
                        "Source figure is attached to the runtime scene.",
                    )
                )
            else:
                checks.append(
                    _check(
                        f"visual.{diagram_id}",
                        "visual_pedagogy",
                        "fail",
                        "error",
                        "Expected source figure is not attached to any scene.",
                    )
                )
            continue
        if scene_match is None:
            checks.append(
                _check(
                    f"visual.{diagram_id}",
                    "visual_pedagogy",
                    "fail",
                    "error",
                    f"Expected diagram kind {kind!r} was not found in the lesson.",
                )
            )
            continue
        missing_labels = [label for label in labels if not _term_present(output, label)]
        if missing_labels:
            checks.append(
                _check(
                    f"visual.{diagram_id}.labels",
                    "visual_pedagogy",
                    "fail",
                    "error",
                    "Expected diagram labels are missing from visible content.",
                    diagram_id=diagram_id,
                    missing_labels=missing_labels,
                )
            )
        else:
            checks.append(
                _check(
                    f"visual.{diagram_id}.labels",
                    "visual_pedagogy",
                    "pass",
                    "info",
                    "Expected diagram labels are visible.",
                    diagram_id=diagram_id,
                )
            )
        relationships = [
            str(item) for item in expectation.get("required_relationships") or []
        ]
        if relationships:
            ratio = _token_ratio(output, relationships)
            checks.append(
                _check(
                    f"visual.{diagram_id}.relationships",
                    "visual_pedagogy",
                    "pass" if ratio >= 0.5 else "warning",
                    "info" if ratio >= 0.5 else "warning",
                    "Diagram relationship vocabulary is represented."
                    if ratio >= 0.5
                    else "Diagram relationship explanation is weak or missing.",
                    ratio=round(ratio, 3),
                    relationships=relationships,
                )
            )
    for scene in evidence.scenes:
        if scene.visual.get("items"):
            for item in scene.visual["items"]:
                if not isinstance(item, Mapping):
                    continue
                relevance = _token_ratio(
                    " ".join(
                        [
                            scene.title,
                            scene.objective,
                            scene.narration,
                        ]
                    ),
                    [str(item.get("description") or "")],
                )
                if relevance < 0.15:
                    checks.append(
                        _check(
                            f"visual.relevance.{scene.scene_id}.{item.get('visual_id', '?')}",
                            "visual_pedagogy",
                            "warning",
                            "warning",
                            "Visual item has weak lexical relevance to the scene.",
                            scene_id=scene.scene_id,
                            visual_id=item.get("visual_id"),
                            relevance=round(relevance, 3),
                        )
                    )
        failed_checks = [
            check
            for check in (scene.validation.get("checks") or [])
            if isinstance(check, Mapping) and check.get("status") == "fail"
        ]
        if failed_checks:
            checks.append(
                _check(
                    f"visual.validation.{scene.scene_id}",
                    "visual_pedagogy",
                    "fail",
                    "error",
                    "Runtime scene validation has blocking visual failures.",
                    scene_id=scene.scene_id,
                    check_ids=[item.get("check_id") for item in failed_checks],
                )
            )
    if not case.expected_diagrams:
        checks.append(
            _check(
                "visual.expected",
                "visual_pedagogy",
                "not_applicable",
                "info",
                "The benchmark case does not require a specific diagram.",
            )
        )
    return _dimension("visual_pedagogy", checks)


def _narration_quality(
    case: BenchmarkCase, evidence: BenchmarkEvidence
) -> DimensionResult:
    checks: list[CheckResult] = []
    if not evidence.scenes:
        checks.append(
            _check(
                "narration.presence",
                "narration_quality",
                "fail",
                "error",
                "No scene evidence is available for narration evaluation.",
            )
        )
        return _dimension("narration_quality", checks)
    for scene in evidence.scenes:
        if not scene.narration.strip():
            checks.append(
                _check(
                    f"narration.{scene.scene_id}.presence",
                    "narration_quality",
                    "fail",
                    "critical",
                    "Scene has no narration.",
                    scene_id=scene.scene_id,
                )
            )
            continue
        checks.append(
            _check(
                f"narration.{scene.scene_id}.presence",
                "narration_quality",
                "pass",
                "info",
                "Scene has narration.",
                scene_id=scene.scene_id,
                word_count=scene.narration_word_count,
            )
        )
        if scene.narration_word_count < 5:
            checks.append(
                _check(
                    f"narration.{scene.scene_id}.length",
                    "narration_quality",
                    "warning",
                    "warning",
                    "Scene narration is very short.",
                    scene_id=scene.scene_id,
                    word_count=scene.narration_word_count,
                )
            )
        if scene.target_duration_seconds and scene.measured_duration_seconds:
            delta = scene.measured_duration_seconds - scene.target_duration_seconds
            tolerance = max(2.0, scene.target_duration_seconds * 0.25)
            if abs(delta) > tolerance:
                checks.append(
                    _check(
                        f"narration.{scene.scene_id}.duration",
                        "narration_quality",
                        "warning",
                        "warning",
                        "Measured narration/video duration differs from the scene target.",
                        scene_id=scene.scene_id,
                        target=scene.target_duration_seconds,
                        measured=scene.measured_duration_seconds,
                        delta=round(delta, 3),
                    )
                )
            elif delta > 0:
                checks.append(
                    _check(
                        f"narration.{scene.scene_id}.duration",
                        "narration_quality",
                        "pass",
                        "info",
                        "Scene duration accommodates measured narration.",
                        scene_id=scene.scene_id,
                        delta=round(delta, 3),
                    )
                )
        script = scene.script or {}
        segments = script.get("segments") or []
        if segments:
            words = sum(
                len(str(segment.get("text") or "").split())
                for segment in segments
                if isinstance(segment, Mapping)
            )
            duration = sum(
                float(segment.get("estimated_duration_seconds") or 0)
                for segment in segments
                if isinstance(segment, Mapping)
            )
            if duration > 0:
                wpm = words / (duration / 60.0)
                if wpm < 70 or wpm > 220:
                    checks.append(
                        _check(
                            f"narration.{scene.scene_id}.pacing",
                            "narration_quality",
                            "warning",
                            "warning",
                            "Estimated narration pace is outside the supported speaking range.",
                            scene_id=scene.scene_id,
                            words_per_minute=round(wpm, 1),
                        )
                    )
    duplicates = _duplicate_texts(scene.narration for scene in evidence.scenes)
    if duplicates:
        checks.append(
            _check(
                "narration.duplicate",
                "narration_quality",
                "warning",
                "warning",
                "Duplicate narration was found across scenes.",
                duplicates=duplicates,
            )
        )
    if not case.expected_objectives:
        checks.append(
            _check(
                "narration.objectives",
                "narration_quality",
                "not_applicable",
                "info",
                "No expected objectives were supplied for narration relevance.",
            )
        )
    return _dimension("narration_quality", checks)


def _agent_consistency(
    case: BenchmarkCase, evidence: BenchmarkEvidence
) -> DimensionResult:
    checks: list[CheckResult] = []
    if evidence.lesson_plan and evidence.scene_set:
        lesson_ids = [
            str(item.get("scene_id"))
            for item in evidence.lesson_plan.get("scenes") or []
            if isinstance(item, Mapping) and item.get("scene_id")
        ]
        runtime_ids = [
            str(item.get("scene_id"))
            for item in evidence.scene_set.get("scenes") or []
            if isinstance(item, Mapping) and item.get("scene_id")
        ]
        if lesson_ids != runtime_ids:
            checks.append(
                _check(
                    "consistency.scene_identity",
                    "agent_consistency",
                    "fail",
                    "error",
                    "Lesson-plan and runtime scene identifiers/order disagree.",
                    lesson_scene_ids=lesson_ids,
                    runtime_scene_ids=runtime_ids,
                )
            )
        else:
            checks.append(
                _check(
                    "consistency.scene_identity",
                    "agent_consistency",
                    "pass",
                    "info",
                    "Lesson-plan and runtime scene order agree.",
                )
            )
    if evidence.planning_results:
        planning_ids = [
            str((item.get("scene") or {}).get("scene_id"))
            for item in evidence.planning_results
            if isinstance(item, Mapping)
        ]
        runtime_ids = [scene.scene_id for scene in evidence.scenes]
        if set(planning_ids) != set(runtime_ids):
            checks.append(
                _check(
                    "consistency.planning_scene_set",
                    "agent_consistency",
                    "fail",
                    "error",
                    "Planning artifacts are missing scenes or contain extra scenes.",
                    planning_scene_ids=planning_ids,
                    runtime_scene_ids=runtime_ids,
                )
            )
        else:
            checks.append(
                _check(
                    "consistency.planning_scene_set",
                    "agent_consistency",
                    "pass",
                    "info",
                    "Every lesson scene has a planning artifact.",
                )
            )
        for scene in evidence.scenes:
            for point in (scene.script or {}).get("key_points") or []:
                if not isinstance(point, Mapping):
                    continue
                unknown = set(str(item) for item in point.get("source_ids") or []) - set(
                    scene.source_ids
                )
                if unknown:
                    checks.append(
                        _check(
                            f"consistency.source.{scene.scene_id}.{point.get('key_point_id')}",
                            "agent_consistency",
                            "fail",
                            "error",
                            "Script key point cites source IDs not present in its scene.",
                            scene_id=scene.scene_id,
                            unknown_source_ids=sorted(unknown),
                        )
                    )
    else:
        checks.append(
            _check(
                "consistency.planning_scene_set",
                "agent_consistency",
                "not_applicable",
                "info",
                "No scene-planning artifacts were supplied for cross-agent checks.",
            )
        )
    for formula in case.required_formulas:
        value = str(formula.get("formula") or "")
        if formula.get("visual_required", True) and not _formula_present(
            evidence.visible_text, value
        ):
            checks.append(
                _check(
                    f"consistency.formula.{formula.get('formula_id', '?')}",
                    "agent_consistency",
                    "fail",
                    "error",
                    "Required formula is absent from visible runtime content.",
                    formula=value,
                )
            )
    if evidence.scenes:
        duplicate_objectives = _duplicate_texts(
            scene.objective for scene in evidence.scenes if scene.objective
        )
        if duplicate_objectives:
            checks.append(
                _check(
                    "consistency.duplicate_objectives",
                    "agent_consistency",
                    "warning",
                    "warning",
                    "Scene objectives are duplicated.",
                    objectives=duplicate_objectives,
                )
            )
    return _dimension("agent_consistency", checks)


def evaluate_case(
    case: BenchmarkCase,
    *,
    workflow_dir: Path | str | None = None,
    job_dir: Path | str | None = None,
    mode: str = "artifacts",
    benchmark_version: str = "1.0.0",
    evaluation_dir: Path | str | None = None,
    evaluate_video: bool = True,
    metrics: dict[str, Any] | None = None,
    run_context: Mapping[str, Any] | None = None,
) -> CaseEvaluation:
    from .evidence import load_benchmark_evidence

    evidence = load_benchmark_evidence(workflow_dir=workflow_dir, job_dir=job_dir)
    dimensions = [
        _subject_accuracy(case, evidence),
        _source_fidelity(case, evidence),
        _objective_coverage(case, evidence),
        _explanation_quality(case, evidence),
        _visual_pedagogy(case, evidence),
        _narration_quality(case, evidence),
        _agent_consistency(case, evidence),
    ]
    video: VideoEvaluation | None = None
    if evaluate_video:
        video = evaluate_final_video(
            evidence,
            output_dir=(
                Path(evaluation_dir) / "frames" if evaluation_dir else None
            ),
        )
        dimensions.append(
            _dimension(
                "video_integrity",
                [
                    _check(
                        check.check_id,
                        "video_integrity",
                        check.status,
                        check.severity,
                        check.message,
                        details=check.details,
                    )
                    for check in video.checks
                ],
            )
        )
    failed = tuple(
        check
        for dimension in dimensions
        for check in dimension.checks
        if check.status == "fail"
    )
    warnings = tuple(
        check
        for dimension in dimensions
        for check in dimension.checks
        if check.status == "warning"
    )
    need_review = tuple(
        check
        for dimension in dimensions
        for check in dimension.checks
        if check.status == "needs_review"
    )
    if any(check.severity == "critical" for check in failed):
        overall = "rejected"
    elif failed:
        overall = "needs_revision"
    elif need_review:
        overall = "needs_human_review"
    elif warnings:
        overall = "ready_for_educational_use_after_review"
    else:
        overall = "ready_for_review"
    questions = list(
        dict.fromkeys(
            [
                *(f"Verify: {check.message}" for check in need_review),
                *(f"Review: {check.message}" for check in warnings[:8]),
            ]
        )
    )
    context = dict(run_context or {})
    return CaseEvaluation(
        case_id=case.case_id,
        benchmark_version=benchmark_version,
        input_hash=case.canonical_hash(),
        mode=mode,
        dimensions=tuple(dimensions),
        overall=overall,
        failed_checks=failed,
        warnings=warnings,
        needs_review=need_review,
        human_review_questions=tuple(questions),
        video=video,
        evidence_summary={
            "scenes": len(evidence.scenes),
            "planning_results": len(evidence.planning_results),
            "has_lesson_plan": evidence.lesson_plan is not None,
            "has_scene_set": evidence.scene_set is not None,
            "has_final_video": evidence.final_video is not None,
            "artifacts_found": list(evidence.artifacts_found),
            "missing_artifacts": list(evidence.missing_artifacts),
        },
        started_at=context.get("started_at"),
        finished_at=context.get("finished_at"),
        provider=context.get("provider"),
        model=context.get("model"),
        prompt_versions=dict(context.get("prompt_versions") or {}),
        schema_versions=dict(context.get("schema_versions") or {}),
        cache_status=context.get("cache_status"),
        limitations=(
            "Automated checks do not prove factual correctness beyond the curated "
            "benchmark expectations.",
            "No word-level audio timestamps are collected; synchronization is "
            "scene-level only.",
            "Visual checks measure deterministic layout/readability signals, not "
            "whether a learner understood the diagram.",
            "No student-learning study was conducted; this benchmark measures "
            "artifact quality, not measured learning outcomes.",
        ),
        metrics=dict(metrics or {}),
    )


__all__ = [
    "CaseEvaluation",
    "CheckResult",
    "DimensionResult",
    "evaluate_case",
]
