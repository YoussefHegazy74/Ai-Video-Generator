"""Regression tests for the Egyptian pronunciation lexicon."""

from __future__ import annotations

import pytest

from ai_video_generator.integrations.egyptian_lexicon import (
    EGYPTIAN_LEXICON_VERSION,
    LexiconMode,
    LexiconStatus,
    apply_egyptian_lexicon,
    lexicon_entries,
)
from ai_video_generator.integrations.egyptian_speech import (
    EGYPTIAN_SPEECH_VERSION,
    apply_egyptian_pronunciation,
)
from ai_video_generator.integrations.narration_synthesizer import (
    SingleVoicePronunciationNarrator,
)


def test_reported_word_uses_verified_egyptian_form():
    result = apply_egyptian_lexicon("النهارده هنشرح الفكرة.")
    assert result.version == EGYPTIAN_LEXICON_VERSION
    assert result.text.startswith("إنَّهَارْدَة")
    replacement = result.replacements[0]
    assert replacement.canonical == "النهارده"
    assert replacement.status is LexiconStatus.CONFIRMED_HUMAN
    assert replacement.confidence >= 0.9


def test_safe_mode_skips_high_risk_entries_and_extended_mode_keeps_them():
    text = "الطريقة والنتيجة محتاجين توضيح."
    safe = apply_egyptian_lexicon(text, mode=LexiconMode.SAFE)
    extended = apply_egyptian_lexicon(text, mode=LexiconMode.EXTENDED)
    assert "الطَّرِيقَة" not in safe.text
    assert "النَّتِيجَة" not in safe.text
    assert "الطَّرِيقَة" in extended.text
    assert "النَّتِيجَة" in extended.text
    assert {item.canonical for item in extended.replacements} == {
        "الطريقة",
        "النتيجة",
        "محتاجين",
    }


def test_prefixes_are_preserved_and_stems_are_mapped():
    result = apply_egyptian_lexicon("وإزاي والفكرة عشان نفهم.")
    assert "وإِزَّاي" in result.text
    assert "والفِكْرَة" in result.text
    assert "عَشَان" in result.text


def test_word_boundaries_prevent_substring_replacement():
    # No entry is a substring of these unrelated words; all must survive.
    text = "النهاردهات والفكرتين ومحتاجينات."
    result = apply_egyptian_lexicon(text)
    assert result.replacements == ()
    assert result.text == text


def test_code_math_and_urls_are_protected():
    text = (
        "النهارده نستخدم model.fit(x) ونشوف "
        "https://example.com/النهارده والمعادلة $النهارده = 1$."
    )
    result = apply_egyptian_lexicon(text)
    # The prose word is mapped; protected occurrences are untouched.
    assert result.text.count("إنَّهَارْدَة") == 1
    assert "model.fit(x)" in result.text
    assert "https://example.com/النهارده" in result.text
    assert "$النهارده = 1$" in result.text


def test_lexicon_strategy_applies_safe_forms_and_vowel_regression():
    spoken = apply_egyptian_pronunciation(
        "النهارده خلينا نفهم الفكرة.", strategy="lexicon"
    )
    assert "إنَّهَارْدَة" in spoken
    assert "خَلّينا نِفهم" in spoken
    assert "الفِكْرَة" in spoken


def test_extended_strategy_includes_suspected_forms():
    spoken = apply_egyptian_pronunciation(
        "الطريقة والنتيجة.", strategy="lexicon_extended"
    )
    assert "الطَّرِيقَة" in spoken
    assert "النَّتِيجَة" in spoken


def test_english_text_is_not_changed():
    text = "Today we use the Neural Network idea."
    result = apply_egyptian_lexicon(text)
    assert result.text == text
    assert result.replacements == ()


def test_visible_text_is_never_mutated_by_calling_lexicon():
    visible = "النهارده هنشرح الفكرة."
    original = str(visible)
    apply_egyptian_lexicon(visible)
    assert visible == original


def test_single_voice_wrapper_applies_lexicon_to_provider_input_only(tmp_path):
    captured = {}

    class Capture:
        name = "capture"

        def available(self):
            return True

        def synthesize(self, text, output_path, *, timeout_seconds=60.0):
            captured["text"] = text

        @property
        def cache_identity(self):
            return {"narrator": "capture"}

    narrator = SingleVoicePronunciationNarrator(
        Capture(), strategy="lexicon", language="ar-EG"
    )
    visible = "النهارده هنشرح الفكرة."
    narrator.synthesize(visible, tmp_path / "out.wav", timeout_seconds=10)
    assert visible == "النهارده هنشرح الفكرة."
    assert "إنَّهَارْدَة" in captured["text"]
    assert "الفِكْرَة" in captured["text"]
    assert narrator.cache_identity["egyptian_lexicon"] == EGYPTIAN_LEXICON_VERSION


def test_lexicon_version_and_statuses_are_explicit():
    entries = lexicon_entries()
    assert EGYPTIAN_LEXICON_VERSION == "egyptian_lexicon_v1"
    assert EGYPTIAN_SPEECH_VERSION == "egyptian_speech_v2"
    assert any(item.status is LexiconStatus.CONFIRMED_HUMAN for item in entries)
    assert any(item.status is LexiconStatus.REFERENCE_VERIFIED for item in entries)
    assert all(0.0 <= item.confidence <= 1.0 for item in entries)
    assert all(item.example for item in entries)
