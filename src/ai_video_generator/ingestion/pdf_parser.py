"""Text PDF extraction with page-level provenance.

Responsibility: read text-based PDFs and return per-page content, page counts,
metadata, and explicit warnings for pages without extractable text.
Workflow: first step of document ingestion, before page selection and planning.
Inputs: a local PDF path and optional password.
Outputs: ``PdfDocument`` with one ``PdfPage`` per page; never OCRs implicitly.
Interacts with: ``document_loader``, ``page_extractor``, and the document service.

Scanned/image-only pages are reported as empty with an OCR warning instead of
being silently treated as successfully extracted.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class PdfParseError(ValueError):
    """Raised when a PDF cannot be opened or parsed safely."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


@dataclass(frozen=True, slots=True)
class PdfPage:
    """Extracted text and provenance for one PDF page."""

    page_number: int
    text: str
    char_count: int
    extraction_source: str = "native"

    @property
    def is_empty(self) -> bool:
        return self.char_count == 0


@dataclass(frozen=True, slots=True)
class PdfDocument:
    """Extracted document with stable one-based page numbers."""

    path: str
    page_count: int
    pages: tuple[PdfPage, ...]
    metadata: dict[str, str] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()

    def page_by_number(self, page_number: int) -> PdfPage:
        for page in self.pages:
            if page.page_number == page_number:
                return page
        raise PdfParseError(
            f"PDF does not contain page {page_number}",
            details={"page_number": page_number, "page_count": self.page_count},
        )


def _normalize_page_text(text: str) -> str:
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    # Preserve paragraph breaks but remove large runs of empty lines.
    normalized: list[str] = []
    blank = False
    for line in lines:
        if line.strip():
            normalized.append(line)
            blank = False
        elif not blank:
            normalized.append("")
            blank = True
    while normalized and not normalized[0].strip():
        normalized.pop(0)
    while normalized and not normalized[-1].strip():
        normalized.pop()
    return "\n".join(normalized).strip()


def parse_pdf(path: Path | str, *, password: str | None = None) -> PdfDocument:
    """Extract text from a text-based PDF.

    Raises:
        PdfParseError: missing/empty/non-PDF/encrypted/corrupt files.
    """
    pdf_path = Path(path).expanduser()
    if not pdf_path.is_file():
        raise PdfParseError(
            f"PDF file does not exist: {pdf_path}",
            details={"path": str(pdf_path)},
        )
    if pdf_path.stat().st_size <= 0:
        raise PdfParseError(
            f"PDF file is empty: {pdf_path}",
            details={"path": str(pdf_path)},
        )
    try:
        with pdf_path.open("rb") as handle:
            signature = handle.read(5)
    except OSError as exc:
        raise PdfParseError(
            f"PDF file could not be read: {pdf_path}",
            details={"path": str(pdf_path)},
        ) from exc
    if signature != b"%PDF-":
        raise PdfParseError(
            f"File is not a PDF: {pdf_path}",
            details={"path": str(pdf_path), "signature": signature.hex()},
        )

    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - declared dependency
        raise PdfParseError(
            "pypdf is required for PDF ingestion; install project dependencies",
            details={"package": "pypdf"},
        ) from exc

    try:
        reader = PdfReader(str(pdf_path))
        if reader.is_encrypted:
            if not password:
                raise PdfParseError(
                    f"PDF is encrypted and no password was provided: {pdf_path}",
                    details={"path": str(pdf_path)},
                )
            if not reader.decrypt(password):
                raise PdfParseError(
                    f"PDF password was rejected: {pdf_path}",
                    details={"path": str(pdf_path)},
                )
        pages: list[PdfPage] = []
        warnings: list[str] = []
        for index, raw_page in enumerate(reader.pages, start=1):
            try:
                text = _normalize_page_text(raw_page.extract_text() or "")
            except Exception as exc:  # pypdf backends differ in error types
                raise PdfParseError(
                    f"Page {index} text extraction failed",
                    details={"page_number": index},
                ) from exc
            pages.append(
                PdfPage(
                    page_number=index,
                    text=text,
                    char_count=len(text),
                )
            )
            if not text:
                warnings.append(
                    f"Page {index} has no extractable text; it may be scanned "
                    "or image-only and require OCR."
                )
    except PdfParseError:
        raise
    except Exception as exc:
        raise PdfParseError(
            f"PDF could not be parsed: {pdf_path}",
            details={"path": str(pdf_path)},
        ) from exc

    if not pages:
        raise PdfParseError(
            f"PDF contains no pages: {pdf_path}",
            details={"path": str(pdf_path)},
        )

    raw_metadata: Any = getattr(reader, "metadata", None) or {}
    metadata: dict[str, str] = {}
    if raw_metadata:
        for key, value in dict(raw_metadata).items():
            if value is None:
                continue
            normalized_key = str(key).lstrip("/").lower()
            metadata[normalized_key] = str(value)

    return PdfDocument(
        path=str(pdf_path.resolve()),
        page_count=len(pages),
        pages=tuple(pages),
        metadata=metadata,
        warnings=tuple(warnings),
    )


__all__ = ["PdfDocument", "PdfPage", "PdfParseError", "parse_pdf"]
