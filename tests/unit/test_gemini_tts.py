"""Focused tests for the selected Gemini Egyptian Arabic TTS provider."""

from __future__ import annotations

import base64
import io
import math
import wave
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from ai_video_generator.core.exceptions import TtsUnavailableError
from ai_video_generator.core.settings import load_settings
from ai_video_generator.integrations.gemini_tts import GeminiTTSNarrator
from ai_video_generator.integrations.narration_synthesizer import (
    AutoNarrator,
    SingleVoicePronunciationNarrator,
)
from ai_video_generator.integrations.provider_factory import build_narrator
from ai_video_generator.integrations.terminology import plan_segment_speech
from ai_video_generator.services.pipeline_factory import build_planning_pipeline

REPO_ROOT = Path(__file__).resolve().parents[2]


def _wav_bytes(duration_seconds: float = 0.30, rate: int = 24000) -> bytes:
    samples = np.arange(int(rate * duration_seconds), dtype=np.float32)
    tone = 0.2 * np.sin(2 * math.pi * 220 * samples / rate)
    pcm = (tone * 32767).astype("<i2").tobytes()
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(pcm)
    return buffer.getvalue()


class _Interactions:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            output_audio=SimpleNamespace(
                data=base64.b64encode(self.payload).decode("ascii")
            )
        )


class _Client:
    def __init__(self, interactions: _Interactions) -> None:
        self.interactions = interactions


def _settings(env: dict[str, str] | None = None):
    return load_settings(
        config_dir=REPO_ROOT / "config",
        project_root=REPO_ROOT,
        env=env or {},
    )


def test_gemini_uses_the_verified_model_voice_and_request_shape(tmp_path):
    interactions = _Interactions(_wav_bytes())
    narrator = GeminiTTSNarrator(client=_Client(interactions), chunk_chars=2200)

    narrator.synthesize(
        "الـ Machine Learning فكرته إن الكمبيوتر بيتعلم من الأمثلة.",
        tmp_path / "out.wav",
        timeout_seconds=20,
    )

    assert len(interactions.calls) == 1
    call = interactions.calls[0]
    assert call["model"] == "gemini-3.8-flash-tts"
    assert call["response_format"] == {"type": "audio"}
    assert call["generation_config"] == {
        "speech_config": [{"voice": "ar-eg-training-8"}]
    }
    content = call["input"][0]["content"][0]
    assert content["text"].startswith("الـ Machine Learning")
    assert content["annotations"][0]["type"] == "speech_metadata"
    assert "Egyptian" in content["annotations"][0]["style"]
    assert narrator.last_request_count == 1

    with wave.open(str(tmp_path / "out.wav"), "rb") as handle:
        assert handle.getframerate() == 24000
        assert handle.getnchannels() == 1
        assert handle.getnframes() > 0


def test_gemini_chunking_is_sentence_aware_and_concatenates_audio(tmp_path):
    interactions = _Interactions(_wav_bytes())
    narrator = GeminiTTSNarrator(
        client=_Client(interactions),
        chunk_chars=300,
        chunk_pause_ms=100,
        request_interval_seconds=0,
    )
    text = "دي جملة قصيرة عن تعلم الآلة. " * 18

    narrator.synthesize(text, tmp_path / "long.wav", timeout_seconds=20)

    assert len(interactions.calls) == narrator.last_request_count
    assert len(interactions.calls) == 2
    chunks = [call["input"][0]["content"][0]["text"] for call in interactions.calls]
    assert all(len(chunk) <= 300 for chunk in chunks)
    assert " ".join(chunks).replace("  ", " ") == text.strip()

    with wave.open(str(tmp_path / "long.wav"), "rb") as handle:
        duration = handle.getnframes() / handle.getframerate()
        assert handle.getframerate() == 24000
        assert handle.getnchannels() == 1
    # Two 0.30 s chunks plus the configured 0.10 s join pause.
    assert 0.70 <= duration <= 0.85


def test_gemini_refuses_to_exceed_the_chunk_ceiling(tmp_path):
    interactions = _Interactions(_wav_bytes())
    narrator = GeminiTTSNarrator(
        client=_Client(interactions),
        chunk_chars=300,
        max_chunks=1,
    )

    with pytest.raises(TtsUnavailableError, match="ceiling"):
        narrator.synthesize(
            "دي جملة قصيرة عن تعلم الآلة. " * 18,
            tmp_path / "out.wav",
            timeout_seconds=20,
        )
    assert interactions.calls == []


def test_gemini_quota_error_is_not_retried_and_has_no_fallback(tmp_path, monkeypatch):
    class QuotaError(Exception):
        status_code = 429

    calls = {"count": 0}

    class Interactions:
        def create(self, **kwargs):
            calls["count"] += 1
            raise QuotaError("RESOURCE_EXHAUSTED")

    narrator = GeminiTTSNarrator(
        client=_Client(Interactions()),
        chunk_chars=300,
    )

    with pytest.raises(TtsUnavailableError, match="quota"):
        narrator.synthesize(
            "دي جملة قصيرة عن تعلم الآلة. " * 18,
            tmp_path / "out.wav",
            timeout_seconds=20,
        )
    assert calls["count"] == 1


def test_gemini_missing_key_is_unavailable_and_does_not_call_a_provider(
    tmp_path, monkeypatch
):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    narrator = GeminiTTSNarrator(api_key=None)

    assert narrator.available() is False
    with pytest.raises(TtsUnavailableError, match="GEMINI_API_KEY"):
        narrator.synthesize("نص", tmp_path / "out.wav", timeout_seconds=10)


def test_gemini_allows_a_single_12k_character_request():
    narrator = GeminiTTSNarrator(api_key="not-a-real-key", chunk_chars=12000)
    assert narrator.chunk_chars == 12000


def test_gemini_cache_identity_selects_the_male_voice_without_secrets():
    narrator = GeminiTTSNarrator(api_key="not-a-real-key")

    identity = narrator.cache_identity
    assert identity["provider"] == "gemini_developer_api"
    assert identity["model"] == "gemini-3.8-flash-tts"
    assert identity["api_version"] == "v1beta"
    assert identity["voice"] == "ar-eg-training-8"
    assert identity["chunking"] == "sentence_arabic_v1_trimmed"
    assert "not-a-real-key" not in repr(identity)


def test_factory_builds_gemini_for_arabic_and_keeps_english_on_kokoro():
    settings = _settings({"GEMINI_API_KEY": "test-key"})

    arabic = build_narrator(settings, "ar-EG")
    english = build_narrator(settings, "en")

    assert isinstance(arabic, GeminiTTSNarrator)
    assert arabic.voice == "ar-eg-training-8"
    assert arabic.model == "gemini-3.8-flash-tts"
    assert arabic.style == settings.provider.whiteboard.gemini_tts_style_ar
    assert arabic.available() is True

    assert isinstance(english, AutoNarrator)
    assert english.name == "auto_local"
    assert not isinstance(english, GeminiTTSNarrator)


def test_arabic_planning_wires_english_term_preservation_for_gemini():
    class _LLM:
        def generate(self, request):
            raise NotImplementedError

    settings = _settings({"GEMINI_API_KEY": "test-key"})

    arabic = build_planning_pipeline(
        settings, llm_client=_LLM(), language="ar-EG"
    )
    english = build_planning_pipeline(
        settings, llm_client=_LLM(), language="en"
    )

    assert arabic.runtime_options.preserve_english_terms is True
    assert english.runtime_options.preserve_english_terms is False


def test_gemini_configuration_can_be_overridden_explicitly():
    settings = _settings(
        {
            "AIVG_TTS_NARRATOR_AR": "gemini_tts",
            "AIVG_TTS_GEMINI_MODEL": "gemini-3.8-flash-tts",
            "AIVG_TTS_GEMINI_VOICE_AR": "ar-eg-training-8",
            "AIVG_TTS_GEMINI_CHUNK_CHARS": "1800",
            "AIVG_TTS_GEMINI_CHUNK_PAUSE_MS": "150",
            "AIVG_TTS_GEMINI_MAX_CHUNKS": "6",
            "GEMINI_API_KEY": "test-key",
        }
    )

    narrator = build_narrator(settings, "ar-EG")

    assert isinstance(narrator, GeminiTTSNarrator)
    assert narrator.chunk_chars == 1800
    assert narrator.chunk_pause_ms == 150
    assert narrator.max_chunks == 6
    assert settings.provider.whiteboard.narrator == "auto"


def test_factory_keeps_the_existing_edge_wrapper_when_explicitly_selected():
    settings = _settings()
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
    assert narrator.base.name == "edge_tts"


def test_gemini_preserves_standard_english_terms_in_arabic_script():
    text = (
        "الـ Machine Learning أو تعلم الآلة، فكرته إن الكمبيوتر بيتعلم "
        "من الأمثلة والبيانات."
    )

    preserved = plan_segment_speech(
        text, language="ar-EG", preserve_english_terms=True
    )
    mapped = plan_segment_speech(text, language="ar-EG")

    assert preserved.speech_text == text
    assert preserved.source == "preserve_english_terms"
    assert "Machine Learning" in preserved.speech_text
    assert "Machine Learning" not in mapped.speech_text
    assert mapped.speech_text.startswith("تعلّم الآلة")
    assert mapped.source == "terminology_map"
