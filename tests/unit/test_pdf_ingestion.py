"""Tests for text-PDF ingestion, page selection, and provenance excerpts."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from pypdf import PdfWriter

from ai_video_generator.ingestion.content_normalizer import normalize_source_text
from ai_video_generator.ingestion.page_extractor import (
    PageSelectionError,
    excerpts_from_pages,
    parse_page_ranges,
    select_pages,
)
from ai_video_generator.ingestion.document_loader import load_pdf_document
from ai_video_generator.ingestion.pdf_parser import PdfParseError
from ai_video_generator.models.source import PageRange
from ai_video_generator.services.document_service import ingest_pdf_document

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = REPO_ROOT / "examples" / "mini_lesson.pdf"


def test_parse_text_pdf_preserves_pages_and_warns_on_empty_page():
    document = load_pdf_document(FIXTURE)

    assert document.page_count == 3
    assert [page.page_number for page in document.pages] == [1, 2, 3]
    assert "fraction" in document.pages[0].text.lower()
    assert "denominator" in document.pages[0].text.lower()
    assert document.pages[2].is_empty
    assert any("Page 3" in warning for warning in document.warnings)


def test_page_selection_keeps_one_based_page_numbers():
    document = load_pdf_document(FIXTURE)

    pages = select_pages(document, (PageRange(2, 2),))

    assert len(pages) == 1
    assert pages[0].page_number == 2
    assert "Adding Fractions" in pages[0].text


def test_excerpts_preserve_document_and_page_provenance():
    result = ingest_pdf_document(FIXTURE, (PageRange(1, 2),), document_id="mini")

    assert [excerpt.source_id for excerpt in result.excerpts] == ["src-p1", "src-p2"]
    assert [excerpt.reference.document_id for excerpt in result.excerpts] == [
        "mini",
        "mini",
    ]
    assert [excerpt.reference.page_number for excerpt in result.excerpts] == [1, 2]


def test_page_selection_rejects_out_of_range_pages():
    document = load_pdf_document(FIXTURE)
    with pytest.raises(PageSelectionError, match="exceeds"):
        select_pages(document, (PageRange(2, 9),))


def test_empty_selection_reports_ocr_requirement():
    document = load_pdf_document(FIXTURE)
    pages = select_pages(document, (PageRange(3, 3),))
    with pytest.raises(PageSelectionError, match="OCR"):
        excerpts_from_pages(pages, document_id="mini")


def test_non_pdf_and_corrupt_files_are_rejected(tmp_path):
    text_file = tmp_path / "not.pdf"
    text_file.write_text("this is not a PDF")
    with pytest.raises(PdfParseError, match="not a PDF"):
        load_pdf_document(text_file)

    corrupt = tmp_path / "corrupt.pdf"
    corrupt.write_bytes(b"%PDF-1.4\nnot really a pdf")
    with pytest.raises(PdfParseError, match="could not be parsed"):
        load_pdf_document(corrupt)


def test_blank_pdf_is_reported_as_empty(tmp_path):
    path = tmp_path / "blank.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    with path.open("wb") as handle:
        writer.write(handle)

    document = load_pdf_document(path)

    assert document.page_count == 1
    assert document.pages[0].is_empty
    assert document.warnings


def test_page_range_parser_accepts_commas_and_ranges():
    assert parse_page_ranges("1-2,4,6-7", page_count=7) == (
        PageRange(1, 2),
        PageRange(4, 4),
        PageRange(6, 7),
    )
    with pytest.raises(PageSelectionError):
        parse_page_ranges("0-2")
    with pytest.raises(PageSelectionError):
        parse_page_ranges("1-9", page_count=7)


def test_normalizer_preserves_line_structure_and_math():
    text = "  x^2 + y^2 = z^2  \n\n\n  numerator = 1/2\t"
    assert normalize_source_text(text) == "x^2 + y^2 = z^2\n\nnumerator = 1/2"


def test_pdf_cli_outputs_safe_excerpt_json():
    completed = subprocess.run(
        [
            sys.executable,
            "scripts/inspect_pdf.py",
            "examples/mini_lesson.pdf",
            "--pages",
            "1-2",
            "--excerpts",
            "--json",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    assert payload["page_count"] == 3
    assert [page["page_number"] for page in payload["selected_pages"]] == [1, 2]
    assert [excerpt["source_id"] for excerpt in payload["excerpts"]] == [
        "src-p1",
        "src-p2",
    ]
    assert "text" in payload["selected_pages"][0]


def test_ocr_can_recover_an_empty_selected_page(monkeypatch):
    from ai_video_generator.ingestion.ocr import OCRResult
    from ai_video_generator.services import document_service

    def fake_ocr(path, page_number, **kwargs):
        return OCRResult(
            page_number=page_number,
            text="Scanned fraction text.",
            backend="tesseract",
            confidence=None,
            source="ocr",
        )

    monkeypatch.setattr(document_service, "ocr_pdf_page", fake_ocr)
    result = ingest_pdf_document(
        FIXTURE,
        (PageRange(3, 3),),
        document_id="mini",
        ocr_language="eng",
    )

    assert result.document.pages[2].extraction_source.startswith("ocr:")
    assert result.excerpts[0].text == "Scanned fraction text."
    assert result.excerpts[0].caption is not None
    assert "OCR-derived" in result.excerpts[0].caption
    assert any("used OCR" in warning for warning in result.document.warnings)
