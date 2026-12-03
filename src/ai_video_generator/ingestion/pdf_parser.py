"""PDF and DOCX parsing into page/section structures."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .content_normalizer import clean_page_text

_HEADING_RE = re.compile(r"^\s*(\d+(?:\.\d+)*\.)\s+([A-Z][^\n]{2,140})$")
_KNOWN_HEADINGS = {
    "A short history",
    "Architecture comparison",
    "Glossary",
    "Frequently Asked Questions",
}
_PSEUDO_PAGE_CHARS = 2_500


@dataclass(frozen=True, slots=True)
class ParsedPage:
    page_number: int
    text: str
    section_title: str | None = None


@dataclass(frozen=True, slots=True)
class ParsedSection:
    title: str
    start_page: int
    end_page: int


@dataclass(slots=True)
class ParsedDocument:
    document_id: str
    title: str
    source_path: Path
    pages: list[ParsedPage]
    metadata: dict[str, Any] = field(default_factory=dict)
    sections: list[ParsedSection] = field(default_factory=list)

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def full_text(self) -> str:
        return "\n\n".join(page.text for page in self.pages if page.text.strip())

    @property
    def total_chars(self) -> int:
        return sum(len(page.text) for page in self.pages)

    def to_metadata(self) -> dict[str, Any]:
        return {
            "document_id": self.document_id,
            "title": self.title,
            "source_path": str(self.source_path),
            "page_count": self.page_count,
            "total_chars": self.total_chars,
            "sections": [
                {
                    "title": section.title,
                    "start_page": section.start_page,
                    "end_page": section.end_page,
                }
                for section in self.sections
            ],
            "pdf_metadata": self.metadata,
        }


def _slug(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "_", value.strip()).strip("_").lower()
    return slug or "document"


def _detect_heading(line: str) -> str | None:
    stripped = line.strip()
    match = _HEADING_RE.match(stripped)
    if match:
        return stripped
    if stripped in _KNOWN_HEADINGS:
        return stripped
    return None


def _sections_from_pages(pages: list[ParsedPage]) -> list[ParsedSection]:
    sections: list[ParsedSection] = []
    for page in pages:
        title = page.section_title or "Document"
        if sections and sections[-1].title == title:
            sections[-1] = ParsedSection(title, sections[-1].start_page, page.page_number)
        else:
            sections.append(ParsedSection(title, page.page_number, page.page_number))
    return sections


def parse_pdf(path: Path, *, document_id: str | None = None) -> ParsedDocument:
    """Extract text and section headings from a text-based PDF."""
    import fitz  # PyMuPDF

    path = path.resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    doc = fitz.open(path)
    if doc.page_count == 0:
        raise ValueError(f"PDF contains no pages: {path}")

    pages: list[ParsedPage] = []
    current_section: str | None = None
    for index in range(doc.page_count):
        raw = doc[index].get_text("text")
        cleaned = clean_page_text(raw)
        lines = [line.strip() for line in cleaned.split("\n") if line.strip()]
        # The first page is a table of contents. Its numbered lines look like
        # headings, so treat the whole page as front matter.
        if index == 0 and any(line == "Contents" for line in lines):
            current_section = "Contents"
            pages.append(
                ParsedPage(
                    page_number=1,
                    text=cleaned,
                    section_title="Contents",
                )
            )
            continue

        headings = [
            heading
            for heading in (_detect_heading(line) for line in lines)
            if heading is not None
        ]
        page_section = headings[0] if headings else current_section
        if headings:
            current_section = headings[-1]
        pages.append(
            ParsedPage(
                page_number=index + 1,
                text=cleaned,
                section_title=page_section,
            )
        )

    metadata = dict(doc.metadata or {})
    title = str(metadata.get("title") or "").strip()
    if not title:
        for page in pages:
            first_line = next(
                (line.strip() for line in page.text.split("\n") if line.strip()),
                "",
            )
            if first_line:
                title = first_line
                break
    if not title:
        title = path.stem.replace("_", " ").title()

    parsed = ParsedDocument(
        document_id=document_id or _slug(path.stem),
        title=title,
        source_path=path,
        pages=pages,
        metadata=metadata,
    )
    parsed.sections = _sections_from_pages(pages)
    return parsed


def parse_docx(path: Path, *, document_id: str | None = None) -> ParsedDocument:
    """Extract DOCX paragraphs and group them into deterministic pseudo-pages."""
    from docx import Document

    path = path.resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    doc = Document(path)
    paragraphs: list[tuple[str, str | None]] = []
    current_section: str | None = None
    for paragraph in doc.paragraphs:
        text = " ".join(paragraph.text.split()).strip()
        if not text:
            continue
        style_name = (paragraph.style.name if paragraph.style else "") or ""
        if style_name.lower().startswith("heading"):
            current_section = text
        heading = _detect_heading(text)
        if heading:
            current_section = heading
        paragraphs.append((text, current_section))

    pages: list[ParsedPage] = []
    buffer: list[str] = []
    section_for_page: str | None = None
    page_number = 1
    for text, section in paragraphs:
        if not buffer:
            section_for_page = section
        buffer.append(text)
        if sum(len(item) for item in buffer) >= _PSEUDO_PAGE_CHARS:
            pages.append(
                ParsedPage(page_number, "\n\n".join(buffer), section_for_page)
            )
            page_number += 1
            buffer = []
    if buffer:
        pages.append(ParsedPage(page_number, "\n\n".join(buffer), section_for_page))
    if not pages:
        raise ValueError(f"DOCX contains no readable text: {path}")

    title = path.stem.replace("_", " ").title()
    parsed = ParsedDocument(
        document_id=document_id or _slug(path.stem),
        title=title,
        source_path=path,
        pages=pages,
        metadata={"format": "docx"},
    )
    parsed.sections = _sections_from_pages(pages)
    return parsed


__all__ = [
    "ParsedDocument",
    "ParsedPage",
    "ParsedSection",
    "parse_docx",
    "parse_pdf",
]
