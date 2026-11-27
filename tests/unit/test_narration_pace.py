"""Tests for the provider-independent narration pace policy."""

from __future__ import annotations

import inspect
import math
from dataclasses import FrozenInstanceError

import pytest

from ai_video_generator.integrations import narration_pace
from ai_video_generator.integrations.narration_pace import (
    DEFAULT_PACE_FACTOR,
    DEFAULT_PACE_POLICY,
    MAX_PACE_FACTOR,
    MIN_PACE_FACTOR,
    NARRATION_PACE_VERSION,
    PACE_STRATEGY_AZURE_PROSODY,
    PACE_STRATEGY_EDGE_RATE,
    PACE_STRATEGY_KOKORO_SPEED,
    PACE_STRATEGY_PIPER_LENGTH_SCALE,
    PACE_STRATEGY_UNSUPPORTED,
    NarrationPacePolicy,
    azure_prosody_rate,
    edge_rate_percent,
    kokoro_speed,
    piper_length_scale,
    resolve_pace,
    wrap_azure_prosody,
    wrap_azure_prosody_text,
)


def test_default_policy_is_versioned_and_five_percent_slower():
    policy = NarrationPacePolicy()

    assert NARRATION_PACE_VERSION == "narration_pace_v1"
    assert policy.version == NARRATION_PACE_VERSION
    assert policy.factor == DEFAULT_PACE_FACTOR == 0.95
    assert policy.factor_for("en") == 0.95
    assert policy.factor_for("ar-EG") == 0.95
    assert policy.factor_for("ar") == 0.95
    assert policy.factor_for("AR-eg") == 0.95
    assert DEFAULT_PACE_POLICY.factor_for("ar-EG") == 0.95

    # A 5% slower speech rate makes the same words take ~5.26% longer.
    assert (1.0 / 0.95) - 1.0 == pytest.approx(0.0526316, rel=1e-6)


def test_policy_and_language_overrides_are_immutable():
    policy = NarrationPacePolicy(language_factors={"ar-EG": 0.90})

    with pytest.raises(FrozenInstanceError):
        policy.factor = 0.90  # type: ignore[misc]
    with pytest.raises(TypeError):
        policy.language_factors["ar-EG"] = 0.91  # type: ignore[index]


def test_language_overrides_are_independent():
    arabic_slower = NarrationPacePolicy(language_factors={"ar-EG": 0.90})
    english_faster = NarrationPacePolicy(language_factors={"en": 1.03})
    both = NarrationPacePolicy(
        language_factors={"ar-EG": 0.90, "en": 1.03}
    )

    assert arabic_slower.factor_for("ar-EG") == 0.90
    assert arabic_slower.factor_for("en") == 0.95
    assert english_faster.factor_for("en") == 1.03
    assert english_faster.factor_for("ar-EG") == 0.95
    assert both.factor_for("ar-EG") == 0.90
    assert both.factor_for("en") == 1.03


def test_for_languages_builds_separate_optional_overrides():
    default = NarrationPacePolicy.for_languages()
    customized = NarrationPacePolicy.for_languages(
        ar_eg_factor=0.92,
        en_factor=0.98,
    )
    arabic_only = NarrationPacePolicy.for_languages(ar_eg_factor=0.92)

    assert default.factor_for("ar-EG") == 0.95
    assert default.factor_for("en") == 0.95
    assert customized.factor_for("ar-EG") == 0.92
    assert customized.factor_for("en") == 0.98
    assert arabic_only.factor_for("ar-EG") == 0.92
    assert arabic_only.factor_for("en") == 0.95


def test_with_language_factor_returns_a_new_policy():
    original = NarrationPacePolicy(language_factors={"ar-EG": 0.90})

    changed = original.with_language_factor("en", 0.97)

    assert changed is not original
    assert changed.factor_for("en") == 0.97
    assert changed.factor_for("ar-EG") == 0.90
    assert original.factor_for("en") == 0.95
    assert original.factor_for("ar-EG") == 0.90


def test_language_override_aliases_are_normalized_and_deduplicated():
    aliased = NarrationPacePolicy(language_factors={"ar": 0.92})
    assert aliased.factor_for("ar-EG") == 0.92

    with pytest.raises(ValueError, match="duplicate"):
        NarrationPacePolicy(language_factors={"ar": 0.90, "ar-EG": 0.91})
    with pytest.raises(ValueError):
        NarrationPacePolicy(language_factors={"fr": 0.90})
    with pytest.raises(ValueError):
        NarrationPacePolicy().factor_for("fr")


@pytest.mark.parametrize(
    "factor",
    [MIN_PACE_FACTOR, 0.85, 0.95, 1.0, 1.10, MAX_PACE_FACTOR],
)
def test_valid_factors_are_accepted(factor):
    assert NarrationPacePolicy(factor=factor).factor == factor


@pytest.mark.parametrize(
    "factor",
    [0.0, 0.79, 0.7999, 1.2001, 1.21, 2.0, -0.95],
)
def test_out_of_bounds_factors_are_rejected(factor):
    with pytest.raises(ValueError, match="between"):
        NarrationPacePolicy(factor=factor)
    with pytest.raises(ValueError, match="between"):
        NarrationPacePolicy(language_factors={"ar-EG": factor})


@pytest.mark.parametrize("factor", [math.nan, math.inf, -math.inf])
def test_non_finite_factors_are_rejected(factor):
    with pytest.raises(ValueError, match="finite"):
        NarrationPacePolicy(factor=factor)


@pytest.mark.parametrize("factor", [True, False, "0.95", None])
def test_non_numeric_factors_are_rejected(factor):
    with pytest.raises(TypeError):
        NarrationPacePolicy(factor=factor)  # type: ignore[arg-type]


def test_version_is_validated_and_whitespace_trimmed():
    policy = NarrationPacePolicy(version=" narration_pace_v2 ")
    assert policy.version == "narration_pace_v2"

    with pytest.raises(ValueError):
        NarrationPacePolicy(version="")
    with pytest.raises(ValueError):
        NarrationPacePolicy(version="   ")


def test_edge_mapping_uses_speech_rate_percent():
    mapping = resolve_pace("edge_tts", "ar-EG")

    assert mapping.provider == "edge_tts"
    assert mapping.language == "ar-EG"
    assert mapping.factor == 0.95
    assert mapping.strategy == PACE_STRATEGY_EDGE_RATE
    assert mapping.effective_value == "-5%"
    assert mapping.effective == "-5%"
    assert mapping.value == "-5%"
    assert mapping.supported is True
    assert "speech-rate percentage" in mapping.notes
    assert "duration percentage" in mapping.notes

    assert edge_rate_percent(0.95) == "-5%"
    assert edge_rate_percent(1.0) == "+0%"
    assert edge_rate_percent(1.10) == "+10%"
    assert edge_rate_percent(0.80) == "-20%"
    assert edge_rate_percent(1.20) == "+20%"


def test_kokoro_mapping_uses_native_speed_float():
    mapping = resolve_pace("kokoro", "en")

    assert mapping.provider == "kokoro"
    assert mapping.language == "en"
    assert mapping.strategy == PACE_STRATEGY_KOKORO_SPEED
    assert mapping.effective_value == pytest.approx(0.95)
    assert isinstance(mapping.effective_value, float)
    assert mapping.supported is True

    assert kokoro_speed(0.95) == 0.95
    assert kokoro_speed(1.0) == 1.0


def test_piper_mapping_inverts_factor_to_length_scale():
    mapping = resolve_pace("piper", "en")

    assert mapping.provider == "piper"
    assert mapping.strategy == PACE_STRATEGY_PIPER_LENGTH_SCALE
    assert mapping.effective_value == pytest.approx(1.052632, abs=1e-6)
    assert mapping.effective_value == pytest.approx(1.0 / 0.95, abs=1e-6)
    assert mapping.supported is True

    assert piper_length_scale(0.95) == pytest.approx(1.052632, abs=1e-6)
    assert piper_length_scale(1.0) == 1.0
    assert piper_length_scale(1.20) == pytest.approx(0.833333, abs=1e-6)
    assert piper_length_scale(0.80) == 1.25


def test_azure_mapping_and_prosody_wrapper():
    mapping = resolve_pace("azure_speech", "ar-EG")

    assert mapping.provider == "azure_speech"
    assert mapping.strategy == PACE_STRATEGY_AZURE_PROSODY
    assert mapping.effective_value == "-5%"
    assert mapping.supported is True
    assert "prosody" in mapping.notes

    assert azure_prosody_rate(0.95) == "-5%"

    body = (
        '<voice name="ar-EG-SalmaNeural">'
        '<lang xml:lang="ar-EG">مرحبا</lang>'
        "</voice>"
    )
    wrapped = wrap_azure_prosody(body, 0.95)

    assert wrapped == f'<prosody rate="-5%">{body}</prosody>'
    assert "pitch" not in wrapped
    assert "volume" not in wrapped
    assert "<voice" in wrapped


def test_azure_plain_text_wrapper_escapes_xml_but_preserves_arabic():
    text = "خلينا نفهم <الرقم> & 5%"

    wrapped = wrap_azure_prosody_text(text, 0.95)

    assert wrapped == (
        '<prosody rate="-5%">خلينا نفهم &lt;الرقم&gt; &amp; 5%</prosody>'
    )
    assert "خلينا نفهم" in wrapped


def test_pacing_never_applies_pronunciation_or_text_normalization():
    text = "خلينا نفهم Neural Network واللي تحت هو المقام."

    wrapped = wrap_azure_prosody_text(text, 0.90)

    assert text in wrapped
    assert "خَلّينا" not in wrapped
    assert "نيورال" not in wrapped
    assert "نِفهم" not in wrapped
    assert wrapped.startswith('<prosody rate="-10%">')
    assert wrapped.endswith("</prosody>")


def test_mapping_changes_rate_only_not_voice_or_pitch():
    for provider in ("edge_tts", "kokoro", "piper", "azure_speech"):
        identity = resolve_pace(provider, "ar-EG").cache_identity()
        assert "voice" not in identity
        assert "pitch" not in identity
        assert "volume" not in identity
        assert set(identity) == {
            "version",
            "factor",
            "language",
            "provider",
            "strategy",
            "supported",
            "effective",
        }


def test_cache_identity_includes_version_factor_language_provider_and_effective():
    identity = NarrationPacePolicy().cache_identity("edge_tts", "ar-EG")

    assert identity == {
        "version": "narration_pace_v1",
        "factor": 0.95,
        "language": "ar-EG",
        "provider": "edge_tts",
        "strategy": "edge_rate_percent",
        "supported": True,
        "effective": "-5%",
    }
    assert resolve_pace("edge_tts", "ar-EG").cache_identity() == identity


def test_cache_identity_changes_with_factor_language_and_provider():
    policy = NarrationPacePolicy()
    baseline = policy.cache_identity("edge_tts", "ar-EG")

    slower = NarrationPacePolicy(factor=0.90).cache_identity("edge_tts", "ar-EG")
    english = policy.cache_identity("edge_tts", "en")
    kokoro = policy.cache_identity("kokoro", "ar-EG")

    assert baseline != slower
    assert slower["factor"] == 0.90
    assert slower["effective"] == "-10%"

    assert baseline != english
    assert english["language"] == "en"
    assert english["effective"] == "-5%"

    assert baseline != kokoro
    assert kokoro["provider"] == "kokoro"
    assert kokoro["effective"] == 0.95


def test_exact_factor_invalidates_cache_even_when_rounded_rate_matches():
    first = NarrationPacePolicy(factor=0.9501).cache_identity("edge_tts", "en")
    second = NarrationPacePolicy(factor=0.9502).cache_identity("edge_tts", "en")

    assert first["effective"] == second["effective"] == "-5%"
    assert first["factor"] != second["factor"]
    assert first != second


def test_language_override_changes_identity_and_effective_value():
    policy = NarrationPacePolicy(language_factors={"ar-EG": 0.90})

    arabic = policy.cache_identity("edge_tts", "ar-EG")
    english = policy.cache_identity("edge_tts", "en")

    assert arabic["effective"] == "-10%"
    assert english["effective"] == "-5%"
    assert arabic != english

    piper_arabic = policy.cache_identity("piper", "ar-EG")
    assert piper_arabic["effective"] == pytest.approx(1.111111, abs=1e-6)


def test_policy_version_changes_cache_identity():
    v1 = NarrationPacePolicy()
    v2 = NarrationPacePolicy(version="narration_pace_v2")

    first = v1.cache_identity("kokoro", "en")
    second = v2.cache_identity("kokoro", "en")

    assert second["version"] == "narration_pace_v2"
    assert first["version"] == "narration_pace_v1"
    assert first != second


@pytest.mark.parametrize(
    "provider",
    [
        "windows_sapi",
        "ffmpeg_flite",
        "auto_local",
        "single_voice_pronunciation",
        "pronunciation_aware",
        "google_cloud",
    ],
)
def test_unsupported_providers_do_not_fake_stretching(provider):
    mapping = resolve_pace(provider, "en")

    assert mapping.provider == provider
    assert mapping.strategy == PACE_STRATEGY_UNSUPPORTED
    assert mapping.supported is False
    assert mapping.effective_value is None
    assert mapping.factor == 0.95
    assert "no native pace control" in mapping.notes
    assert "time-stretch" in mapping.notes
    assert "ffmpeg" in mapping.notes

    identity = mapping.cache_identity()
    assert identity["provider"] == provider
    assert identity["effective"] is None
    assert identity["factor"] == 0.95


@pytest.mark.parametrize(
    ("raw_provider", "canonical"),
    [
        ("Edge-TTS", "edge_tts"),
        ("edge", "edge_tts"),
        ("Edge TTS", "edge_tts"),
        ("kokoro_onnx", "kokoro"),
        ("piper_tts", "piper"),
        ("azure", "azure_speech"),
        ("azure-tts", "azure_speech"),
    ],
)
def test_provider_aliases_are_canonicalized(raw_provider, canonical):
    assert resolve_pace(raw_provider, "en").provider == canonical


def test_invalid_provider_values_are_rejected():
    with pytest.raises(ValueError):
        resolve_pace("   ", "en")
    with pytest.raises(TypeError):
        resolve_pace(None, "en")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "helper",
    [
        edge_rate_percent,
        kokoro_speed,
        piper_length_scale,
        azure_prosody_rate,
    ],
)
def test_provider_helpers_validate_the_factor(helper):
    with pytest.raises(ValueError):
        helper(0.5)
    with pytest.raises(ValueError):
        helper(1.5)
    with pytest.raises(TypeError):
        helper("0.95")  # type: ignore[arg-type]


def test_azure_wrapper_rejects_missing_or_empty_bodies():
    with pytest.raises(TypeError):
        wrap_azure_prosody(None, 0.95)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        wrap_azure_prosody("   ", 0.95)
    with pytest.raises(TypeError):
        wrap_azure_prosody_text(None, 0.95)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        wrap_azure_prosody_text("   ", 0.95)


def test_module_contains_no_audio_processing_calls():
    source = inspect.getsource(narration_pace)

    assert "subprocess" not in source
    assert "atempo=" not in source
    assert "-filter:a" not in source
    assert "-filter_complex" not in source
