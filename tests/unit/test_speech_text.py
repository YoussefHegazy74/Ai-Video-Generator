"""Tests for speech-only mathematical normalization."""

from __future__ import annotations

from ai_video_generator.integrations.speech_text import (
    SPEECH_TEXT_VERSION,
    normalize_for_speech,
    split_speech_chunks,
)


def test_fractions_become_spoken_words():
    assert normalize_for_speech("1/2 plus 1/4") == "one half plus one quarter"
    assert normalize_for_speech("3/5 of the whole") == "three fifths of the whole"
    assert normalize_for_speech(r"\frac{2}{3}") == "two thirds"


def test_roots_and_powers_are_spoken():
    assert "the square root of 25" in normalize_for_speech(r"\sqrt{25} = 5")
    assert normalize_for_speech("x^2 + 3^3") == "x squared plus 3 cubed"
    assert normalize_for_speech("3² + 4²") == "3 squared plus 4 squared"


def test_equations_and_units_are_spoken():
    spoken = normalize_for_speech("x = 3 + 4 × 2")
    assert "equals" in spoken
    assert "plus" in spoken
    assert "times" in spoken
    assert normalize_for_speech("60 km/h") == "60 kilometers per hour"
    assert normalize_for_speech("25%") == "25 percent"


def test_coordinate_pairs_and_plain_prose():
    spoken = normalize_for_speech("The point (3,4) is right of (0,0).")
    assert "3 comma 4" in spoken
    assert "0 comma 0" in spoken
    prose = "A fraction represents a part of a whole."
    assert normalize_for_speech(prose) == prose


def test_version_is_stable_for_cache_keys():
    assert SPEECH_TEXT_VERSION == "speech_text_v2"


def test_arabic_question_mark_is_a_sentence_boundary():
    chunks = split_speech_chunks(
        "إيه هو الـ Machine Learning؟ هو إن الكمبيوتر بيتعلم من الأمثلة.",
        max_chars=60,
    )
    assert len(chunks) == 2
    assert chunks[0].endswith("؟")
    assert " ".join(chunks) == (
        "إيه هو الـ Machine Learning؟ هو إن الكمبيوتر بيتعلم من الأمثلة."
    )


def test_egyptian_arabic_math_normalization():
    spoken = normalize_for_speech(
        "عندنا 1/2 و 3/4، و x^2 = 5. النسبة 25%.",
        language="ar-EG",
    )
    assert "نصف" in spoken
    assert "ثلاثة أرباع" in spoken
    assert "تربيع" in spoken
    assert "في المية" in spoken
