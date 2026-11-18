"""Page-range selection and source excerpt construction for PDFs."""

from __future__ import annotations

from dataclasses import dataclass

from ..models.source import PageRange, SourceExcerpt, SourceReference
from .pdf_parser import PdfDocument


class PageSelectionError(ValueError):
    """Raised when requested PDF pages are invalid or empty."""


@dataclass(frozen=True, slots=True)
class SelectedPdfPage:
    page_number: int
    text: str
    extraction_source: str = "native"


def parse_page_ranges(value: str, *, page_count: int | None = None) -> tuple[PageRange, ...]:
    """Parse CLI syntax such as ``1-3,5,8-9`` into PageRange contracts."""
    if not value.strip():
        raise PageSelectionError("page range expression must not be empty")
    ranges: list[PageRange] = []
    for token in value.split(","):
        token = token.strip()
        if not token:
            continue
        if "-" in token:
            start_text, end_text = token.split("-", 1)
        else:
            start_text = end_text = token
        try:
            start, end = int(start_text), int(end_text)
        except ValueError as exc:
            raise PageSelectionError(
                f"invalid page range token: {token!r}"
            ) from exc
        if start < 1 or end < start:
            raise PageSelectionError(f"invalid page range: {token!r}")
        if page_count is not None and end > page_count:
            raise PageSelectionError(
                f"page range {token!r} exceeds the PDF page count {page_count}"
            )
        ranges.append(PageRange(start, end))
    if not ranges:
        raise PageSelectionError("page range expression contains no pages")
    return tuple(ranges)


def select_pages(
    document: PdfDocument,
    ranges: tuple[PageRange, ...] | list[PageRange] | None = None,
) -> tuple[SelectedPdfPage, ...]:
    """Select pages in one-based order without duplicating pages.

    ``None`` selects every page. Selected pages keep their original page numbers.
    """
    if not isinstance(document, PdfDocument):
        raise PageSelectionError("document must be a PdfDocument")
    if ranges is None:
        numbers = list(range(1, document.page_count + 1))
    else:
        selected: set[int] = set()
        for page_range in ranges:
            if not isinstance(page_range, PageRange):
                raise PageSelectionError("ranges must contain PageRange objects")
            if page_range.end_page > document.page_count:
                raise PageSelectionError(
                    f"page range {page_range.label} exceeds PDF page count "
                    f"{document.page_count}"
                )
            selected.update(
                range(page_range.start_page, page_range.end_page + 1)
            )
        numbers = sorted(selected)
    if not numbers:
        raise PageSelectionError("page selection contains no pages")
    return tuple(
        SelectedPdfPage(
            page_number=number,
            text=document.page_by_number(number).text,
            extraction_source=document.page_by_number(number).extraction_source,
        )
        for number in numbers
    )


def infer_section_title(text: str) -> str | None:
    """Conservatively infer a heading from the first line of extracted text.

    Only short, sentence-like lines are accepted. The text is returned unchanged;
    this is a display/provenance label, never a rewritten heading.
    """
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) < 2:
        return None
    candidate = lines[0]
    if len(candidate) > 80 or len(candidate.split()) > 12:
        return None
    if candidate.endswith((".", ";", ":", ",")):
        return None
    if candidate.startswith(("-", "*", "•", ">", "#")):
        return None
    return candidate


def excerpts_from_pages(
    pages: tuple[SelectedPdfPage, ...] | list[SelectedPdfPage],
    *,
    document_id: str,
    max_chars_per_page: int = 4_000,
    infer_headings: bool = True,
) -> tuple[SourceExcerpt, ...]:
    """Create planning-compatible excerpts with stable source IDs and pages."""
    if not document_id.strip():
        raise PageSelectionError("document_id must not be blank")
    if max_chars_per_page < 1:
        raise PageSelectionError("max_chars_per_page must be positive")
    excerpts: list[SourceExcerpt] = []
    for page in pages:
        if not isinstance(page, SelectedPdfPage):
            raise PageSelectionError("pages must contain SelectedPdfPage objects")
        if page.page_number < 1:
            raise PageSelectionError("page_number must be one-based")
        if not page.text.strip():
            continue
        text = page.text
        if len(text) > max_chars_per_page:
            text = text[:max_chars_per_page].rstrip()
        excerpts.append(
            SourceExcerpt(
                source_id=f"src-p{page.page_number}",
                reference=SourceReference(
                    document_id=document_id,
                    page_number=page.page_number,
                    section_title=(
                        infer_section_title(page.text) if infer_headings else None
                    ),
                ),
                text=text,
                caption=(
                    f"OCR-derived text ({page.extraction_source})"
                    if page.extraction_source != "native"
                    else None
                ),
            )
        )
    if not excerpts:
        raise PageSelectionError(
            "selected pages contain no extractable text; OCR may be required"
        )
    return tuple(excerpts)


__all__ = [
    "PageSelectionError",
    "SelectedPdfPage",
    "excerpts_from_pages",
    "infer_section_title",
    "parse_page_ranges",
    "select_pages",
]
