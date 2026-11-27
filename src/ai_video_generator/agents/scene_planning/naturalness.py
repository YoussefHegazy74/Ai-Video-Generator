"""Heuristics for narration that is written to be spoken, not read.

These are warnings, not content gates. They catch common failures that make TTS
sound like a textbook: MSA register in an Egyptian script, repeated sentence
openings, long unbroken sentences, and excessive English switching.
"""

from __future__ import annotations

import re

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?؟])\s+")
_WORD = re.compile(r"[A-Za-z]+|[\u0600-\u06FF]+")

_ARABIC_MSA_MARKERS = (
    "يجب أن",
    "يمكننا",
    "من أجل",
    "بالإضافة إلى",
    "كما نرى",
    "تجدر الإشارة",
    "فيما يتعلق",
    "علاوة على ذلك",
    "ومن الجدير بالذكر",
    "دعونا",
    "نحن بحاجة",
    "في هذا الدرس سوف",
    "سوف نقوم",
    "يتم",
    "يعتبر",
    "من خلال",
    "في هذه الحالة",
    "بشكل عام",
    "من المهم أن",
    # Common MSA words whose Egyptian conversational equivalents are stronger.
    "إذا ",
    "لكن ",
    "أيضًا",
    "أيضا",
    "جدًا",
    "جدا ",
    "الذي ",
    "التي ",
    "هذا ",
    "هذه ",
    "كذلك",
    "بينما",
    "حيث ",
    "ليس ",
    "نحن ",
    "سوف ",
    "هل ",
)
_ENGLISH_ROBOTIC_MARKERS = (
    "in this lesson, we will",
    "it is important to note",
    "as we can see",
    "furthermore",
    "moreover",
    "in conclusion",
    "let us",
)


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_SPLIT.split(text or "") if part.strip()]


def narration_naturalness_issues(
    text: str, language: str = "ar-EG"
) -> list[tuple[str, str]]:
    """Return ``(code, message)`` warnings for spoken-style narration."""
    if not text or not text.strip():
        return []
    issues: list[tuple[str, str]] = []
    lowered = text.casefold()
    sentences = _sentences(text)
    words = _WORD.findall(text)
    word_count = max(1, len(words))

    if language == "ar-EG":
        found = [marker for marker in _ARABIC_MSA_MARKERS if marker in lowered]
        if found:
            issues.append(
                (
                    "script.msa_register",
                    "Egyptian Arabic narration contains formal MSA marker(s): "
                    + ", ".join(found[:4])
                    + ". Rewrite them as natural Egyptian speech.",
                )
            )
        latin = len(re.findall(r"[A-Za-z]+", text))
        if latin / word_count > 0.45:
            issues.append(
                (
                    "script.excessive_english",
                    f"{latin}/{word_count} tokens are English; keep English for "
                    "technical terms, not general explanation.",
                )
            )
        max_words = 38
    else:
        found = [marker for marker in _ENGLISH_ROBOTIC_MARKERS if marker in lowered]
        if found:
            issues.append(
                (
                    "script.robotic_phrasing",
                    "Narration contains textbook filler: " + ", ".join(found[:4]),
                )
            )
        max_words = 45

    long_sentences = [sentence for sentence in sentences if len(sentence.split()) > max_words]
    if long_sentences:
        issues.append(
            (
                "script.long_sentence",
                f"{len(long_sentences)} sentence(s) exceed {max_words} words; "
                "split them at natural spoken pauses.",
            )
        )

    first_words = [
        sentence.split()[0].strip("،,:؛").casefold()
        for sentence in sentences
        if sentence.split()
    ]
    for word in {"خلينا", "بص", "طيب"}:
        if first_words.count(word) >= 2:
            issues.append(
                (
                    "script.repeated_opening",
                    f"{first_words.count(word)} sentences start with "
                    f"'{word}'; vary the transitions.",
                )
            )
            break
    openings = [" ".join(sentence.split()[:2]).casefold() for sentence in sentences]
    for opening in set(openings):
        if opening and openings.count(opening) >= 3:
            issues.append(
                (
                    "script.repeated_opening",
                    f"{openings.count(opening)} sentences start with "
                    f"'{opening}'; vary the transitions.",
                )
            )
            break
    return issues


__all__ = ["narration_naturalness_issues"]
