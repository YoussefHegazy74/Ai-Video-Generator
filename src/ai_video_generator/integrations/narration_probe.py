"""Measure real local TTS duration before scene packaging."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Callable

from ..core.settings import AppSettings
from ..video.media_probe import FFmpegTools
from .narration_synthesizer import NarrationSynthesizer
from .speech_text import normalize_for_speech


class NarrationDurationProbe:
    """Synthesize narration to a temporary WAV and return its real duration."""

    def __init__(
        self,
        narrator: NarrationSynthesizer,
        media_tools: FFmpegTools,
        *,
        timeout_seconds: float = 180.0,
    ) -> None:
        self.narrator = narrator
        self.media_tools = media_tools
        self.timeout_seconds = timeout_seconds

    def __call__(self, text: str) -> float:
        if not text.strip():
            return 0.0
        with tempfile.TemporaryDirectory(prefix="aivg-tts-probe-") as directory:
            path = Path(directory) / "narration.wav"
            self.narrator.synthesize(
                normalize_for_speech(text),
                path,
                timeout_seconds=self.timeout_seconds,
            )
            info = self.media_tools.probe(path)
            return float(info.duration_seconds)


def build_narration_probe(
    settings: AppSettings, language: str = "en"
) -> Callable[[str], float]:
    from .provider_factory import build_narrator

    return NarrationDurationProbe(
        build_narrator(settings, language),
        FFmpegTools(
            settings.media.ffmpeg_path,
            settings.media.ffprobe_path,
            timeout_seconds=settings.media.probe_timeout_seconds,
        ),
    )


__all__ = ["NarrationDurationProbe", "build_narration_probe"]
