"""Visual regression tests for the deterministic whiteboard geometry renderer."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from ai_video_generator.integrations.deterministic_whiteboard_provider import (
    DeterministicWhiteboardProvider,
)
from ai_video_generator.video.generation_contract import (
    DrawingActionSpec,
    DrawingPoint,
    DrawingRegion,
    HighlightSpec,
    SceneSpec,
    TextElement,
    VisualSpec,
)


def _action(
    action_id: str,
    action_type: str,
    points: list[tuple[float, float]] = (),
    *,
    order: int = 1,
    text: str | None = None,
    label: str | None = None,
    color: str | None = None,
    stroke_width: float | None = None,
    start: float = 0.0,
    end: float = 1.0,
    region: DrawingRegion | None = None,
) -> DrawingActionSpec:
    return DrawingActionSpec(
        action_id=action_id,
        action_type=action_type,
        order=order,
        points=[DrawingPoint(x=x, y=y) for x, y in points],
        text=text,
        label=label,
        color=color,
        stroke_width=stroke_width,
        start_fraction=start,
        end_fraction=end,
        region=region,
    )


def _scene(
    actions: list[DrawingActionSpec],
    *,
    highlights: list[HighlightSpec] | None = None,
    text_elements: list[TextElement] | None = None,
    show_title: bool = False,
) -> SceneSpec:
    return SceneSpec(
        scene_id="geometry-test",
        scene_index=0,
        title="Geometry Test",
        learning_objective="Render geometry.",
        narration="Geometry narration.",
        visual=VisualSpec(
            background_color="#F8FAFC",
            accent_color="#2563EB",
            instructions=["Render geometry."],
            drawing_actions=actions,
            highlight_cues=highlights or [],
            text_elements=text_elements or [],
            show_scene_title=show_title,
        ),
        target_duration_seconds=10.0,
    )


def _provider() -> DeterministicWhiteboardProvider:
    return DeterministicWhiteboardProvider(
        None, None, width=640, height=360, fps=12
    )


def _is_red(pixel: tuple[int, int, int]) -> bool:
    return pixel[0] > 150 and pixel[1] < 130 and pixel[2] < 130


def _count_red(image, box: tuple[int, int, int, int]) -> int:
    crop = image.crop(box)
    pixels = (
        crop.get_flattened_data()
        if hasattr(crop, "get_flattened_data")
        else crop.getdata()
    )
    return sum(1 for pixel in pixels if _is_red(pixel))


def test_circle_and_ellipse_geometry_render_progressively():
    provider = _provider()
    circle = _action(
        "circle",
        "draw_circle",
        [(0.2, 0.2), (0.6, 0.6)],
        color="#DC2626",
        stroke_width=6,
    )
    image = provider._render_frame(_scene([circle]), 0.25)
    partial = _count_red(image, (120, 64, 392, 224))
    assert partial > 0

    full = provider._render_frame(_scene([circle]), 1.0)
    assert _count_red(full, (120, 64, 392, 224)) > partial

    ellipse = _action(
        "ellipse",
        "draw_circle",
        [(0.2, 0.3), (0.6, 0.5)],
        color="#DC2626",
        stroke_width=6,
    )
    ellipse_image = provider._render_frame(_scene([ellipse]), 1.0)
    assert _count_red(ellipse_image, (120, 100, 392, 188)) > 0


def test_line_and_arrow_render_with_arrowhead():
    provider = _provider()
    line = _action(
        "line", "draw_line", [(0.2, 0.2), (0.8, 0.2)], color="#DC2626", stroke_width=6
    )
    line_image = provider._render_frame(_scene([line]), 1.0)
    assert _count_red(line_image, (120, 64, 520, 80)) > 0

    arrow = _action(
        "arrow",
        "draw_arrow",
        [(0.2, 0.5), (0.8, 0.5)],
        color="#DC2626",
        stroke_width=6,
    )
    arrow_image = provider._render_frame(_scene([arrow]), 1.0)
    assert _count_red(arrow_image, (480, 160, 530, 200)) > 0


def test_rectangle_polygon_and_boundary_points_render():
    provider = _provider()
    rectangle = _action(
        "rect",
        "draw_rectangle",
        [(0.2, 0.2), (0.6, 0.6)],
        color="#DC2626",
        stroke_width=6,
    )
    rect_image = provider._render_frame(_scene([rectangle]), 1.0)
    assert _count_red(rect_image, (120, 64, 392, 80)) > 0

    triangle = _action(
        "poly",
        "draw_path",
        [(0.2, 0.3), (0.4, 0.1), (0.6, 0.3), (0.2, 0.3)],
        color="#DC2626",
        stroke_width=6,
    )
    poly_image = provider._render_frame(_scene([triangle]), 1.0)
    assert _count_red(poly_image, (120, 20, 392, 130)) > 0

    edge = _action(
        "edge",
        "draw_line",
        [(0.0, 0.0), (1.0, 1.0)],
        color="#DC2626",
        stroke_width=6,
    )
    edge_image = provider._render_frame(_scene([edge]), 1.0)
    assert edge_image.size == (640, 360)


def test_fraction_circle_with_highlighted_sector():
    provider = _provider()
    circle = _action(
        "circle",
        "draw_circle",
        [(0.2, 0.2), (0.6, 0.6)],
        color="#111827",
        stroke_width=4,
    )
    division = _action(
        "division",
        "draw_line",
        [(0.4, 0.2), (0.4, 0.6)],
        order=2,
        color="#111827",
        stroke_width=3,
    )
    sector = _action(
        "sector",
        "draw_path",
        [(0.4, 0.4), (0.4, 0.2), (0.6, 0.4), (0.4, 0.4)],
        order=3,
        color="#2563EB",
        stroke_width=2,
    )
    highlight = HighlightSpec(
        highlight_id="sector-highlight",
        target_action_id="sector",
        style="marker",
        color="#DC2626",
    )
    image = provider._render_frame(
        _scene([circle, division, sector], highlights=[highlight]), 1.0
    )

    # Inside the highlighted quarter, away from the outline.
    pixel = image.getpixel((320, 108))
    assert pixel != (248, 250, 252)
    assert pixel[0] > pixel[1]


def test_labels_and_annotations_are_rendered():
    provider = _provider()
    line = _action(
        "line",
        "draw_line",
        [(0.2, 0.5), (0.6, 0.5)],
        label="radius",
        color="#DC2626",
        stroke_width=5,
    )
    with_label = provider._render_frame(_scene([line]), 1.0)
    without_label = provider._render_frame(
        _scene([_action(
            "line", "draw_line", [(0.2, 0.5), (0.6, 0.5)],
            color="#DC2626", stroke_width=5,
        )]),
        1.0,
    )
    assert with_label.tobytes() != without_label.tobytes()


def test_highlight_styles_render_for_shapes():
    provider = _provider()
    rectangle = _action(
        "rect",
        "draw_rectangle",
        [(0.2, 0.2), (0.6, 0.6)],
        color="#111827",
        stroke_width=3,
    )
    for style in ("marker", "underline", "circle", "box"):
        cue = HighlightSpec(
            highlight_id=f"hl-{style}",
            target_action_id="rect",
            style=style,
            color="#DC2626",
        )
        image = provider._render_frame(
            _scene([rectangle], highlights=[cue]), 1.0
        )
        # Highlight is drawn around the rectangle and must add red pixels.
        assert _count_red(image, (100, 50, 420, 380)) > 0, style


def test_drawing_order_uses_action_order_for_overlaps():
    provider = _provider()
    first = _action(
        "first",
        "draw_line",
        [(0.1, 0.5), (0.9, 0.5)],
        order=1,
        color="#DC2626",
        stroke_width=12,
    )
    second = _action(
        "second",
        "draw_line",
        [(0.5, 0.1), (0.5, 0.9)],
        order=2,
        color="#2563EB",
        stroke_width=12,
    )
    image = provider._render_frame(_scene([first, second]), 1.0)
    pixel = image.getpixel((320, 180))
    assert pixel[2] > pixel[0]


def test_text_region_clipping_is_bounded_and_repeatable():
    provider = _provider()
    region = DrawingRegion(
        region_id="small",
        kind="content",
        x=0.02,
        y=0.16,
        width=0.3,
        height=0.2,
    )
    action = _action(
        "text",
        "write_text",
        text=(
            "This is a deliberately long sentence intended to exercise clipping "
            "inside a small region without escaping the canvas."
        ),
        region=region,
    )
    scene = _scene([action])
    first = provider._render_frame(scene, 1.0)
    second = provider._render_frame(scene, 1.0)
    assert first.size == (640, 360)
    assert first.tobytes() == second.tobytes()


def test_legacy_text_only_scene_still_renders():
    provider = _provider()
    scene = _scene(
        [],
        text_elements=[
            TextElement(text="Legacy bullet", kind="body"),
            TextElement(text="1/2", kind="equation"),
        ],
    )
    image = provider._render_frame(scene, 1.0)
    assert image.size == (640, 360)
    assert image.getbbox() is not None


def test_unsupported_geometry_action_raises():
    provider = _provider()
    draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    action = SimpleNamespace(
        action_id="bad",
        action_type="spiral",
        points=[
            SimpleNamespace(x=0.1, y=0.1),
            SimpleNamespace(x=0.2, y=0.2),
        ],
        color=None,
        stroke_width=None,
    )
    with pytest.raises(ValueError, match="Unsupported drawing action type"):
        provider._draw_geometry_action(
            draw,
            action,
            1.0,
            render_width=640,
            render_height=360,
            scale=1.0,
            accent=(37, 99, 235),
            background=(248, 250, 252),
        )


def test_axis_aligned_circle_uses_center_radius_semantics():
    provider = _provider()
    circle = _action(
        "live-circle",
        "draw_circle",
        [(0.5, 0.4), (0.6, 0.4)],
        color="#DC2626",
        stroke_width=6,
    )
    image = provider._render_frame(_scene([circle]), 1.0)
    # Radius ~0.1 of a 640x360 canvas: the right edge is near x=384.
    assert _count_red(image, (300, 100, 400, 200)) > 0


def test_long_scene_title_does_not_overlap_geometry():
    long_title = (
        "What Is a Fraction and How to Add Fractions with the Same Denominator"
    )
    region = DrawingRegion(
        region_id="diagram",
        kind="diagram",
        x=0.5,
        y=0.15,
        width=0.5,
        height=0.85,
        label="Diagram",
    )
    action = _action(
        "rect-1",
        "draw_rectangle",
        [(0.55, 0.2), (0.95, 0.6)],
        region=region,
    )
    scene = _scene([action], show_title=True).model_copy(update={"title": long_title})

    image = _provider()._render_frame(scene, 1.0).convert("RGB")

    # The long title must remain above the rectangle; otherwise dark title
    # glyphs would appear inside the otherwise empty rectangle interior.
    interior_dark = 0
    for y in range(80, 210):
        for x in range(360, 600):
            red, green, blue = image.getpixel((x, y))
            if red + green + blue < 180:
                interior_dark += 1
    assert interior_dark == 0

    title_dark = 0
    for y in range(0, 70):
        for x in range(0, 640):
            red, green, blue = image.getpixel((x, y))
            if red + green + blue < 180:
                title_dark += 1
    assert title_dark > 0


def test_circle_diameters_use_the_visible_screen_circle():
    region = DrawingRegion(
        region_id="diagram",
        kind="diagram",
        x=0.1,
        y=0.2,
        width=0.8,
        height=0.7,
        label="Diagram",
    )
    circle = _action(
        "circle",
        "draw_circle",
        [(0.2, 0.25), (0.8, 0.85)],
        region=region,
    )
    horizontal = _action(
        "horizontal",
        "draw_line",
        [(0.2, 0.55), (0.8, 0.55)],
        order=2,
        region=region,
    )
    image = _provider()._render_frame(_scene([circle, horizontal]), 1.0).convert("RGB")

    # The normalized-square circle is rendered as a screen circle. A diameter
    # endpoint must therefore stop at the visible circle, not at the old
    # normalized x extent.
    outside = image.getpixel((150, 198))
    inside = image.getpixel((250, 198))
    assert outside == (248, 250, 252)
    assert inside[2] > 200 and inside[0] < 120


def test_circle_marker_highlight_uses_a_round_fill():
    circle = _action(
        "circle",
        "draw_circle",
        [(0.2, 0.25), (0.8, 0.85)],
    )
    highlight = HighlightSpec(
        highlight_id="circle-marker",
        target_action_id="circle",
        style="marker",
        start_fraction=0.0,
        end_fraction=1.0,
    )
    image = _provider()._render_frame(
        _scene([circle], highlights=[highlight]), 1.0
    ).convert("RGB")

    # The corner of the circle's square bounding box must not be tinted.
    assert image.getpixel((220, 100)) == (248, 250, 252)
    # The interior is covered by the translucent round marker fill.
    assert image.getpixel((320, 198)) != (248, 250, 252)
