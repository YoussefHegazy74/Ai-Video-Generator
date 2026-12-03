"""Edge TTS narration with a Windows SAPI offline fallback."""

from __future__ import annotations

import asyncio
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import edge_tts
from mutagen.mp3 import MP3
from mutagen.wave import WAVE

from ..agents.scene_planning.errors import ScenePlanningError
from ..core.settings import Settings
from ..ingestion.content_normalizer import normalize_for_speech
from ..models.scene import SceneScript
from ..video.scene_contract import ScenePackage


class TTSError(ScenePlanningError):
    """Raised when narration cannot be synthesized."""


@dataclass(frozen=True, slots=True)
class SentenceBoundary:
    start_seconds: float
    duration_seconds: float
    text: str

    def to_dict(self) -> dict[str, object]:
        return {
            "start_seconds": round(self.start_seconds, 4),
            "duration_seconds": round(self.duration_seconds, 4),
            "text": self.text,
        }


@dataclass(slots=True)
class AudioSegment:
    segment_id: str
    path: Path
    relative_path: str
    duration_seconds: float
    text: str
    provider: str
    voice: str
    sentence_boundaries: tuple[SentenceBoundary, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "segment_id": self.segment_id,
            "path": str(self.path),
            "relative_path": self.relative_path,
            "duration_seconds": round(self.duration_seconds, 4),
            "text": self.text,
            "provider": self.provider,
            "voice": self.voice,
            "sentence_boundaries": [
                boundary.to_dict() for boundary in self.sentence_boundaries
            ],
        }


@dataclass(slots=True)
class SceneAudio:
    scene_id: str
    segments: list[AudioSegment]
    provider: str
    voice: str

    @property
    def total_duration_seconds(self) -> float:
        return sum(segment.duration_seconds for segment in self.segments)

    def to_dict(self) -> dict[str, object]:
        return {
            "scene_id": self.scene_id,
            "provider": self.provider,
            "voice": self.voice,
            "total_duration_seconds": round(self.total_duration_seconds, 4),
            "segments": [segment.to_dict() for segment in self.segments],
        }


class EdgeTTSService:
    """Synthesize one audio file per narration segment."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _voice(self, language: str) -> str:
        return self._settings.voice_for_language(language)

    def synthesize_scene(self, package: ScenePackage, lesson_dir: Path) -> SceneAudio:
        script: SceneScript = package.script
        voice = self._voice(script.language)
        audio_dir = lesson_dir / "audio" / package.scene_id
        audio_dir.mkdir(parents=True, exist_ok=True)
        segments: list[AudioSegment] = []
        provider = "edge-tts"

        for segment in script.segments:
            text = normalize_for_speech(segment.text)
            if not text.strip():
                raise TTSError(
                    f"segment '{segment.segment_id}' has no speakable narration"
                )
            mp3_path = audio_dir / f"{segment.segment_id}.mp3"
            try:
                boundaries = self._synthesize_edge(text, voice, mp3_path)
                duration = self._mp3_duration(mp3_path)
                segment_provider = "edge-tts"
                segment_voice = voice
            except Exception as edge_error:
                if self._settings.tts_fallback != "windows_sapi":
                    raise TTSError(
                        f"edge-tts failed for {package.scene_id}/"
                        f"{segment.segment_id}: {edge_error}"
                    ) from edge_error
                wav_path = audio_dir / f"{segment.segment_id}.wav"
                self._synthesize_sapi(text, wav_path)
                duration = self._wav_duration(wav_path)
                mp3_path = wav_path
                segment_provider = "windows-sapi"
                segment_voice = "Windows SAPI"
                boundaries = ()

            segments.append(
                AudioSegment(
                    segment_id=segment.segment_id,
                    path=mp3_path,
                    relative_path=mp3_path.relative_to(lesson_dir).as_posix(),
                    duration_seconds=duration,
                    text=segment.text,
                    provider=segment_provider,
                    voice=segment_voice,
                    sentence_boundaries=tuple(boundaries),
                )
            )
            provider = segment_provider
        return SceneAudio(package.scene_id, segments, provider, voice)

    def _synthesize_edge(
        self, text: str, voice: str, output: Path
    ) -> list[SentenceBoundary]:
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                communicate = edge_tts.Communicate(
                    text,
                    voice,
                    rate=self._settings.tts_rate,
                    volume=self._settings.tts_volume,
                    boundary="SentenceBoundary",
                )

                async def stream_to_file() -> list[SentenceBoundary]:
                    boundaries: list[SentenceBoundary] = []
                    with output.open("wb") as handle:
                        async for chunk in communicate.stream():
                            if chunk["type"] == "audio":
                                handle.write(chunk["data"])
                            elif chunk["type"] == "SentenceBoundary":
                                boundaries.append(
                                    SentenceBoundary(
                                        # Edge returns 100-nanosecond units.
                                        start_seconds=float(chunk["offset"])
                                        / 10_000_000.0,
                                        duration_seconds=float(chunk["duration"])
                                        / 10_000_000.0,
                                        text=str(chunk.get("text") or ""),
                                    )
                                )
                    return boundaries

                boundaries = asyncio.run(stream_to_file())
                if not output.is_file() or output.stat().st_size < 1_000:
                    raise TTSError("edge-tts produced an empty audio file")
                return boundaries
            except Exception as exc:
                last_error = exc
                output.unlink(missing_ok=True)
                if attempt < 2:
                    time.sleep(2.0 * (attempt + 1))
        raise TTSError(f"edge-tts failed after retries: {last_error}")

    def _synthesize_sapi(self, text: str, output: Path) -> None:
        text_path = output.with_suffix(".txt")
        text_path.write_text(text, encoding="utf-8")
        escaped_output = str(output).replace("'", "''")
        escaped_text = str(text_path).replace("'", "''")
        script = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"$s.SetOutputToWaveFile('{escaped_output}'); "
            f"$text = Get-Content -Raw -LiteralPath '{escaped_text}'; "
            "$s.Speak($text); $s.Dispose();"
        )
        result = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                script,
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0 or not output.is_file():
            raise TTSError(
                f"Windows SAPI failed: {result.stderr.strip()[:500]}"
            )
        text_path.unlink(missing_ok=True)

    @staticmethod
    def _mp3_duration(path: Path) -> float:
        return float(MP3(path).info.length)

    @staticmethod
    def _wav_duration(path: Path) -> float:
        return float(WAVE(path).info.length)


__all__ = ["AudioSegment", "EdgeTTSService", "SceneAudio", "TTSError"]
