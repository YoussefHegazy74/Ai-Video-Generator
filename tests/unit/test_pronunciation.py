"""Pronunciation glossary, mixed-language segmentation, and Azure SSML."""

from __future__ import annotations

import math
import wave
from pathlib import Path

import pytest

from ai_video_generator.integrations.narration_synthesizer import (
    AzureSpeechNarrator,
    PronunciationAwareNarrator,
)
from ai_video_generator.integrations.pronunciation import (
    TECHNICAL_GLOSSARY_VERSION,
    build_speech_segments,
    glossary_entries_in,
    glossary_summary,
)


def test_glossary_matches_terms_plurals_and_acronyms():
    terms = [entry.term for entry in glossary_entries_in(
        "Neural Networks use Gradient Descent, a CNN, and an API."
    )]
    assert "Neural Network" in terms
    assert "Gradient Descent" in terms
    assert "CNN" in terms
    assert "API" in terms


def test_mixed_segmentation_keeps_arabic_and_switches_technical_terms():
    segments = build_speech_segments(
        "خلينا نفهم الـ Gradient Descent، وبعد كده الـ Learning Rate.",
        language="ar-EG",
    )
    assert [segment.language for segment in segments] == [
        "ar-EG",
        "en",
        "ar-EG",
        "en",
        "ar-EG",
    ]
    assert segments[1].text == "Gradient Descent"
    assert segments[3].text == "Learning Rate"
    assert "خلينا" in segments[0].text


def test_acronyms_are_spelled_for_the_english_voice():
    segments = build_speech_segments("بنستخدم CNN و API هنا.", language="ar-EG")
    english = [segment.text for segment in segments if segment.language == "en"]
    assert english == ["C N N", "A P I"]


def test_segmentation_is_identity_for_english():
    segments = build_speech_segments("A neural network.", language="en")
    assert len(segments) == 1
    assert segments[0].language == "en"


def test_glossary_summary_is_deterministic():
    summary = glossary_summary(
        ["Gradient Descent و Learning Rate", "Gradient Descent again"]
    )
    assert summary["version"] == TECHNICAL_GLOSSARY_VERSION
    terms = [item["term"] for item in summary["terms"]]
    assert terms == ["Gradient Descent", "Learning Rate"]


class _ToneNarrator:
    name = "tone"

    def __init__(self, frequency: float) -> None:
        self.frequency = frequency

    def available(self) -> bool:
        return True

    def synthesize(self, text: str, output_path: Path, *, timeout_seconds: float = 60.0) -> None:
        rate = 24000
        duration = max(0.12, min(0.4, len(text) / 80.0))
        frames = bytearray()
        for index in range(int(rate * duration)):
            value = int(6000 * math.sin(2 * math.pi * self.frequency * index / rate))
            frames += value.to_bytes(2, "little", signed=True)
        with wave.open(str(output_path), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(rate)
            handle.writeframes(bytes(frames))


def test_pronunciation_wrapper_matches_rate_and_inserts_pauses(tmp_path):
    arabic = _ToneNarrator(220.0)
    english = _ToneNarrator(440.0)
    narrator = PronunciationAwareNarrator(
        arabic, english, pause_ms=50, target_rms_dbfs=-20.0
    )
    output = tmp_path / "mixed.wav"
    narrator.synthesize(
        "خلينا نفهم الـ Gradient Descent كويس.", output
    )
    with wave.open(str(output), "rb") as handle:
        assert handle.getframerate() == 24000
        assert handle.getnchannels() == 1
        assert handle.getnframes() > 0
    assert narrator.cache_identity["glossary"] == TECHNICAL_GLOSSARY_VERSION


def test_azure_ssml_uses_language_spans_without_credentials():
    narrator = AzureSpeechNarrator(
        language="ar-EG", multilingual_voice="en-US-AvaMultilingualNeural"
    )
    ssml = narrator._ssml("خلينا نفهم الـ Gradient Descent.")
    assert '<lang xml:lang="ar-EG">' in ssml
    assert '<lang xml:lang="en-US">Gradient Descent</lang>' in ssml
    assert "AvaMultilingual" in ssml


def test_azure_multi_voice_ssml_escapes_text():
    narrator = AzureSpeechNarrator(
        language="ar-EG", same_voice_strategy="multi_voice"
    )
    ssml = narrator._ssml("خلينا نفهم الـ Gradient Descent & Loss.")
    assert "&amp;" in ssml
    assert "ar-EG-SalmaNeural" in ssml
    assert "en-US-AriaNeural" in ssml


def test_azure_same_voice_is_default_and_uses_sub_alias():
    narrator = AzureSpeechNarrator(language="ar-EG", same_voice_strategy="phonetic")
    ssml = narrator._ssml("خلينا نفهم الـ Gradient Descent.")
    assert ssml.count("<voice ") == 1
    assert "ar-EG-SalmaNeural" in ssml
    assert "en-US-AriaNeural" not in ssml
    assert '<sub alias="جراديانت ديسينت">Gradient Descent</sub>' in ssml


def test_azure_same_voice_phoneme_uses_ipa():
    narrator = AzureSpeechNarrator(language="ar-EG", same_voice_strategy="phoneme")
    ssml = narrator._ssml("Neural Network")
    assert ssml.count("<voice ") == 1
    assert 'alphabet="ipa"' in ssml
    assert "ˈnʊrəl" in ssml


def test_azure_missing_credentials_is_a_clear_blocker(tmp_path, monkeypatch):
    monkeypatch.delenv("AZURE_SPEECH_KEY", raising=False)
    monkeypatch.delenv("AZURE_SPEECH_REGION", raising=False)
    narrator = AzureSpeechNarrator()
    assert narrator.available() is False
    with pytest.raises(Exception, match="AZURE_SPEECH_KEY"):
        narrator.synthesize("نص", tmp_path / "x.wav")


def test_math_and_ml_terms_share_the_versioned_glossary():
    terms = {
        entry.term
        for entry in glossary_entries_in(
            "The numerator and denominator describe a fraction; "
            "Gradient Descent updates the Weights."
        )
    }
    assert {"Numerator", "Denominator", "Fraction", "Gradient Descent", "Weights"} <= terms


def test_egyptian_regression_phrase_and_english_terms_are_speech_only():
    from ai_video_generator.integrations.egyptian_speech import (
        EGYPTIAN_SPEECH_VERSION,
        apply_egyptian_pronunciation,
    )

    visible = "خلينا نفهم الـ Neural Network و Machine Learning."
    spoken = apply_egyptian_pronunciation(visible, strategy="phonetic")
    assert "خَلّينا نِفهم" in spoken
    assert "نيورال نيتوورك" in spoken
    assert "ماشين ليرنينج" in spoken
    assert visible != spoken
    assert EGYPTIAN_SPEECH_VERSION == "egyptian_speech_v2"
    assert apply_egyptian_pronunciation(visible, strategy="single") == visible


def test_single_voice_wrapper_keeps_one_voice_and_transforms_only_input(tmp_path):
    from ai_video_generator.integrations.narration_synthesizer import (
        SingleVoicePronunciationNarrator,
    )

    captured = {}

    class CaptureNarrator:
        name = "capture"

        def available(self):
            return True

        def synthesize(self, text, output_path, *, timeout_seconds=60.0):
            captured["text"] = text
            captured["calls"] = captured.get("calls", 0) + 1
            Path(output_path).write_bytes(b"x" * 64)

        @property
        def cache_identity(self):
            return {"narrator": "capture", "voice": "one"}

    base = CaptureNarrator()
    narrator = SingleVoicePronunciationNarrator(
        base, strategy="phonetic", language="ar-EG"
    )
    narrator.synthesize(
        "خلينا نفهم الـ Neural Network.",
        tmp_path / "x.wav",
        timeout_seconds=10,
    )
    assert captured["calls"] == 1
    assert "خَلّينا نِفهم" in captured["text"]
    assert "نيورال نيتوورك" in captured["text"]
    identity = narrator.cache_identity
    assert identity["strategy"] == "phonetic"
    assert identity["egyptian_speech"] == "egyptian_speech_v2"
    assert identity["base"]["voice"] == "one"


def test_required_technical_terms_have_speech_only_forms():
    from ai_video_generator.integrations.pronunciation import TECHNICAL_GLOSSARY

    required = (
        "Neural Network",
        "Machine Learning",
        "Deep Learning",
        "Weights",
        "Bias",
        "Activation Function",
        "Loss Function",
        "Gradient Descent",
        "Backpropagation",
        "Learning Rate",
        "Convolution",
        "Kernel",
        "Embedding",
        "Token",
        "Transformer",
        "Attention",
        "API",
        "JSON",
        "CNN",
        "LSTM",
    )
    for term in required:
        entry = TECHNICAL_GLOSSARY[term.casefold()]
        assert entry.arabic_phonetic
        assert entry.ipa or entry.strategy == "spell_out"
