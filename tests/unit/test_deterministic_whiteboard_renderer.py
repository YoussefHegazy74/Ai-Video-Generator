"""Tests for the deterministic whiteboard frame renderer.

Responsibility: verify active-line highlighting remains legible and that the
renderer handles body and equation elements correctly.
Workflow: renders frames directly from a runtime ``SceneSpec`` using Pillow; no
FFmpeg or network access is required.
Inputs: a minimal runtime scene and explicit colors.
Outputs: pixel-level assertions on the active body highlight.
"""

from __future__ import annotations

from ai_video_generator.integrations.deterministic_whiteboard_provider import (
    DeterministicWhiteboardProvider,
)
from ai_video_generator.video.generation_contract import (
    SceneSpec,
    TextElement,
    VisualSpec,
)


def _scene(*, show_title: bool = False) -> SceneSpec:
    return SceneSpec(
        scene_id="render-scene",
        scene_index=0,
        title="A Fraction Is Part of a Whole",
        learning_objective="Explain a fraction.",
        narration="A fraction is part of a whole.",
        visual=VisualSpec(
            background_color="#F8FAFC",
            accent_color="#2563EB",
            instructions=["Write one short line."],
            text_elements=[TextElement(text="A fraction is part of a whole", kind="body")],
            show_scene_title=show_title,
        ),
        target_duration_seconds=10.0,
    )


def test_active_body_highlight_is_light_and_legible():
    provider = DeterministicWhiteboardProvider(
        None, None, width=640, height=360, fps=12
    )
    scene = _scene(show_title=False)

    image = provider._render_frame(scene, 0.0)

    # The active body background spans the left margin above the text. With the
    # bug this pixel was near-black (3, 10, 25), making dark text unreadable.
    pixel = image.getpixel((32, 35))
    assert sum(pixel) > 500, pixel
    assert all(channel > 180 for channel in pixel), pixel


def test_provider_capabilities_allow_ten_minute_scenes():
    # A 30-minute lesson may use long scenes to stay within a strict TTS
    # request budget; the renderer streams frames and must accept them.
    assert DeterministicWhiteboardProvider.capabilities.max_duration_seconds >= 600
