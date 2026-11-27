"""Content-driven lesson duration estimation.

There is no fixed 30-minute target. The estimate is derived from the submitted
source: its word count, sentence count, section headings, technical density, and
the number of concepts that need definitions, examples, and holds. A user
preference is optional and is only honored inside the content-supported range.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

_SENTENCE_RE = re.compile(r"(?<=[.!?؟])\s+|\n+")
_HEADING_RE = re.compile(
    r"^\s*(?:#{1,6}\s+|\d+(?:\.\d+)*\s+|[A-Z][A-Za-z0-9 ,:/-]{2,80}$)"
)
_TECHNICAL_RE = re.compile(
    r"\b(?:[A-Z]{2,}|[A-Za-z]+[-_][A-Za-z0-9]+|\d+(?:\.\d+)?%?)\b"
)


@dataclass(frozen=True, slots=True)
class DurationEstimate:
    source_words: int
    source_sentences: int
    source_headings: int
    estimated_concepts: int
    complexity_factor: float
    narration_words: int
    narration_seconds: float
    pause_seconds: float
    hold_seconds: float
    intro_outro_seconds: float
    estimated_duration_seconds: float
    minimum_duration_seconds: float
    maximum_duration_seconds: float
    episode_count: int
    recommended_chapter_count: int
    rationale: str

    def to_dict(self) -> dict:
        return {
            "source_words": self.source_words,
            "source_sentences": self.source_sentences,
            "source_headings": self.source_headings,
            "estimated_concepts": self.estimated_concepts,
            "complexity_factor": round(self.complexity_factor, 3),
            "narration_words": self.narration_words,
            "narration_seconds": round(self.narration_seconds, 2),
            "pause_seconds": round(self.pause_seconds, 2),
            "hold_seconds": round(self.hold_seconds, 2),
            "intro_outro_seconds": self.intro_outro_seconds,
            "estimated_duration_seconds": round(
                self.estimated_duration_seconds, 2
            ),
            "minimum_duration_seconds": round(self.minimum_duration_seconds, 2),
            "maximum_duration_seconds": round(self.maximum_duration_seconds, 2),
            "episode_count": self.episode_count,
            "recommended_chapter_count": self.recommended_chapter_count,
            "rationale": self.rationale,
        }


@dataclass(frozen=True, slots=True)
class DurationDecision:
    mode: str
    estimated: DurationEstimate
    preference_seconds: float | None
    target_seconds: float
    adjusted: bool
    reason: str

    def to_dict(self) -> dict:
        return {
            "mode": self.mode,
            "preference_seconds": self.preference_seconds,
            "target_seconds": round(self.target_seconds, 2),
            "adjusted": self.adjusted,
            "reason": self.reason,
            "estimate": self.estimated.to_dict(),
        }


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_RE.split(text) if part.strip()]


def _headings(text: str) -> int:
    return sum(
        1
        for line in text.splitlines()
        if line.strip() and _HEADING_RE.match(line.strip())
    )


def estimate_content_duration(
    text: str,
    *,
    page_count: int | None = None,
    language: str = "en",
    level: str = "beginner",
) -> DurationEstimate:
    normalized = " ".join((text or "").split())
    words = re.findall(r"[^\W_]+", normalized, re.UNICODE)
    source_words = len(words)
    if source_words == 0:
        raise ValueError("source text is empty; duration cannot be estimated")
    sentences = _sentences(text or "")
    source_sentences = max(1, len(sentences))
    headings = _headings(text or "")
    if page_count and headings == 0:
        headings = max(1, int(page_count))
    estimated_concepts = int(
        round(headings * 0.8 + source_words / 110.0)
    )
    estimated_concepts = max(3, min(60, estimated_concepts))
    technical = len(_TECHNICAL_RE.findall(normalized))
    technical_ratio = technical / max(1, source_words)
    average_sentence_words = source_words / source_sentences
    complexity = 1.0 + min(
        0.35,
        technical_ratio * 1.8 + max(0.0, average_sentence_words - 18.0) / 120.0,
    )
    level_factor = {"beginner": 1.08, "intermediate": 1.0, "advanced": 0.95}.get(
        level, 1.0
    )
    # The generated narration defines and connects concepts; it is not a
    # verbatim read of the PDF. The factor is deliberately modest and bounded.
    narration_words = int(
        round(source_words * 1.05 + estimated_concepts * 18)
    )
    speaking_rate = 2.40 / complexity
    narration_seconds = narration_words / speaking_rate * level_factor
    pause_seconds = source_sentences * 0.22
    hold_seconds = estimated_concepts * 3.0
    intro_outro_seconds = 6.0
    total = (
        narration_seconds
        + pause_seconds
        + hold_seconds
        + intro_outro_seconds
    )
    episode_count = max(1, math.ceil(total / 1800.0))
    recommended_chapters = max(1, math.ceil(total / 300.0))
    rationale = (
        f"{source_words} source words, {source_sentences} sentences, "
        f"{headings} headings → {estimated_concepts} concepts; "
        f"complexity {complexity:.2f}; narration {narration_words} words at "
        f"{speaking_rate:.2f} words/s."
    )
    return DurationEstimate(
        source_words=source_words,
        source_sentences=source_sentences,
        source_headings=headings,
        estimated_concepts=estimated_concepts,
        complexity_factor=complexity,
        narration_words=narration_words,
        narration_seconds=narration_seconds,
        pause_seconds=pause_seconds,
        hold_seconds=hold_seconds,
        intro_outro_seconds=intro_outro_seconds,
        estimated_duration_seconds=total,
        minimum_duration_seconds=max(15.0, total * 0.82),
        maximum_duration_seconds=total * 1.22,
        episode_count=episode_count,
        recommended_chapter_count=recommended_chapters,
        rationale=rationale,
    )


def decide_duration(
    estimate: DurationEstimate,
    preference_seconds: float | None,
    *,
    tolerance_ratio: float = 0.22,
) -> DurationDecision:
    """Honor a preference only when it does not truncate or pad the content."""
    if preference_seconds is None or preference_seconds <= 0:
        return DurationDecision(
            mode="auto",
            estimated=estimate,
            preference_seconds=None,
            target_seconds=estimate.estimated_duration_seconds,
            adjusted=False,
            reason="Automatic content-driven duration.",
        )
    low = estimate.minimum_duration_seconds * (1.0 - tolerance_ratio)
    high = estimate.maximum_duration_seconds * (1.0 + tolerance_ratio)
    if low <= preference_seconds <= high:
        return DurationDecision(
            mode="preference",
            estimated=estimate,
            preference_seconds=preference_seconds,
            target_seconds=preference_seconds,
            adjusted=False,
            reason="Preference is inside the content-supported duration range.",
        )
    direction = "shorter" if preference_seconds < low else "longer"
    reason = (
        f"Preference was {direction} than the content-supported range; using the "
        "content-driven estimate instead of truncating or padding."
    )
    return DurationDecision(
        mode="preference",
        estimated=estimate,
        preference_seconds=preference_seconds,
        target_seconds=estimate.estimated_duration_seconds,
        adjusted=True,
        reason=reason,
    )


__all__ = [
    "DurationDecision",
    "DurationEstimate",
    "decide_duration",
    "estimate_content_duration",
]
