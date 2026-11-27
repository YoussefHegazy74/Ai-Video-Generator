"""Provider-independent, versioned narration pace policy.

This module answers one question only: how much slower than the provider's
baseline should the voice speak? It never edits narration text, never selects a
voice, never changes pitch or volume, and never time-stretches rendered audio.

Factor convention
-----------------
``factor`` is a **speech-rate multiplier**, not a duration multiplier:

* ``1.00`` keeps the provider's configured baseline;
* ``0.95`` means 95% of baseline speed, i.e. 5% slower;
* audio duration is proportional to ``1 / factor``, so 0.95 grows duration by
  about 5.26% for the same words.

Provider mappings
-----------------
====================================  =========================================
Provider                              Native control
====================================  =========================================
``edge_tts``                          ``rate`` percentage, e.g. ``"-5%"``
``kokoro``                            ``speed`` float, e.g. ``0.95``
``piper``                             ``length_scale = 1 / factor``
``azure_speech``                      SSML ``<prosody rate="-5%">``
anything else                         strategy ``"unsupported"``, no effect
====================================  =========================================

Edge TTS (and Azure SSML) ``rate`` is a **speech-rate percentage**, not a
duration percentage. ``"-5%"`` slows speech by 5%; it does not lengthen audio
by exactly 5%. The duration change is ``1 / 0.95 - 1`` ≈ 5.26%.

Piper's ``length_scale`` is the inverse convention: it is a duration
multiplier, so ``length_scale = 1 / 0.95`` ≈ 1.052632.

Providers without a native rate control return an unsupported mapping with no
effective value. Callers must not emulate pacing by time-stretching audio with
FFmpeg (``atempo``/``rubberband``) because that changes timbre and can break
lip-sync assumptions.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Final, Mapping
from xml.sax.saxutils import escape

from ai_video_generator.core.languages import normalize_language

NARRATION_PACE_VERSION: Final[str] = "narration_pace_v1"
DEFAULT_PACE_FACTOR: Final[float] = 0.95
MIN_PACE_FACTOR: Final[float] = 0.80
MAX_PACE_FACTOR: Final[float] = 1.20

PACE_STRATEGY_EDGE_RATE: Final[str] = "edge_rate_percent"
PACE_STRATEGY_KOKORO_SPEED: Final[str] = "kokoro_speed"
PACE_STRATEGY_PIPER_LENGTH_SCALE: Final[str] = "piper_length_scale"
PACE_STRATEGY_AZURE_PROSODY: Final[str] = "azure_ssml_prosody"
PACE_STRATEGY_UNSUPPORTED: Final[str] = "unsupported"

_EDGE_NOTE = (
    "Edge TTS rate is a speech-rate percentage, not a duration percentage; "
    "duration scales as 1/factor (about +5.26% at 0.95)."
)
_KOKORO_NOTE = (
    "Kokoro receives the factor directly as its native speed float; voice "
    "identity and pitch are unchanged."
)
_PIPER_NOTE = (
    "Piper length_scale is a duration multiplier: 1/factor gives 1.052632 at "
    "0.95; speaker identity and pitch are unchanged."
)
_AZURE_NOTE = (
    "Azure SSML prosody rate is a relative speech-rate percentage; wrap only "
    "the voice body and keep voice, pitch, and volume unchanged."
)

_PROVIDER_ALIASES: Final[Mapping[str, str]] = MappingProxyType(
    {
        "edge": "edge_tts",
        "edge_tts": "edge_tts",
        "edgetts": "edge_tts",
        "kokoro": "kokoro",
        "kokoro_onnx": "kokoro",
        "piper": "piper",
        "piper_tts": "piper",
        "azure": "azure_speech",
        "azure_speech": "azure_speech",
        "azure_tts": "azure_speech",
    }
)


def _validate_factor(value: float, *, name: str = "factor") -> float:
    """Return a validated speech-rate factor inside the allowed bounds."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number")
    factor = float(value)
    if not math.isfinite(factor):
        raise ValueError(f"{name} must be finite")
    if not MIN_PACE_FACTOR <= factor <= MAX_PACE_FACTOR:
        raise ValueError(
            f"{name} must be between {MIN_PACE_FACTOR:.2f} and "
            f"{MAX_PACE_FACTOR:.2f}, got {factor:.4f}"
        )
    return factor


def _normalize_language_factors(
    overrides: Mapping[str, float],
) -> dict[str, float]:
    if not isinstance(overrides, Mapping):
        raise TypeError("language_factors must be a mapping")
    normalized: dict[str, float] = {}
    for raw_language, raw_factor in overrides.items():
        if not isinstance(raw_language, str):
            raise TypeError("language override keys must be strings")
        language = normalize_language(raw_language)
        if language in normalized:
            raise ValueError(
                f"duplicate language override for {language!r}; use one "
                "spelling of the language code"
            )
        normalized[language] = _validate_factor(
            raw_factor, name=f"language_factors[{raw_language!r}]"
        )
    return normalized


def _canonical_provider(value: str) -> str:
    if not isinstance(value, str):
        raise TypeError("provider must be a string")
    key = value.strip().casefold().replace("-", "_").replace(" ", "_")
    if not key:
        raise ValueError("provider must be a non-empty string")
    return _PROVIDER_ALIASES.get(key, key)


def _rate_percent(factor: float) -> str:
    """Format a speech-rate percentage, rounded to whole percent.

    Edge TTS and Azure both accept values such as ``"-5%"``. Whole-percent
    rounding keeps the provider input unambiguous; the exact factor is still
    recorded separately in cache identity so near-identical values cannot
    collide in the audio cache.
    """
    factor = _validate_factor(factor)
    delta = round((factor - 1.0) * 100.0, 6)
    magnitude = int(math.floor(abs(delta) + 0.5))
    sign = "+" if delta >= 0 or magnitude == 0 else "-"
    return f"{sign}{magnitude}%"


def edge_rate_percent(factor: float) -> str:
    """Return the Edge TTS ``rate`` string for a speech-rate factor.

    Edge's percentage is a speech-rate percentage: 0.95 -> ``"-5%"`` (5%
    slower speech), and duration grows about 5.26%, not 5%.
    """
    return _rate_percent(factor)


def kokoro_speed(factor: float) -> float:
    """Return the native Kokoro ``speed`` value for a speech-rate factor."""
    return round(_validate_factor(factor), 6)


def piper_length_scale(factor: float) -> float:
    """Return Piper's duration multiplier: ``1 / factor``.

    At the default 0.95 this is 1.052632, the value Piper needs to speak 5%
    slower.
    """
    return round(1.0 / _validate_factor(factor), 6)


def azure_prosody_rate(factor: float) -> str:
    """Return the Azure SSML ``prosody rate`` value, e.g. ``"-5%"``."""
    return _rate_percent(factor)


def wrap_azure_prosody(body: str, factor: float = DEFAULT_PACE_FACTOR) -> str:
    """Wrap already-escaped SSML ``body`` in a rate-only ``<prosody>`` element.

    ``body`` may contain trusted provider markup such as ``<voice>``,
    ``<sub>``, ``<phoneme>`` or ``<lang>``; it is inserted verbatim, so plain
    narration must be escaped first (or use
    :func:`wrap_azure_prosody_text`). Only ``rate`` is added: voice, pitch, and
    volume are untouched. The outer ``<speak>`` element is the caller's job.
    """
    if not isinstance(body, str):
        raise TypeError("body must be a string")
    if not body.strip():
        raise ValueError("body must be a non-empty SSML fragment")
    return f'<prosody rate="{azure_prosody_rate(factor)}">{body}</prosody>'


def wrap_azure_prosody_text(
    text: str, factor: float = DEFAULT_PACE_FACTOR
) -> str:
    """Escape plain narration text and wrap it in a rate-only ``<prosody>``.

    Arabic text is preserved byte-for-byte apart from XML escaping of ``&``,
    ``<``, and ``>``; no diacritics, pronunciation substitutions, or other text
    normalization are applied.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    return wrap_azure_prosody(escape(text), factor)


@dataclass(frozen=True, slots=True)
class NarrationPaceMapping:
    """Resolved provider-native pace control for one provider and language."""

    provider: str
    language: str
    factor: float
    strategy: str
    effective_value: float | str | None
    supported: bool
    version: str
    notes: str = ""

    @property
    def effective(self) -> float | str | None:
        """Alias for the provider-native effective value."""
        return self.effective_value

    @property
    def value(self) -> float | str | None:
        """Alias for the provider-native effective value."""
        return self.effective_value

    def cache_identity(self) -> dict[str, Any]:
        """Return a JSON-safe identity for narration cache keys.

        The exact factor is included even when a provider rounds the effective
        value, so changing the requested pace always invalidates cached audio.
        """
        return {
            "version": self.version,
            "factor": self.factor,
            "language": self.language,
            "provider": self.provider,
            "strategy": self.strategy,
            "supported": self.supported,
            "effective": self.effective_value,
        }


@dataclass(frozen=True, slots=True)
class NarrationPacePolicy:
    """Immutable, versioned narration pace policy.

    ``factor`` applies to every supported language unless that language has an
    explicit override in ``language_factors``. Overrides are independent:
    changing Egyptian Arabic never changes English, and vice versa.
    """

    factor: float = DEFAULT_PACE_FACTOR
    language_factors: Mapping[str, float] = field(default_factory=dict)
    version: str = NARRATION_PACE_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "factor", _validate_factor(self.factor))
        if not isinstance(self.version, str) or not self.version.strip():
            raise ValueError("version must be a non-empty string")
        object.__setattr__(self, "version", self.version.strip())
        object.__setattr__(
            self,
            "language_factors",
            MappingProxyType(_normalize_language_factors(self.language_factors)),
        )

    @classmethod
    def for_languages(
        cls,
        *,
        default_factor: float = DEFAULT_PACE_FACTOR,
        ar_eg_factor: float | None = None,
        en_factor: float | None = None,
        version: str = NARRATION_PACE_VERSION,
    ) -> "NarrationPacePolicy":
        """Build a policy with optional explicit per-language overrides."""
        overrides: dict[str, float] = {}
        if ar_eg_factor is not None:
            overrides["ar-EG"] = ar_eg_factor
        if en_factor is not None:
            overrides["en"] = en_factor
        return cls(
            factor=default_factor,
            language_factors=overrides,
            version=version,
        )

    def factor_for(self, language: str) -> float:
        """Return the effective speech-rate factor for a language."""
        return self.language_factors.get(
            normalize_language(language), self.factor
        )

    def with_language_factor(
        self, language: str, factor: float
    ) -> "NarrationPacePolicy":
        """Return a new policy with one language override changed.

        The original policy is never mutated, so a shared default policy is
        safe.
        """
        canonical = normalize_language(language)
        updated = dict(self.language_factors)
        updated[canonical] = _validate_factor(
            factor, name=f"language_factors[{canonical!r}]"
        )
        return NarrationPacePolicy(
            factor=self.factor,
            language_factors=updated,
            version=self.version,
        )

    def resolve(self, provider: str, language: str) -> NarrationPaceMapping:
        """Resolve this policy to a provider-native pace mapping."""
        return resolve_pace(provider, language, policy=self)

    def cache_identity(self, provider: str, language: str) -> dict[str, Any]:
        """Return the cache identity for one provider/language pair."""
        return self.resolve(provider, language).cache_identity()


def resolve_pace(
    provider: str,
    language: str,
    *,
    policy: NarrationPacePolicy | None = None,
) -> NarrationPaceMapping:
    """Map a pace policy to provider-native controls.

    Unknown or unsupported providers return ``strategy="unsupported"``,
    ``supported=False``, and ``effective_value=None``. No audio processing is
    performed or suggested.
    """
    active = policy if policy is not None else DEFAULT_PACE_POLICY
    canonical_provider = _canonical_provider(provider)
    canonical_language = normalize_language(language)
    factor = active.factor_for(canonical_language)
    common = {
        "provider": canonical_provider,
        "language": canonical_language,
        "factor": factor,
        "version": active.version,
    }

    if canonical_provider == "edge_tts":
        return NarrationPaceMapping(
            **common,
            strategy=PACE_STRATEGY_EDGE_RATE,
            effective_value=edge_rate_percent(factor),
            supported=True,
            notes=_EDGE_NOTE,
        )
    if canonical_provider == "kokoro":
        return NarrationPaceMapping(
            **common,
            strategy=PACE_STRATEGY_KOKORO_SPEED,
            effective_value=kokoro_speed(factor),
            supported=True,
            notes=_KOKORO_NOTE,
        )
    if canonical_provider == "piper":
        return NarrationPaceMapping(
            **common,
            strategy=PACE_STRATEGY_PIPER_LENGTH_SCALE,
            effective_value=piper_length_scale(factor),
            supported=True,
            notes=_PIPER_NOTE,
        )
    if canonical_provider == "azure_speech":
        return NarrationPaceMapping(
            **common,
            strategy=PACE_STRATEGY_AZURE_PROSODY,
            effective_value=azure_prosody_rate(factor),
            supported=True,
            notes=_AZURE_NOTE,
        )
    return NarrationPaceMapping(
        **common,
        strategy=PACE_STRATEGY_UNSUPPORTED,
        effective_value=None,
        supported=False,
        notes=(
            f"{canonical_provider!r} has no native pace control in this policy; "
            "return no effective value and do not time-stretch audio with "
            "ffmpeg. If this is a wrapper narrator, resolve its underlying "
            "provider instead."
        ),
    )


DEFAULT_PACE_POLICY: Final[NarrationPacePolicy] = NarrationPacePolicy()

__all__ = [
    "DEFAULT_PACE_FACTOR",
    "DEFAULT_PACE_POLICY",
    "MAX_PACE_FACTOR",
    "MIN_PACE_FACTOR",
    "NARRATION_PACE_VERSION",
    "NarrationPaceMapping",
    "NarrationPacePolicy",
    "PACE_STRATEGY_AZURE_PROSODY",
    "PACE_STRATEGY_EDGE_RATE",
    "PACE_STRATEGY_KOKORO_SPEED",
    "PACE_STRATEGY_PIPER_LENGTH_SCALE",
    "PACE_STRATEGY_UNSUPPORTED",
    "azure_prosody_rate",
    "edge_rate_percent",
    "kokoro_speed",
    "piper_length_scale",
    "resolve_pace",
    "wrap_azure_prosody",
    "wrap_azure_prosody_text",
]
