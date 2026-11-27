"""Tests for local neural narration adapters and speech chunking."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_video_generator.core.settings import load_settings
from ai_video_generator.integrations.narration_synthesizer import (
    AutoNarrator,
    KokoroNarrator,
    PiperNarrator,
)
from ai_video_generator.integrations.provider_factory import build_narrator
from ai_video_generator.integrations.speech_text import split_speech_chunks


def test_chunking_keeps_sentences_and_bounds_length():
    text = (
        "A fraction represents a part of a whole. The numerator is the top "
        "number. The denominator is the bottom number. Equivalent fractions "
        "name the same amount with different numbers."
    )
    chunks = split_speech_chunks(text, max_chars=70)

    assert len(chunks) >= 3
    assert all(len(chunk) <= 70 for chunk in chunks)
    assert " ".join(chunks).replace("  ", " ") == text


def test_chunking_does_not_split_a_short_sentence():
    chunks = split_speech_chunks("One short sentence.", max_chars=100)
    assert chunks == ["One short sentence."]


def test_factory_builds_kokoro_and_piper_candidates_for_auto():
    settings = load_settings(config_dir=Path("config"), project_root=Path.cwd())
    narrator = build_narrator(settings)

    assert isinstance(narrator, AutoNarrator)
    assert isinstance(narrator.kokoro, KokoroNarrator)
    assert isinstance(narrator.piper, PiperNarrator)
    assert narrator.kokoro.voice == "af_heart"
    assert narrator.piper.model_path.name == "en_US-ljspeech-high.onnx"


def test_missing_model_files_report_unavailable(tmp_path):
    kokoro = KokoroNarrator(
        tmp_path / "missing.onnx",
        tmp_path / "missing.bin",
    )
    piper = PiperNarrator(tmp_path / "missing.onnx")

    assert kokoro.available() is False
    assert piper.available() is False


def test_auto_cache_identity_includes_selected_engine():
    narrator = AutoNarrator(ffmpeg_path="ffmpeg")
    identity = narrator.cache_identity

    assert identity["narrator"] == "auto_local"
    assert "selected" in identity


def test_silence_trim_removes_dead_air_but_keeps_margin():
    import numpy as np

    from ai_video_generator.integrations.narration_synthesizer import (
        _trim_pcm_silence,
    )

    rate = 24000
    audio = np.concatenate(
        [
            np.zeros(rate, dtype=np.float32),
            np.full(rate, 0.2, dtype=np.float32),
            np.zeros(rate, dtype=np.float32),
        ]
    )
    trimmed = _trim_pcm_silence(audio, rate)
    assert trimmed.size < audio.size
    assert 0.9 * rate < trimmed.size < 1.2 * rate


def test_edge_cache_identity_records_chunk_pause():
    from ai_video_generator.integrations.narration_synthesizer import (
        EdgeTTSNarrator,
    )

    narrator = EdgeTTSNarrator(chunk_pause_ms=120)
    identity = narrator.cache_identity
    assert identity["chunking"] == "sentence_v2_trimmed"
    assert identity["chunk_pause_ms"] == 120


def test_arabic_factory_defaults_to_selected_gemini_voice():
    from ai_video_generator.integrations.gemini_tts import GeminiTTSNarrator

    settings = load_settings(config_dir=Path("config"), project_root=Path.cwd())
    narrator = build_narrator(settings, "ar-EG")
    assert isinstance(narrator, GeminiTTSNarrator)
    identity = narrator.cache_identity
    assert identity["language"] == "ar-EG"
    assert identity["voice"] == "ar-eg-training-8"
    assert identity["model"] == "gemini-3.8-flash-tts"
    assert identity["narration_versions"]["arabic_terminology"] == "arabic_terminology_v1"


def test_arabic_factory_still_builds_the_edge_lexicon_wrapper_when_selected():
    from ai_video_generator.integrations.narration_synthesizer import (
        SingleVoicePronunciationNarrator,
    )

    settings = load_settings(config_dir=Path("config"), project_root=Path.cwd())
    settings = settings.model_copy(
        update={
            "provider": settings.provider.model_copy(
                update={
                    "whiteboard": settings.provider.whiteboard.model_copy(
                        update={"narrator_ar": "edge_tts"}
                    )
                }
            )
        }
    )
    narrator = build_narrator(settings, "ar-EG")
    assert isinstance(narrator, SingleVoicePronunciationNarrator)
    identity = narrator.cache_identity
    assert identity["language"] == "ar-EG"
    assert identity["glossary"] == "technical_terms_v1"
    assert identity["strategy"] == "lexicon"
    assert identity["egyptian_lexicon"] == "egyptian_lexicon_v1"
    assert narrator.base.rate == "-5%"
    assert identity["narration_versions"]["arabic_terminology"] == "arabic_terminology_v1"


def test_english_edge_factory_applies_pace_and_voice_settings():
    settings = load_settings(config_dir=Path("config"), project_root=Path.cwd())
    settings = settings.model_copy(
        update={
            "provider": settings.provider.model_copy(
                update={
                    "whiteboard": settings.provider.whiteboard.model_copy(
                        update={"narrator": "edge_tts"}
                    )
                }
            )
        }
    )
    narrator = build_narrator(settings, "en")
    assert narrator.rate == "-5%"
    assert narrator.pitch == settings.provider.whiteboard.edge_tts_pitch_en


def test_english_factory_never_uses_the_arabic_pronunciation_wrapper():
    from ai_video_generator.integrations.narration_synthesizer import (
        SingleVoicePronunciationNarrator,
    )

    settings = load_settings(config_dir=Path("config"), project_root=Path.cwd())
    narrator = build_narrator(settings, "en")
    assert not isinstance(narrator, SingleVoicePronunciationNarrator)
    assert narrator.name in {"auto_local", "kokoro", "piper"}


def test_arabic_factory_can_build_the_historical_segmented_narrator():
    from ai_video_generator.integrations.narration_synthesizer import (
        PronunciationAwareNarrator,
    )

    settings = load_settings(config_dir=Path("config"), project_root=Path.cwd())
    settings = settings.model_copy(
        update={
            "provider": settings.provider.model_copy(
                update={
                    "whiteboard": settings.provider.whiteboard.model_copy(
                        update={
                            "narrator_ar": "edge_tts",
                            "pronunciation_strategy": "segmented",
                        }
                    )
                }
            )
        }
    )
    narrator = build_narrator(settings, "ar-EG")
    assert isinstance(narrator, PronunciationAwareNarrator)
    assert narrator.cache_identity["segmentation"] == "mixed_script_segments_v1"


def test_edge_tts_retries_are_bounded_and_do_not_fallback(monkeypatch, tmp_path):
    import sys
    import types

    from ai_video_generator.core.exceptions import TtsUnavailableError
    from ai_video_generator.integrations.narration_synthesizer import (
        EdgeTTSNarrator,
    )

    calls = {"count": 0}

    class FailingCommunicate:
        def __init__(self, *args, **kwargs):
            pass

        async def save(self, path):
            calls["count"] += 1
            raise RuntimeError("NoAudioReceived")

    monkeypatch.setitem(
        sys.modules,
        "edge_tts",
        types.SimpleNamespace(Communicate=FailingCommunicate),
    )
    narrator = EdgeTTSNarrator()
    with pytest.raises(TtsUnavailableError, match="bounded retries"):
        narrator.synthesize("نص تجريبي", tmp_path / "x.wav", timeout_seconds=30)
    assert calls["count"] == 3
