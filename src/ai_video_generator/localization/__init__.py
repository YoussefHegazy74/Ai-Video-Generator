"""Egyptian Arabic localization, glossary, and mixed-language TTS support."""

from .agent import ArabicLocalizer, LocalizationValidationError, LocalizedSceneData
from .glossary import (
    ARABIC_VOICE,
    ENGLISH_TECH_VOICE,
    GLOSSARY_VERSION,
    GlossaryEntry,
    TECH_GLOSSARY,
    glossary_for_prompt,
    spoken_english_text,
    terms_in_text,
)
from .tts_helpers import MixedSpan, split_mixed_spans, split_sentences

__all__ = [
    "ARABIC_VOICE",
    "ENGLISH_TECH_VOICE",
    "GLOSSARY_VERSION",
    "ArabicLocalizer",
    "GlossaryEntry",
    "LocalizationValidationError",
    "LocalizedSceneData",
    "MixedLanguageTTSService",
    "MixedSpan",
    "MixedTTSError",
    "TECH_GLOSSARY",
    "glossary_for_prompt",
    "spoken_english_text",
    "split_mixed_spans",
    "split_sentences",
    "terms_in_text",
]


def __getattr__(name: str):
    if name in {"MixedLanguageTTSService", "MixedTTSError"}:
        from . import tts

        return getattr(tts, name)
    raise AttributeError(name)
