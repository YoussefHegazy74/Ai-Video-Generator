"""Visual-polish contract for deterministic whiteboard scene frames.

The scene renderer must not paint playback-style footer UI (a dark progress
band or a blue progress strip/cursor) into the educational frame. It also must
use the reclaimed bottom band without clipping text at the canvas edges.

These tests render frames directly with Pillow; FFmpeg and narration are not
required. Assertions use broad region statistics rather than exact glyph
pixels so they stay stable across font fallbacks.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from ai_video_generator.integrations.deterministic_whiteboard_provider import (
    DeterministicWhiteboardProvider,
)
from ai_video_generator.video.generation_contract import (
    DrawingActionSpec,
    DrawingPoint,
    DrawingRegion,
    SceneSpec,
    TextElement,
    VisualSpec,
)
from ai_video_generator.video.text_rendering import (
    contains_arabic,
    load_font,
    needs_dual_script,
    shape_arabic,
    supports_raqm,
)

FRAME_SIZES = ((1280, 720), (640, 360))
BACKGROUND = (248, 250, 252)
ACCENT = (37, 99, 235)

ARABIC_TEXT = (
    "الكسور المتكافئة بتوصف نفس المقدار حتى لو البسط والمقام مختلفين."
)
MIXED_TEXT = (
    "خوارزمية Gradient Descent بتقلل الـ Loss مع كل خطوة، "
    "والـ Learning Rate بتحدد حجم الخطوة."
)


def _action(
    action_id: str,
    action_type: str,
    *,
    text: str | None = None,
    points: list[tuple[float, float]] | None = None,
    region: DrawingRegion | None = None,
    label: str | None = None,
    order: int = 1,
    color: str | None = None,
) -> DrawingActionSpec:
    return DrawingActionSpec(
        action_id=action_id,
        action_type=action_type,
        order=order,
        points=[DrawingPoint(x=x, y=y) for x, y in (points or [])],
        text=text,
        label=label,
        color=color,
        region=region,
        start_fraction=0.0,
        end_fraction=1.0,
    )


def _region(
    region_id: str,
    *,
    x: float,
    y: float,
    width: float,
    height: float,
    kind: str = "content",
) -> DrawingRegion:
    return DrawingRegion(
        region_id=region_id,
        kind=kind,
        x=x,
        y=y,
        width=width,
        height=height,
    )


def _scene(
    actions: list[DrawingActionSpec],
    *,
    title: str,
    show_title: bool = True,
    text_elements: list[TextElement] | None = None,
) -> SceneSpec:
    return SceneSpec(
        scene_id="visual-polish",
        scene_index=0,
        title=title,
        learning_objective="Explain the concept.",
        narration="Narration is not used for frame rendering.",
        visual=VisualSpec(
            background_color="#F8FAFC",
            accent_color="#2563EB",
            instructions=["Render the concept."],
            drawing_actions=actions,
            text_elements=text_elements or [],
            show_scene_title=show_title,
        ),
        target_duration_seconds=10.0,
    )


def _provider(width: int, height: int) -> DeterministicWhiteboardProvider:
    return DeterministicWhiteboardProvider(
        None, None, width=width, height=height, fps=12
    )


def _english_scene() -> SceneSpec:
    region = _region("body", x=0.06, y=0.23, width=0.88, height=0.46)
    return _scene(
        [
            _action(
                "body-1",
                "write_text",
                region=region,
                order=1,
                text=(
                    "A fraction is part of a whole. Equal parts have the same "
                    "size, even when they are written differently."
                ),
            ),
            _action(
                "body-2",
                "write_text",
                region=region,
                order=2,
                text=(
                    "The denominator tells how many equal parts are in the "
                    "whole."
                ),
            ),
        ],
        title="Understanding Fractions",
    )


def _arabic_scene() -> SceneSpec:
    region = _region("body", x=0.06, y=0.24, width=0.88, height=0.42)
    return _scene(
        [
            _action(
                "body-1",
                "write_text",
                region=region,
                text=ARABIC_TEXT,
            )
        ],
        title="الكسور المتكافئة",
    )


def _mixed_scene() -> SceneSpec:
    region = _region("body", x=0.06, y=0.24, width=0.88, height=0.44)
    return _scene(
        [
            _action(
                "body-1",
                "write_text",
                region=region,
                text=MIXED_TEXT,
            )
        ],
        title="Gradient Descent بالعربي",
    )


def _fraction_equation_scene() -> SceneSpec:
    body = _region("body", x=0.08, y=0.21, width=0.84, height=0.24)
    equation = _region(
        "equation",
        x=0.18,
        y=0.55,
        width=0.64,
        height=0.11,
        kind="equation",
    )
    return _scene(
        [
            _action(
                "body-1",
                "write_text",
                region=body,
                order=1,
                text=(
                    "Multiply the numerator and denominator by the same "
                    "number to keep the fraction equivalent."
                ),
            ),
            _action(
                "equation-1",
                "write_equation",
                region=equation,
                order=2,
                text="3/4 = 6/8 = 9/12",
            ),
        ],
        title="Equivalent Fractions",
    )


def _diagram_scene() -> SceneSpec:
    diagram = _region(
        "diagram", x=0.08, y=0.22, width=0.52, height=0.5, kind="diagram"
    )
    note = _region("note", x=0.64, y=0.25, width=0.30, height=0.28)
    return _scene(
        [
            _action(
                "circle",
                "draw_circle",
                points=[(0.36, 0.48), (0.46, 0.48)],
                region=diagram,
                order=1,
            ),
            _action(
                "radius",
                "draw_line",
                points=[(0.36, 0.48), (0.46, 0.48)],
                region=diagram,
                order=2,
                label="radius",
                color="#DC2626",
            ),
            _action(
                "note-1",
                "write_text",
                region=note,
                order=3,
                text="The radius is half the diameter.",
            ),
        ],
        title="Parts of a Circle",
    )


SCENE_FACTORIES = (
    pytest.param(_english_scene, id="english"),
    pytest.param(_arabic_scene, id="arabic-rtl"),
    pytest.param(_mixed_scene, id="mixed-script"),
    pytest.param(_fraction_equation_scene, id="fraction-equation"),
    pytest.param(_diagram_scene, id="diagram"),
)


def _pixels(image: Image.Image) -> list[tuple[int, int, int]]:
    rgb = image.convert("RGB")
    if hasattr(rgb, "get_flattened_data"):
        return list(rgb.get_flattened_data())
    return list(rgb.getdata())


def _dark(pixel: tuple[int, int, int], threshold: int = 200) -> bool:
    return sum(pixel) < threshold


def _accent_like(pixel: tuple[int, int, int]) -> bool:
    red, green, blue = pixel
    return blue > 170 and blue - red > 80 and blue - green > 55


def _row_fraction(
    image: Image.Image, row: int, predicate
) -> float:
    width = image.width
    pixels = [image.getpixel((x, row)) for x in range(width)]
    return sum(1 for pixel in pixels if predicate(pixel)) / width


def _bottom_row_statistics(
    image: Image.Image, top_fraction: float
) -> tuple[float, float, float]:
    """Return (max dark row fraction, max accent row fraction, mean luma)."""
    start = int(image.height * top_fraction)
    max_dark = 0.0
    max_accent = 0.0
    total = 0
    count = 0
    for y in range(start, image.height):
        row = [image.getpixel((x, y)) for x in range(image.width)]
        max_dark = max(
            max_dark,
            sum(1 for pixel in row if _dark(pixel)) / image.width,
        )
        max_accent = max(
            max_accent,
            sum(1 for pixel in row if _accent_like(pixel)) / image.width,
        )
        total += sum(sum(pixel) for pixel in row)
        count += len(row)
    return max_dark, max_accent, total / max(1, count) / 3


def _edge_dark_count(image: Image.Image, fraction: float = 0.02) -> int:
    """Count dark ink in the outer canvas border, where clipping would land."""
    width, height = image.size
    band_x = max(2, int(width * fraction))
    band_y = max(2, int(height * fraction))
    count = 0
    for x in list(range(band_x)) + list(range(width - band_x, width)):
        for y in range(height):
            if _dark(image.getpixel((x, y))):
                count += 1
    for y in list(range(height - band_y, height)):
        for x in range(width):
            if _dark(image.getpixel((x, y))):
                count += 1
    return count


def _ink_statistics(
    image: Image.Image, top_fraction: float, bottom_fraction: float
) -> tuple[int, float]:
    """Return dark-pixel count and mean x coordinate in a horizontal band."""
    start = int(image.height * top_fraction)
    end = int(image.height * bottom_fraction)
    count = 0
    x_total = 0
    for y in range(start, end):
        for x in range(image.width):
            if _dark(image.getpixel((x, y)), threshold=260):
                count += 1
                x_total += x
    return count, (x_total / count if count else 0.0)


@pytest.mark.parametrize("size", FRAME_SIZES, ids=("1280x720", "640x360"))
@pytest.mark.parametrize("scene_factory", SCENE_FACTORIES)
def test_representative_frame_has_no_playback_footer_and_no_edge_clipping(
    size: tuple[int, int], scene_factory
):
    width, height = size
    provider = _provider(width, height)
    scene = scene_factory()

    image = provider._render_frame(scene, 1.0)

    assert image.size == (width, height)
    assert image.mode == "RGB"

    max_dark, max_accent, mean_luma = _bottom_row_statistics(image, 0.85)
    # No nearly full-width dark footer/UI bar in the bottom of the frame.
    assert max_dark < 0.05, max_dark
    # No blue progress track/strip spanning the bottom of the frame.
    assert max_accent < 0.35, max_accent
    assert mean_luma > 230, mean_luma
    # No educational text may be clipped by the canvas border.
    assert _edge_dark_count(image) == 0


@pytest.mark.parametrize("size", FRAME_SIZES, ids=("1280x720", "640x360"))
def test_finished_frame_does_not_change_with_playback_progress(
    size: tuple[int, int],
):
    """Once content is complete, no cursor/progress UI may keep moving."""
    width, height = size
    provider = _provider(width, height)
    scene = _english_scene()

    nearly_finished = provider._render_frame(scene, 0.90)
    finished = provider._render_frame(scene, 1.0)

    assert nearly_finished.size == (width, height)
    assert nearly_finished.tobytes() == finished.tobytes()


@pytest.mark.parametrize("size", FRAME_SIZES, ids=("1280x720", "640x360"))
def test_bottom_band_is_reclaimed_for_multiline_text(size: tuple[int, int]):
    width, height = size
    provider = _provider(width, height)
    region = _region("bottom-note", x=0.06, y=0.78, width=0.88, height=0.20)
    scene = _scene(
        [
            _action(
                "bottom-note",
                "write_text",
                region=region,
                text=(
                    "This bottom-margin explanation is deliberately long enough "
                    "to wrap across three lines, proving that reclaimed space "
                    "below the old reserved footer band is now usable while the "
                    "last descenders remain inside the canvas."
                ),
            )
        ],
        title="Bottom Band",
    )

    image = provider._render_frame(scene, 1.0)

    assert image.size == (width, height)
    # Ink below y=0.88 proves the renderer used the band that the old progress
    # area reserved; one clipped line near y=0.80 would not reach this far.
    ink_count, _ = _ink_statistics(image, 0.88, 0.97)
    assert ink_count > 50, ink_count
    # The bottom clip guard keeps the final rendered line off the canvas edge.
    assert _edge_dark_count(image) == 0
    max_dark, max_accent, _ = _bottom_row_statistics(image, 0.95)
    assert max_dark < 0.55, max_dark
    assert max_accent < 0.35, max_accent


@pytest.mark.parametrize("size", FRAME_SIZES, ids=("1280x720", "640x360"))
def test_arabic_rtl_frame_uses_right_aligned_joined_text(size: tuple[int, int]):
    width, height = size
    provider = _provider(width, height)
    scene = _arabic_scene()

    image = provider._render_frame(scene, 1.0)

    assert contains_arabic(ARABIC_TEXT)
    if supports_raqm():
        # Raqm shapes logical text itself; double-shaping would break joining.
        assert shape_arabic(ARABIC_TEXT) == ARABIC_TEXT
    ink_count, mean_x = _ink_statistics(image, 0.24, 0.72)
    assert ink_count > 100, ink_count
    # Arabic body text is right-aligned in its region.
    assert mean_x > width * 0.55, (mean_x, width)
    assert _edge_dark_count(image) == 0


@pytest.mark.parametrize("size", FRAME_SIZES, ids=("1280x720", "640x360"))
def test_mixed_script_frame_preserves_rtl_body_and_ltr_terms(
    size: tuple[int, int],
):
    width, height = size
    provider = _provider(width, height)
    scene = _mixed_scene()

    image = provider._render_frame(scene, 1.0)

    assert needs_dual_script(MIXED_TEXT)
    mixed_font = load_font(30, "regular", arabic=True, mixed=True)
    arabic_font = load_font(30, "regular", arabic=True, mixed=False)
    # Mixed Arabic/English text must not use a pure-Arabic face that would turn
    # Latin identifiers into tofu boxes.
    assert Path(mixed_font.path).name != Path(arabic_font.path).name
    ink_count, mean_x = _ink_statistics(image, 0.24, 0.72)
    assert ink_count > 100, ink_count
    assert mean_x > width * 0.50, (mean_x, width)
    assert _edge_dark_count(image) == 0


@pytest.mark.parametrize("size", FRAME_SIZES, ids=("1280x720", "640x360"))
def test_equation_box_stays_inside_canvas_and_above_bottom_guard(
    size: tuple[int, int],
):
    width, height = size
    provider = _provider(width, height)
    scene = _fraction_equation_scene()

    image = provider._render_frame(scene, 1.0)

    # Find the dark equation-box pixels and measure their bounds.
    dark_points = [
        (x, y)
        for y in range(height)
        for x in range(width)
        if sum(image.getpixel((x, y))) < 120
    ]
    assert dark_points
    left = min(x for x, _ in dark_points)
    right = max(x for x, _ in dark_points)
    bottom = max(y for _, y in dark_points)
    assert left > width * 0.03
    assert right < width * 0.97
    assert bottom < height * 0.85
    assert _edge_dark_count(image) == 0
