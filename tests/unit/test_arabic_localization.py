"""Arabic localization and mixed-language narration tests."""

from __future__ import annotations

from ai_video_generator.localization.glossary import (
    ARABIC_VOICE,
    ENGLISH_TECH_VOICE,
    spoken_english_text,
    terms_in_text,
)
from ai_video_generator.localization.tts_helpers import (
    contains_arabic,
    split_mixed_spans,
    split_sentences,
)
from ai_video_generator.prompts import (
    ARABIC_LOCALIZATION_POLICY,
    ARABIC_TYPOGRAPHY_POLICY,
    prompt_with_policy,
)


def test_split_mixed_spans_routes_technical_terms_to_english() -> None:
    text = "خلينا نفهم الـ Neural Network، وبعدها الـ RAG والـ CNN."
    spans = split_mixed_spans(text)
    languages = [span.language for span in spans]
    assert languages == ["ar", "en", "ar", "en", "ar", "en"]
    assert spans[1].text == "Neural Network"
    assert spans[3].text == "RAG"
    assert spans[5].text == "CNN."


def test_split_mixed_spans_keeps_formula_together() -> None:
    spans = split_mixed_spans("المعادلة y = Wx + b، والـ Loss Function.")
    english = [span.text for span in spans if span.language == "en"]
    assert "y = Wx + b" in english
    assert "Loss Function." in english


def test_split_mixed_spans_handles_slash_notation() -> None:
    spans = split_mixed_spans("بنستخدم Q/K/V في الـ Attention.")
    assert any(span.language == "en" and "Q/K/V" in span.text for span in spans)


def test_split_mixed_spans_preserves_numeric_ranges() -> None:
    spans = split_mixed_spans("القيم بين 0 و1، والـ Tanh بين −1 و1.")
    english = [span.text for span in spans if span.language == "en"]
    assert any("0" in text for text in english)
    assert any("1" in text for text in english)


def test_split_sentences_handles_arabic_question_mark_and_decimal() -> None:
    sentences = split_sentences(
        "يعني إيه الـ Embedding؟ الـ Learning Rate 0.001 مهمة. بعد كده نكمل."
    )
    assert len(sentences) == 3
    assert sentences[0].endswith("؟")
    assert "0.001" in sentences[1]


def test_glossary_whole_token_detection_avoids_false_gan() -> None:
    assert not terms_in_text("neurons are organized into layers")
    assert set(entry.term for entry in terms_in_text("GAN and CNN")) == {
        "GAN",
        "CNN",
    }


def test_spoken_english_text_spells_acronyms_and_keeps_model_names() -> None:
    spoken = spoken_english_text("RAG uses CNN, LSTM, Adam, and AdamW")
    assert "R A G" in spoken
    assert "C N N" in spoken
    assert "L S T M" in spoken
    assert "Adam" in spoken
    assert "Adam W" in spoken


def test_spoken_english_text_handles_plural_acronyms() -> None:
    spoken = spoken_english_text("CNNs and GANs")
    assert "C N Ns" in spoken
    assert "G A Ns" in spoken


def test_voice_pair_is_bilingual() -> None:
    assert ARABIC_VOICE.startswith("ar-EG-")
    assert ENGLISH_TECH_VOICE.startswith("en-US-")
    assert ARABIC_VOICE != ENGLISH_TECH_VOICE


def test_contains_arabic() -> None:
    assert contains_arabic("خلينا")
    assert not contains_arabic("Neural Network")


def test_arabic_policies_can_be_composed_without_changing_english() -> None:
    prompt = prompt_with_policy(
        "Base system prompt.",
        ARABIC_LOCALIZATION_POLICY,
        ARABIC_TYPOGRAPHY_POLICY,
    )
    assert "Base system prompt." in prompt
    assert "EGYPTIAN ARABIC" in prompt
    assert "ARABIC TYPOGRAPHY" in prompt
    assert "right-to-left" in prompt
