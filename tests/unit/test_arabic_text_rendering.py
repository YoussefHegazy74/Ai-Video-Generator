"""Arabic shaping and RTL rendering helpers."""

from __future__ import annotations

from PIL import Image, ImageDraw

from ai_video_generator.video.text_rendering import (
    contains_arabic,
    draw_wrapped,
    load_font,
    shape_arabic,
)


def test_arabic_detection_and_font_selection():
    assert contains_arabic("خلينا نفهم الفكرة")
    assert not contains_arabic("x + 2 = 5")
    font = load_font(24, "regular", arabic=True)
    assert font is not None


def test_arabic_draws_rtl_without_crashing():
    image = Image.new("RGB", (640, 360), "white")
    draw = ImageDraw.Draw(image)
    font = load_font(24, "regular", arabic=True)
    bottom = draw_wrapped(
        draw,
        "خلينا نفهم الفكرة واحدة واحدة. عندنا هنا متغير اسمه x.",
        (40, 40),
        font,
        520,
        (20, 20, 20),
        rtl=True,
    )
    assert bottom > 40
    assert shape_arabic("خلينا") == "خلينا"  # Raqm path leaves logical text


def test_mixed_arabic_english_paragraph_wraps_without_reversing_terms():
    image = Image.new("RGB", (640, 360), "white")
    draw = ImageDraw.Draw(image)
    font = load_font(24, "regular", arabic=True)
    text = (
        "خوارزمية Gradient Descent بتقلل الـ Loss تدريجيًا، "
        "والـ Learning Rate بتحدد حجم الخطوة."
    )
    bottom = draw_wrapped(
        draw,
        text,
        (40, 40),
        font,
        520,
        (20, 20, 20),
        rtl=True,
    )
    assert bottom > 40
    # With Raqm the logical string must reach Pillow unshaped; double shaping
    # would corrupt the Latin identifiers and the Arabic joining.
    assert shape_arabic(text) == text
    assert contains_arabic(text)


def test_long_arabic_technical_term_and_equation_stay_visible():
    image = Image.new("RGB", (640, 360), "white")
    draw = ImageDraw.Draw(image)
    font = load_font(22, "regular", arabic=True)
    text = "معدل التعلّم Learning Rate = 0.01 والمتغير x بيمثل القيمة اللي بنحاول نحسبها."
    bottom = draw_wrapped(
        draw,
        text,
        (40, 40),
        font,
        560,
        (20, 20, 20),
        rtl=True,
    )
    assert bottom > 40
    assert shape_arabic(text) == text


def test_mixed_script_uses_a_dual_script_font_not_an_arabic_only_face():
    from pathlib import Path

    mixed_font = load_font(24, "regular", arabic=True, mixed=True)
    arabic_font = load_font(24, "regular", arabic=True, mixed=False)

    assert Path(mixed_font.path).name.startswith("FreeSerif")
    assert Path(arabic_font.path).name.startswith("Noto")


def test_arabic_with_ascii_digits_requires_a_dual_script_font():
    from ai_video_generator.video.text_rendering import needs_dual_script

    assert needs_dual_script("مضاعفة نصف القطر: المحيط ×2، المساحة ×4")
    assert needs_dual_script("الـ numerator = 3")
    assert not needs_dual_script("الكسور المتكافئة: نفس المقدار")
