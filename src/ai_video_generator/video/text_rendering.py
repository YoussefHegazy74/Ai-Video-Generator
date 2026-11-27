"""Small Pillow text/layout helpers shared by the renderer and assembly."""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path

from PIL import ImageColor, ImageDraw, ImageFont

_HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")
_LATIN_RE = re.compile(r"[A-Za-z]")


def parse_color(value: str, fallback: str = "#111827") -> tuple[int, int, int]:
    candidate = value if _HEX_RE.fullmatch(value) else fallback
    rgb = ImageColor.getrgb(candidate)
    return int(rgb[0]), int(rgb[1]), int(rgb[2])


def contrasting_text_color(background: str) -> tuple[int, int, int]:
    red, green, blue = parse_color(background)
    luminance = (0.2126 * red + 0.7152 * green + 0.0722 * blue) / 255
    return (17, 24, 39) if luminance > 0.55 else (248, 250, 252)


def contains_arabic(text: str) -> bool:
    return bool(_ARABIC_RE.search(text or ""))


def contains_latin(text: str) -> bool:
    return bool(_LATIN_RE.search(text or ""))


_DUAL_SCRIPT_RE = re.compile(r"[A-Za-z0-9×÷≈^+*=<>()\[\]{}%_\-/\\|…]")


def needs_dual_script(text: str) -> bool:
    """True when Arabic text also contains glyphs missing from Noto Arabic."""
    return contains_arabic(text) and bool(_DUAL_SCRIPT_RE.search(text or ""))


def supports_raqm() -> bool:
    try:
        from PIL import features

        return bool(features.check("raqm"))
    except Exception:
        return False


def shape_arabic(text: str) -> str:
    """Return text ready for Pillow's Arabic shaping.

    Pillow/libraqm handles shaping and bidi when available; applying
    arabic_reshaper on top would double-shape. The reshaper path is only a
    fallback for Pillow builds without Raqm.
    """
    if not contains_arabic(text):
        return text
    if supports_raqm():
        return text
    import arabic_reshaper
    from bidi.algorithm import get_display

    return get_display(arabic_reshaper.reshape(text))


def _font_candidates(
    weight: str, *, arabic: bool = False, mixed: bool = False
) -> list[Path]:
    env_name = {
        "regular": "AIVG_FONT_REGULAR",
        "bold": "AIVG_FONT_BOLD",
        "mono": "AIVG_FONT_MONO",
    }[weight]
    candidates: list[Path] = []
    if mixed and weight != "mono":
        # The Noto Arabic families contain no Latin glyphs. FreeSerif is the
        # installed dual-script face that shapes Arabic and keeps embedded
        # English identifiers visible instead of rendering tofu boxes.
        candidates.extend(
            [
                Path("/usr/share/fonts/truetype/freefont/FreeSerifBold.ttf")
                if weight == "bold"
                else Path("/usr/share/fonts/truetype/freefont/FreeSerif.ttf"),
            ]
        )
    if arabic:
        candidates.extend(
            [
                Path("/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf")
                if weight != "bold"
                else Path("/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf"),
                Path("/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf")
                if weight != "bold"
                else Path("/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf"),
            ]
        )
    configured = os.environ.get(env_name)
    if configured:
        candidates.append(Path(configured).expanduser())

    windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
    if weight == "bold":
        candidates.extend(
            [
                windir / "Fonts" / "segoeuib.ttf",
                windir / "Fonts" / "arialbd.ttf",
            ]
        )
    elif weight == "mono":
        candidates.extend(
            [
                windir / "Fonts" / "consola.ttf",
                windir / "Fonts" / "cour.ttf",
            ]
        )
    else:
        candidates.extend(
            [
                windir / "Fonts" / "segoeui.ttf",
                windir / "Fonts" / "arial.ttf",
            ]
        )

    candidates.extend(
        [
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
            if weight == "bold"
            else Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf")
            if weight == "mono"
            else Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
        ]
    )
    return candidates


@lru_cache(maxsize=128)
def load_font(
    size: int,
    weight: str = "regular",
    *,
    arabic: bool = False,
    mixed: bool = False,
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in _font_candidates(weight, arabic=arabic, mixed=mixed):
        try:
            if candidate.is_file():
                return ImageFont.truetype(str(candidate), size=size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


@lru_cache(maxsize=128)
def load_premium_font(
    size: int,
    weight: str = "regular",
    *,
    arabic: bool = False,
    mixed: bool = False,
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load the restrained premium type system.

    Lato carries the Latin editorial voice. Noto Sans Arabic is used for pure
    Arabic copy. FreeSans is the dual-script face for mixed Arabic/English
    sentences because it keeps both scripts in one sans-serif rhythm; the old
    FreeSerif fallback made embedded English look like a different document.
    """

    if mixed and weight != "mono":
        # DejaVu Sans is the installed sans face with both full Latin and
        # Arabic coverage. FreeSans surprisingly contains only Arabic marks,
        # not Arabic letters, and produced tofu in the first premium probe.
        candidates = [
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
            if weight == "bold"
            else Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
        ]
    elif arabic and weight != "mono":
        candidates = [
            Path("/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf")
            if weight == "bold"
            else Path("/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf")
        ]
    elif weight == "mono":
        candidates = [
            Path("/usr/share/fonts/truetype/noto/NotoSansMono-Regular.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"),
        ]
    else:
        candidates = [
            Path("/usr/share/fonts/truetype/lato/Lato-Bold.ttf")
            if weight == "bold"
            else Path("/usr/share/fonts/truetype/lato/Lato-Regular.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
            if weight == "bold"
            else Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        ]
    for candidate in candidates:
        try:
            if candidate.is_file():
                return ImageFont.truetype(str(candidate), size=size)
        except OSError:
            continue
    return load_font(size, weight, arabic=arabic, mixed=mixed)


def wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_width: int,
    *,
    direction: str | None = None,
) -> list[str]:
    """Wrap text without discarding content.

    Explicit newlines are preserved. A single word wider than the box is kept
    intact and reported by the caller's fit check; it is never sliced or
    replaced with an ellipsis.
    """

    paragraphs = str(text).splitlines() or [str(text)]
    lines: list[str] = []
    for paragraph in paragraphs:
        words = paragraph.split()
        if not words:
            if paragraphs == [""]:
                return []
            lines.append("")
            continue
        current = words[0]
        for word in words[1:]:
            candidate = f"{current} {word}"
            if draw.textlength(
                candidate, font=font, direction=direction
            ) <= max_width:
                current = candidate
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines


def draw_wrapped(
    draw: ImageDraw.ImageDraw,
    text: str,
    xy: tuple[int, int],
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_width: int,
    fill: tuple[int, int, int],
    *,
    line_spacing: int = 8,
    max_lines: int | None = None,
    rtl: bool = False,
) -> int:
    """Draw wrapped text and return the bottom y coordinate."""

    direction = "rtl" if rtl else None
    lines = wrap_text(draw, text, font, max_width, direction=direction)
    if max_lines is not None and len(lines) > max_lines:
        lines = lines[:max_lines]
        if lines:
            lines[-1] = lines[-1].rstrip() + "…"
    x, y = xy
    ascent, descent = font.getmetrics()
    line_height = ascent + descent + line_spacing
    for line in lines:
        visible = shape_arabic(line) if rtl else line
        draw_x = x
        if rtl:
            draw_x = x + max_width - int(
                draw.textlength(visible, font=font, direction="rtl")
            )
        draw.text(
            (draw_x, y),
            visible,
            font=font,
            fill=fill,
            direction="rtl" if rtl else None,
            language="ar" if rtl else None,
        )
        y += line_height
    return y


def draw_grid(
    draw: ImageDraw.ImageDraw,
    size: tuple[int, int],
    *,
    color: tuple[int, int, int],
    spacing: int = 48,
) -> None:
    width, height = size
    for x in range(0, width, spacing):
        draw.line([(x, 0), (x, height)], fill=color, width=1)
    for y in range(0, height, spacing):
        draw.line([(0, y), (width, y)], fill=color, width=1)
