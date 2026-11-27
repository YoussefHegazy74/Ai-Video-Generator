"""Regression tests for the opt-in premium visual system."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from ai_video_generator.integrations.deterministic_whiteboard_provider import (
    DeterministicWhiteboardProvider,
)
from ai_video_generator.integrations.visual_storytelling import (
    build_premium_composition_visual,
    build_story_visual,
)
from ai_video_generator.video.generation_contract import SceneSpec, VisualSpec
from ai_video_generator.video.text_layout import fit_text_block
from ai_video_generator.video.text_rendering import load_premium_font


def _scene(visual: VisualSpec, *, language: str = "en", duration: float = 14.0) -> SceneSpec:
    text = " ".join(
        action.text or "" for action in visual.drawing_actions if action.text
    ) or "Machine learning learns a pattern from data."
    return SceneSpec(
        scene_id="premium-test",
        scene_index=0,
        title="Premium visual test",
        learning_objective="Verify readable premium text.",
        narration=text,
        speech_narration=text,
        narration_segments=[
            {
                "segment_id": "seg-1",
                "text": text,
                "speech_text": text,
                "visual_text": text,
                "estimated_duration_seconds": duration,
            }
        ],
        visual=visual,
        target_duration_seconds=duration,
        language=language,
    )


def test_premium_text_layout_never_ellipsizes_and_reports_overflow():
    image = Image.new("RGB", (800, 300), "white")
    draw = ImageDraw.Draw(image)
    text = (
        "This is a deliberately long explanation of a machine-learning decision. "
        "It must wrap across several lines instead of being cut off with dots."
    )
    layout = fit_text_block(
        draw,
        text,
        base_size=28,
        weight="regular",
        max_width=320,
        max_height=40,
        scale=1.0,
        premium=True,
    )

    assert not layout.fits
    assert "…" not in "".join(layout.lines)
    assert not any(line.endswith("...") for line in layout.lines)
    assert "cut off with dots." in " ".join(layout.lines)

    with pytest.raises(ValueError, match="does not fit"):
        fit_text_block(
            draw,
            text,
            base_size=28,
            weight="regular",
            max_width=320,
            max_height=40,
            scale=1.0,
            premium=True,
            strict=True,
        )


def test_premium_font_system_has_a_dual_script_face():
    arabic = load_premium_font(28, "regular", arabic=True, mixed=False)
    mixed = load_premium_font(28, "regular", arabic=True, mixed=True)
    english = load_premium_font(28, "regular")

    assert arabic.getname()[0] == "Noto Sans Arabic"
    assert mixed.getname()[0] in {"DejaVu Sans", "Lato"}
    assert english.getname()[0] == "Lato"


def test_premium_story_focus_is_complete_and_linked_to_each_beat():
    visual = VisualSpec(instructions=["base"])
    segments = (
        (
            "seg-1",
            "A dataset is a collection of examples. Each example is described by features and a label.",
            30.0,
        ),
        (
            "seg-2",
            "The model learns a mapping from features to a prediction. We evaluate it on unseen examples.",
            30.0,
        ),
    )
    premium = build_story_visual(
        visual,
        scene_id="scene-premium",
        title="Core data concepts",
        segments=segments,
        key_points=["This legacy key point must not be used."],
        total_seconds=60.0,
        language="en",
        premium=True,
    )

    statements = [
        action
        for action in premium.drawing_actions
        if action.semantic_role == "focus_statement"
    ]
    assert statements
    assert len(statements) == len(premium.story_events)
    for action in statements:
        assert action.region is not None
        assert action.region.region_id == "premium-body"
        assert "..." not in (action.text or "")
        assert "This legacy key point" not in (action.text or "")
    for event in premium.story_events:
        assert any(
            action_id in event.action_ids
            for action_id in (action.action_id for action in statements)
        )


def test_premium_composition_text_and_labels_fit_without_loss():
    provider = DeterministicWhiteboardProvider(
        None,
        None,
        width=960,
        height=540,
        fps=15,
        premium_visuals=True,
    )
    visual = build_premium_composition_visual(
        "confusion",
        language="ar-EG",
        excerpt=(
            "خلينا نحسب Confusion Matrix لمثال Spam. عندنا 100 إيميل. "
            "الـ Model قال Spam على 20 إيميل. 15 منهم Spam فعلاً و5 غلط."
        ),
        duration=14.0,
        scene_id="premium-ar",
    )
    scene = _scene(visual, language="ar-EG")
    records = provider.audit_scene_text(scene)

    assert records
    assert not any(
        record.get("kind") == "label" and not record.get("fits")
        for record in records
    )
    assert not any(
        "…" in str(record.get("text") or record.get("label") or "")
        for record in records
    )
    for record in records:
        bbox = record.get("bbox")
        if bbox:
            assert 0 <= bbox[0] <= 1920
            assert 0 <= bbox[1] <= 1080
            assert 0 <= bbox[2] <= 1920
            assert 0 <= bbox[3] <= 1080
    arabic = [
        record
        for record in records
        if record.get("kind") != "label" and record.get("arabic")
    ]
    assert arabic
    assert all(record.get("shaped") for record in arabic)


def test_premium_arabic_punctuation_uses_a_dual_script_face():
    from ai_video_generator.video.text_rendering import needs_dual_script

    assert needs_dual_script("الجزء (أ) من الكل")
    assert needs_dual_script("نسبة 90% من الحالات")
    assert needs_dual_script("الـ fit / predict")


def test_expired_headline_is_not_stacked_into_the_next_sentence_slot():
    from ai_video_generator.video.generation_contract import (
        DrawingActionSpec,
        DrawingRegion,
    )

    region = DrawingRegion(
        region_id="test-headline",
        kind="content",
        x=0.05,
        y=0.20,
        width=0.60,
        height=0.20,
    )
    visual = VisualSpec(
        instructions=["One live sentence at a time."],
        show_scene_title=False,
        drawing_actions=[
            DrawingActionSpec(
                action_id="old-headline",
                action_type="write_text",
                order=1,
                text="The first sentence has expired.",
                region_id=region.region_id,
                region=region,
                start_fraction=0.0,
                end_fraction=0.4,
                direction="ltr",
                alignment="left",
                semantic_role="focus_statement",
                expires=True,
            ),
            DrawingActionSpec(
                action_id="live-headline",
                action_type="write_text",
                order=2,
                text="The current sentence is visible.",
                region_id=region.region_id,
                region=region,
                start_fraction=0.5,
                end_fraction=1.0,
                direction="ltr",
                alignment="left",
                semantic_role="focus_statement",
                expires=True,
            ),
        ],
    )
    scene = _scene(visual)
    provider = DeterministicWhiteboardProvider(
        None, None, width=960, height=540, fps=15, premium_visuals=True
    )
    provider.capture_text_audit = True
    provider._render_frame(scene, 0.75)
    live = {
        record.get("action_id")
        for record in provider._text_audit
        if record.get("action_id")
    }
    assert "live-headline" in live
    assert "old-headline" not in live


def test_explicit_title_region_above_body_is_renderable():
    from ai_video_generator.video.generation_contract import (
        DrawingActionSpec,
        DrawingRegion,
    )

    region = DrawingRegion(
        region_id="test-title",
        kind="title",
        x=0.05,
        y=0.02,
        width=0.60,
        height=0.09,
    )
    visual = VisualSpec(
        instructions=["A title above the body start."],
        show_scene_title=False,
        drawing_actions=[
            DrawingActionSpec(
                action_id="title-above-body",
                action_type="write_text",
                order=1,
                text="Dataset: samples, features, and labels",
                region_id=region.region_id,
                region=region,
                start_fraction=0.0,
                end_fraction=0.0,
                direction="ltr",
                alignment="left",
                semantic_role="focus_kicker",
            )
        ],
    )
    provider = DeterministicWhiteboardProvider(
        None, None, width=960, height=540, fps=15, premium_visuals=True
    )
    provider._render_frame(_scene(visual), 0.5)
