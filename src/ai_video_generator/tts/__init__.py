"""Text-to-speech services."""

from .edge_tts_provider import (
    AudioSegment,
    EdgeTTSService,
    SceneAudio,
    SentenceBoundary,
    TTSError,
)

__all__ = [
    "AudioSegment",
    "EdgeTTSService",
    "SceneAudio",
    "SentenceBoundary",
    "TTSError",
]
