"""Safe PDF loading entry point used by the ingestion service and CLI."""

from __future__ import annotations

from pathlib import Path

from .pdf_parser import PdfDocument, PdfParseError, parse_pdf


def load_pdf_document(
    path: Path | str,
    *,
    password: str | None = None,
) -> PdfDocument:
    """Validate a local PDF path and delegate to the PDF parser."""
    candidate = Path(path).expanduser()
    if candidate.suffix.lower() != ".pdf":
        raise PdfParseError(
            f"Only .pdf files are supported: {candidate}",
            details={"path": str(candidate)},
        )
    return parse_pdf(candidate, password=password)


__all__ = ["load_pdf_document"]
