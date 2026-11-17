"""Deterministic narration pacing calibration.

Responsibility: replace a script's LLM-estimated segment durations with a
word-count estimate based on an explicit local speech rate.
Workflow: after the Script Agent returns a validated ``SceneScript`` and before
whiteboard/visual planning and scene packaging.
Inputs: a validated ``SceneScript`` and words-per-second configuration.
Outputs: a new ``SceneScript`` with calibrated segment durations; text, IDs, and
key-point references are unchanged.
Interacts with: ``LessonPlanningPipeline``, the planning timeline, and runtime
duration validation.

This is still a planning estimate, not measured TTS timing. It uses the known
behaviour of the local flite narrator (roughly 2.7-3.1 words/second) to avoid a
systematic mismatch between LLM estimates and generated audio. Measured audio
remains the source of truth in validation.
"""

from __future__ import annotations

import math
from dataclasses import replace

from ...models.scene import NarrationSegment, SceneScript

DEFAULT_WORDS_PER_SECOND = 2.8
MIN_SEGMENT_SECONDS = 0.5
MAX_SEGMENT_SECONDS = 600.0


class PacingError(ValueError):
    """Raised when pacing calibration input is invalid."""


def word_count(text: str) -> int:
    """Count whitespace-separated words without normalizing authored text."""
    return len([word for word in text.split() if word.strip()])


def calibrate_script_durations(
    script: SceneScript,
    *,
    words_per_second: float = DEFAULT_WORDS_PER_SECOND,
) -> SceneScript:
    """Return a copy with segment durations derived from word counts.

    The local TTS voice is the target of this calibration. The returned values
    are still estimates and are never written into measured media metadata.
    """
    if not isinstance(script, SceneScript):
        raise PacingError("script must be a SceneScript")
    if (
        isinstance(words_per_second, bool)
        or not isinstance(words_per_second, (int, float))
        or not math.isfinite(float(words_per_second))
        or float(words_per_second) <= 0
    ):
        raise PacingError("words_per_second must be a positive finite number")
    rate = float(words_per_second)
    segments: list[NarrationSegment] = []
    for segment in script.segments:
        words = word_count(segment.text)
        duration = max(MIN_SEGMENT_SECONDS, words / rate)
        duration = min(MAX_SEGMENT_SECONDS, round(duration, 3))
        segments.append(
            replace(segment, estimated_duration_seconds=duration)
        )
    return replace(script, segments=tuple(segments))


__all__ = [
    "DEFAULT_WORDS_PER_SECOND",
    "MAX_SEGMENT_SECONDS",
    "MIN_SEGMENT_SECONDS",
    "PacingError",
    "calibrate_script_durations",
    "word_count",
]
