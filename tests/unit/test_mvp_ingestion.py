"""MVP ingestion and chunking tests against the real input PDF."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_video_generator.ingestion import chunk_document, load_document

PDF = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "uploads"
    / "deep_learning_guide.pdf"
)

pytestmark = pytest.mark.skipif(
    not PDF.is_file(),
    reason="Sample PDF fixture is not included in the repository.",
)


def test_pdf_is_readable_and_page_metadata_is_preserved():
    document = load_document(PDF)
    assert document.page_count == 11
    assert "Deep Learning" in document.title
    assert document.total_chars > 10_000
    assert all(page.text.strip() for page in document.pages)
    assert all("|  Page " not in page.text for page in document.pages)
    assert document.sections
    assert document.sections[0].title == "Contents"


def test_chunking_produces_page_grounded_unique_chunks():
    document = load_document(PDF)
    chunks = chunk_document(document)
    assert 15 <= len(chunks) <= 40
    assert len({chunk.chunk_id for chunk in chunks}) == len(chunks)
    assert all(chunk.text.strip() for chunk in chunks)
    assert all(1 <= chunk.page_number <= document.page_count for chunk in chunks)
    assert all(chunk.section_title for chunk in chunks)
    assert sum(chunk.char_count for chunk in chunks) > 10_000
