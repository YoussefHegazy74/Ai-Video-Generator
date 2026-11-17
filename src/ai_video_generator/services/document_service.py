"""Document ingestion use-case coordination."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..ingestion.document_loader import load_pdf_document
from ..ingestion.page_extractor import (
    SelectedPdfPage,
    excerpts_from_pages,
    select_pages,
)
from ..ingestion.pdf_parser import PdfDocument
from ..models.source import PageRange, SourceExcerpt


@dataclass(frozen=True, slots=True)
class DocumentIngestionResult:
    document: PdfDocument
    selected_pages: tuple[SelectedPdfPage, ...]
    excerpts: tuple[SourceExcerpt, ...]


def ingest_pdf_document(
    path: Path | str,
    ranges: tuple[PageRange, ...] | list[PageRange] | None = None,
    *,
    document_id: str | None = None,
    max_chars_per_page: int = 4_000,
    password: str | None = None,
) -> DocumentIngestionResult:
    """Extract a PDF, select pages, and produce planning-compatible excerpts."""
    document = load_pdf_document(path, password=password)
    pages = select_pages(document, ranges)
    resolved_id = document_id or Path(document.path).stem
    excerpts = excerpts_from_pages(
        pages,
        document_id=resolved_id,
        max_chars_per_page=max_chars_per_page,
    )
    return DocumentIngestionResult(
        document=document,
        selected_pages=pages,
        excerpts=excerpts,
    )


__all__ = ["DocumentIngestionResult", "ingest_pdf_document"]
