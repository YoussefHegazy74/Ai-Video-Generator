"""Mixed Egyptian-Arabic and English technical narration for Edge TTS.

Arabic explanatory spans are synthesized with an Egyptian Arabic neural voice.
Latin-script technical spans are synthesized with an English neural voice and
stitched back into sentence-level audio. The renderer still receives one audio
file per narration segment with measured sentence boundaries.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import edge_tts
from pydub import AudioSegment as PydubAudioSegment
from pydub.exceptions import CouldntDecodeError

from ..agents.scene_planning.errors import ScenePlanningError
from ..core.settings import Settings
from ..models.scene import SceneScript
from ..video.scene_contract import ScenePackage
from .glossary import (
    ARABIC_VOICE,
    ENGLISH_TECH_VOICE,
    spoken_english_text,
)
from .tts_helpers import split_mixed_spans, split_sentences


class MixedTTSError(ScenePlanningError):
    """Raised when mixed-language narration cannot be produced."""


@dataclass(frozen=True, slots=True)
class WordTiming:
    text: str
    offset_seconds: float
    duration_seconds: float


@dataclass(frozen=True, slots=True)
class SpanAudio:
    text: str
    language: str
    duration_seconds: float
    rms_dbfs: float


@dataclass(frozen=True, slots=True)
class StitchedSentence:
    text: str
    start_seconds: float
    duration_seconds: float
    spans: tuple[SpanAudio, ...]


class MixedLanguageTTSService:
    """Synthesize Arabic narration with English-voice technical spans.

    The service caches every synthesized span by voice, speech rate, volume and
    text so retries or checkpoint recovery never repeat a network request for
    an identical span. Sentence boundaries are derived from the actual stitched
    PCM durations, not from estimated word counts.
    """

    def __init__(
        self,
        settings: Settings,
        *,
        arabic_voice: str = ARABIC_VOICE,
        english_voice: str = ENGLISH_TECH_VOICE,
        cache_dir: Path | None = None,
    ) -> None:
        self._settings = settings
        self._arabic_voice = arabic_voice
        self._english_voice = english_voice
        self._cache_dir = cache_dir
        self._ffmpeg = settings.ffmpeg_exe
        self._last_request_at = 0.0
        self._min_request_interval = 0.55
        if self._ffmpeg:
            PydubAudioSegment.converter = self._ffmpeg

    @property
    def arabic_voice(self) -> str:
        return self._arabic_voice

    @property
    def english_voice(self) -> str:
        return self._english_voice

    def synthesize_scene(
        self, package: ScenePackage, lesson_dir: Path
    ) -> "SceneAudio":
        from ..tts.edge_tts_provider import AudioSegment, SceneAudio, SentenceBoundary

        script: SceneScript = package.script
        audio_dir = lesson_dir / "audio" / package.scene_id
        audio_dir.mkdir(parents=True, exist_ok=True)
        cache_dir = self._cache_dir or (lesson_dir / "tts_cache")
        cache_dir.mkdir(parents=True, exist_ok=True)
        segments: list[AudioSegment] = []
        voice_label = f"{self._arabic_voice} + {self._english_voice}"

        for segment in script.segments:
            mp3_path = audio_dir / f"{segment.segment_id}.mp3"
            boundaries, duration = self._synthesize_segment(
                segment.text, mp3_path, cache_dir
            )
            segments.append(
                AudioSegment(
                    segment_id=segment.segment_id,
                    path=mp3_path,
                    relative_path=mp3_path.relative_to(lesson_dir).as_posix(),
                    duration_seconds=duration,
                    text=segment.text,
                    provider="edge-tts-mixed",
                    voice=voice_label,
                    sentence_boundaries=tuple(
                        SentenceBoundary(
                            start_seconds=item.start_seconds,
                            duration_seconds=item.duration_seconds,
                            text=item.text,
                        )
                        for item in boundaries
                    ),
                )
            )
        return SceneAudio(
            scene_id=package.scene_id,
            segments=segments,
            provider="edge-tts-mixed",
            voice=voice_label,
        )

    def _synthesize_segment(
        self, text: str, output: Path, cache_dir: Path
    ) -> tuple[list[StitchedSentence], float]:
        sentences = split_sentences(text)
        if not sentences:
            raise MixedTTSError("narration segment has no speakable sentence")
        stitched: list[StitchedSentence] = []
        combined = PydubAudioSegment.silent(
            duration=0, frame_rate=24_000
        ).set_channels(1)
        cursor_ms = 0
        for sentence_index, sentence in enumerate(sentences):
            spans = split_mixed_spans(sentence)
            if not spans:
                continue
            sentence_audio = PydubAudioSegment.silent(
                duration=0, frame_rate=24_000
            ).set_channels(1)
            span_metadata: list[SpanAudio] = []
            for span_index, span in enumerate(spans):
                if span.language == "ar":
                    voice = self._arabic_voice
                    spoken = span.text
                else:
                    voice = self._english_voice
                    spoken = spoken_english_text(span.text)
                span_audio = self._synthesize_span(
                    spoken, voice, cache_dir
                )
                if span_audio is None:
                    continue
                span_metadata.append(
                    SpanAudio(
                        text=span.text,
                        language=span.language,
                        duration_seconds=round(
                            len(span_audio) / 1000.0, 4
                        ),
                        rms_dbfs=round(span_audio.dBFS, 2),
                    )
                )
                if span_index > 0:
                    sentence_audio += PydubAudioSegment.silent(
                        duration=45, frame_rate=24_000
                    ).set_channels(1)
                sentence_audio += span_audio
            if not span_metadata:
                continue
            # A short sentence pause keeps the two voices from colliding while
            # preserving a continuous educational cadence.
            trailing_ms = 170 if sentence_index < len(sentences) - 1 else 90
            sentence_audio += PydubAudioSegment.silent(
                duration=trailing_ms, frame_rate=24_000
            ).set_channels(1)
            if sentence_audio.frame_rate != 24_000:
                sentence_audio = sentence_audio.set_frame_rate(24_000)
            sentence_duration = len(sentence_audio) / 1000.0
            stitched.append(
                StitchedSentence(
                    text=sentence,
                    start_seconds=round(cursor_ms / 1000.0, 4),
                    duration_seconds=round(sentence_duration, 4),
                    spans=tuple(span_metadata),
                )
            )
            combined += sentence_audio
            cursor_ms = len(combined)

        if not stitched or len(combined) == 0:
            raise MixedTTSError("mixed TTS produced no speakable audio")
        output.parent.mkdir(parents=True, exist_ok=True)
        combined.export(
            output,
            format="mp3",
            bitrate="64k",
            parameters=["-ar", "24000", "-ac", "1"],
        )
        if not output.is_file() or output.stat().st_size < 1_000:
            raise MixedTTSError("mixed TTS produced an empty audio file")
        return stitched, round(len(combined) / 1000.0, 4)

    def _synthesize_span(
        self, text: str, voice: str, cache_dir: Path
    ) -> PydubAudioSegment | None:
        clean = text.strip()
        if voice == self._arabic_voice:
            # A leading comma/question mark after a preceding English term can
            # make the free Arabic endpoint reject an otherwise valid short
            # span. The pause is represented by the inter-span silence instead.
            stripped = re.sub(r"^[\s،,;؛:.!?؟\-–—]+", "", clean)
            if stripped:
                clean = stripped
        if not clean or not re.search(r"[A-Za-z0-9\u0600-\u06FF]", clean):
            return None
        key = hashlib.sha256(
            "|".join(
                (
                    "mixed-tts-v2",
                    voice,
                    self._settings.tts_rate,
                    self._settings.tts_volume,
                    clean,
                )
            ).encode("utf-8")
        ).hexdigest()[:32]
        cached = cache_dir / f"{key}.mp3"
        if not cached.is_file() or cached.stat().st_size < 1_000:
            if voice == self._arabic_voice:
                self._synthesize_arabic_span(clean, voice, cached)
            else:
                self._synthesize_edge(clean, voice, cached)
        try:
            audio = self._decode_to_pcm(cached)
        except (CouldntDecodeError, OSError, subprocess.SubprocessError) as exc:
            raise MixedTTSError(
                f"could not decode synthesized span: {exc}"
            ) from exc
        if len(audio) == 0:
            raise MixedTTSError("synthesized span has zero duration")
        # Edge utterances carry roughly a second of trailing silence. Remove
        # only leading/trailing silence; internal pauses and prosody stay intact.
        try:
            audio = audio.strip_silence(
                silence_len=100,
                silence_thresh=-42,
                padding=55,
            )
        except Exception:  # noqa: BLE001 - keep the untrimmed audio on failure
            pass
        # Keep the two neural voices at a comparable level without crushing
        # natural dynamics. Edge output is already fairly consistent; the gain
        # is bounded so a quiet span cannot be blown up into noise.
        target_rms = -20.0
        dbfs = float(audio.dBFS) if audio.dBFS != float("-inf") else target_rms
        gain = max(-7.0, min(7.0, target_rms - dbfs))
        if abs(gain) >= 0.5:
            audio = audio.apply_gain(gain)
        return audio

    def _decode_to_pcm(self, path: Path) -> PydubAudioSegment:
        """Decode an MP3 with the bundled FFmpeg without requiring ffprobe."""
        if not self._ffmpeg:
            raise MixedTTSError(
                "FFmpeg is required to decode mixed-language TTS audio"
            )
        wav_path = path.with_suffix(".decode.wav")
        command = [
            self._ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(path),
            "-ar",
            "24000",
            "-ac",
            "1",
            "-sample_fmt",
            "s16",
            str(wav_path),
        ]
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=90,
            )
            if result.returncode != 0 or not wav_path.is_file():
                raise MixedTTSError(
                    "FFmpeg decode failed: "
                    + (result.stderr or "")[-500:]
                )
            return PydubAudioSegment.from_wav(str(wav_path))
        finally:
            try:
                wav_path.unlink(missing_ok=True)
            except OSError:
                pass

    def _synthesize_arabic_span(
        self, text: str, voice: str, output: Path
    ) -> None:
        """Synthesize Arabic with a carrier word for unstable short spans.

        The free Edge endpoint intermittently returns no audio for short Arabic
        spans that end in a bare definite-article marker (for example
        ``الـ``). A direct attempt is preferred for natural prosody; if it
        fails, a two-word carrier is appended and trimmed using measured word
        boundaries so the spoken content still contains only the original
        Arabic span.
        """
        output.parent.mkdir(parents=True, exist_ok=True)
        output.unlink(missing_ok=True)
        if not self._needs_carrier(text):
            try:
                self._synthesize_edge(text, voice, output, attempts=1)
                return
            except MixedTTSError:
                pass

        carrier = "طيب كده."
        last_error: Exception | None = None
        for attempt in range(4):
            temp = output.with_suffix(f".carrier{attempt}.mp3")
            try:
                boundaries = self._synthesize_edge(
                    f"{text} {carrier}",
                    voice,
                    temp,
                    attempts=1,
                    word_boundaries=True,
                )
                carrier_start = self._carrier_start_seconds(boundaries)
                if carrier_start is None:
                    raise MixedTTSError(
                        "carrier word boundary was not returned"
                    )
                audio = self._decode_to_pcm(temp)
                trim_ms = max(
                    80,
                    min(
                        len(audio) - 20,
                        round(carrier_start * 1000.0) - 25,
                    ),
                )
                trimmed = audio[:trim_ms] + PydubAudioSegment.silent(
                    duration=30, frame_rate=24_000
                ).set_channels(1)
                trimmed.export(
                    output,
                    format="mp3",
                    bitrate="64k",
                    parameters=["-ar", "24000", "-ac", "1"],
                )
                temp.unlink(missing_ok=True)
                if output.stat().st_size >= 1_000:
                    return
                raise MixedTTSError("trimmed Arabic span was empty")
            except Exception as exc:  # noqa: BLE001 - provider boundary
                last_error = exc
                for candidate in (temp, output):
                    try:
                        candidate.unlink(missing_ok=True)
                    except OSError:
                        pass
                if attempt < 3:
                    time.sleep(1.0 * (attempt + 1))
        # A final direct retry handles transient provider throttling and avoids
        # losing a segment when the carrier form happened to be rejected.
        try:
            self._synthesize_edge(text, voice, output, attempts=2)
            return
        except MixedTTSError as exc:
            last_error = exc
        # The free Edge endpoint occasionally throttles a single voice for a
        # short window. Let the window expire instead of aborting a 20-minute
        # lesson; this path is rare and only runs after normal retries fail.
        for attempt in range(6):
            time.sleep(8.0 + 4.0 * attempt)
            try:
                self._synthesize_edge(text, voice, output, attempts=1)
                return
            except MixedTTSError as exc:
                last_error = exc
        raise MixedTTSError(
            f"Arabic span failed after throttling cooldown: {last_error}"
        )

    @staticmethod
    def _needs_carrier(text: str) -> bool:
        """Short Arabic particles are more reliable with a carrier word."""
        stripped = text.strip()
        if not stripped:
            return False
        words = re.findall(r"[\u0600-\u06FF]+", stripped)
        if len(words) <= 4:
            return True
        if re.search(
            r"(?:الـ|بـ|لـ|والـ|للـ|من|في|على|عن|مع|إلى|بعد|قبل)[.!؟،؛:]?$",
            stripped,
        ):
            return True
        return False

    @staticmethod
    def _carrier_start_seconds(
        boundaries: tuple[WordTiming, ...]
    ) -> float | None:
        if not boundaries:
            return None
        if len(boundaries) >= 2:
            # The carrier is always the final two spoken words; the first of
            # them is the second-to-last measured boundary. This is more robust
            # than searching for a carrier word that may also occur in the
            # original narration.
            return boundaries[-2].offset_seconds
        return None

    def _synthesize_edge(
        self,
        text: str,
        voice: str,
        output: Path,
        *,
        attempts: int = 3,
        word_boundaries: bool = False,
    ) -> tuple[WordTiming, ...]:
        last_error: Exception | None = None
        output.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(max(1, attempts)):
            try:
                elapsed = time.monotonic() - self._last_request_at
                if elapsed < self._min_request_interval:
                    time.sleep(self._min_request_interval - elapsed)
                self._last_request_at = time.monotonic()
                communicate = edge_tts.Communicate(
                    text,
                    voice,
                    rate=self._settings.tts_rate,
                    volume=self._settings.tts_volume,
                    boundary=(
                        "WordBoundary" if word_boundaries else "SentenceBoundary"
                    ),
                )
                boundaries: list[WordTiming] = []

                async def stream_to_file() -> None:
                    with output.open("wb") as handle:
                        async for chunk in communicate.stream():
                            if chunk["type"] == "audio":
                                handle.write(chunk["data"])
                            elif chunk["type"] == "WordBoundary":
                                boundaries.append(
                                    WordTiming(
                                        text=str(chunk.get("text") or ""),
                                        offset_seconds=float(
                                            chunk.get("offset", 0)
                                        )
                                        / 10_000_000.0,
                                        duration_seconds=float(
                                            chunk.get("duration", 0)
                                        )
                                        / 10_000_000.0,
                                    )
                                )

                asyncio.run(stream_to_file())
                if not output.is_file() or output.stat().st_size < 1_000:
                    raise MixedTTSError("edge-tts produced an empty span")
                return tuple(boundaries)
            except Exception as exc:  # noqa: BLE001 - provider boundary
                last_error = exc
                output.unlink(missing_ok=True)
                if attempt < attempts - 1:
                    time.sleep(2.0 * (attempt + 1))
        raise MixedTTSError(f"edge-tts span failed after retries: {last_error}")

    @staticmethod
    def _mp3_duration(path: Path) -> float:
        from mutagen.mp3 import MP3

        return float(MP3(path).info.length)


__all__ = [
    "MixedLanguageTTSService",
    "MixedTTSError",
    "SpanAudio",
    "StitchedSentence",
    "WordTiming",
]
