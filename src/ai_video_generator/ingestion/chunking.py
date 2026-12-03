"""Deterministic page-aware chunking with retrieval metadata."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .content_normalizer import clean_paragraphs
from .pdf_parser import ParsedDocument

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


@dataclass(slots=True)
class Chunk:
    chunk_id: str
    document_id: str
    page_number: int
    section_title: str
    text: str
    char_count: int
    token_estimate: int
    ordinal: int
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "document_id": self.document_id,
            "page_number": self.page_number,
            "section_title": self.section_title,
            "text": self.text,
            "char_count": self.char_count,
            "token_estimate": self.token_estimate,
            "ordinal": self.ordinal,
            "metadata": self.metadata,
        }


def _sentence_units(paragraph: str, max_chars: int) -> list[str]:
    if len(paragraph) <= max_chars:
        return [paragraph]
    sentences = [part.strip() for part in _SENTENCE_SPLIT.split(paragraph) if part.strip()]
    units: list[str] = []
    current = ""
    for sentence in sentences:
        if len(sentence) > max_chars:
            if current:
                units.append(current)
                current = ""
            for start in range(0, len(sentence), max_chars):
                units.append(sentence[start : start + max_chars])
            continue
        if current and len(current) + 1 + len(sentence) > max_chars:
            units.append(current)
            current = sentence
        elif current:
            current = f"{current} {sentence}"
        else:
            current = sentence
    if current:
        units.append(current)
    return units


def chunk_document(
    document: ParsedDocument,
    *,
    target_chars: int = 1_000,
    overlap_chars: int = 120,
) -> list[Chunk]:
    """Chunk text per page and attach page/section metadata.

    Page-level chunking keeps every source citation page-accurate. Short pages
    remain short chunks rather than being merged across page boundaries.
    """
    if target_chars < 300:
        raise ValueError("target_chars must be at least 300")
    if overlap_chars < 0 or overlap_chars >= target_chars:
        raise ValueError("overlap_chars must be >= 0 and < target_chars")

    chunks: list[Chunk] = []
    ordinal = 1
    for page in document.pages:
        if not page.text.strip():
            continue
        paragraphs = clean_paragraphs(page.text)
        units: list[str] = []
        for paragraph in paragraphs:
            units.extend(_sentence_units(paragraph, target_chars))
        current = ""
        overlap = ""
        for unit in units:
            candidate = f"{overlap} {unit}".strip() if overlap else unit
            if current and len(current) + 1 + len(unit) > target_chars:
                chunks.append(
                    _make_chunk(
                        document,
                        page.page_number,
                        page.section_title or "Document",
                        current,
                        ordinal,
                    )
                )
                ordinal += 1
                overlap = current[-overlap_chars:].strip() if overlap_chars else ""
                current = f"{overlap} {unit}".strip() if overlap else unit
            else:
                current = f"{current} {unit}".strip() if current else candidate
        if current.strip():
            chunks.append(
                _make_chunk(
                    document,
                    page.page_number,
                    page.section_title or "Document",
                    current,
                    ordinal,
                )
            )
            ordinal += 1
    return chunks


def _make_chunk(
    document: ParsedDocument,
    page_number: int,
    section_title: str,
    text: str,
    ordinal: int,
) -> Chunk:
    normalized = " ".join(text.split()).strip()
    return Chunk(
        chunk_id=f"chunk-{ordinal:03d}",
        document_id=document.document_id,
        page_number=page_number,
        section_title=section_title,
        text=normalized,
        char_count=len(normalized),
        token_estimate=max(1, len(normalized) // 4),
        ordinal=ordinal,
        metadata={
            "document_id": document.document_id,
            "chunk_id": f"chunk-{ordinal:03d}",
            "chunk_index": ordinal - 1,
            "source_filename": document.source_path.name,
            "page_number": page_number,
            "section_title": section_title,
            "ordinal": ordinal,
        },
    )


__all__ = ["Chunk", "chunk_document"]
