"""Deterministic narration pacing calibration.

Responsibility: replace a script's LLM-estimated segment durations with a
deterministic estimate based on measured local flite timing.
Workflow: after the Script Agent returns a validated ``SceneScript`` and before
whiteboard/visual planning and scene packaging.
Inputs: a validated ``SceneScript`` and an optional explicit words-per-second
override.
Outputs: a new ``SceneScript`` with calibrated segment durations; text, IDs, and
key-point references are unchanged.
Interacts with: ``LessonPlanningPipeline``, the planning timeline, and runtime
duration validation.

The default estimator is a small linear model refitted on 13 measured flite
narrations from the v10-v14 baseline and the OpenCode Go runs. It uses syllable
count, punctuation, and numeric-token count because flite slows down at sentence
boundaries, commas, colons, and spoken numbers. An explicit ``words_per_second``
value still selects the original flat word-count estimate, so callers that
pinned a speech rate keep that behaviour. These values remain planning
estimates; measured audio is the source of truth in validation.
"""

from __future__ import annotations

import math
import re
from dataclasses import replace

from ...models.scene import NarrationSegment, SceneScript

DEFAULT_WORDS_PER_SECOND = 2.8
MIN_SEGMENT_SECONDS = 0.5
MAX_SEGMENT_SECONDS = 600.0

DURATION_MODEL_ID = "flite_calibrated_v2"
DURATION_MODEL_COEFFICIENTS = {
    "syllables": 0.168749,
    "sentences": 0.748923,
    "commas": 0.523035,
    "colons": 0.513901,
    "numeric_tokens": 0.170493,
    "intercept": -0.833218,
}
KOKORO_DURATION_MODEL_ID = "kokoro_calibrated_v1"
KOKORO_DURATION_MODEL_COEFFICIENTS = {
    "syllables": 0.17981574415207752,
    "sentences": 0.6136730807497702,
    "commas": 0.3631243642587351,
    "colons": 0.0,
    "numeric_tokens": 0.0,
    "intercept": 0.5237937145543791,
}
PIPER_DURATION_MODEL_ID = "piper_calibrated_v1"
# Piper's high-quality voice is close to Kokoro's measured pace; the offline
# fallback keeps the same profile until a dedicated Piper sample is fitted.
PIPER_DURATION_MODEL_COEFFICIENTS = dict(KOKORO_DURATION_MODEL_COEFFICIENTS)

_EXPANDED_TOKEN = re.compile(r"[A-Za-z]+|\d+(?:\.\d+)?")
_SYLLABLE_GROUP = re.compile(r"[aeiouy]+")
_SENTENCE_END = re.compile(r"[.!?]")
_NUMERIC_TOKEN = re.compile(r"\d+(?:\.\d+)?")


class PacingError(ValueError):
    """Raised when pacing calibration input is invalid."""


def word_count(text: str) -> int:
    """Count whitespace-separated words without normalizing authored text."""
    return len([word for word in text.split() if word.strip()])


def _validate_rate(words_per_second: float) -> float:
    if (
        isinstance(words_per_second, bool)
        or not isinstance(words_per_second, (int, float))
        or not math.isfinite(float(words_per_second))
        or float(words_per_second) <= 0
    ):
        raise PacingError("words_per_second must be a positive finite number")
    return float(words_per_second)


def count_syllables(text: str) -> int:
    """Count syllable groups using the same expansion as the fitted model."""
    total = 0
    for token in _EXPANDED_TOKEN.findall(text or ""):
        if token.isdigit():
            total += max(1, len(token))
        else:
            total += max(1, len(_SYLLABLE_GROUP.findall(token.casefold())))
    return total


def resolve_pacing_profile(
    narrator: str,
    *,
    kokoro_available: bool = False,
    piper_available: bool = False,
) -> str:
    """Return the measured voice profile for a configured narrator."""
    if narrator == "kokoro":
        return "kokoro"
    if narrator == "piper":
        return "piper"
    if narrator == "auto":
        if kokoro_available:
            return "kokoro"
        if piper_available:
            return "piper"
    return "flite"


def _profile_model(profile: str) -> tuple[str, dict[str, float]]:
    if profile == "kokoro":
        return KOKORO_DURATION_MODEL_ID, KOKORO_DURATION_MODEL_COEFFICIENTS
    if profile == "piper":
        return PIPER_DURATION_MODEL_ID, PIPER_DURATION_MODEL_COEFFICIENTS
    return DURATION_MODEL_ID, DURATION_MODEL_COEFFICIENTS


def estimate_narration_seconds(
    text: str,
    *,
    words_per_second: float | None = None,
    profile: str = "flite",
) -> float:
    """Estimate narration duration for one narration string.

    ``words_per_second`` keeps the legacy flat estimate for callers that
    explicitly configured a rate. ``None`` selects the calibrated model for the
    configured voice profile.
    """
    if not isinstance(text, str):
        raise PacingError("text must be a string")
    if words_per_second is not None:
        rate = _validate_rate(words_per_second)
        return word_count(text) / rate
    if re.search(r"[\u0600-\u06FF]", text):
        # The syllable model is trained on English flite/Kokoro speech. Arabic
        # words have no Latin syllables; use the measured Edge Salma pace until
        # a dedicated Arabic model is fitted.
        return word_count(text) / 1.65
    _, coefficients = _profile_model(profile)
    estimate = (
        coefficients["syllables"] * count_syllables(text)
        + coefficients["sentences"] * len(_SENTENCE_END.findall(text))
        + coefficients["commas"] * text.count(",")
        + coefficients["colons"] * (text.count(":") + text.count(";"))
        + coefficients["numeric_tokens"] * len(_NUMERIC_TOKEN.findall(text))
        + coefficients["intercept"]
    )
    return max(0.0, estimate)


def calibrate_script_durations(
    script: SceneScript,
    *,
    words_per_second: float | None = None,
    profile: str = "flite",
) -> SceneScript:
    """Return a copy with segment durations derived from narration content.

    The local TTS voice is the target of this calibration. The returned values
    are still estimates and are never written into measured media metadata.
    """
    if not isinstance(script, SceneScript):
        raise PacingError("script must be a SceneScript")
    if words_per_second is not None:
        _validate_rate(words_per_second)
    texts = [segment.text for segment in script.segments]
    if not texts:
        return script
    if words_per_second is not None:
        durations = [
            estimate_narration_seconds(text, words_per_second=words_per_second)
            for text in texts
        ]
    else:
        # Estimate once for the whole scene, then distribute that measured-style
        # total across segments. Per-segment estimates would add the model
        # intercept and sentence pauses once per segment and overpredict.
        total = estimate_narration_seconds(" ".join(texts), profile=profile)
        raw = [
            estimate_narration_seconds(text, profile=profile)
            for text in texts
        ]
        raw_total = sum(raw)
        if raw_total <= 0:
            durations = [total / len(texts) for text in texts]
        else:
            durations = [total * value / raw_total for value in raw]
    durations = [
        min(MAX_SEGMENT_SECONDS, max(MIN_SEGMENT_SECONDS, round(value, 3)))
        for value in durations
    ]
    if len(durations) > 1:
        target = (
            sum(durations)
            if words_per_second is not None
            else estimate_narration_seconds(" ".join(texts), profile=profile)
        )
        drift = target - sum(durations)
        if abs(drift) > 1e-6:
            index = max(range(len(durations)), key=lambda item: durations[item])
            durations[index] = round(
                min(
                    MAX_SEGMENT_SECONDS,
                    max(MIN_SEGMENT_SECONDS, durations[index] + drift),
                ),
                3,
            )
    segments = [
        replace(segment, estimated_duration_seconds=duration)
        for segment, duration in zip(script.segments, durations)
    ]
    return replace(script, segments=tuple(segments))


def calibrate_script_to_measured(
    script: SceneScript,
    measured_seconds: float,
) -> SceneScript:
    """Set segment durations to a measured narration duration.

    The total is distributed by word count. This is used when a local TTS
    preflight has measured the real audio, so the runtime target matches the
    audio instead of a statistical estimate.
    """
    if not isinstance(script, SceneScript):
        raise PacingError("script must be a SceneScript")
    if (
        isinstance(measured_seconds, bool)
        or not isinstance(measured_seconds, (int, float))
        or not math.isfinite(float(measured_seconds))
        or float(measured_seconds) <= 0
    ):
        raise PacingError("measured_seconds must be a positive finite number")
    total = float(measured_seconds)
    weights = [max(1, word_count(segment.text)) for segment in script.segments]
    weight_total = sum(weights) or len(weights)
    durations = [
        round(max(MIN_SEGMENT_SECONDS, total * weight / weight_total), 3)
        for weight in weights
    ]
    if durations:
        index = max(range(len(durations)), key=lambda item: durations[item])
        durations[index] = round(
            max(MIN_SEGMENT_SECONDS, durations[index] + total - sum(durations)),
            3,
        )
    return replace(
        script,
        segments=tuple(
            replace(segment, estimated_duration_seconds=duration)
            for segment, duration in zip(script.segments, durations)
        ),
    )


def duration_model_metadata(
    *,
    words_per_second: float | None = None,
    profile: str = "flite",
) -> dict[str, object]:
    """Return serializable pacing metadata for planning artifacts."""
    if words_per_second is not None:
        return {
            "model": "flat_words_per_second",
            "words_per_second": _validate_rate(words_per_second),
        }
    model_id, coefficients = _profile_model(profile)
    return {
        "model": model_id,
        "profile": profile,
        "coefficients": dict(coefficients),
    }


def compact_script_to_budget(script: SceneScript, max_words: int) -> SceneScript:
    """Shorten narration deterministically to a word limit.

    The LLM is asked to respect the budget, but a strict failure blocks the
    whole chapter when it misses by a few words. This fallback removes complete
    trailing sentences of elaboration, then drops trailing segments and their
    now-unreferenced key points. It never cuts mid-sentence, because an
    incomplete spoken clause sounds worse than a small duration overage.
    """
    if max_words < 1:
        raise PacingError("max_words must be positive")
    segments = list(script.segments)
    key_points = list(script.key_points)

    def total_words() -> int:
        return sum(len(segment.text.split()) for segment in segments)

    while total_words() > max_words:
        candidates = [
            index
            for index, segment in enumerate(segments)
            if len(_split_sentences(segment.text)) > 1
        ]
        if candidates:
            index = max(
                candidates,
                key=lambda item: len(segments[item].text.split()),
            )
            sentences = _split_sentences(segments[index].text)
            sentences.pop()
            segments[index] = _trim_segment_text(
                segments[index], " ".join(sentences)
            )
            continue
        # No complete trailing sentence remains. Keep the narration grammatical
        # rather than cutting mid-sentence with an ellipsis; accept the overage
        # if the content is already sentence-minimal.
        break

    # Dropping a whole key point is a last resort for a grossly overlong
    # response; ordinary overruns are handled by complete-sentence trimming.
    hard_drop_threshold = int(round(max_words * 1.6))
    while total_words() > hard_drop_threshold and len(segments) > 1:
        segments.pop()
        referenced = {
            point_id
            for segment in segments
            for point_id in segment.key_point_ids
        }
        key_points = [
            point
            for point in key_points
            if point.key_point_id in referenced
        ]

    return replace(
        script,
        segments=tuple(segments),
        key_points=tuple(key_points),
        delivery_notes=script.delivery_notes
        + ("Narration was shortened deterministically to fit the word budget.",),
    )


_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?؟])\s+")


def _split_sentences(text: str) -> list[str]:
    return [part for part in _SENTENCE_BOUNDARY.split(text.strip()) if part]


def _trim_segment_text(segment: NarrationSegment, text: str) -> NarrationSegment:
    """Drop metadata that could now describe removed sentences.

    An explicit speech form must never outlive its canonical sentence: keeping
    it would make the voice say content that no longer belongs to the script.
    Deterministic terminology planning can regenerate the spoken form safely
    from the trimmed canonical text.
    """
    lowered = text.casefold()
    return replace(
        segment,
        text=text,
        speech_text=None,
        visual_text=None,
        pause_hints=tuple(
            hint
            for hint in segment.pause_hints
            if hint.after_text.casefold() in lowered
        ),
        emphasis_hints=tuple(
            hint for hint in segment.emphasis_hints if hint.casefold() in lowered
        ),
        pronunciation_hints=tuple(
            hint
            for hint in segment.pronunciation_hints
            if hint.term.casefold() in lowered
            or (
                bool(hint.spoken)
                and hint.spoken.casefold() in lowered
            )
        ),
    )


__all__ = [
    "DEFAULT_WORDS_PER_SECOND",
    "DURATION_MODEL_COEFFICIENTS",
    "DURATION_MODEL_ID",
    "KOKORO_DURATION_MODEL_COEFFICIENTS",
    "KOKORO_DURATION_MODEL_ID",
    "PIPER_DURATION_MODEL_COEFFICIENTS",
    "PIPER_DURATION_MODEL_ID",
    "MAX_SEGMENT_SECONDS",
    "MIN_SEGMENT_SECONDS",
    "PacingError",
    "calibrate_script_durations",
    "calibrate_script_to_measured",
    "compact_script_to_budget",
    "count_syllables",
    "duration_model_metadata",
    "estimate_narration_seconds",
    "resolve_pacing_profile",
    "word_count",
]
