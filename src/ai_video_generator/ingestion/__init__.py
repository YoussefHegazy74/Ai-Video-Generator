"""PDF ingestion, page selection, normalization, and source provenance."""

from .content_normalizer import normalize_source_text
from .figure_mapping import FigureAssociation, associate_figures
from .figure_extractor import (
    FigureExtractionError,
    PdfFigure,
    extract_page_figures,
    save_figures,
)
from .document_loader import load_pdf_document
from .page_extractor import (
    PageSelectionError,
    SelectedPdfPage,
    excerpts_from_pages,
    infer_section_title,
    parse_page_ranges,
    select_pages,
)
from .ocr import (
    OCRError,
    OCRResult,
    OCRStatus,
    OCRUnavailableError,
    detect_ocr_backend,
    ocr_pdf_page,
)
from .pdf_parser import PdfDocument, PdfPage, PdfParseError, parse_pdf

__all__ = [
    "PageSelectionError",
    "PdfDocument",
    "PdfPage",
    "PdfParseError",
    "SelectedPdfPage",
    "excerpts_from_pages",
    "extract_page_figures",
    "FigureAssociation",
    "FigureExtractionError",
    "associate_figures",
    "PdfFigure",
    "save_figures",
    "infer_section_title",
    "load_pdf_document",
    "normalize_source_text",
    "OCRError",
    "OCRResult",
    "OCRStatus",
    "OCRUnavailableError",
    "detect_ocr_backend",
    "ocr_pdf_page",
    "parse_page_ranges",
    "parse_pdf",
    "select_pages",
]
