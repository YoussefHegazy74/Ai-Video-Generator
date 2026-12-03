"""Language detection and localized fallback messages for chat."""

from __future__ import annotations

import re

_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
_EGYPTIAN_MARKERS = re.compile(
    r"(?:إيه|ايه|إزاي|ازاي|ليه|عشان|ده|دي|دول|بتاع|بتاعة|خلينا|مش|كده|أوي|اوي|بص|يعني|فين|امتى|إمتى|كام)"
)
_MSA_MARKERS = re.compile(
    r"(?:ما هو|ما هي|لماذا|كيف يمكن|هل |التي|الذي|يُعد|يعد|يمكننا|سوف|إن |أن |بشكل عام)"
)


def detect_language(text: str) -> str:
    """Return en, ar, or ar-EG for response routing.

    This is deterministic routing, not a claim of perfect dialect detection.
    Egyptian markers produce ar-EG; clear MSA markers produce ar; otherwise
    Arabic defaults to ar-EG because that is the product's Arabic voice/style.
    """
    if not _ARABIC_RE.search(text or ""):
        return "en"
    if _EGYPTIAN_MARKERS.search(text or ""):
        return "ar-EG"
    if _MSA_MARKERS.search(text or ""):
        return "ar"
    # The product's Arabic educational default is Egyptian Arabic. Formal
    # Arabic is selected only when the question contains clear MSA markers.
    return "ar-EG"


def normalize_language(value: str | None, question: str) -> str:
    if value:
        normalized = value.strip().lower().replace("_", "-")
        if normalized in {"en", "english"}:
            return "en"
        if normalized in {"ar-eg", "ar-egy", "egyptian", "egyptian-arabic"}:
            return "ar-EG"
        if normalized in {"ar", "arabic", "ar-sa", "ar-eg"}:
            return "ar-EG" if normalized == "ar-eg" else "ar"
    return detect_language(question)


def unsupported_message(language: str) -> str:
    if language.startswith("ar"):
        return (
            "مش لاقي معلومات كفاية في المستند اللي اترفع للإجابة على السؤال ده. "
            "جرّب تسأل عن مفهوم أو صفحة أو قسم موجود في المستند، أو وضّح السؤال أكتر."
        )
    return (
        "I could not find enough information in the uploaded document to answer "
        "that. Try asking about a concept, section, or page covered by the document."
    )


def language_label(language: str) -> str:
    if language == "ar-EG":
        return "natural Egyptian Arabic"
    if language == "ar":
        return "clear Arabic"
    return "English"


__all__ = [
    "detect_language",
    "language_label",
    "normalize_language",
    "unsupported_message",
]
