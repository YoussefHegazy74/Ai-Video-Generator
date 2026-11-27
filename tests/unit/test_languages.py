"""Tests for the bilingual language contract."""

from __future__ import annotations

import pytest

from ai_video_generator.core.languages import (
    UnsupportedLanguageError,
    is_rtl,
    language_guidance,
    normalize_language,
)
from ai_video_generator.integrations.narration_synthesizer import EdgeTTSNarrator
from ai_video_generator.services.pdf_workflow import PDFWorkflowError, PDFWorkflowRequest
from pathlib import Path


def test_only_english_and_egyptian_arabic_are_supported():
    assert normalize_language("en") == "en"
    assert normalize_language("ar-EG") == "ar-EG"
    assert normalize_language("ar") == "ar-EG"  # legacy alias
    assert is_rtl("ar-EG")
    assert not is_rtl("en")
    with pytest.raises(UnsupportedLanguageError):
        normalize_language("fr")


def test_language_guidance_is_explicit():
    assert "Egyptian Arabic" in language_guidance("ar-EG")
    assert "Modern Standard Arabic" in language_guidance("ar-EG")
    assert "professional educational English" in language_guidance("en")


def test_pdf_request_rejects_unsupported_language(tmp_path: Path):
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    with pytest.raises(PDFWorkflowError, match="unsupported language"):
        PDFWorkflowRequest(pdf_path=pdf, language="fr")


def test_edge_tts_arabic_voice_identity():
    narrator = EdgeTTSNarrator(voice="ar-EG-SalmaNeural", language="ar-EG")
    assert narrator.available()
    identity = narrator.cache_identity
    assert identity["voice"] == "ar-EG-SalmaNeural"
    assert identity["language"] == "ar-EG"


def test_text_elements_support_explicit_mixed_script_metadata():
    from ai_video_generator.video.generation_contract import TextElement

    element = TextElement(
        text="Gradient Descent (طريقة لتقليل الخطأ)",
        kind="body",
        language="mixed",
        direction="rtl",
        alignment="right",
        semantic_role="technical_heading",
    )
    assert element.direction == "rtl"
    assert element.language == "mixed"

    legacy = TextElement(text="Plain English")
    assert legacy.language == "auto"
    assert legacy.direction == "auto"


def test_arabic_script_word_budget_rejects_overlong_narration(planning_input, script_payload):
    from dataclasses import replace

    from ai_video_generator.agents.scene_planning.validation import validate_script
    from ai_video_generator.models.scene import SceneScript

    arabic_input = replace(
        planning_input,
        scene=replace(planning_input.scene, target_duration_seconds=10.0),
        preferences=replace(planning_input.preferences, language="ar-EG"),
    )
    script = SceneScript.from_dict(script_payload)
    report = validate_script(script, arabic_input)

    codes = {issue.code for issue in report.warnings}
    assert "script.word_budget_exceeded" in codes

    english_report = validate_script(script, planning_input)
    assert "script.word_budget_exceeded" not in {
        issue.code for issue in english_report.warnings
    }


def test_language_speech_rates_are_explicit():
    from ai_video_generator.core.languages import script_words_per_second

    assert script_words_per_second("en") == 2.6
    assert script_words_per_second("ar-EG") == 2.26
    assert script_words_per_second("ar") == 2.26


def test_arabic_short_script_warns_under_budget(planning_input, script_payload):
    from dataclasses import replace

    from ai_video_generator.agents.scene_planning.validation import validate_script
    from ai_video_generator.models.scene import SceneScript

    arabic_input = replace(
        planning_input,
        scene=replace(planning_input.scene, target_duration_seconds=60.0),
        preferences=replace(planning_input.preferences, language="ar-EG"),
    )
    report = validate_script(SceneScript.from_dict(script_payload), arabic_input)

    codes = {issue.code for issue in report.warnings}
    assert "script.under_budget" in codes
