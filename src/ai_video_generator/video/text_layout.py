"""Deterministic text fitting for the premium whiteboard renderer.

The legacy renderer is allowed to ellipsize a block when a caller supplies more
text than a region can hold. That behaviour is deliberately not used by the
premium mode: premium layouts either fit the full text or raise a structured
layout error so the planner can be corrected. This module contains the pure
measurement/fitting logic so it can be tested without rendering a video.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PIL import ImageDraw, ImageFont

from ai_video_generator.video.text_rendering import (
    load_font,
    load_premium_font,
    wrap_text,
)

FontLoader = Callable[..., ImageFont.FreeTypeFont | ImageFont.ImageFont]


@dataclass(frozen=True, slots=True)
class TextLayout:
    """Measured, wrapped text and its fit result."""

    text: str
    lines: tuple[str, ...]
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont
    font_size: int
    line_height: int
    max_line_width: float
    available_width: int
    available_height: int
    fits: bool
    reason: str | None = None

    @property
    def height(self) -> int:
        return self.line_height * len(self.lines)


def _line_width(
    draw: ImageDraw.ImageDraw,
    line: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    direction: str | None,
) -> float:
    if not line:
        return 0.0
    return float(draw.textlength(line, font=font, direction=direction))


def fit_text_block(
    draw: ImageDraw.ImageDraw,
    text: str,
    *,
    base_size: int,
    weight: str = "regular",
    max_width: int,
    max_height: int,
    scale: float = 1.0,
    arabic: bool = False,
    mixed: bool = False,
    premium: bool = True,
    min_size: int | None = None,
    line_spacing: int | None = None,
    direction: str | None = None,
    strict: bool = False,
) -> TextLayout:
    """Fit the complete text into a box without truncating it.

    Font size is reduced within a sensible range. If the complete text still
    does not fit, the returned layout has ``fits=False`` and retains every
    wrapped line. ``strict`` raises instead of returning an unfit layout.
    """

    text = (text or "").strip()
    if not text:
        font = (
            load_premium_font(base_size, weight, arabic=arabic, mixed=mixed)
            if premium
            else load_font(base_size, weight, arabic=arabic, mixed=mixed)
        )
        return TextLayout(
            text="",
            lines=(),
            font=font,
            font_size=base_size,
            line_height=max(1, base_size),
            max_line_width=0.0,
            available_width=max_width,
            available_height=max_height,
            fits=True,
        )

    if min_size is None:
        min_size = max(11, int(base_size * 0.62))
    min_size = max(8, min(base_size, int(min_size)))
    spacing = (
        max(3, int(round(base_size * 0.18)))
        if line_spacing is None
        else max(0, int(line_spacing))
    )
    direction = direction or ("rtl" if arabic else None)

    best: TextLayout | None = None
    # Try the preferred size first, then decrease in small steps. Measuring a
    # handful of sizes is cheap compared with a video frame and avoids the
    # "shrink everything to 60%" failure mode.
    sizes = list(range(int(base_size), int(min_size) - 1, -1))
    if not sizes:
        sizes = [int(base_size)]
    for size in sizes:
        font = (
            load_premium_font(size, weight, arabic=arabic, mixed=mixed)
            if premium
            else load_font(size, weight, arabic=arabic, mixed=mixed)
        )
        lines = tuple(
            wrap_text(
                draw,
                text,
                font,
                max(20, int(max_width)),
                direction=direction,
            )
        )
        if not lines:
            continue
        max_line_width = max(
            _line_width(draw, line, font, direction) for line in lines
        )
        ascent, descent = font.getmetrics()
        line_height = max(1, ascent + descent + spacing)
        layout = TextLayout(
            text=text,
            lines=lines,
            font=font,
            font_size=size,
            line_height=line_height,
            max_line_width=max_line_width,
            available_width=max_width,
            available_height=max_height,
            fits=(
                max_line_width <= max_width + 0.5
                and line_height * len(lines) <= max_height + 0.5
            ),
            reason=None,
        )
        if best is None:
            best = layout
        if layout.fits:
            return layout
        # Keep the smallest attempt as the diagnostic result.
        best = layout

    assert best is not None
    reasons = []
    if best.max_line_width > best.available_width + 0.5:
        reasons.append(
            f"line width {best.max_line_width:.1f} > {best.available_width}"
        )
    if best.height > best.available_height + 0.5:
        reasons.append(
            f"height {best.height} > {best.available_height}"
        )
    best = TextLayout(
        text=best.text,
        lines=best.lines,
        font=best.font,
        font_size=best.font_size,
        line_height=best.line_height,
        max_line_width=best.max_line_width,
        available_width=best.available_width,
        available_height=best.available_height,
        fits=False,
        reason="; ".join(reasons) or "text does not fit",
    )
    if strict:
        raise ValueError(
            f"Premium text does not fit: {best.reason}; "
            f"text={best.text[:120]!r}"
        )
    return best
