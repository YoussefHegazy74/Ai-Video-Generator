"""Deterministic long-form planning from ingested source sections.

The planner does not invent source facts. It converts the ingested pages into
bounded chapters, allocates time proportionally to source length, and records
the exact source excerpt IDs that each chapter may cite. The existing lesson
planner still produces the detailed scene plan for every chapter.
"""

from __future__ import annotations

import hashlib
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

from ..core.languages import normalize_language
from ..ingestion.document_loader import load_pdf_document
from ..ingestion.page_extractor import PageRange
from ..services.document_service import ingest_pdf_document
from .models import (
    MAX_CHAPTER_SECONDS,
    MIN_CHAPTER_SECONDS,
    LongFormChapter,
    LongFormLessonPlan,
    require_valid_long_form_plan,
)

_STOPWORDS = {
    "a",
    "an",
    "and",
    "as",
    "at",
    "by",
    "for",
    "from",
    "in",
    "into",
    "is",
    "of",
    "on",
    "or",
    "the",
    "to",
    "with",
}
_TITLE_PREFIX = re.compile(r"^\s*(?:chapter|section|unit|lesson)\s+\d+\s*[:.-]\s*", re.I)
_TERMINOLOGY = (
    "fraction",
    "numerator",
    "denominator",
    "equivalent fractions",
    "decimal",
    "place value",
    "percent",
    "percentage",
    "ratio",
    "proportion",
    "unit rate",
    "variable",
    "expression",
    "equation",
    "coordinate plane",
    "ordered pair",
    "origin",
    "distance",
    "rectangle",
    "parallelogram",
    "triangle",
    "area",
    "perimeter",
    "square units",
    "circle",
    "radius",
    "diameter",
    "circumference",
    "pi",
    "speed",
    "rate",
    "time",
    "gradient descent",
    "loss",
    "learning rate",
    "input layer",
    "hidden layer",
    "output layer",
    "algorithm",
    "loop",
)
_MIN_SOURCE_WORDS_PER_MINUTE = 40.0


class LongFormPlanningError(ValueError):
    """Raised when the source cannot support the requested long-form lesson."""


def chapter_count_for_duration(requested_duration_seconds: float, available: int) -> int:
    """Choose a content-sized chapter count, not a fixed milestone count."""
    duration = float(requested_duration_seconds)
    # Roughly one-minute chapters, capped at 40. This is content-sized, not a
    # fixed 30-minute milestone.
    wanted = min(40, max(2, math.ceil(duration / 60.0)))
    return max(1, min(wanted, max(1, available)))


def allocate_chapter_durations(
    weights: Iterable[float],
    total_seconds: float,
    *,
    minimum_seconds: float = MIN_CHAPTER_SECONDS,
    maximum_seconds: float = MAX_CHAPTER_SECONDS,
) -> list[float]:
    """Allocate a duration budget proportionally, then correct the remainder."""
    values = [max(0.0, float(weight)) for weight in weights]
    if not values:
        raise LongFormPlanningError("at least one chapter weight is required")
    if total_seconds <= 0:
        raise LongFormPlanningError("total_seconds must be positive")
    if len(values) * minimum_seconds > total_seconds:
        minimum_seconds = total_seconds / len(values)
    total_weight = sum(values) or float(len(values))
    raw = [
        total_seconds * (weight / total_weight if total_weight else 1 / len(values))
        for weight in values
    ]
    durations = [min(maximum_seconds, max(minimum_seconds, value)) for value in raw]
    # Correct rounding drift on the largest chapter while keeping bounds.
    delta = total_seconds - sum(durations)
    if abs(delta) > 1e-6:
        index = max(range(len(durations)), key=lambda item: durations[item])
        candidate = durations[index] + delta
        if minimum_seconds <= candidate <= maximum_seconds:
            durations[index] = candidate
        else:
            remaining = delta
            for offset in range(len(durations)):
                idx = (index + offset) % len(durations)
                room = (
                    maximum_seconds - durations[idx]
                    if remaining > 0
                    else durations[idx] - minimum_seconds
                )
                if room <= 0:
                    continue
                step = math.copysign(min(abs(remaining), room), remaining)
                durations[idx] += step
                remaining -= step
                if abs(remaining) <= 1e-6:
                    break
    return [round(value, 3) for value in durations]


def _section_title(page_text: str, sequence: int) -> str:
    lines = [line.strip() for line in page_text.splitlines() if line.strip()]
    if not lines:
        return f"Section {sequence}"
    title = _TITLE_PREFIX.sub("", lines[0]).strip()
    # PDF headings often wrap the part number onto a second line. Join a short
    # continuation so "— Part" + "1" becomes a unique chapter title.
    if len(lines) > 1 and title:
        continuation = lines[1]
        if (
            len(continuation) <= 6
            or re.match(r"(?i)^part\b", continuation)
            or title.rstrip().endswith(
                ("Part", "Section", "and", "of", "the", "—", "-", ",")
            )
        ):
            title = f"{title} {continuation}"
    return title[:300] or f"Section {sequence}"


def _concepts(title: str, text: str) -> list[str]:
    words = [
        word
        for word in re.findall(r"[A-Za-z][A-Za-z-]{2,}", title.casefold())
        if word not in _STOPWORDS
    ]
    concepts = list(dict.fromkeys(words))[:6]
    if "worked example" not in concepts:
        concepts.append("worked example")
    return concepts or ["worked example"]


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_long_form_plan(
    pdf_path: Path | str,
    *,
    requested_duration_seconds: float,
    lesson_id: str,
    lesson_title: str | None = None,
    document_id: str | None = None,
    page_ranges: tuple[PageRange, ...] | None = None,
    language: str = "en",
    max_chars_per_page: int = 8_000,
    ocr_language: str | None = None,
) -> LongFormLessonPlan:
    """Ingest the PDF and build a deterministic, source-linked chapter plan."""
    path = Path(pdf_path).expanduser().resolve()
    if not path.is_file():
        raise LongFormPlanningError(f"PDF file does not exist: {path}")
    if not 300.0 <= float(requested_duration_seconds) <= 14_400.0:
        raise LongFormPlanningError(
            "long-form duration must be between 300 and 14400 seconds"
        )
    resolved_document_id = document_id or re.sub(
        r"[^A-Za-z0-9._-]+", "-", path.stem
    ).strip("-._") or "long-form-document"
    ingestion = ingest_pdf_document(
        path,
        ranges=page_ranges,
        document_id=resolved_document_id,
        max_chars_per_page=max_chars_per_page,
        ocr_language=ocr_language,
    )
    pages = [
        page
        for page in ingestion.selected_pages
        if (page.text or "").strip()
    ]
    if not pages:
        raise LongFormPlanningError(
            "The source has no extractable text; OCR or a text-based PDF is required."
        )
    count = chapter_count_for_duration(requested_duration_seconds, len(pages))
    selected = pages[:count]
    excerpt_by_page: dict[int, list[Any]] = {}
    for excerpt in ingestion.excerpts:
        excerpt_by_page.setdefault(excerpt.reference.page_number, []).append(excerpt)

    weights = [max(1.0, float(len((page.text or "").split()))) for page in selected]
    durations = allocate_chapter_durations(weights, float(requested_duration_seconds))
    for page, target in zip(selected, durations):
        words = len((page.text or "").split())
        minutes = target / 60.0
        if words < _MIN_SOURCE_WORDS_PER_MINUTE * minutes:
            raise LongFormPlanningError(
                f"Page {page.page_number} has {words} words for a {target:.1f}s "
                "chapter. Add more source material rather than padding the video."
            )

    chapters: list[LongFormChapter] = []
    previous_id: str | None = None
    for sequence, (page, target) in enumerate(zip(selected, durations), 1):
        title = _section_title(page.text or "", sequence)
        excerpts = excerpt_by_page.get(page.page_number) or []
        source_ids = [excerpt.source_id for excerpt in excerpts]
        if not source_ids:
            raise LongFormPlanningError(
                f"Page {page.page_number} produced no source excerpt IDs."
            )
        chapter_id = f"ch{sequence:02d}"
        concepts = _concepts(title, page.text or "")
        chapters.append(
            LongFormChapter(
                chapter_id=chapter_id,
                sequence=sequence,
                title=title,
                page_start=page.page_number,
                page_end=page.page_number,
                source_pages=[page.page_number],
                source_excerpt_ids=source_ids,
                learning_objectives=[
                    f"Explain the main ideas of {title}.",
                    f"Apply {title} to a worked example.",
                ],
                concepts=concepts,
                required_examples=1,
                target_duration_seconds=target,
                expected_scene_count=max(3, min(8, math.ceil(target / 30.0))),
                dependencies=[previous_id] if previous_id else [],
                completion_criteria=[
                    "Chapter video exists and decodes.",
                    "Chapter duration is recorded.",
                    "Source references resolve.",
                ],
            )
        )
        previous_id = chapter_id

    metadata_title = ""
    try:
        metadata = load_pdf_document(path).metadata or {}
        metadata_title = str(metadata.get("title") or "").strip()
    except Exception:
        metadata_title = ""
    title = (lesson_title or metadata_title or path.stem.replace("_", " ").title())[:500]
    plan = LongFormLessonPlan(
        lesson_id=lesson_id,
        title=title,
        document_id=resolved_document_id,
        source_sha256=_sha256_file(path),
        requested_duration_seconds=float(requested_duration_seconds),
        language=normalize_language(language),
        terminology=[
            term
            for term in _TERMINOLOGY
            if term in " ".join((page.text or "").casefold() for page in pages)
        ],
        chapters=chapters,
        planner="deterministic_sections_v1",
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    require_valid_long_form_plan(
        plan, available_pages=[page.page_number for page in pages]
    )
    return plan


__all__ = [
    "LongFormPlanningError",
    "allocate_chapter_durations",
    "build_long_form_plan",
    "chapter_count_for_duration",
]
