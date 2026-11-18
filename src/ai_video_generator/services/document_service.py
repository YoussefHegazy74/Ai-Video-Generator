"""Document ingestion use-case coordination."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from ..ingestion.document_loader import load_pdf_document
from ..ingestion.page_extractor import (
    SelectedPdfPage,
    excerpts_from_pages,
    select_pages,
)
from ..ingestion.ocr import OCRError, OCRUnavailableError, ocr_pdf_page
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
    ocr_language: str | None = None,
) -> DocumentIngestionResult:
    """Extract a PDF, optionally OCR empty selected pages, and build excerpts."""
    document = load_pdf_document(path, password=password)
    pages = select_pages(document, ranges)
    if ocr_language:
        revised_pages = list(document.pages)
        changed = False
        warnings = list(document.warnings)
        selected_numbers = {page.page_number for page in pages}
        for index, page in enumerate(revised_pages):
            if page.page_number not in selected_numbers or not page.is_empty:
                continue
            try:
                result = ocr_pdf_page(
                    document.path, page.page_number, language=ocr_language
                )
            except OCRUnavailableError:
                raise
            except OCRError as exc:
                warnings.append(
                    f"Page {page.page_number} OCR failed: {exc}"
                )
                continue
            revised_pages[index] = replace(
                page,
                text=result.text,
                char_count=len(result.text),
                extraction_source=f"ocr:{result.backend}:{ocr_language}",
            )
            warnings = [
                warning
                for warning in warnings
                if f"Page {page.page_number} has no extractable text" not in warning
            ]
            warnings.append(
                f"Page {page.page_number} used OCR ({ocr_language}); text is "
                "OCR-derived, not native PDF text."
            )
            changed = True
        if changed:
            document = replace(
                document,
                pages=tuple(revised_pages),
                warnings=tuple(warnings),
            )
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
