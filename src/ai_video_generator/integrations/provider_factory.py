"""Configuration-driven construction of audiovisual providers.

The factory never makes a paid call. It only constructs an adapter and optional
local tools; callers must invoke ``check_ready`` before generation.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from ai_video_generator.core.exceptions import ConfigurationError
from ai_video_generator.core.settings import AppSettings
from ai_video_generator.integrations.audiovisual_generation_provider import (
    AudiovisualGenerationProvider,
    ProviderCapabilities,
)
from ai_video_generator.integrations.deterministic_whiteboard_provider import (
    DeterministicWhiteboardProvider,
)
from ai_video_generator.integrations.gemini_llm_client import GeminiLLMClient
from ai_video_generator.integrations.gemini_omni_provider import GeminiOmniProvider
from ai_video_generator.integrations.gemini_tts import GeminiTTSNarrator
from ai_video_generator.integrations.hosted_egyptian_tts import (
    NamaaSpaceNarrator,
    VoiceTutSpaceNarrator,
)
from ai_video_generator.integrations.groq_llm_client import GroqLLMClient
from ai_video_generator.integrations.ollama_llm_client import OllamaLLMClient
from ai_video_generator.integrations.opencode_go_llm_client import (
    OpenCodeGoLLMClient,
)
from ai_video_generator.integrations.narration_pace import (
    NarrationPacePolicy,
    edge_rate_percent,
)
from ai_video_generator.integrations.narration_synthesizer import (
    AutoNarrator,
    AzureSpeechNarrator,
    EdgeTTSNarrator,
    FliteNarrator,
    KokoroNarrator,
    NarrationSynthesizer,
    PiperNarrator,
    PronunciationAwareNarrator,
    SingleVoicePronunciationNarrator,
    WindowsSapiNarrator,
)
from ai_video_generator.video.media_probe import FFmpegTools


def _tts_path(settings: AppSettings, value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else settings.project_root / path


def _pace_policy(settings: AppSettings) -> NarrationPacePolicy:
    whiteboard = settings.provider.whiteboard
    return NarrationPacePolicy.for_languages(
        default_factor=whiteboard.narration_pace_factor,
        ar_eg_factor=whiteboard.narration_pace_factor_ar,
        en_factor=whiteboard.narration_pace_factor_en,
    )


def _edge_rate_with_pace(configured: str, factor: float) -> str:
    """Compose a configured Edge baseline with the pace policy.

    Edge rates are relative speech-rate percentages. A non-neutral configured
    baseline is preserved instead of being silently replaced.
    """
    import re

    match = re.fullmatch(r"\s*([+-]?\d+(?:\.\d+)?)\s*%\s*", configured)
    if match is None:
        raise ConfigurationError(
            "edge_tts_rate_* must be a percentage such as +0% or -5%",
            details={"configured": configured},
        )
    baseline = 1.0 + float(match.group(1)) / 100.0
    combined = baseline * factor
    if not 0.80 <= combined <= 1.20:
        raise ConfigurationError(
            "configured Edge baseline combined with narration pace is outside "
            "the supported range",
            details={"configured": configured, "factor": factor},
        )
    return edge_rate_percent(combined)


def build_narrator(
    settings: AppSettings, language: str = "en"
) -> NarrationSynthesizer:
    from ai_video_generator.core.languages import normalize_language

    language = normalize_language(language)
    whiteboard = settings.provider.whiteboard
    pace = _pace_policy(settings)
    if language == "ar-EG":
        selected = whiteboard.narrator_ar or whiteboard.narrator
        if selected not in {
            "auto",
            "edge_tts",
            "azure_speech",
            "gemini_tts",
            "namaa_space",
            "voicetut_space",
        }:
            raise ConfigurationError(
                "Egyptian Arabic narration requires gemini_tts, edge_tts, "
                "azure_speech, namaa_space, or voicetut_space; "
                f"configured narrator_ar is {selected!r}",
                details={
                    "language": language,
                    "narrator_ar": selected,
                },
            )
        if selected == "gemini_tts":
            api_key = (
                settings.provider.gemini_api_key.get_secret_value()
                if settings.provider.gemini_api_key is not None
                else None
            )
            return GeminiTTSNarrator(
                api_key=api_key,
                model=whiteboard.gemini_tts_model,
                api_version=whiteboard.gemini_tts_api_version,
                voice=whiteboard.gemini_tts_voice_ar,
                language="ar-EG",
                style=whiteboard.gemini_tts_style_ar,
                chunk_chars=whiteboard.gemini_tts_chunk_chars,
                chunk_pause_ms=whiteboard.gemini_tts_chunk_pause_ms,
                max_chunks=whiteboard.gemini_tts_max_chunks,
                request_interval_seconds=(
                    whiteboard.gemini_tts_request_interval_seconds
                ),
            )
        if selected == "namaa_space":
            return NamaaSpaceNarrator(
                space_id=whiteboard.namaa_space_id,
                timeout_seconds=whiteboard.hosted_egyptian_tts_timeout_seconds,
            )
        if selected == "voicetut_space":
            return VoiceTutSpaceNarrator(
                speaker=whiteboard.voicetut_speaker,
                language=whiteboard.voicetut_language,
                num_step=whiteboard.voicetut_num_step,
                guidance=whiteboard.voicetut_guidance,
                speed=whiteboard.voicetut_speed,
                timeout_seconds=whiteboard.hosted_egyptian_tts_timeout_seconds,
            )
        if selected == "azure_speech":
            return AzureSpeechNarrator(
                language="ar-EG",
                voice_ar=whiteboard.azure_tts_voice_ar,
                voice_en=whiteboard.azure_tts_voice_en,
                multilingual_voice=whiteboard.azure_tts_multilingual_voice
                or None,
                same_voice_strategy=(
                    "multi_voice"
                    if whiteboard.pronunciation_strategy == "segmented"
                    else whiteboard.pronunciation_strategy
                ),
                glossary_version=whiteboard.pronunciation_glossary_version,
                pace_factor=pace.factor_for("ar-EG"),
            )
        arabic = EdgeTTSNarrator(
            voice=whiteboard.edge_tts_voice_ar,
            language="ar-EG",
            ffmpeg_path=settings.media.ffmpeg_path,
            rate=_edge_rate_with_pace(
                whiteboard.edge_tts_rate_ar, pace.factor_for("ar-EG")
            ),
            pitch=whiteboard.edge_tts_pitch_ar,
            chunk_pause_ms=whiteboard.edge_tts_chunk_pause_ms,
        )
        if whiteboard.pronunciation_strategy == "segmented":
            english = EdgeTTSNarrator(
                voice=whiteboard.edge_tts_voice_en,
                language="en",
                ffmpeg_path=settings.media.ffmpeg_path,
                rate=_edge_rate_with_pace(
                    whiteboard.edge_tts_rate_en, pace.factor_for("en")
                ),
                pitch=whiteboard.edge_tts_pitch_en,
                chunk_pause_ms=whiteboard.edge_tts_chunk_pause_ms,
            )
            return PronunciationAwareNarrator(
                arabic,
                english,
                language="ar-EG",
                ffmpeg_path=settings.media.ffmpeg_path,
                pause_ms=whiteboard.pronunciation_pause_ms,
                target_rms_dbfs=whiteboard.pronunciation_target_rms_dbfs,
                glossary_version=whiteboard.pronunciation_glossary_version,
                max_workers=whiteboard.pronunciation_workers,
            )
        if whiteboard.pronunciation_strategy == "phoneme":
            raise ConfigurationError(
                "Edge TTS does not support SSML phonemes. Use "
                "pronunciation_strategy='phonetic' for a same-voice Edge "
                "experiment, or narrator='azure_speech' for phoneme/lexicon "
                "SSML.",
                details={"narrator": whiteboard.narrator},
            )
        return SingleVoicePronunciationNarrator(
            arabic,
            language="ar-EG",
            strategy=whiteboard.pronunciation_strategy,
            glossary_version=whiteboard.pronunciation_glossary_version,
        )
    kokoro = KokoroNarrator(
        _tts_path(settings, whiteboard.kokoro_model_path),
        _tts_path(settings, whiteboard.kokoro_voices_path),
        voice=whiteboard.kokoro_voice,
        speed=whiteboard.kokoro_speed * pace.factor_for("en"),
    )
    piper = PiperNarrator(
        _tts_path(settings, whiteboard.piper_model_path),
        speaker=whiteboard.piper_speaker,
        length_scale=whiteboard.piper_length_scale / pace.factor_for("en"),
    )
    if whiteboard.narrator == "auto":
        return AutoNarrator(
            ffmpeg_path=settings.media.ffmpeg_path,
            rate=whiteboard.tts_rate,
            kokoro=kokoro,
            piper=piper,
        )
    if whiteboard.narrator == "kokoro":
        return kokoro
    if whiteboard.narrator == "piper":
        return piper
    if whiteboard.narrator == "azure_speech":
        return AzureSpeechNarrator(
            language="en",
            voice_ar=whiteboard.azure_tts_voice_ar,
            voice_en=whiteboard.azure_tts_voice_en,
            multilingual_voice=whiteboard.azure_tts_multilingual_voice
            or None,
            glossary_version=whiteboard.pronunciation_glossary_version,
            pace_factor=pace.factor_for("en"),
        )
    if whiteboard.narrator == "edge_tts":
        return EdgeTTSNarrator(
            voice=whiteboard.edge_tts_voice_en,
            language="en",
            ffmpeg_path=settings.media.ffmpeg_path,
            rate=_edge_rate_with_pace(
                whiteboard.edge_tts_rate_en, pace.factor_for("en")
            ),
            pitch=whiteboard.edge_tts_pitch_en,
            chunk_pause_ms=whiteboard.edge_tts_chunk_pause_ms,
        )
    if whiteboard.narrator == "windows_sapi":
        return WindowsSapiNarrator(rate=whiteboard.tts_rate)
    if whiteboard.narrator == "ffmpeg_flite":
        return FliteNarrator(ffmpeg_path=settings.media.ffmpeg_path)
    raise ConfigurationError(
        f"Unsupported narrator configuration: {whiteboard.narrator!r}",
        details={"narrator": whiteboard.narrator},
    )


def build_provider(
    settings: AppSettings,
    media_tools: FFmpegTools,
    *,
    narrator: NarrationSynthesizer | None = None,
    language: str = "en",
) -> AudiovisualGenerationProvider:
    provider_id = settings.provider.id
    if provider_id == "deterministic_whiteboard":
        whiteboard = settings.provider.whiteboard
        return DeterministicWhiteboardProvider(
            media_tools=media_tools,
            narrator=narrator or build_narrator(settings, language),
            width=whiteboard.width,
            height=whiteboard.height,
            fps=whiteboard.fps,
            preset=whiteboard.preset,
            crf=whiteboard.crf,
            premium_visuals=settings.planning.professional_visuals,
        )
    if provider_id == "gemini_omni":
        gemini = settings.provider.gemini
        api_key = (
            settings.provider.gemini_api_key.get_secret_value()
            if settings.provider.gemini_api_key is not None
            else None
        )
        return GeminiOmniProvider(
            api_key=api_key,
            model=gemini.model,
            aspect_ratio=gemini.aspect_ratio,
            resolution=gemini.resolution,
        )
    raise ConfigurationError(
        f"Unsupported provider: {provider_id!r}",
        details={"provider": provider_id},
    )


def build_llm_client(
    settings: AppSettings,
    *,
    client: Any | None = None,
) -> (
    OpenCodeGoLLMClient
    | GeminiLLMClient
    | GroqLLMClient
    | OllamaLLMClient
):
    """Construct the configured structured-output LLM adapter.

    OpenCode Go is the default. ``client`` injects a fake or alternate transport
    for tests. Production callers omit it; credentials then come only from the
    provider's environment variable.
    """
    llm = settings.llm
    common = dict(
        max_attempts=llm.max_attempts,
        timeout_seconds=llm.timeout_seconds,
        max_output_tokens=llm.max_output_tokens,
        backoff_base_seconds=llm.backoff_base_seconds,
        backoff_max_seconds=llm.backoff_max_seconds,
        backoff_jitter_seconds=llm.backoff_jitter_seconds,
        client=client,
    )
    if llm.provider == "opencode_go":
        api_key = (
            settings.provider.opencode_api_key.get_secret_value()
            if settings.provider.opencode_api_key is not None
            else None
        )
        return OpenCodeGoLLMClient(
            api_key=api_key,
            model=llm.opencode_model,
            base_url=llm.opencode_base_url,
            max_job_cost_usd=llm.max_job_cost_usd,
            reasoning=llm.opencode_reasoning,
            **common,
        )
    if llm.provider == "gemini":
        api_key = (
            settings.provider.gemini_api_key.get_secret_value()
            if settings.provider.gemini_api_key is not None
            else None
        )
        return GeminiLLMClient(
            api_key=api_key,
            model=llm.model,
            **common,
        )
    if llm.provider == "groq":
        api_key = (
            settings.provider.groq_api_key.get_secret_value()
            if settings.provider.groq_api_key is not None
            else None
        )
        return GroqLLMClient(
            api_key=api_key,
            model=llm.groq_model,
            **common,
            tpm_budget=int(os.environ.get("AIVG_GROQ_TPM_BUDGET", "0")),
            tpm_window_seconds=float(
                os.environ.get("AIVG_GROQ_TPM_WINDOW_SECONDS", "60")
            ),
        )
    if llm.provider == "ollama":
        return OllamaLLMClient(
            model=llm.ollama_model,
            base_url=llm.ollama_base_url,
            max_attempts=llm.max_attempts,
            timeout_seconds=llm.timeout_seconds,
            max_output_tokens=llm.max_output_tokens,
            temperature=llm.temperature,
            transport=client if callable(client) else None,
        )
    raise ConfigurationError(
        f"Unsupported LLM provider: {llm.provider!r}",
        details={"provider": llm.provider},
    )


def capabilities_dict(provider: AudiovisualGenerationProvider) -> dict[str, Any]:
    capabilities: ProviderCapabilities = provider.capabilities
    return capabilities.model_dump(mode="json")


__all__ = [
    "build_llm_client",
    "build_narrator",
    "build_provider",
    "capabilities_dict",
]
