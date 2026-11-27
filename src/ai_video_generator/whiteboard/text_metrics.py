"""Renderer-aligned text measurement for deterministic whiteboard layout.

The planner and validator need the same width/height decisions as the Pillow
renderer without drawing frames. Measurements use the renderer's reference
canvas (1280x720), fonts, indentation, and line spacing. Normalized heights are
resolution-independent because the renderer scales fonts and geometry together.
"""

from __future__ import annotations

from functools import lru_cache

from PIL import Image, ImageDraw

from ..video.text_rendering import (
    contains_arabic,
    load_font,
    needs_dual_script,
    shape_arabic,
    wrap_text,
)

REFERENCE_WIDTH = 1280
REFERENCE_HEIGHT = 720
BODY_FONT_SIZE = 30
CODE_FONT_SIZE = 25
LINE_SPACING = 8
REGION_PADDING = 10
BULLET_INDENT = 30
EQUATION_INDENT = 14


@lru_cache(maxsize=1)
def _measure_draw() -> ImageDraw.ImageDraw:
    image = Image.new("RGB", (REFERENCE_WIDTH, REFERENCE_HEIGHT))
    return ImageDraw.Draw(image)


def _measurement_font(text: str, *, code: bool):
    """Match the renderer's font/script choice for measurement."""
    arabic = (not code) and contains_arabic(text)
    mixed = arabic and needs_dual_script(text)
    font = load_font(
        CODE_FONT_SIZE if code else BODY_FONT_SIZE,
        "mono" if code else "regular",
        arabic=arabic,
        mixed=mixed,
    )
    return font, arabic


def _layout(
    text: str,
    width_fraction: float,
    *,
    code: bool,
) -> tuple[list[str], int, int, int]:
    font_size = CODE_FONT_SIZE if code else BODY_FONT_SIZE
    indent = EQUATION_INDENT if code else BULLET_INDENT
    font, arabic = _measurement_font(text, code=code)
    max_width = max(
        20,
        int(width_fraction * REFERENCE_WIDTH) - 2 * REGION_PADDING - indent,
    )
    lines = wrap_text(
        _measure_draw(),
        text,
        font,
        max_width,
        direction="rtl" if arabic else None,
    )
    line_height = font_size + LINE_SPACING
    padding = 2 * REGION_PADDING if code else 16
    return lines, line_height, padding, max_width


def text_block_height(
    text: str,
    width_fraction: float = 0.9,
    *,
    code: bool = False,
) -> float:
    """Return the normalized height needed by one text/equation block."""
    lines, line_height, padding, _ = _layout(
        text, width_fraction, code=code
    )
    return (len(lines) * line_height + padding) / REFERENCE_HEIGHT


def text_fits_region(
    text: str,
    region_width: float,
    region_height: float,
    *,
    code: bool = False,
) -> tuple[bool, dict[str, float | int]]:
    """Return whether text fits without renderer shrink/truncation."""
    lines, line_height, _padding, max_width = _layout(
        text, region_width, code=code
    )
    draw = _measure_draw()
    font, arabic = _measurement_font(text, code=code)
    longest = max(
        [
            float(
                draw.textlength(
                    shape_arabic(line) if arabic else line,
                    font=font,
                    direction="rtl" if arabic else None,
                )
            )
            for line in lines
        ]
        or [0.0]
    )
    available_width = max(
        1,
        int(region_width * REFERENCE_WIDTH) - 2 * REGION_PADDING
        - (EQUATION_INDENT if code else BULLET_INDENT),
    )
    available_height = max(
        1,
        int(region_height * REFERENCE_HEIGHT) - 2 * REGION_PADDING,
    )
    required_height = len(lines) * line_height + (
        2 * REGION_PADDING if code else 0
    )
    return (
        required_height <= available_height
        and longest <= available_width + 1,
        {
            "lines": len(lines),
            "required_height_px": required_height,
            "available_height_px": available_height,
            "longest_line_px": round(longest, 3),
            "available_width_px": available_width,
            "max_width_px": max_width,
        },
    )


__all__ = [
    "BODY_FONT_SIZE",
    "BULLET_INDENT",
    "CODE_FONT_SIZE",
    "EQUATION_INDENT",
    "LINE_SPACING",
    "REFERENCE_HEIGHT",
    "REFERENCE_WIDTH",
    "REGION_PADDING",
    "text_block_height",
    "text_fits_region",
]
