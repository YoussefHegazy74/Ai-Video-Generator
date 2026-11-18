"""Configuration-driven construction of audiovisual providers.

The factory never makes a paid call. It only constructs an adapter and optional
local tools; callers must invoke ``check_ready`` before generation.
"""

from __future__ import annotations

import os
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
from ai_video_generator.integrations.groq_llm_client import GroqLLMClient
from ai_video_generator.integrations.ollama_llm_client import OllamaLLMClient
from ai_video_generator.integrations.narration_synthesizer import (
    AutoNarrator,
    FliteNarrator,
    NarrationSynthesizer,
    WindowsSapiNarrator,
)
from ai_video_generator.video.media_probe import FFmpegTools


def build_narrator(settings: AppSettings) -> NarrationSynthesizer:
    whiteboard = settings.provider.whiteboard
    if whiteboard.narrator == "auto":
        return AutoNarrator(
            ffmpeg_path=settings.media.ffmpeg_path,
            rate=whiteboard.tts_rate,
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
) -> AudiovisualGenerationProvider:
    provider_id = settings.provider.id
    if provider_id == "deterministic_whiteboard":
        whiteboard = settings.provider.whiteboard
        return DeterministicWhiteboardProvider(
            media_tools=media_tools,
            narrator=narrator or build_narrator(settings),
            width=whiteboard.width,
            height=whiteboard.height,
            fps=whiteboard.fps,
            preset=whiteboard.preset,
            crf=whiteboard.crf,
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
) -> GeminiLLMClient | GroqLLMClient | OllamaLLMClient:
    """Construct the configured structured-output LLM adapter.

    ``client`` injects a fake or alternate SDK transport for tests. Production
    callers omit it; credentials then come only from the provider's environment
    variable.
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
