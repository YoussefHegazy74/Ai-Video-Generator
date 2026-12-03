"""Audio-only refinement for the existing Arabic v4 lesson.

This module rebuilds narration from the exact saved text and sentence timings.
It never plans, localizes, draws, or renders video. Arabic spans use the
existing Egyptian voice; English technical spans use a closely matched English
voice with acronym and formula pronunciation normalization. Every sentence is
fitted to its original boundary so the existing visuals remain synchronized.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import subprocess
import time
import wave
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

import edge_tts
import numpy as np

from .glossary import spoken_english_text
from .tts_helpers import MixedSpan, split_mixed_spans

ARABIC_VOICE = "ar-EG-ShakirNeural"
ENGLISH_VOICE = "en-GB-RyanNeural"
PROFILE_VERSION = "phase11-v2"
DEFAULT_SAMPLE_RATE = 24_000
DEFAULT_MAX_SPEEDUP = 1.25
DEFAULT_TARGET_RMS_DBFS = -20.0
LOGGER = logging.getLogger(__name__)
_RATE_VARIANTS = (0, 1, -1, 2, -2, 3, -3)
_LEGACY_PROFILE = "mixed-tts-v2"
_LEGACY_ARABIC_PUNCT = re.compile(
    r"^[\s،,;؛:.!?…\-—]+"
)


class AudioRefinementError(RuntimeError):
    """Raised when narration cannot be rebuilt safely."""


@dataclass(frozen=True, slots=True)
class SpeechProfile:
    arabic_voice: str = ARABIC_VOICE
    english_voice: str = ENGLISH_VOICE
    arabic_rate_percent: float = 0.0
    english_rate_percent: float = 5.0
    volume_percent: float = 0.0
    arabic_pitch_hz: float = 0.0
    english_pitch_hz: float = -8.0
    inter_span_gap_ms: int = 8
    trim_padding_ms: int = 20
    target_rms_dbfs: float = DEFAULT_TARGET_RMS_DBFS
    max_speedup: float = DEFAULT_MAX_SPEEDUP
    sample_rate: int = DEFAULT_SAMPLE_RATE

    def rate_for(self, language: str) -> float:
        return (
            self.english_rate_percent
            if language == "en"
            else self.arabic_rate_percent
        )

    def pitch_for(self, language: str) -> float:
        return (
            self.english_pitch_hz
            if language == "en"
            else self.arabic_pitch_hz
        )


@dataclass(frozen=True, slots=True)
class SpeechSpan:
    original_text: str
    tts_text: str
    language: str
    voice: str
    rate_percent: float
    pitch_hz: float = 0.0
    pause_after_ms: int = 0


@dataclass(frozen=True, slots=True)
class NarrationSentence:
    scene_id: str
    segment_id: str
    sentence_index: int
    text: str
    spans: tuple[SpeechSpan, ...]
    start_seconds: float
    duration_seconds: float
    segment_start_seconds: float
    segment_duration_seconds: float
    boundary_index: int

    @property
    def end_seconds(self) -> float:
        return self.start_seconds + self.duration_seconds

    @property
    def tts_text(self) -> str:
        return " ".join(span.tts_text for span in self.spans)


@dataclass(slots=True)
class SentenceSynthesis:
    sentence: NarrationSentence
    path: Path
    natural_seconds: float
    fitted_seconds: float
    atempo: float
    arabic_rate: float
    english_rate: float
    attempt: int


@dataclass(slots=True)
class RefinementReport:
    status: str = "pending"
    profile: dict[str, Any] = field(default_factory=dict)
    timeline: list[dict[str, Any]] = field(default_factory=list)
    synthesis: list[dict[str, Any]] = field(default_factory=list)
    assembly: dict[str, Any] = field(default_factory=dict)
    candidate: dict[str, Any] = field(default_factory=dict)
    validation: dict[str, Any] = field(default_factory=dict)
    replacement: dict[str, Any] = field(default_factory=dict)
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "profile": self.profile,
            "timeline": self.timeline,
            "synthesis": self.synthesis,
            "assembly": self.assembly,
            "candidate": self.candidate,
            "validation": self.validation,
            "replacement": self.replacement,
            "error": self.error,
        }


_MATH_EXACT: tuple[tuple[str, str], ...] = (
    (
        "attention = softmax(Q K-transpose / sqrt(d_k)) V.",
        "attention equals softmax of Q K transpose divided by square root of d k, times V.",
    ),
    (
        "y = f(w1*x1 + w2*x2 + ... + wn*xn + b).",
        "y equals f of w one times x one plus w two times x two plus and so on plus w n times x n plus b.",
    ),
    ("max(0, x):", "max of zero and x:"),
    ("Recall@k", "Recall at k"),
    ("Precision@k", "Precision at k"),
)

_MATH_GENERIC: tuple[tuple[str, str], ...] = (
    ("Q K-transpose", "Q K transpose"),
    ("d_k", "d k"),
    ("w1", "w one"),
    ("x1", "x one"),
    ("w2", "w two"),
    ("x2", "x two"),
    ("wn", "w n"),
    ("xn", "x n"),
    ("L1", "L one"),
    ("L2", "L two"),
    ("...", " and so on "),
    ("@", " at "),
    ("_", " "),
    ("=", " equals "),
    ("*", " times "),
    ("+", " plus "),
    ("/", " divided by "),
    ("sqrt(", "square root of "),
    ("softmax(", "softmax of "),
    ("f(", "f of "),
    ("(", " "),
    (")", " "),
)

_LEADING_ARABIC_PUNCT = re.compile(
    r"^[\s\u060C\u061B\u061F,;:.!?\-–—]+"
)


def normalize_span_tts(text: str, language: str) -> str:
    """Return TTS-only text without changing the saved narration."""
    clean = " ".join(text.split())
    if not clean:
        return ""
    if language == "ar":
        return clean
    for source, target in _MATH_EXACT:
        clean = clean.replace(source, target)
    for source, target in _MATH_GENERIC:
        clean = clean.replace(source, target)
    clean = spoken_english_text(clean)
    clean = re.sub(r"\s+([,.;:!?])", r"\1", clean)
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean


def _pause_for_punctuation(punctuation: str) -> int:
    if any(mark in punctuation for mark in ("?", "!", ".")):
        return 120
    if any(mark in punctuation for mark in (":", ";", "،", ",")):
        return 50
    return 30


def _span_objects(
    text: str,
    profile: SpeechProfile,
) -> tuple[SpeechSpan, ...]:
    spans: list[SpeechSpan] = []
    for mixed in split_mixed_spans(text):
        tts_text = normalize_span_tts(mixed.text, mixed.language)
        if not tts_text:
            continue
        pause_after = 0
        if mixed.language == "ar":
            match = _LEADING_ARABIC_PUNCT.match(tts_text)
            if match:
                punctuation = match.group(0)
                tts_text = tts_text[match.end() :].strip()
                if spans and not spans[-1].tts_text.rstrip().endswith(
                    (".", ",", "!", "?", ":", ";")
                ):
                    spans[-1] = replace(
                        spans[-1],
                        pause_after_ms=max(
                            spans[-1].pause_after_ms,
                            _pause_for_punctuation(punctuation),
                        ),
                    )
                # A leading mark on the very first span has no predecessor;
                # dropping it here only affects TTS, never the saved script.
            if not tts_text:
                continue
        spans.append(
            SpeechSpan(
                original_text=mixed.text,
                tts_text=tts_text,
                language=mixed.language,
                voice=(
                    profile.english_voice
                    if mixed.language == "en"
                    else profile.arabic_voice
                ),
                rate_percent=profile.rate_for(mixed.language),
                pitch_hz=profile.pitch_for(mixed.language),
                pause_after_ms=pause_after,
            )
        )
    return tuple(spans)


def _scene_start_frames(render_props: dict[str, Any]) -> dict[str, int]:
    cursor = int(render_props["titleDurationInFrames"])
    starts: dict[str, int] = {}
    for scene in render_props.get("scenes", []):
        scene_id = str(scene["sceneId"])
        starts[scene_id] = cursor
        cursor += int(scene["durationInFrames"])
    return starts


def build_sentences(
    narration_manifest: Sequence[dict[str, Any]],
    render_props: dict[str, Any],
    profile: SpeechProfile | None = None,
) -> list[NarrationSentence]:
    """Build exact sentence jobs from the saved manifest and render timeline."""
    profile = profile or SpeechProfile()
    fps = float(render_props["fps"])
    scene_starts = _scene_start_frames(render_props)
    scenes = {str(scene["sceneId"]): scene for scene in render_props.get("scenes", [])}
    sentences: list[NarrationSentence] = []

    if len(narration_manifest) != len(scenes):
        raise AudioRefinementError(
            "Narration and render scene counts do not match."
        )

    for scene in narration_manifest:
        scene_id = str(scene["scene_id"])
        render_scene = scenes.get(scene_id)
        if render_scene is None:
            raise AudioRefinementError(f"Render props are missing {scene_id}.")
        render_segments = {
            str(item["segmentId"]): item
            for item in render_scene.get("audioSegments", [])
        }
        manifest_segments = list(scene.get("segments", []))
        if len(manifest_segments) != len(render_segments):
            raise AudioRefinementError(
                f"{scene_id} segment counts do not match."
            )
        for segment in manifest_segments:
            segment_id = str(segment["segment_id"])
            render_segment = render_segments.get(segment_id)
            if render_segment is None:
                raise AudioRefinementError(
                    f"Render props are missing {scene_id}/{segment_id}."
                )
            segment_start = (
                scene_starts[scene_id] + int(render_segment["startFrame"])
            ) / fps
            segment_duration = float(segment["duration_seconds"])
            boundaries = list(segment.get("sentence_boundaries") or [])
            if not boundaries:
                boundaries = [
                    {
                        "start_seconds": 0.0,
                        "duration_seconds": segment_duration,
                        "text": str(segment["text"]),
                    }
                ]
            previous_end = 0.0
            for index, boundary in enumerate(boundaries):
                start = float(boundary.get("start_seconds", 0.0))
                duration = float(boundary["duration_seconds"])
                if start < -0.01 or duration <= 0:
                    raise AudioRefinementError(
                        f"{scene_id}/{segment_id} has an invalid boundary."
                    )
                if start + 0.02 < previous_end:
                    raise AudioRefinementError(
                        f"{scene_id}/{segment_id} boundaries overlap."
                    )
                if start + duration > segment_duration + 0.05:
                    raise AudioRefinementError(
                        f"{scene_id}/{segment_id} boundary exceeds its segment."
                    )
                spans = _span_objects(str(boundary["text"]), profile)
                if not spans:
                    raise AudioRefinementError(
                        f"{scene_id}/{segment_id} boundary {index} has no speech."
                    )
                sentences.append(
                    NarrationSentence(
                        scene_id=scene_id,
                        segment_id=segment_id,
                        sentence_index=index,
                        text=str(boundary["text"]),
                        spans=spans,
                        start_seconds=segment_start + start,
                        duration_seconds=duration,
                        segment_start_seconds=segment_start,
                        segment_duration_seconds=segment_duration,
                        boundary_index=index,
                    )
                )
                previous_end = start + duration
    return sentences


def timeline_payload(sentences: Iterable[NarrationSentence]) -> list[dict[str, Any]]:
    return [
        {
            "scene_id": item.scene_id,
            "segment_id": item.segment_id,
            "sentence_index": item.sentence_index,
            "text": item.text,
            "tts_text": item.tts_text,
            "start_seconds": round(item.start_seconds, 4),
            "duration_seconds": round(item.duration_seconds, 4),
            "end_seconds": round(item.end_seconds, 4),
            "segment_start_seconds": round(item.segment_start_seconds, 4),
            "segment_duration_seconds": round(item.segment_duration_seconds, 4),
            "spans": [
                {
                    "language": span.language,
                    "voice": span.voice,
                    "original_text": span.original_text,
                    "tts_text": span.tts_text,
                    "rate_percent": span.rate_percent,
                    "pitch_hz": span.pitch_hz,
                    "pause_after_ms": span.pause_after_ms,
                }
                for span in item.spans
            ],
        }
        for item in sentences
    ]


def _decode_mp3(path: Path, ffmpeg_exe: str, sample_rate: int) -> np.ndarray:
    command = [
        ffmpeg_exe,
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(path),
        "-f",
        "s16le",
        "-acodec",
        "pcm_s16le",
        "-ar",
        str(sample_rate),
        "-ac",
        "1",
        "-",
    ]
    result = subprocess.run(command, capture_output=True, timeout=120)
    if result.returncode != 0 or not result.stdout:
        raise AudioRefinementError(
            "FFmpeg could not decode synthesized speech: "
            + result.stderr.decode("utf-8", "replace")[-500:]
        )
    return np.frombuffer(result.stdout, dtype="<i2").astype(np.float32) / 32768.0


def _trim_silence(audio: np.ndarray, sample_rate: int, padding_ms: int) -> np.ndarray:
    if len(audio) == 0:
        return audio
    threshold = 10 ** (-45 / 20)
    mask = np.abs(audio) >= threshold
    if not np.any(mask):
        return audio
    first = int(np.argmax(mask))
    last = int(len(mask) - np.argmax(mask[::-1]))
    pad = max(0, int(sample_rate * padding_ms / 1000))
    first = max(0, first - pad)
    last = min(len(audio), last + pad)
    return audio[first:last]


def _level_match(audio: np.ndarray, target_dbfs: float) -> np.ndarray:
    if len(audio) == 0:
        return audio
    rms = float(np.sqrt(np.mean(audio * audio)))
    if rms <= 1e-9:
        return audio
    current = 20.0 * math.log10(rms)
    gain_db = max(-6.0, min(6.0, target_dbfs - current))
    return np.clip(audio * (10 ** (gain_db / 20)), -1.0, 1.0)


def _fade_edges(audio: np.ndarray, sample_rate: int, fade_ms: int = 5) -> np.ndarray:
    if len(audio) < 8:
        return audio
    fade = max(1, min(len(audio) // 2, int(sample_rate * fade_ms / 1000)))
    result = audio.copy()
    ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
    result[:fade] *= ramp
    result[-fade:] *= ramp[::-1]
    return result


class SpeechSynthesizer:
    """Synthesize individual bilingual spans with a bounded local cache."""

    def __init__(
        self,
        profile: SpeechProfile,
        *,
        ffmpeg_exe: str,
        cache_dir: Path,
        sleep: Callable[[float], None] = time.sleep,
        communicate_factory: Callable[..., Any] | None = None,
        min_request_interval: float = 0.8,
        legacy_arabic_cache_dir: Path | None = None,
    ) -> None:
        self.profile = profile
        self._ffmpeg = ffmpeg_exe
        self._cache_dir = cache_dir
        self._legacy_arabic_cache_dir = legacy_arabic_cache_dir
        self._sleep = sleep
        self._communicate_factory = communicate_factory or edge_tts.Communicate
        self._min_request_interval = min_request_interval
        self._last_request_at = 0.0
        self.request_log: list[dict[str, Any]] = []
        cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_path(self, text: str, voice: str, rate: float, pitch: float) -> Path:
        key = hashlib.sha256(
            "|".join(
                (
                    PROFILE_VERSION,
                    voice,
                    str(int(round(rate))),
                    str(int(round(self.profile.volume_percent))),
                    str(int(round(pitch))),
                    text,
                )
            ).encode("utf-8")
        ).hexdigest()[:32]
        return self._cache_dir / f"{key}.mp3"

    def legacy_arabic_path(self, span: SpeechSpan) -> Path | None:
        """Find the approved Shakir span audio from the original v4 run."""
        if (
            self._legacy_arabic_cache_dir is None
            or span.language != "ar"
            or span.voice != ARABIC_VOICE
        ):
            return None
        clean = span.original_text.strip()
        stripped = _LEGACY_ARABIC_PUNCT.sub("", clean)
        if stripped:
            clean = stripped
        if not clean:
            return None
        for rate in ("+0%", "+0", "0%"):
            for volume in ("+0%", "+0", "0%"):
                key = hashlib.sha256(
                    "|".join(
                        (
                            _LEGACY_PROFILE,
                            ARABIC_VOICE,
                            rate,
                            volume,
                            clean,
                        )
                    ).encode("utf-8")
                ).hexdigest()[:32]
                candidate = self._legacy_arabic_cache_dir / f"{key}.mp3"
                if candidate.is_file() and candidate.stat().st_size > 1_000:
                    return candidate
        return None

    def _request_audio(
        self, text: str, voice: str, rate: float, pitch: float
    ) -> tuple[Path, int]:
        last_error: Exception | None = None
        for attempt, delta in enumerate(_RATE_VARIANTS):
            effective_rate = max(-50, min(50, int(round(rate)) + delta))
            path = self._cache_path(
                text, voice, effective_rate, pitch
            )
            if path.is_file() and path.stat().st_size > 1_000:
                self.request_log.append(
                    {
                        "voice": voice,
                        "requested_rate": round(rate, 3),
                        "effective_rate": effective_rate,
                        "pitch_hz": pitch,
                        "cached": True,
                        "attempt": attempt + 1,
                        "text_sha256": hashlib.sha256(
                            text.encode("utf-8")
                        ).hexdigest()[:16],
                    }
                )
                return path, effective_rate
            try:
                gap = self._min_request_interval - (time.time() - self._last_request_at)
                if gap > 0:
                    self._sleep(gap)
                self._last_request_at = time.time()
                communicate = self._communicate_factory(
                    text,
                    voice,
                    rate=f"{effective_rate:+d}%",
                    volume=f"{int(round(self.profile.volume_percent)):+d}%",
                    pitch=f"{int(round(pitch)):+d}Hz",
                )

                async def stream_to_file() -> None:
                    with path.open("wb") as handle:
                        async for chunk in communicate.stream():
                            if chunk["type"] == "audio":
                                handle.write(chunk["data"])

                import asyncio

                async def stream_with_timeout() -> None:
                    await asyncio.wait_for(stream_to_file(), timeout=120)

                asyncio.run(stream_with_timeout())
                if path.is_file() and path.stat().st_size > 1_000:
                    if effective_rate != int(round(rate)):
                        LOGGER.warning(
                            "TTS rate fallback voice=%s requested=%s effective=%s",
                            voice,
                            int(round(rate)),
                            effective_rate,
                        )
                    self.request_log.append(
                        {
                            "voice": voice,
                            "requested_rate": round(rate, 3),
                            "effective_rate": effective_rate,
                            "pitch_hz": pitch,
                            "cached": False,
                            "attempt": attempt + 1,
                            "text_sha256": hashlib.sha256(
                                text.encode("utf-8")
                            ).hexdigest()[:16],
                        }
                    )
                    return path, effective_rate
                raise AudioRefinementError("edge-tts returned empty audio")
            except Exception as exc:  # noqa: BLE001 - retry bounded transport errors
                last_error = exc
                path.unlink(missing_ok=True)
                if attempt < len(_RATE_VARIANTS) - 1:
                    self._sleep(1.5 + 0.5 * attempt)
        raise AudioRefinementError(
            f"edge-tts failed for {voice}: {last_error}"
        )

    def synthesize_span(self, span: SpeechSpan, rate: float | None = None) -> np.ndarray:
        rate = span.rate_percent if rate is None else rate
        legacy = self.legacy_arabic_path(span)
        if legacy is not None:
            try:
                audio = _decode_mp3(
                    legacy, self._ffmpeg, self.profile.sample_rate
                )
                audio = _trim_silence(
                    audio,
                    self.profile.sample_rate,
                    self.profile.trim_padding_ms,
                )
                self.request_log.append(
                    {
                        "voice": span.voice,
                        "requested_rate": round(rate, 3),
                        "effective_rate": 0,
                        "pitch_hz": span.pitch_hz,
                        "cached": "legacy",
                        "attempt": 0,
                        "text_sha256": hashlib.sha256(
                            span.original_text.encode("utf-8")
                        ).hexdigest()[:16],
                    }
                )
                return _level_match(audio, self.profile.target_rms_dbfs)
            except Exception:  # noqa: BLE001 - fall back to a new request
                LOGGER.warning(
                    "Legacy Shakir span could not be decoded; synthesizing again"
                )
        path, _ = self._request_audio(
            span.tts_text, span.voice, rate, span.pitch_hz
        )
        audio = _decode_mp3(path, self._ffmpeg, self.profile.sample_rate)
        audio = _trim_silence(
            audio, self.profile.sample_rate, self.profile.trim_padding_ms
        )
        return _level_match(audio, self.profile.target_rms_dbfs)

    def synthesize_sentence(
        self,
        sentence: NarrationSentence,
        *,
        rate_adjustment: float = 0.0,
    ) -> np.ndarray:
        pieces: list[np.ndarray] = []
        gap = np.zeros(
            max(0, int(self.profile.sample_rate * self.profile.inter_span_gap_ms / 1000)),
            dtype=np.float32,
        )
        for index, span in enumerate(sentence.spans):
            if index:
                pieces.append(gap)
            rate = span.rate_percent + rate_adjustment
            pieces.append(
                _fade_edges(
                    self.synthesize_span(span, rate=rate),
                    self.profile.sample_rate,
                )
            )
            if span.pause_after_ms:
                pieces.append(
                    np.zeros(
                        max(
                            0,
                            int(
                                self.profile.sample_rate
                                * span.pause_after_ms
                                / 1000
                            ),
                        ),
                        dtype=np.float32,
                    )
                )
        if not pieces:
            raise AudioRefinementError(
                f"{sentence.scene_id}/{sentence.segment_id} has no audio."
            )
        combined = np.concatenate(pieces)
        return _fade_edges(combined, self.profile.sample_rate)


def _write_wav(path: Path, audio: np.ndarray, sample_rate: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(audio, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype("<i2").tobytes()
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm)


def _read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as handle:
        frames = handle.readframes(handle.getnframes())
    return np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0


def _atempo(
    audio: np.ndarray,
    ratio: float,
    *,
    ffmpeg_exe: str,
    sample_rate: int,
    temp_dir: Path,
) -> np.ndarray:
    if ratio <= 1.001:
        return audio
    temp_dir.mkdir(parents=True, exist_ok=True)
    source = temp_dir / "atempo-source.wav"
    output = temp_dir / "atempo-output.wav"
    _write_wav(source, audio, sample_rate)
    filters: list[str] = []
    remaining = ratio
    while remaining > 2.0:
        filters.append("atempo=2.0")
        remaining /= 2.0
    if remaining > 1.001:
        filters.append(f"atempo={remaining:.6f}")
    command = [
        ffmpeg_exe,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(source),
        "-filter:a",
        ",".join(filters),
        "-ar",
        str(sample_rate),
        "-ac",
        "1",
        str(output),
    ]
    result = subprocess.run(command, capture_output=True, timeout=180)
    if result.returncode != 0 or not output.is_file():
        raise AudioRefinementError(
            "FFmpeg atempo failed: "
            + result.stderr.decode("utf-8", "replace")[-500:]
        )
    return _read_wav(output)


def _fit_to_duration(
    audio: np.ndarray,
    target_seconds: float,
    *,
    sample_rate: int,
) -> np.ndarray:
    target = max(1, int(round(target_seconds * sample_rate)))
    if len(audio) == target:
        return audio
    if len(audio) < target:
        return np.pad(audio, (0, target - len(audio)))
    # More than a few milliseconds long: trim only trailing silence already
    # removed, so keep the exact target window.
    return audio[:target]


def _rate_for_ratio(base_rate: float, ratio: float) -> float:
    # Edge rate is a percentage of natural speed: duration scales roughly
    # inversely with (1 + rate/100).
    return max(-50.0, min(50.0, ((1.0 + base_rate / 100.0) * ratio - 1.0) * 100.0))


def fit_sentence_audio(
    synthesizer: SpeechSynthesizer,
    sentence: NarrationSentence,
    *,
    output_path: Path,
    temp_dir: Path,
) -> SentenceSynthesis:
    """Synthesize one sentence and fit it exactly into its original window."""
    target = sentence.duration_seconds
    has_english = any(span.language == "en" for span in sentence.spans)
    rate_adjustment = 0.0
    last_audio = np.zeros(0, dtype=np.float32)
    natural_seconds = 0.0
    last_ratio = 1.0
    attempt = 0
    for attempt in range(3):
        audio = synthesizer.synthesize_sentence(
            sentence, rate_adjustment=rate_adjustment
        )
        last_audio = audio
        natural_seconds = len(audio) / synthesizer.profile.sample_rate
        last_ratio = natural_seconds / target if target > 0 else 1.0
        if last_ratio <= 1.08 or not has_english:
            break
        if attempt >= 2:
            break
        # Ask edge-tts to speak faster on the next attempt instead of relying
        # on a large time-stretch.
        rate_adjustment = _rate_for_ratio(
            sentence.spans[0].rate_percent, last_ratio
        ) - sentence.spans[0].rate_percent
        if rate_adjustment > 50.0:
            break
    if last_ratio > synthesizer.profile.max_speedup:
        raise AudioRefinementError(
            f"{sentence.scene_id}/{sentence.segment_id} sentence "
            f"{sentence.sentence_index} needs {last_ratio:.2f}x speed-up; "
            f"limit is {synthesizer.profile.max_speedup:.2f}x."
        )
    if last_ratio > 1.005:
        last_audio = _atempo(
            last_audio,
            last_ratio,
            ffmpeg_exe=synthesizer._ffmpeg,
            sample_rate=synthesizer.profile.sample_rate,
            temp_dir=temp_dir,
        )
    fitted = _fit_to_duration(
        last_audio, target, sample_rate=synthesizer.profile.sample_rate
    )
    _write_wav(output_path, fitted, synthesizer.profile.sample_rate)
    return SentenceSynthesis(
        sentence=sentence,
        path=output_path,
        natural_seconds=round(natural_seconds, 4),
        fitted_seconds=round(len(fitted) / synthesizer.profile.sample_rate, 4),
        atempo=round(last_ratio if last_ratio > 1.005 else 1.0, 4),
        arabic_rate=round(
            sentence.spans[0].rate_percent + rate_adjustment, 2
        ),
        english_rate=round(
            max(
                span.rate_percent + rate_adjustment
                for span in sentence.spans
                if span.language == "en"
            )
            if any(span.language == "en" for span in sentence.spans)
            else 0.0,
            2,
        ),
        attempt=attempt + 1,
    )


def assemble_sentences(
    sentences: Sequence[NarrationSentence],
    synthesis: Sequence[SentenceSynthesis],
    *,
    total_seconds: float,
    output_path: Path,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
) -> dict[str, Any]:
    total_samples = int(round(total_seconds * sample_rate))
    track = np.zeros(total_samples, dtype=np.float32)
    placed: list[dict[str, Any]] = []
    for item in synthesis:
        audio = _read_wav(item.path)
        start = int(round(item.sentence.start_seconds * sample_rate))
        end = start + len(audio)
        if start < 0 or end > total_samples:
            raise AudioRefinementError(
                f"{item.sentence.scene_id}/{item.sentence.segment_id} audio "
                "would fall outside the video timeline."
            )
        track[start:end] += audio
        placed.append(
            {
                "scene_id": item.sentence.scene_id,
                "segment_id": item.sentence.segment_id,
                "sentence_index": item.sentence.sentence_index,
                "start_seconds": round(item.sentence.start_seconds, 4),
                "duration_seconds": round(item.sentence.duration_seconds, 4),
                "path": str(item.path),
            }
        )
    peak = float(np.max(np.abs(track))) if len(track) else 0.0
    if peak > 0.999:
        track = track / peak * 0.98
    _write_wav(output_path, track, sample_rate)
    return {
        "path": str(output_path),
        "sample_rate": sample_rate,
        "channels": 1,
        "duration_seconds": round(len(track) / sample_rate, 4),
        "peak": round(peak, 6),
        "sentences_placed": len(placed),
        "placements": placed,
    }


def _ffmpeg_run(command: list[str], *, timeout: int = 300) -> subprocess.CompletedProcess[bytes]:
    result = subprocess.run(command, capture_output=True, timeout=timeout)
    if result.returncode != 0:
        raise AudioRefinementError(
            "FFmpeg command failed: "
            + result.stderr.decode("utf-8", "replace")[-1000:]
        )
    return result


def normalize_loudness(
    source: Path,
    output: Path,
    *,
    ffmpeg_exe: str,
    integrated_lufs: float = -19.0,
    true_peak_db: float = -2.0,
) -> dict[str, Any]:
    command = [
        ffmpeg_exe,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(source),
        "-af",
        f"loudnorm=I={integrated_lufs}:TP={true_peak_db}:LRA=7",
        "-ar",
        "48000",
        "-ac",
        "2",
        str(output),
    ]
    _ffmpeg_run(command, timeout=600)
    return measure_loudness(output, ffmpeg_exe=ffmpeg_exe)


def decode_audio_pcm(
    path: Path, *, ffmpeg_exe: str, sample_rate: int = 16_000
) -> np.ndarray:
    command = [
        ffmpeg_exe,
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(path),
        "-map",
        "0:a:0",
        "-f",
        "s16le",
        "-acodec",
        "pcm_s16le",
        "-ar",
        str(sample_rate),
        "-ac",
        "1",
        "-",
    ]
    result = subprocess.run(command, capture_output=True, timeout=600)
    if result.returncode != 0 or not result.stdout:
        raise AudioRefinementError(
            "Could not decode audio: "
            + result.stderr.decode("utf-8", "replace")[-500:]
        )
    return np.frombuffer(result.stdout, dtype="<i2").astype(np.float32) / 32768.0


def _onset_seconds(
    audio: np.ndarray,
    start: float,
    *,
    sample_rate: int = 16_000,
    frame_ms: int = 20,
    hop_ms: int = 10,
    search_before: float = 0.02,
    search_after: float = 0.60,
) -> float | None:
    frame = max(1, int(sample_rate * frame_ms / 1000))
    hop = max(1, int(sample_rate * hop_ms / 1000))
    lo = max(0, int((start - search_before) * sample_rate))
    hi = min(len(audio), int((start + search_after) * sample_rate))
    if hi <= lo + frame:
        return None
    window = audio[lo:hi]
    envelope = np.sqrt(
        np.convolve(window * window, np.ones(frame) / frame, mode="valid")[::hop]
    )
    if len(envelope) == 0:
        return None
    threshold = max(0.004, float(np.max(envelope)) * 0.04)
    hits = np.flatnonzero(envelope >= threshold)
    if len(hits) == 0:
        return None
    return lo / sample_rate + float(hits[0] * hop) / sample_rate


def measure_onset_drift(
    *,
    original_media: Path,
    replacement_media: Path,
    segment_starts: Sequence[tuple[str, float]],
    ffmpeg_exe: str,
    sample_rate: int = 16_000,
    maximum_drift_seconds: float = 0.12,
) -> dict[str, Any]:
    old = decode_audio_pcm(
        original_media, ffmpeg_exe=ffmpeg_exe, sample_rate=sample_rate
    )
    new = decode_audio_pcm(
        replacement_media, ffmpeg_exe=ffmpeg_exe, sample_rate=sample_rate
    )
    samples: list[dict[str, Any]] = []
    for segment_id, start in segment_starts:
        old_onset = _onset_seconds(old, start, sample_rate=sample_rate)
        new_onset = _onset_seconds(new, start, sample_rate=sample_rate)
        if old_onset is None or new_onset is None:
            continue
        samples.append(
            {
                "segment_id": segment_id,
                "expected_start": round(start, 4),
                "original_onset": round(old_onset, 4),
                "replacement_onset": round(new_onset, 4),
                "drift_seconds": round(new_onset - old_onset, 4),
            }
        )
    drifts = [abs(item["drift_seconds"]) for item in samples]
    return {
        "checked": len(samples),
        "maximum_abs_drift_seconds": round(max(drifts), 4) if drifts else None,
        "median_abs_drift_seconds": (
            round(float(np.median(drifts)), 4) if drifts else None
        ),
        "maximum_allowed_seconds": maximum_drift_seconds,
        "passed": bool(drifts)
        and max(drifts) <= maximum_drift_seconds,
        "samples": samples,
    }


def measure_loudness(path: Path, *, ffmpeg_exe: str) -> dict[str, Any]:
    command = [
        ffmpeg_exe,
        "-hide_banner",
        "-nostats",
        "-i",
        str(path),
        "-map",
        "0:a:0",
        "-af",
        "loudnorm=I=-19:TP=-2:LRA=7:print_format=json",
        "-f",
        "null",
        "-",
    ]
    result = subprocess.run(command, capture_output=True, timeout=600)
    text = result.stderr.decode("utf-8", "replace")
    start = text.rfind("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise AudioRefinementError("Could not read loudness measurements.")
    payload = json.loads(text[start : end + 1])
    return {
        "input_i": float(payload["input_i"]),
        "input_tp": float(payload["input_tp"]),
        "input_lra": float(payload["input_lra"]),
        "output_i": float(payload["output_i"]),
        "output_tp": float(payload["output_tp"]),
    }


def mux_candidate(
    *,
    video_path: Path,
    audio_path: Path,
    output_path: Path,
    ffmpeg_exe: str,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        ffmpeg_exe,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(video_path),
        "-i",
        str(audio_path),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    _ffmpeg_run(command, timeout=900)
    if not output_path.is_file() or output_path.stat().st_size < 1_000:
        raise AudioRefinementError("Candidate MP4 was not produced.")
    return output_path


def _video_stream_hash(
    path: Path, *, ffmpeg_exe: str, temp_dir: Path
) -> str:
    temp_dir.mkdir(parents=True, exist_ok=True)
    stream_path = temp_dir / f"{path.stem}.h264"
    command = [
        ffmpeg_exe,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(path),
        "-map",
        "0:v:0",
        "-c",
        "copy",
        "-f",
        "h264",
        str(stream_path),
    ]
    _ffmpeg_run(command, timeout=600)
    digest = hashlib.sha256()
    with stream_path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _frame_count(path: Path, *, ffmpeg_exe: str) -> int:
    command = [
        ffmpeg_exe,
        "-hide_banner",
        "-i",
        str(path),
        "-map",
        "0:v:0",
        "-c",
        "copy",
        "-f",
        "null",
        "-",
    ]
    result = subprocess.run(command, capture_output=True, timeout=600)
    text = result.stderr.decode("utf-8", "replace")
    matches = re.findall(r"frame=\s*(\d+)", text)
    if not matches:
        raise AudioRefinementError("Could not count video frames.")
    return int(matches[-1])


def validate_candidate(
    *,
    original: Path,
    candidate: Path,
    ffmpeg_exe: str,
    temp_dir: Path,
    expected_width: int = 1920,
    expected_height: int = 1080,
    expected_fps: int = 30,
    minimum_duration_seconds: float = 30.0,
) -> dict[str, Any]:
    from ..video.validation import validate_mp4

    original_report = validate_mp4(
        original,
        ffmpeg_exe=ffmpeg_exe,
        expected_width=expected_width,
        expected_height=expected_height,
        expected_fps=expected_fps,
        minimum_duration_seconds=minimum_duration_seconds,
    )
    candidate_report = validate_mp4(
        candidate,
        ffmpeg_exe=ffmpeg_exe,
        expected_width=expected_width,
        expected_height=expected_height,
        expected_fps=expected_fps,
        minimum_duration_seconds=minimum_duration_seconds,
    )
    original_hash = _video_stream_hash(
        original, ffmpeg_exe=ffmpeg_exe, temp_dir=temp_dir
    )
    candidate_hash = _video_stream_hash(
        candidate, ffmpeg_exe=ffmpeg_exe, temp_dir=temp_dir
    )
    original_frames = _frame_count(original, ffmpeg_exe=ffmpeg_exe)
    candidate_frames = _frame_count(candidate, ffmpeg_exe=ffmpeg_exe)
    duration_delta = abs(
        float(original_report.get("duration_seconds", 0))
        - float(candidate_report.get("duration_seconds", 0))
    )
    checks = {
        "original_valid": bool(original_report.get("valid")),
        "candidate_valid": bool(candidate_report.get("valid")),
        "video_stream_identical": original_hash == candidate_hash,
        "frame_count_identical": original_frames == candidate_frames,
        "width_identical": original_report.get("width")
        == candidate_report.get("width"),
        "height_identical": original_report.get("height")
        == candidate_report.get("height"),
        "fps_identical": original_report.get("fps")
        == candidate_report.get("fps"),
        "duration_delta_within_one_frame": duration_delta <= (1.0 / expected_fps) + 0.02,
        "audio_codec_aac": str(candidate_report.get("audio_codec", "")).lower()
        in {"aac", "mp4a"},
    }
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "original": original_report,
        "candidate": candidate_report,
        "original_video_stream_sha256": original_hash,
        "candidate_video_stream_sha256": candidate_hash,
        "original_frames": original_frames,
        "candidate_frames": candidate_frames,
        "duration_delta_seconds": round(duration_delta, 6),
    }


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def update_lesson_metadata(
    *,
    video_path: Path,
    phase_dir: Path,
    validation: dict[str, Any],
    original_sha256: str,
    replacement_sha256: str,
    backup_path: Path,
    profile: SpeechProfile,
    synthesis_counts: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Keep the legacy catalog's run_metadata in sync with an in-place edit."""
    lesson_dir = video_path.parent / video_path.stem
    metadata_path = lesson_dir / "run_metadata.json"
    if not metadata_path.is_file():
        return {}
    backup_metadata = phase_dir / "run_metadata.pre-phase11.json"
    if not backup_metadata.is_file():
        backup_metadata.parent.mkdir(parents=True, exist_ok=True)
        backup_metadata.write_bytes(metadata_path.read_bytes())
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    candidate = validation.get("candidate", {})
    metadata["video"] = {
        "path": str(video_path),
        "width": int(candidate.get("width") or 1920),
        "height": int(candidate.get("height") or 1080),
        "fps": float(candidate.get("fps") or 30.0),
        "video_codec": str(candidate.get("video_codec") or "h264"),
        "audio_codec": str(candidate.get("audio_codec") or "aac"),
        "size_bytes": video_path.stat().st_size,
        "sha256": replacement_sha256,
    }
    metadata["validation"] = {
        **metadata.get("validation", {}),
        "path": str(video_path),
        "exists": True,
        "size_bytes": video_path.stat().st_size,
        "valid": True,
        "duration_seconds": float(
            candidate.get("duration_seconds")
            or (metadata.get("validation") or {}).get("duration_seconds")
            or 0.0
        ),
        "width": int(candidate.get("width") or 1920),
        "height": int(candidate.get("height") or 1080),
        "fps": float(candidate.get("fps") or 30.0),
        "video_codec": str(candidate.get("video_codec") or "h264"),
        "audio_codec": str(candidate.get("audio_codec") or "aac"),
    }
    counts = synthesis_counts or {}
    metadata["audio_replacement"] = {
        "phase": "11",
        "original_sha256": original_sha256,
        "replacement_sha256": replacement_sha256,
        "backup": str(backup_path),
        "arabic_voice": profile.arabic_voice,
        "english_voice": profile.english_voice,
        "english_pitch_hz": profile.english_pitch_hz,
        "english_rate_percent": profile.english_rate_percent,
        "reused_arabic_spans": int(
            counts.get("reused_arabic_spans", 0)
        ),
        "new_arabic_spans": int(counts.get("new_arabic_spans", 0)),
        "new_english_spans": int(counts.get("new_english_spans", 0)),
        "note": "Audio-only replacement; video stream copied unchanged.",
    }
    metadata_path.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    sidecar = lesson_dir / "audio_replacement_manifest.json"
    sidecar.write_text(
        json.dumps(
            {
                "audio_replacement": metadata["audio_replacement"],
                "video": metadata["video"],
                "validation": metadata["validation"],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return metadata["audio_replacement"]


def atomic_replace_with_backup(
    *,
    candidate: Path,
    target: Path,
    backup: Path,
    validation: dict[str, Any],
) -> None:
    if not validation.get("passed"):
        raise AudioRefinementError("Candidate validation did not pass.")
    if not candidate.is_file():
        raise AudioRefinementError("Candidate MP4 is missing.")
    backup.parent.mkdir(parents=True, exist_ok=True)
    if not backup.is_file():
        backup.write_bytes(target.read_bytes())
    if file_sha256(backup) != file_sha256(target):
        raise AudioRefinementError("Backup does not match the original MP4.")
    os_replace(candidate, target)


def os_replace(source: Path, target: Path) -> None:
    import os

    os.replace(source, target)


__all__ = [
    "ARABIC_VOICE",
    "ENGLISH_VOICE",
    "AudioRefinementError",
    "NarrationSentence",
    "RefinementReport",
    "SentenceSynthesis",
    "SpeechProfile",
    "SpeechSpan",
    "SpeechSynthesizer",
    "assemble_sentences",
    "atomic_replace_with_backup",
    "build_sentences",
    "decode_audio_pcm",
    "file_sha256",
    "fit_sentence_audio",
    "measure_loudness",
    "measure_onset_drift",
    "mux_candidate",
    "normalize_loudness",
    "normalize_span_tts",
    "timeline_payload",
    "update_lesson_metadata",
    "validate_candidate",
]
