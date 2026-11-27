"""Continuous-lesson timing for approved narration manifests.

The approved V3 concept audio files contain a legacy 3-second silent hold at the
end of every concept. That hold is not narration. This module defines the V5
continuity policy: preserve the spoken passage exactly, replace the appended
hold with a short transition pause, and give the final concept a brief ending.

The helpers are deliberately pure so the timeline, captions, and audit tools can
share the same numbers.
"""

from __future__ import annotations

from typing import Iterable

TRANSITION_PAUSE_SECONDS = 1.50
FINAL_HOLD_SECONDS = 1.05
MIN_TRANSITION_PAUSE_SECONDS = 0.25
MAX_TRANSITION_PAUSE_SECONDS = 2.00


def continuity_hold_seconds(index: int, count: int) -> float:
    """Return the V5 hold after concept ``index`` of ``count`` concepts."""
    if count <= 0:
        raise ValueError("count must be positive")
    if index < 0 or index >= count:
        raise ValueError("index must be inside count")
    return FINAL_HOLD_SECONDS if index == count - 1 else TRANSITION_PAUSE_SECONDS


def continuity_concepts(
    concepts: Iterable[dict],
    *,
    transition_seconds: float = TRANSITION_PAUSE_SECONDS,
    final_hold_seconds: float = FINAL_HOLD_SECONDS,
) -> list[dict]:
    """Return concept copies with V5 event/hold timing.

    ``speech_seconds`` is preserved exactly. ``event_seconds`` becomes
    ``speech_seconds + hold``. The source audio path is untouched; callers that
    concatenate audio must trim the legacy appended hold from the WAV.
    """
    if transition_seconds < MIN_TRANSITION_PAUSE_SECONDS:
        raise ValueError("transition_seconds is too short")
    if transition_seconds > MAX_TRANSITION_PAUSE_SECONDS:
        raise ValueError("transition_seconds is too long")
    if final_hold_seconds < MIN_TRANSITION_PAUSE_SECONDS:
        raise ValueError("final_hold_seconds is too short")
    if final_hold_seconds > MAX_TRANSITION_PAUSE_SECONDS:
        raise ValueError("final_hold_seconds is too long")

    items = list(concepts)
    result: list[dict] = []
    for index, concept in enumerate(items):
        speech_seconds = float(concept["speech_seconds"])
        hold = (
            float(final_hold_seconds)
            if index == len(items) - 1
            else float(transition_seconds)
        )
        copied = dict(concept)
        copied["hold_seconds"] = round(hold, 4)
        copied["event_seconds"] = round(speech_seconds + hold, 4)
        result.append(copied)
    return result


def continuity_total_seconds(concepts: Iterable[dict]) -> float:
    return round(sum(float(concept["event_seconds"]) for concept in concepts), 3)


__all__ = [
    "FINAL_HOLD_SECONDS",
    "MAX_TRANSITION_PAUSE_SECONDS",
    "MIN_TRANSITION_PAUSE_SECONDS",
    "TRANSITION_PAUSE_SECONDS",
    "continuity_concepts",
    "continuity_hold_seconds",
    "continuity_total_seconds",
]
