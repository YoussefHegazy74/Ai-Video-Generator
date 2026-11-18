from __future__ import annotations

import pytest

from ai_video_generator.ingestion import ocr


def test_ocr_reports_missing_local_dependencies(monkeypatch, tmp_path):
    monkeypatch.setattr(ocr.shutil, "which", lambda _name: None)
    status = ocr.detect_ocr_backend()
    assert status.available is False
    assert "missing local executable" in status.reason

    path = tmp_path / "page.pdf"
    path.write_bytes(b"%PDF-fake")
    with pytest.raises(ocr.OCRUnavailableError, match="OCR is unavailable"):
        ocr.ocr_pdf_page(path, 1)


def test_ocr_validates_page_and_dpi_before_execution(tmp_path):
    path = tmp_path / "page.pdf"
    path.write_bytes(b"%PDF-fake")
    with pytest.raises(ocr.OCRError, match="one-based"):
        ocr.ocr_pdf_page(path, 0)
    with pytest.raises(ocr.OCRError, match="dpi"):
        ocr.ocr_pdf_page(path, 1, dpi=10)
