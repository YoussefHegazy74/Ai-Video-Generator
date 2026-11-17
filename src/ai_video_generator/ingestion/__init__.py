"""PDF ingestion, page selection, normalization, and source provenance."""

from .content_normalizer import normalize_source_text
from .document_loader import load_pdf_document
from .page_extractor import (
    PageSelectionError,
    SelectedPdfPage,
    excerpts_from_pages,
    infer_section_title,
    parse_page_ranges,
    select_pages,
)
from .pdf_parser import PdfDocument, PdfPage, PdfParseError, parse_pdf

__all__ = [
    "PageSelectionError",
    "PdfDocument",
    "PdfPage",
    "PdfParseError",
    "SelectedPdfPage",
    "excerpts_from_pages",
    "infer_section_title",
    "load_pdf_document",
    "normalize_source_text",
    "parse_page_ranges",
    "parse_pdf",
    "select_pages",
]
