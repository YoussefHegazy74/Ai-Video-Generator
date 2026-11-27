"""Speech-only Egyptian pronunciation normalization.

This module never changes the displayed narration or whiteboard text. It only
prepares provider input. Diacritics and Arabic phonetic spellings are explicit,
versioned hypotheses that must be verified through listening; they are not proof
of correct pronunciation.
"""

from __future__ import annotations

import re

from .egyptian_lexicon import (
    EGYPTIAN_LEXICON_VERSION,
    LexiconMode,
    apply_egyptian_lexicon,
)
from .pronunciation import TECHNICAL_GLOSSARY

EGYPTIAN_SPEECH_VERSION = "egyptian_speech_v2"
EGYPTIAN_VOWEL_FORMS_VERSION = "egyptian_vowel_forms_v1"

# Regression case required by the mission. The visible narration stays
# "خلينا نفهم"; this only changes provider input for the phonetic strategy.
EGYPTIAN_VOWEL_FORMS: dict[str, str] = {
    "خلينا نفهم": "خَلّينا نِفهم",
    "خلينا نبدأ": "خَلّينا نِبدأ",
    "هنشوف": "هَنشوف",
    "بنستخدم": "بِنِستخدم",
    "بيحصل": "بيحصل",
    "إزاي": "إزّاي",
    "عشان": "عَشان",
    "مش": "مِش",
}

# Longest first so "Attention Mechanism" wins over "Attention".
_VOWEL_PHRASES = sorted(EGYPTIAN_VOWEL_FORMS.items(), key=lambda item: len(item[0]), reverse=True)
_PHONETIC_ENTRIES = [
    entry
    for entry in TECHNICAL_GLOSSARY.values()
    if entry.arabic_phonetic
]
_PHONETIC_ALIASES: list[tuple[str, str]] = []
for entry in _PHONETIC_ENTRIES:
    _PHONETIC_ALIASES.append((entry.term, entry.arabic_phonetic or entry.term))
    for alias in entry.aliases:
        _PHONETIC_ALIASES.append((alias, entry.arabic_phonetic or entry.term))
_PHONETIC_ALIASES.sort(key=lambda item: len(item[0]), reverse=True)
_PHONETIC_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_])("
    + "|".join(re.escape(term) for term, _ in _PHONETIC_ALIASES)
    + r")(?![A-Za-z0-9_])",
    re.IGNORECASE,
)
_PHONETIC_LOOKUP = {
    term.casefold(): spoken for term, spoken in _PHONETIC_ALIASES
}


def _apply_vowel_forms(text: str) -> str:
    value = text
    for phrase, spoken in _VOWEL_PHRASES:
        value = value.replace(phrase, spoken)
    return value


def apply_egyptian_pronunciation(text: str, strategy: str = "single") -> str:
    """Return speech-only provider input for an Egyptian narration.

    ``single`` keeps the canonical text and a single voice. ``lexicon`` applies
    only reviewed, auto-approved Egyptian pronunciation entries.
    ``lexicon_extended`` also applies suspected entries for A/B evaluation.
    ``phonetic`` applies the older vowel forms and Arabic phonetic spellings
    for technical terms. ``phoneme`` is handled by providers that support SSML
    phonemes; this function leaves the text canonical for that provider.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if strategy in {"single", "phoneme"}:
        return text
    if strategy in {"lexicon", "lexicon_extended"}:
        mode = (
            LexiconMode.SAFE
            if strategy == "lexicon"
            else LexiconMode.EXTENDED
        )
        value = apply_egyptian_lexicon(text, mode=mode).text
        return _apply_vowel_forms(value)
    if strategy != "phonetic":
        raise ValueError(f"unsupported Egyptian pronunciation strategy: {strategy!r}")
    value = _apply_vowel_forms(text)

    def replace_term(match: re.Match[str]) -> str:
        return _PHONETIC_LOOKUP.get(match.group(1).casefold(), match.group(0))

    return _PHONETIC_PATTERN.sub(replace_term, value)


__all__ = [
    "EGYPTIAN_LEXICON_VERSION",
    "EGYPTIAN_SPEECH_VERSION",
    "EGYPTIAN_VOWEL_FORMS",
    "EGYPTIAN_VOWEL_FORMS_VERSION",
    "apply_egyptian_pronunciation",
]
