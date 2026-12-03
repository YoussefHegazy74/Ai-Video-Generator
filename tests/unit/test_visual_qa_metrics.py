"""Programmatic visual-QA metric tests."""

from __future__ import annotations

import shutil
from pathlib import Path

from PIL import Image, ImageDraw

from ai_video_generator.video.visual_qa import _frame_diff, _metrics

ROOT = Path(__file__).resolve().parents[2]
CASE_DIR = ROOT / "data" / "generated" / "_qa_unit"


def test_frame_metrics_and_progressive_difference():
    CASE_DIR.mkdir(parents=True, exist_ok=True)
    first = CASE_DIR / "first.jpg"
    second = CASE_DIR / "second.jpg"
    try:
        image = Image.new("RGB", (640, 360), "#fbfaf5")
        draw = ImageDraw.Draw(image)
        draw.rectangle((40, 40, 180, 140), outline="#0f766e", width=4)
        draw.text((60, 70), "Concept", fill="#0b1f38")
        image.save(first)

        changed = Image.new("RGB", (640, 360), "#fbfaf5")
        draw = ImageDraw.Draw(changed)
        draw.rectangle((40, 40, 180, 140), outline="#0f766e", width=4)
        draw.text((60, 70), "Concept", fill="#0b1f38")
        draw.line((220, 90, 470, 90), fill="#b45309", width=6)
        draw.polygon([(470, 78), (500, 90), (470, 102)], fill="#b45309")
        draw.text((250, 110), "Progressive connection", fill="#0b1f38")
        changed.save(second)

        brightness, variance, edges, width, height = _metrics(first)
        assert width == 640
        assert height == 360
        assert brightness > 0
        assert variance > 0
        assert edges > 0
        assert _frame_diff(first, second) > 0.001
    finally:
        shutil.rmtree(CASE_DIR, ignore_errors=True)
