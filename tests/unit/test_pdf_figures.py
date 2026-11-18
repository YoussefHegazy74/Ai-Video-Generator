"""Tests for embedded PDF figure extraction and provenance."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from ai_video_generator.ingestion.figure_extractor import (
    extract_page_figures,
    save_figures,
)


def _pdf_with_figure(path: Path) -> Path:
    image_path = path.with_suffix(".png")
    Image.new("RGB", (64, 48), (190, 100, 70)).save(image_path)
    pdf_path = path.with_suffix(".pdf")
    pdf = canvas.Canvas(str(pdf_path))
    pdf.drawString(72, 720, "Embedded figure")
    pdf.drawImage(ImageReader(str(image_path)), 72, 600, width=128, height=96)
    pdf.showPage()
    pdf.drawString(72, 720, "Text-only page")
    pdf.showPage()
    pdf.save()
    return pdf_path


def test_extract_figure_preserves_page_and_hash(tmp_path):
    pdf_path = _pdf_with_figure(tmp_path / "figure")
    figures = extract_page_figures(pdf_path, [1])
    assert len(figures) == 1
    figure = figures[0]
    assert figure.page_number == 1
    assert figure.figure_id == "fig-p1-1"
    assert figure.mime_type == "image/png"
    assert len(figure.sha256) == 64
    assert figure.width == 64 and figure.height == 48

    manifest = save_figures(figures, tmp_path / "out")
    assert manifest.is_file()
    payload = json.loads(manifest.read_text())
    assert payload["figures"][0]["source"] == "pdf_embedded_figure"
    assert (tmp_path / "out" / "fig-p1-1.png").is_file()


def test_extract_figures_from_text_only_page_is_empty(tmp_path):
    pdf_path = _pdf_with_figure(tmp_path / "figure")
    assert extract_page_figures(pdf_path, [2]) == ()
