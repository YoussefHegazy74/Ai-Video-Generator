"""Supported narration/teaching languages and direction helpers."""

from __future__ import annotations

SUPPORTED_LANGUAGES = ("en", "ar-EG")
LANGUAGE_LABELS = {"en": "English", "ar-EG": "العربية المصرية"}
# Measured speech rates used to budget narration before synthesis. English
# Kokoro/Piper averages near 2.6 words/s. The selected Gemini Egyptian voice
# `ar-eg-training-8` measured about 2.5 words/s; 2.26 leaves room for sentence
# pauses and keeps long-form chapters near their target duration.
SCRIPT_WORDS_PER_SECOND = {"en": 2.6, "ar-EG": 2.26}
_LANGUAGE_ALIASES = {
    "en": "en",
    "en-us": "en",
    "english": "en",
    "ar": "ar-EG",
    "ar-eg": "ar-EG",
    "ar_eg": "ar-EG",
    "arabic": "ar-EG",
    "العربية": "ar-EG",
    "العربية المصرية": "ar-EG",
}


class UnsupportedLanguageError(ValueError):
    """Raised when a job requests a language outside the supported set."""


def normalize_language(value: str) -> str:
    """Return the canonical language code.

    ``ar`` is accepted only as a legacy alias for ``ar-EG`` so old manifests
    remain readable; new jobs should write ``ar-EG`` explicitly.
    """
    if not isinstance(value, str) or not value.strip():
        raise UnsupportedLanguageError("language is required")
    canonical = _LANGUAGE_ALIASES.get(value.strip().casefold())
    if canonical is None:
        raise UnsupportedLanguageError(
            f"unsupported language {value!r}; use 'en' or 'ar-EG'"
        )
    return canonical


def language_label(value: str) -> str:
    return LANGUAGE_LABELS[normalize_language(value)]


def is_rtl(value: str) -> bool:
    return normalize_language(value) == "ar-EG"


def script_words_per_second(value: str) -> float:
    """Return the planning speech rate for a supported language."""
    return SCRIPT_WORDS_PER_SECOND[normalize_language(value)]


def language_guidance(value: str) -> str:
    if normalize_language(value) == "ar-EG":
        return (
            "Write every title, description, objective, scene topic, and "
            "narration in natural Egyptian Arabic (ar-EG). Use professional "
            "educational Egyptian dialect, not Modern Standard Arabic, except "
            "for necessary technical terms. Keep equations, symbols, variable "
            "names, code, and standard notation unchanged and in their correct "
            "direction. Explain English technical terms in Arabic when useful. "
            "Do not translate word-for-word from English."
        )
    return (
        "Write in natural, fluent, professional educational English. Explain "
        "technical terms at the learner's level, use clear transitions, and "
        "avoid robotic textbook phrasing or unnecessary verbosity."
    )


__all__ = [
    "LANGUAGE_LABELS",
    "SUPPORTED_LANGUAGES",
    "UnsupportedLanguageError",
    "is_rtl",
    "language_guidance",
    "language_label",
    "normalize_language",
    "script_words_per_second",
    "SCRIPT_WORDS_PER_SECOND",
]
