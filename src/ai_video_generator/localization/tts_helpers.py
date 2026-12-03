"""Language-span and sentence segmentation for mixed Arabic/English narration."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

_ARABIC_RANGES = (
    "\u0600-\u06ff"
    "\u0750-\u077f"
    "\u08a0-\u08ff"
    "\ufb50-\ufdff"
    "\ufe70-\ufeff"
)
_ARABIC_CHAR_RE = re.compile(f"[{_ARABIC_RANGES}]")
_LATIN_CHAR_RE = re.compile(r"[A-Za-z0-9]")
_SENTENCE_BREAK_RE = re.compile(r"(?<=[.!?؟])\s+(?=\S)")
_PUNCT_ONLY_RE = re.compile(r"^[\s\W_]+$", re.UNICODE)
# A technical token may contain Latin letters, digits, and common notation such
# as GPT-4, BERT-base, Q/K/V, 3.5, C++, and L2. Slash and plus runs are handled
# by the neutral-gap attachment below.
_TOKEN_RE = re.compile(
    rf"([{_ARABIC_RANGES}]+)"
    r"|([A-Za-z0-9]+(?:[._/:@'\-][A-Za-z0-9]+)*)"
)


@dataclass(frozen=True, slots=True)
class MixedSpan:
    """One contiguous Arabic or English synthesis span."""

    text: str
    language: str  # "ar" or "en"

    @property
    def is_arabic(self) -> bool:
        return self.language == "ar"

    def to_dict(self) -> dict[str, str]:
        return {"text": self.text, "language": self.language}


def contains_arabic(text: str) -> bool:
    return bool(_ARABIC_CHAR_RE.search(text))


def contains_latin(text: str) -> bool:
    return bool(re.search(r"[A-Za-z]", text))


def split_sentences(text: str) -> list[str]:
    """Split narration into complete spoken sentences without dropping text."""
    normalized = " ".join(unicodedata.normalize("NFC", text).split())
    if not normalized:
        return []
    sentences = [
        part.strip()
        for part in _SENTENCE_BREAK_RE.split(normalized)
        if part.strip()
    ]
    return [sentence for sentence in sentences if not _PUNCT_ONLY_RE.match(sentence)]


def _token_language(token: str) -> str:
    if _ARABIC_CHAR_RE.search(token):
        return "ar"
    if _LATIN_CHAR_RE.search(token):
        return "en"
    return "neutral"


def split_mixed_spans(text: str) -> tuple[MixedSpan, ...]:
    """Return contiguous Arabic/English spans while preserving punctuation.

    Neutral characters (spaces, punctuation, brackets, math symbols) are
    attached to the preceding span, or to the first token when the text starts
    with punctuation. This keeps sentence punctuation with the voice that is
    already speaking and avoids tiny punctuation-only utterances.
    """
    normalized = unicodedata.normalize("NFC", text).strip()
    if not normalized:
        return ()
    tokens: list[tuple[str, str]] = []
    for match in _TOKEN_RE.finditer(normalized):
        token = match.group(0)
        language = _token_language(token)
        if language == "neutral":
            continue
        tokens.append((token, language))
    if not tokens:
        return ()

    spans: list[list[str]] = []
    cursor = 0
    for token, language in tokens:
        start = normalized.find(token, cursor)
        if start < 0:
            start = cursor
        end = start + len(token)
        gap = normalized[cursor:start]
        if not spans:
            spans.append([gap + token, language])
        elif spans[-1][1] == language:
            spans[-1][0] += gap + token
        else:
            spans[-1][0] += gap
            spans.append([token, language])
        cursor = end
    spans[-1][0] += normalized[cursor:]

    result: list[MixedSpan] = []
    for span_text, language in spans:
        clean = " ".join(span_text.split())
        if not clean:
            continue
        if language == "ar" and not contains_arabic(clean):
            continue
        if language == "en" and not re.search(r"[A-Za-z0-9]", clean):
            continue
        result.append(MixedSpan(text=clean, language=language))
    return tuple(result)


__all__ = [
    "MixedSpan",
    "contains_arabic",
    "contains_latin",
    "split_mixed_spans",
    "split_sentences",
]
