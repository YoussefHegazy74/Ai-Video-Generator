"""Regression tests for diagram label placement."""

from __future__ import annotations

from PIL import Image, ImageDraw, ImageFont

from ai_video_generator.integrations.deterministic_whiteboard_provider import (
    DeterministicWhiteboardProvider,
)


def test_origin_label_uses_diagonal_slot_next_to_both_axes():
    provider = DeterministicWhiteboardProvider(
        None, None, width=640, height=360, fps=12
    )
    image = Image.new("RGB", (640, 360), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=16)
    point_bbox = (416, 145, 432, 151)
    obstacles = [
        (410, 147, 592, 149),  # x-axis
        (414, 82, 418, 148),   # y-axis
    ]

    rect = provider._draw_label(
        draw,
        "(0,0)",
        point_bbox,
        font,
        render_width=640,
        render_height=360,
        scale=1.0,
        margin=8,
        accent=(37, 99, 235),
        background=(248, 250, 252),
        text_color=(15, 23, 42),
        min_y=60,
        max_y=180,
        min_x=388,
        max_x=614,
        obstacles=obstacles,
        preferred_position="above",
    )

    assert rect is not None
    assert rect[0] >= 388
    assert rect[2] <= 614
    assert rect[1] >= 60
    assert rect[3] <= 180
    assert not any(
        rect[0] < other[2]
        and rect[2] > other[0]
        and rect[1] < other[3]
        and rect[3] > other[1]
        for other in obstacles
    )


def test_inside_label_stays_within_node_box():
    provider = DeterministicWhiteboardProvider(
        None, None, width=640, height=360, fps=12
    )
    image = Image.new("RGB", (640, 360), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=14)
    node = (400, 100, 600, 130)

    rect = provider._draw_label(
        draw,
        "Substitute into formula",
        node,
        font,
        render_width=640,
        render_height=360,
        scale=1.0,
        margin=8,
        accent=(37, 99, 235),
        background=(248, 250, 252),
        text_color=(15, 23, 42),
        min_y=80,
        max_y=180,
        min_x=390,
        max_x=610,
        obstacles=[node],
        preferred_position="inside",
    )

    assert rect is not None
    assert rect[0] >= node[0]
    assert rect[2] <= node[2]
    assert rect[1] >= node[1]
    assert rect[3] <= node[3]
