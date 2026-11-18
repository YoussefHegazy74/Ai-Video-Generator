"""Grounded association of extracted PDF figures to lesson provenance.

Responsibility: derive conservative figure-to-page/section/scene associations
from captured text evidence without inventing captions or semantic claims.
Workflow: after PDF text extraction and optional lesson planning; writes a
separate association artifact.
Inputs: extracted ``PdfFigure`` values, page text, source excerpts, and an
optional validated ``LessonPlan``.
Outputs: ``FigureAssociation`` records with confirmed/probable/unmapped status,
evidence, source provenance, and a conservative usage recommendation.
Interacts with: PDF workflow, quality reporting, and future figure renderers.

A confirmed association requires a caption or explicit figure reference plus
page/section grounding. Page/section proximity alone is only probable.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable, TYPE_CHECKING

from ..models.source import SourceExcerpt
from .figure_extractor import PdfFigure

if TYPE_CHECKING:
    from ..models.lesson_plan import LessonPlan

_CAPTION = re.compile(
    r"(?im)^\s*((?:figure|fig\.?|table)\s+(\d+)[^\n]{0,220})"
)
_REFERENCE = re.compile(r"(?i)\b(?:figure|fig\.?|table)\s+(\d+)\b")


@dataclass(frozen=True, slots=True)
class FigureAssociation:
    figure_id: str
    page_number: int
    status: str  # confirmed | probable | unmapped
    caption: str | None
    section_title: str | None
    excerpt_source_id: str | None
    scene_ids: tuple[str, ...]
    evidence: tuple[str, ...]
    recommended_use: str
    source_origin: str = "pdf_embedded_figure"
    extracted_asset: str = "extracted_image"
    source_excerpt: str | None = None
    figure_sha256: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "figure_id": self.figure_id,
            "page_number": self.page_number,
            "status": self.status,
            "caption": self.caption,
            "section_title": self.section_title,
            "excerpt_source_id": self.excerpt_source_id,
            "scene_ids": list(self.scene_ids),
            "evidence": list(self.evidence),
            "recommended_use": self.recommended_use,
            "source_origin": self.source_origin,
            "extracted_asset": self.extracted_asset,
            "source_excerpt": self.source_excerpt,
            "figure_sha256": self.figure_sha256,
            "ai_generated_visual": False,
            "generated_whiteboard_diagram": False,
        }


def _page_caption(text: str, figure_index: int) -> tuple[str | None, int | None]:
    matches = [
        (match.group(1).strip(), int(match.group(2)))
        for match in _CAPTION.finditer(text or "")
    ]
    if not matches:
        return None, None
    for caption, number in matches:
        if number == figure_index:
            return caption, number
    if len(matches) == 1:
        return matches[0][0], matches[0][1]
    return None, None


def _page_mentions(text: str, figure_index: int) -> bool:
    return any(
        int(match.group(1)) == figure_index
        for match in _REFERENCE.finditer(text or "")
    )


def associate_figures(
    figures: Iterable[PdfFigure],
    *,
    page_texts: dict[int, str],
    excerpts: Iterable[SourceExcerpt],
    lesson_plan: "LessonPlan | None" = None,
) -> tuple[FigureAssociation, ...]:
    excerpt_by_page = {
        excerpt.page_number: excerpt for excerpt in excerpts
    }
    page_counts: dict[int, int] = {}
    for figure in figures:
        page_counts[figure.page_number] = page_counts.get(figure.page_number, 0) + 1

    associations: list[FigureAssociation] = []
    for figure in figures:
        page_text = page_texts.get(figure.page_number, "")
        excerpt = excerpt_by_page.get(figure.page_number)
        caption, caption_number = _page_caption(page_text, figure.figure_index)
        explicit = _page_mentions(page_text, figure.figure_index)
        evidence: list[str] = []
        if caption:
            evidence.append(f"caption: {caption}")
        if explicit:
            evidence.append(f"explicit text reference to figure {figure.figure_index}")
        if excerpt is not None:
            evidence.append(f"source excerpt {excerpt.source_id} on page {figure.page_number}")
            if excerpt.reference.section_title:
                evidence.append(f"section: {excerpt.reference.section_title}")

        status = "unmapped"
        if caption and (excerpt is not None or explicit):
            status = "confirmed"
        elif excerpt is not None and (
            explicit or (page_counts.get(figure.page_number, 0) == 1 and page_text.strip())
        ):
            status = "probable"
        elif explicit:
            status = "probable"

        scene_ids: tuple[str, ...] = ()
        if lesson_plan is not None and excerpt is not None:
            scene_ids = tuple(
                scene.scene_id
                for scene in lesson_plan.scenes
                if excerpt.source_id in scene.source_ids
            )
        if status == "confirmed":
            recommended = "display_source_figure"
            if not scene_ids:
                evidence.append("no lesson scene cites the containing source excerpt")
                recommended = "preserve_for_review"
        elif status == "probable":
            recommended = (
                "explain_with_generated_diagram"
                if scene_ids
                else "preserve_for_review"
            )
        else:
            recommended = "ignore"

        associations.append(
            FigureAssociation(
                figure_id=figure.figure_id,
                page_number=figure.page_number,
                status=status,
                caption=caption,
                section_title=(
                    excerpt.reference.section_title if excerpt is not None else None
                ),
                excerpt_source_id=(
                    excerpt.source_id if excerpt is not None else None
                ),
                scene_ids=scene_ids,
                evidence=tuple(evidence),
                recommended_use=recommended,
                source_excerpt=(
                    excerpt.text.strip()[:2_000] if excerpt is not None else None
                ),
                figure_sha256=figure.sha256,
            )
        )
    return tuple(associations)


__all__ = ["FigureAssociation", "associate_figures"]
