"""Document loader dispatch for PDF and DOCX inputs."""

from __future__ import annotations

from pathlib import Path

from .pdf_parser import ParsedDocument, parse_docx, parse_pdf


def load_document(path: str | Path, *, document_id: str | None = None) -> ParsedDocument:
    source = Path(path).resolve()
    suffix = source.suffix.lower()
    if suffix == ".pdf":
        return parse_pdf(source, document_id=document_id)
    if suffix == ".docx":
        return parse_docx(source, document_id=document_id)
    raise ValueError(f"Unsupported document format '{suffix}'. Use PDF or DOCX.")


__all__ = ["load_document"]
