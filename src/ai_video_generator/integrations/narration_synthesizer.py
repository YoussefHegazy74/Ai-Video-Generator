"""Local narration synthesis adapters (no network, no paid services).

Preferred adapter: Windows System.Speech via PowerShell, which produces a WAV
file with an installed system voice. Fallback: FFmpeg's optional ``flite`` source
filter when the FFmpeg build includes it. If neither is available, generation
fails clearly rather than assembling a video with silent narration.
"""

from __future__ import annotations

import concurrent.futures
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import Any, Protocol, runtime_checkable
from xml.sax.saxutils import escape

from ai_video_generator.core.exceptions import TtsUnavailableError
from ai_video_generator.integrations.egyptian_lexicon import (
    EGYPTIAN_LEXICON_VERSION,
)
from ai_video_generator.integrations.egyptian_speech import (
    EGYPTIAN_SPEECH_VERSION,
    apply_egyptian_pronunciation,
)
from ai_video_generator.integrations.narration_pace import wrap_azure_prosody
from ai_video_generator.integrations.pronunciation import (
    TECHNICAL_GLOSSARY_VERSION,
    build_speech_segments,
    glossary_entry,
)
from ai_video_generator.integrations.speech_text import (
    SPEECH_TEXT_VERSION,
    split_speech_chunks,
)
from ai_video_generator.integrations.terminology import (
    ARABIC_TERMINOLOGY_VERSION,
)
from ai_video_generator.models.scene import (
    NARRATION_METADATA_VERSION,
    NARRATION_MODEL_VERSION,
)

_SAPI_SCRIPT = r"""
param(
    [Parameter(Mandatory=$true)][string]$TextFile,
    [Parameter(Mandatory=$true)][string]$OutputFile,
    [int]$Rate = 0
)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Speech
$text = [System.IO.File]::ReadAllText($TextFile, [System.Text.Encoding]::UTF8)
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $synth.Rate = $Rate
    $synth.Volume = 100
    $synth.SetOutputToWaveFile($OutputFile)
    $synth.Speak($text)
}
finally {
    $synth.Dispose()
}
""".strip()


@runtime_checkable
class NarrationSynthesizer(Protocol):
    name: str

    def available(self) -> bool: ...

    def synthesize(
        self, text: str, output_path: Path, *, timeout_seconds: float = 60.0
    ) -> None: ...


def narration_version_identity() -> dict[str, str]:
    """Return every narration-layer version that changes provider input.

    Cache keys include this block so a script-prompt, terminology, speech, or
    delivery-metadata change cannot silently reuse stale audio.
    """
    return {
        "narration_model": NARRATION_MODEL_VERSION,
        "delivery_metadata": NARRATION_METADATA_VERSION,
        "arabic_terminology": ARABIC_TERMINOLOGY_VERSION,
        "speech_text": SPEECH_TEXT_VERSION,
        "technical_glossary": TECHNICAL_GLOSSARY_VERSION,
        "egyptian_speech": EGYPTIAN_SPEECH_VERSION,
        "egyptian_lexicon": EGYPTIAN_LEXICON_VERSION,
    }


def _validate_wav(path: Path) -> None:
    if not path.is_file() or path.stat().st_size <= 44:
        raise TtsUnavailableError(
            "Narration synthesis did not produce a non-empty WAV file",
            details={"path": str(path)},
        )
    try:
        with wave.open(str(path), "rb") as handle:
            if handle.getnframes() <= 0 or handle.getframerate() <= 0:
                raise TtsUnavailableError(
                    "Narration WAV has no audio frames",
                    details={"path": str(path)},
                )
    except wave.Error as exc:
        raise TtsUnavailableError(
            "Narration synthesizer produced an invalid WAV file",
            details={"path": str(path)},
            cause=exc,
        ) from exc


class WindowsSapiNarrator:
    name = "windows_sapi"

    def __init__(self, *, rate: int = 0) -> None:
        self.rate = max(-10, min(10, int(rate)))
        self.powershell = shutil.which("powershell.exe") or shutil.which("powershell")

    def available(self) -> bool:
        return sys.platform == "win32" and self.powershell is not None

    def synthesize(
        self, text: str, output_path: Path, *, timeout_seconds: float = 60.0
    ) -> None:
        if not self.available():
            raise TtsUnavailableError(
                "Windows SAPI narration is unavailable on this host",
                details={"platform": sys.platform},
            )
        output_path = Path(output_path).resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="aivg-tts-") as temp:
            temp_path = Path(temp)
            text_path = temp_path / "narration.txt"
            script_path = temp_path / "speak.ps1"
            text_path.write_text(text, encoding="utf-8")
            script_path.write_text(_SAPI_SCRIPT, encoding="utf-8")
            command = [
                str(self.powershell),
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script_path),
                "-TextFile",
                str(text_path),
                "-OutputFile",
                str(output_path),
                "-Rate",
                str(self.rate),
            ]
            try:
                result = subprocess.run(
                    command,
                    shell=False,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout_seconds,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise TtsUnavailableError(
                    f"Windows SAPI narration timed out after {timeout_seconds:.1f}s",
                    details={"timeout_seconds": timeout_seconds},
                    cause=exc,
                ) from exc
            except FileNotFoundError as exc:
                raise TtsUnavailableError(
                    "PowerShell executable was not found",
                    cause=exc,
                ) from exc
            if result.returncode != 0:
                raise TtsUnavailableError(
                    "Windows SAPI narration failed",
                    details={
                        "exit_code": result.returncode,
                        "stderr_tail": (result.stderr or "").strip().splitlines()[-8:],
                    },
                )
        _validate_wav(output_path)


class FliteNarrator:
    name = "ffmpeg_flite"

    def __init__(self, ffmpeg_path: str = "ffmpeg") -> None:
        self.ffmpeg_path = ffmpeg_path

    def available(self) -> bool:
        return shutil.which(self.ffmpeg_path) is not None or Path(
            self.ffmpeg_path
        ).is_file()

    def synthesize(
        self, text: str, output_path: Path, *, timeout_seconds: float = 60.0
    ) -> None:
        if not self.available():
            raise TtsUnavailableError("FFmpeg flite narration is unavailable")
        output_path = Path(output_path).resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="aivg-tts-") as temp:
            temp_path = Path(temp)
            text_path = temp_path / "narration.txt"
            text_path.write_text(text, encoding="utf-8")
            command = [
                self.ffmpeg_path,
                "-hide_banner",
                "-loglevel",
                "error",
                "-nostdin",
                "-f",
                "lavfi",
                "-i",
                "flite=textfile=narration.txt",
                "-ac",
                "1",
                "-ar",
                "22050",
                "-c:a",
                "pcm_s16le",
                "-y",
                str(output_path),
            ]
            try:
                result = subprocess.run(
                    command,
                    cwd=str(temp_path),
                    shell=False,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout_seconds,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise TtsUnavailableError(
                    f"FFmpeg flite narration timed out after {timeout_seconds:.1f}s",
                    details={"timeout_seconds": timeout_seconds},
                    cause=exc,
                ) from exc
            except FileNotFoundError as exc:
                raise TtsUnavailableError(
                    "FFmpeg executable was not found for flite narration",
                    cause=exc,
                ) from exc
            if result.returncode != 0:
                raise TtsUnavailableError(
                    "FFmpeg flite narration failed; this FFmpeg build may lack "
                    "the flite filter or the voice may not support the text",
                    details={
                        "exit_code": result.returncode,
                        "stderr_tail": (result.stderr or "").strip().splitlines()[-8:],
                    },
                )
        _validate_wav(output_path)


def _trim_pcm_silence(
    audio: Any,
    rate: int,
    *,
    threshold_dbfs: float = -40.0,
    keep_ms: int = 35,
) -> Any:
    """Trim leading/trailing silence while keeping a short natural margin."""
    import numpy as np

    values = np.asarray(audio, dtype=np.float32).reshape(-1)
    if values.size == 0:
        return values
    frame = max(1, int(rate * 0.02))
    usable = values[: values.size - (values.size % frame)]
    if usable.size == 0:
        return values
    rms = np.sqrt(np.mean(usable.reshape(-1, frame) ** 2, axis=1))
    voiced = np.flatnonzero(rms >= 10 ** (threshold_dbfs / 20.0))
    if voiced.size == 0:
        return values
    margin = int(rate * keep_ms / 1000.0)
    start = max(0, int(voiced[0]) * frame - margin)
    end = min(values.size, (int(voiced[-1]) + 1) * frame + margin)
    return values[start:end]


def _read_wav_mono(path: Path) -> tuple[Any, int]:
    import numpy as np

    with wave.open(str(path), "rb") as handle:
        rate = handle.getframerate()
        channels = handle.getnchannels()
        width = handle.getsampwidth()
        frames = handle.readframes(handle.getnframes())
    if width != 2:
        raise TtsUnavailableError("Narration segment is not 16-bit PCM")
    audio = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
    if channels == 2:
        audio = audio.reshape(-1, 2).mean(axis=1)
    return audio, rate


def _write_pcm_wav(path: Path, samples: list[Any], sample_rate: int) -> None:
    """Write mono int16 PCM samples produced by a neural TTS engine."""
    import numpy as np

    if not samples:
        raise TtsUnavailableError("TTS returned no audio samples")
    merged = np.concatenate(
        [
            np.asarray(item, dtype=np.float32).reshape(-1)
            for item in samples
        ]
    )
    clipped = np.clip(merged, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype("<i2").tobytes()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(int(sample_rate))
        handle.writeframes(pcm)


class KokoroNarrator:
    """Offline neural narration with Kokoro-82M (Apache-2.0)."""

    name = "kokoro"

    def __init__(
        self,
        model_path: str | Path,
        voices_path: str | Path,
        *,
        voice: str = "af_heart",
        speed: float = 1.0,
        lang: str = "en-us",
    ) -> None:
        self.model_path = Path(model_path)
        self.voices_path = Path(voices_path)
        self.voice = voice
        self.speed = float(speed)
        self.lang = lang
        self._model: Any | None = None
        self._lock = __import__("threading").RLock()

    @property
    def cache_identity(self) -> dict[str, Any]:
        return {
            "narrator": self.name,
            "model": self.model_path.name,
            "voice": self.voice,
            "speed": self.speed,
            "lang": self.lang,
            "chunking": "sentence_v1",
            "narration_versions": narration_version_identity(),
        }

    def available(self) -> bool:
        return (
            self.model_path.is_file()
            and self.voices_path.is_file()
            and importlib.util.find_spec("kokoro_onnx") is not None
        )

    def _load(self) -> Any:
        with self._lock:
            if self._model is not None:
                return self._model
            if not self.available():
                raise TtsUnavailableError(
                    "Kokoro narration is unavailable: install kokoro-onnx and "
                    "place the model and voices files under models/kokoro."
                )
            from kokoro_onnx import Kokoro

            self._model = Kokoro(str(self.model_path), str(self.voices_path))
            return self._model

    def _synthesize(self, text: str, output_path: Path) -> None:
        model = self._load()
        chunks = split_speech_chunks(text, max_chars=350)
        if not chunks:
            raise TtsUnavailableError("Kokoro received empty narration text")
        samples: list[Any] = []
        sample_rate = 24000
        import numpy as np

        for index, chunk in enumerate(chunks):
            audio, sample_rate = model.create(
                chunk,
                voice=self.voice,
                speed=self.speed,
                lang=self.lang,
            )
            if index:
                samples.append(np.zeros(int(sample_rate * 0.18), dtype=np.float32))
            samples.append(audio)
        _write_pcm_wav(output_path, samples, int(sample_rate))

    def synthesize(
        self, text: str, output_path: Path, *, timeout_seconds: float = 60.0
    ) -> None:
        output_path = Path(output_path).resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(self._synthesize, text, output_path)
            try:
                future.result(timeout=timeout_seconds)
            except concurrent.futures.TimeoutError as exc:
                raise TtsUnavailableError(
                    f"Kokoro narration timed out after {timeout_seconds:.1f}s",
                    details={"timeout_seconds": timeout_seconds},
                    cause=exc,
                ) from exc
            except TtsUnavailableError:
                raise
            except Exception as exc:
                raise TtsUnavailableError(
                    f"Kokoro narration failed: {exc}",
                    cause=exc,
                ) from exc
        _validate_wav(output_path)


class PiperNarrator:
    """Offline Piper narration using a public-domain English voice."""

    name = "piper"

    def __init__(
        self,
        model_path: str | Path,
        *,
        speaker: int = 0,
        length_scale: float = 1.0,
    ) -> None:
        self.model_path = Path(model_path)
        self.speaker = int(speaker)
        self.length_scale = float(length_scale)
        self._model: Any | None = None
        self._lock = __import__("threading").RLock()

    @property
    def cache_identity(self) -> dict[str, Any]:
        return {
            "narrator": self.name,
            "model": self.model_path.name,
            "speaker": self.speaker,
            "length_scale": self.length_scale,
            "narration_versions": narration_version_identity(),
        }

    def available(self) -> bool:
        return (
            self.model_path.is_file()
            and self.model_path.with_suffix(".onnx.json").is_file()
            and importlib.util.find_spec("piper") is not None
        )

    def _load(self) -> Any:
        with self._lock:
            if self._model is not None:
                return self._model
            if not self.available():
                raise TtsUnavailableError(
                    "Piper narration is unavailable: install piper-tts and "
                    "place a Piper voice under models/piper."
                )
            from piper import PiperVoice

            self._model = PiperVoice.load(str(self.model_path))
            return self._model

    def _synthesize(self, text: str, output_path: Path) -> None:
        model = self._load()
        from piper import SynthesisConfig

        config = SynthesisConfig(
            speaker_id=self.speaker,
            length_scale=self.length_scale,
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(output_path), "wb") as handle:
            model.synthesize_wav(text, handle, syn_config=config)

    def synthesize(
        self, text: str, output_path: Path, *, timeout_seconds: float = 60.0
    ) -> None:
        output_path = Path(output_path).resolve()
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(self._synthesize, text, output_path)
            try:
                future.result(timeout=timeout_seconds)
            except concurrent.futures.TimeoutError as exc:
                raise TtsUnavailableError(
                    f"Piper narration timed out after {timeout_seconds:.1f}s",
                    details={"timeout_seconds": timeout_seconds},
                    cause=exc,
                ) from exc
            except TtsUnavailableError:
                raise
            except Exception as exc:
                raise TtsUnavailableError(
                    f"Piper narration failed: {exc}",
                    cause=exc,
                ) from exc
        _validate_wav(output_path)


class EdgeTTSNarrator:
    """Hosted edge-tts voice for Egyptian Arabic.

    The voice is an explicit ``ar-EG`` neural voice. This adapter never falls
    back to an English voice; failures raise a typed TTS error.
    """

    name = "edge_tts"

    def __init__(
        self,
        *,
        voice: str = "ar-EG-SalmaNeural",
        language: str = "ar-EG",
        ffmpeg_path: str = "ffmpeg",
        rate: str = "+0%",
        volume: str = "+0%",
        pitch: str = "+0Hz",
        chunk_pause_ms: int = 140,
    ) -> None:
        self.voice = voice
        self.language = language
        self.ffmpeg_path = ffmpeg_path
        self.rate = rate
        self.volume = volume
        self.pitch = pitch
        self.chunk_pause_ms = max(0, min(500, int(chunk_pause_ms)))

    @property
    def cache_identity(self) -> dict[str, Any]:
        return {
            "narrator": self.name,
            "voice": self.voice,
            "language": self.language,
            "rate": self.rate,
            "volume": self.volume,
            "pitch": self.pitch,
            "chunking": "sentence_v2_trimmed",
            "chunk_pause_ms": self.chunk_pause_ms,
            "narration_versions": narration_version_identity(),
        }

    def available(self) -> bool:
        return importlib.util.find_spec("edge_tts") is not None

    def _synthesize(self, text: str, output_path: Path) -> None:
        import asyncio

        import edge_tts

        chunks = split_speech_chunks(text, max_chars=350)
        if not chunks:
            raise TtsUnavailableError("edge-tts received empty narration text")
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="aivg-edge-tts-") as directory:
            temp = Path(directory)
            audio_paths: list[Path] = []
            for index, chunk in enumerate(chunks):
                target = temp / f"chunk-{index}.mp3"
                last_error: Exception | None = None
                for attempt in range(1, 4):
                    try:
                        communicate = edge_tts.Communicate(
                            chunk,
                            self.voice,
                            rate=self.rate,
                            volume=self.volume,
                            pitch=self.pitch,
                        )
                        asyncio.run(communicate.save(str(target)))
                        if target.is_file() and target.stat().st_size > 0:
                            break
                        last_error = TtsUnavailableError(
                            "edge-tts returned no audio for a narration chunk"
                        )
                    except Exception as exc:
                        last_error = exc
                    if attempt < 3:
                        time.sleep(1.2 * attempt)
                else:
                    raise TtsUnavailableError(
                        "edge-tts narration failed after bounded retries: "
                        f"{last_error}",
                        cause=last_error if isinstance(last_error, Exception) else None,
                    )
                audio_paths.append(target)
            # Convert each MP3 chunk to PCM, trim its edge silence, and join
            # with a controlled sentence pause. Concatenating MP3s directly
            # preserved each chunk's leading/trailing silence, producing
            # 1.0-1.6 s dead gaps between sentences.
            import numpy as np

            pieces: list[Any] = []
            sample_rate = 24000
            for index, source in enumerate(audio_paths):
                wav = temp / f"chunk-{index}.wav"
                result = subprocess.run(
                    [
                        self.ffmpeg_path,
                        "-hide_banner",
                        "-loglevel",
                        "error",
                        "-y",
                        "-i",
                        str(source),
                        "-ac",
                        "1",
                        "-ar",
                        str(sample_rate),
                        "-c:a",
                        "pcm_s16le",
                        str(wav),
                    ],
                    shell=False,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    check=False,
                )
                if result.returncode != 0:
                    raise TtsUnavailableError(
                        "edge-tts chunk could not be converted to PCM",
                        details={
                            "exit_code": result.returncode,
                            "stderr_tail": (result.stderr or "").strip().splitlines()[-6:],
                        },
                    )
                audio, _ = _read_wav_mono(wav)
                audio = _trim_pcm_silence(audio, sample_rate)
                if pieces:
                    pieces.append(
                        np.zeros(
                            int(sample_rate * self.chunk_pause_ms / 1000.0),
                            dtype="float32",
                        )
                    )
                if audio.size:
                    pieces.append(audio)
            if not pieces:
                raise TtsUnavailableError("edge-tts produced no usable audio")
            _write_pcm_wav(output_path, pieces, sample_rate)

    def synthesize(
        self, text: str, output_path: Path, *, timeout_seconds: float = 60.0
    ) -> None:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(self._synthesize, text, Path(output_path))
            try:
                future.result(timeout=timeout_seconds)
            except concurrent.futures.TimeoutError as exc:
                raise TtsUnavailableError(
                    f"edge-tts narration timed out after {timeout_seconds:.1f}s",
                    details={"timeout_seconds": timeout_seconds},
                    cause=exc,
                ) from exc
            except TtsUnavailableError:
                raise
            except Exception as exc:
                raise TtsUnavailableError(
                    f"edge-tts narration failed: {exc}",
                    cause=exc,
                ) from exc
        _validate_wav(Path(output_path))


class PronunciationAwareNarrator:
    """Synthesize Arabic and English technical terms with explicit voices.

    The displayed text is untouched. Arabic runs use the Egyptian voice; terms
    in the versioned glossary use the English voice. Segment loudness is matched
    and a short silence is inserted so the switch is not an abrupt cut.
    """

    name = "pronunciation_aware"

    def __init__(
        self,
        arabic: NarrationSynthesizer,
        english: NarrationSynthesizer,
        *,
        language: str = "ar-EG",
        ffmpeg_path: str = "ffmpeg",
        pause_ms: int = 60,
        target_rms_dbfs: float = -20.0,
        glossary_version: str = TECHNICAL_GLOSSARY_VERSION,
        max_workers: int = 2,
    ) -> None:
        if pause_ms < 0 or pause_ms > 500:
            raise ValueError("pause_ms must be between 0 and 500")
        self.arabic = arabic
        self.english = english
        self.language = language
        self.ffmpeg_path = ffmpeg_path
        self.pause_ms = int(pause_ms)
        self.target_rms_dbfs = float(target_rms_dbfs)
        self.glossary_version = glossary_version
        self.max_workers = max(1, min(8, int(max_workers)))

    @property
    def cache_identity(self) -> dict[str, Any]:
        return {
            "narrator": self.name,
            "language": self.language,
            "segmentation": "mixed_script_segments_v1",
            "glossary": self.glossary_version,
            "pause_ms": self.pause_ms,
            "target_rms_dbfs": self.target_rms_dbfs,
            "max_workers": self.max_workers,
            "narration_versions": narration_version_identity(),
            "arabic": dict(getattr(self.arabic, "cache_identity", {}) or {}),
            "english": dict(getattr(self.english, "cache_identity", {}) or {}),
        }

    def available(self) -> bool:
        return self.arabic.available() and self.english.available()

    def _normalize_segment(self, source: Path, target: Path) -> None:
        result = subprocess.run(
            [
                self.ffmpeg_path,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(source),
                "-ac",
                "1",
                "-ar",
                "24000",
                "-c:a",
                "pcm_s16le",
                str(target),
            ],
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if result.returncode != 0:
            raise TtsUnavailableError(
                "Could not normalize pronunciation segment audio",
                details={
                    "exit_code": result.returncode,
                    "stderr_tail": (result.stderr or "").strip().splitlines()[-6:],
                },
            )

    def _synthesize(
        self, text: str, output_path: Path, timeout_seconds: float = 60.0
    ) -> None:
        import numpy as np

        segments = build_speech_segments(
            text, language=self.language, glossary_version=self.glossary_version
        )
        usable = [
            segment for segment in segments if any(ch.isalnum() for ch in segment.text)
        ]
        if not usable:
            raise TtsUnavailableError("Pronunciation planner received empty text")
        if len(usable) == 1 and usable[0].language == "ar-EG":
            # No code-switch in this narration: keep the native performance.
            self.arabic.synthesize(usable[0].text, output_path)
            return

        with tempfile.TemporaryDirectory(prefix="aivg-pron-") as directory:
            temp = Path(directory)
            pieces: list[Any] = []
            rate = 24000
            raw_paths: list[Path] = [temp / f"raw-{index}.wav" for index in range(len(usable))]

            segment_timeout = min(
                30.0,
                max(10.0, timeout_seconds / max(1, len(usable)) * 3.0),
            )

            def render(index: int) -> None:
                segment = usable[index]
                narrator = (
                    self.english if segment.language == "en" else self.arabic
                )
                last_error: Exception | None = None
                for attempt in range(2):
                    try:
                        narrator.synthesize(
                            segment.text,
                            raw_paths[index],
                            timeout_seconds=segment_timeout,
                        )
                        return
                    except Exception as exc:
                        last_error = exc
                        if attempt == 0:
                            time.sleep(0.75)
                raise TtsUnavailableError(
                    f"Pronunciation segment failed after retry: {last_error}",
                    cause=last_error if isinstance(last_error, Exception) else None,
                )

            workers = min(self.max_workers, len(usable))
            with concurrent.futures.ThreadPoolExecutor(
                max_workers=max(1, workers)
            ) as executor:
                futures = [executor.submit(render, index) for index in range(len(usable))]
                for future in futures:
                    future.result()

            for index, segment in enumerate(usable):
                normalized = temp / f"norm-{index}.wav"
                self._normalize_segment(raw_paths[index], normalized)
                audio, rate = _read_wav_mono(normalized)
                audio = _trim_pcm_silence(audio, rate)
                if audio.size == 0:
                    continue
                fade = min(audio.size, max(1, int(rate * 0.008)))
                audio[:fade] *= np.linspace(0.0, 1.0, fade, dtype=np.float32)
                audio[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
                rms = float(np.sqrt(np.mean(audio**2)))
                target = 10 ** (self.target_rms_dbfs / 20.0)
                gain = target / max(rms, 1e-6)
                audio = np.clip(audio * gain, -0.98, 0.98)
                if pieces:
                    pieces.append(
                        np.zeros(int(rate * self.pause_ms / 1000.0), dtype=np.float32)
                    )
                pieces.append(audio)
            if not pieces:
                raise TtsUnavailableError("Pronunciation synthesis produced no audio")
            _write_pcm_wav(output_path, pieces, rate)

    def synthesize(
        self, text: str, output_path: Path, *, timeout_seconds: float = 60.0
    ) -> None:
        output_path = Path(output_path).resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(
                self._synthesize, text, output_path, timeout_seconds
            )
            try:
                future.result(timeout=timeout_seconds)
            except concurrent.futures.TimeoutError as exc:
                raise TtsUnavailableError(
                    f"Pronunciation-aware narration timed out after "
                    f"{timeout_seconds:.1f}s",
                    details={"timeout_seconds": timeout_seconds},
                    cause=exc,
                ) from exc
            except TtsUnavailableError:
                raise
            except Exception as exc:
                raise TtsUnavailableError(
                    f"Pronunciation-aware narration failed: {exc}",
                    cause=exc,
                ) from exc
        _validate_wav(output_path)


class SingleVoicePronunciationNarrator:
    """Keep one voice while applying speech-only Egyptian pronunciation.

    Unlike the segmented strategy, this wrapper calls the base narrator once and
    never changes speaker identity. The phonetic strategy substitutes only the
    provider input; the visible narration is untouched.
    """

    name = "single_voice_pronunciation"

    def __init__(
        self,
        base: NarrationSynthesizer,
        *,
        language: str = "ar-EG",
        strategy: str = "single",
        glossary_version: str = TECHNICAL_GLOSSARY_VERSION,
    ) -> None:
        if strategy not in {
            "single",
            "lexicon",
            "lexicon_extended",
            "phonetic",
            "phoneme",
        }:
            raise ValueError(f"unsupported single-voice strategy: {strategy!r}")
        self.base = base
        self.language = language
        self.strategy = strategy
        self.glossary_version = glossary_version

    @property
    def cache_identity(self) -> dict[str, Any]:
        return {
            "narrator": self.name,
            "language": self.language,
            "strategy": self.strategy,
            "egyptian_speech": EGYPTIAN_SPEECH_VERSION,
            "egyptian_lexicon": EGYPTIAN_LEXICON_VERSION,
            "glossary": self.glossary_version,
            "narration_versions": narration_version_identity(),
            "base": dict(getattr(self.base, "cache_identity", {}) or {}),
        }

    def available(self) -> bool:
        return self.base.available()

    def synthesize(
        self, text: str, output_path: Path, *, timeout_seconds: float = 60.0
    ) -> None:
        spoken = apply_egyptian_pronunciation(text, strategy=self.strategy)
        self.base.synthesize(
            spoken, output_path, timeout_seconds=timeout_seconds
        )


class AzureSpeechNarrator:
    """Licensed Azure AI Speech adapter with SSML language switching.

    Credentials are read only from ``AZURE_SPEECH_KEY`` and
    ``AZURE_SPEECH_REGION``. Missing credentials make the adapter unavailable;
    they are never logged. The real benchmark is BLOCKED until credentials are
    supplied.
    """

    name = "azure_speech"
    endpoint_template = "https://{region}.tts.speech.microsoft.com/cognitiveservices/v1"

    def __init__(
        self,
        *,
        language: str = "ar-EG",
        voice_ar: str = "ar-EG-SalmaNeural",
        voice_en: str = "en-US-AriaNeural",
        multilingual_voice: str | None = None,
        same_voice_strategy: str = "single",
        key_env: str = "AZURE_SPEECH_KEY",
        region_env: str = "AZURE_SPEECH_REGION",
        glossary_version: str = TECHNICAL_GLOSSARY_VERSION,
        pace_factor: float | None = None,
    ) -> None:
        self.language = language
        self.voice_ar = voice_ar
        self.voice_en = voice_en
        self.multilingual_voice = multilingual_voice
        if same_voice_strategy not in {"single", "phonetic", "phoneme", "multi_voice"}:
            raise ValueError(
                f"unsupported Azure same-voice strategy: {same_voice_strategy!r}"
            )
        self.same_voice_strategy = same_voice_strategy
        if pace_factor is not None and not 0.80 <= float(pace_factor) <= 1.20:
            raise ValueError("Azure pace_factor must be between 0.80 and 1.20")
        self.key_env = key_env
        self.region_env = region_env
        self.glossary_version = glossary_version
        self.pace_factor = float(pace_factor) if pace_factor is not None else None

    @property
    def _key(self) -> str | None:
        return os.environ.get(self.key_env) or None

    @property
    def _region(self) -> str | None:
        return os.environ.get(self.region_env) or None

    @property
    def cache_identity(self) -> dict[str, Any]:
        return {
            "narrator": self.name,
            "language": self.language,
            "voice_ar": self.voice_ar,
            "voice_en": self.voice_en,
            "multilingual_voice": self.multilingual_voice or "",
            "same_voice_strategy": self.same_voice_strategy,
            "glossary": self.glossary_version,
            "ssml": "azure_ssml_v2",
            "pace_factor": self.pace_factor,
            "narration_versions": narration_version_identity(),
        }

    def available(self) -> bool:
        return bool(self._key and self._region)

    def _same_voice_segment(self, segment) -> str:
        text = escape(segment.text)
        if segment.language != "en":
            return text
        entry = glossary_entry(segment.term or segment.text)
        if entry is None:
            return text
        if self.same_voice_strategy == "phonetic" and entry.arabic_phonetic:
            return (
                f'<sub alias="{escape(entry.arabic_phonetic)}">'
                f"{text}</sub>"
            )
        if self.same_voice_strategy == "phoneme" and entry.ipa:
            return (
                f'<phoneme alphabet="ipa" ph="{escape(entry.ipa)}">'
                f"{text}</phoneme>"
            )
        return text

    def _paced(self, body: str) -> str:
        if self.pace_factor is None:
            return body
        return wrap_azure_prosody(body, self.pace_factor)

    def _ssml(self, text: str) -> str:
        segments = build_speech_segments(
            text, language=self.language, glossary_version=self.glossary_version
        )
        root_lang = "ar-EG" if self.language == "ar-EG" else "en-US"
        if self.multilingual_voice:
            body = "".join(
                f'<lang xml:lang="{"ar-EG" if segment.language == "ar-EG" else "en-US"}">'
                f"{escape(segment.text)}</lang>"
                for segment in segments
            )
            return (
                '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
                'xmlns:mstts="http://www.w3.org/2001/mstts" xml:lang="en-US">'
                f'<voice name="{escape(self.multilingual_voice)}">'
                f"{self._paced(body)}</voice>"
                "</speak>"
            )
        if self.same_voice_strategy != "multi_voice":
            voice = self.voice_ar if self.language == "ar-EG" else self.voice_en
            body = "".join(self._same_voice_segment(segment) for segment in segments)
            return (
                '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
                'xmlns:mstts="http://www.w3.org/2001/mstts" '
                f'xml:lang="{root_lang}">'
                f'<voice name="{escape(voice)}">{self._paced(body)}</voice>'
                "</speak>"
            )
        parts: list[str] = []
        for segment in segments:
            voice = self.voice_en if segment.language == "en" else self.voice_ar
            parts.append(
                f'<voice name="{escape(voice)}">'
                f"{self._paced(escape(segment.text))}</voice>"
            )
        return (
            '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
            'xmlns:mstts="http://www.w3.org/2001/mstts" '
            f'xml:lang="{root_lang}">'
            + "".join(parts)
            + "</speak>"
        )

    def _synthesize(self, text: str, output_path: Path) -> None:
        key, region = self._key, self._region
        if not key or not region:
            raise TtsUnavailableError(
                "Azure Speech credentials are missing; set AZURE_SPEECH_KEY and "
                "AZURE_SPEECH_REGION in the local environment. The licensed "
                "benchmark is BLOCKED.",
                details={"key_env": self.key_env, "region_env": self.region_env},
            )
        request = urllib.request.Request(
            self.endpoint_template.format(region=region),
            data=self._ssml(text).encode("utf-8"),
            headers={
                "Ocp-Apim-Subscription-Key": key,
                "Content-Type": "application/ssml+xml",
                "X-Microsoft-OutputFormat": "riff-24khz-16bit-mono-pcm",
                "User-Agent": "ai-video-generator",
            },
            method="POST",
        )
        last_error: Exception | None = None
        for attempt in range(1, 4):
            try:
                with urllib.request.urlopen(request, timeout=90) as response:
                    payload = response.read()
                if not payload:
                    raise TtsUnavailableError("Azure Speech returned no audio")
                output_path = Path(output_path)
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_bytes(payload)
                return
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", "replace")[:500]
                if exc.code in {401, 403}:
                    raise TtsUnavailableError(
                        "Azure Speech authentication failed; verify "
                        "AZURE_SPEECH_KEY and AZURE_SPEECH_REGION.",
                        details={"status": exc.code, "body": detail},
                    ) from exc
                last_error = exc
                if exc.code == 429:
                    raise TtsUnavailableError(
                        "Azure Speech quota or rate limit reached.",
                        details={"status": exc.code, "body": detail},
                    ) from exc
            except Exception as exc:  # network/timeout
                last_error = exc
            if attempt < 3:
                time.sleep(1.5 * attempt)
        raise TtsUnavailableError(
            f"Azure Speech narration failed after bounded retries: {last_error}",
            cause=last_error if isinstance(last_error, Exception) else None,
        )

    def synthesize(
        self, text: str, output_path: Path, *, timeout_seconds: float = 60.0
    ) -> None:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(self._synthesize, text, Path(output_path))
            try:
                future.result(timeout=timeout_seconds)
            except concurrent.futures.TimeoutError as exc:
                raise TtsUnavailableError(
                    f"Azure Speech narration timed out after {timeout_seconds:.1f}s",
                    details={"timeout_seconds": timeout_seconds},
                    cause=exc,
                ) from exc
            except TtsUnavailableError:
                raise
            except Exception as exc:
                raise TtsUnavailableError(
                    f"Azure Speech narration failed: {exc}",
                    cause=exc,
                ) from exc
        _validate_wav(Path(output_path))


class AutoNarrator:
    """Prefer neural local voices, then SAPI, then FFmpeg flite."""

    name = "auto_local"

    def __init__(
        self,
        *,
        ffmpeg_path: str = "ffmpeg",
        rate: int = 0,
        kokoro: KokoroNarrator | None = None,
        piper: PiperNarrator | None = None,
    ) -> None:
        self.sapi = WindowsSapiNarrator(rate=rate)
        self.flite = FliteNarrator(ffmpeg_path=ffmpeg_path)
        self.kokoro = kokoro
        self.piper = piper
        self.rate = rate
        self._selected: NarrationSynthesizer | None = None

    def _select(self) -> NarrationSynthesizer:
        if self._selected is not None:
            return self._selected
        candidates: list[NarrationSynthesizer | None] = [
            self.kokoro,
            self.piper,
            self.sapi,
            self.flite,
        ]
        for candidate in candidates:
            if candidate is not None and candidate.available():
                self._selected = candidate
                return candidate
        raise TtsUnavailableError(
            "No local narration synthesizer is available. Install the optional "
            "Kokoro or Piper model, enable Windows System.Speech, or use an "
            "FFmpeg build with the flite filter."
        )

    def available(self) -> bool:
        return any(
            candidate is not None and candidate.available()
            for candidate in (self.kokoro, self.piper, self.sapi, self.flite)
        )

    @property
    def selected_name(self) -> str | None:
        try:
            return self._select().name
        except TtsUnavailableError:
            return None

    @property
    def cache_identity(self) -> dict[str, Any]:
        try:
            selected = self._select()
        except TtsUnavailableError:
            return {"narrator": self.name, "selected": None, "rate": self.rate}
        return {
            "narrator": self.name,
            "selected": selected.name,
            "rate": self.rate,
            "identity": dict(
                getattr(selected, "cache_identity", {}) or {}
            ),
        }

    def synthesize(
        self, text: str, output_path: Path, *, timeout_seconds: float = 60.0
    ) -> None:
        self._select().synthesize(
            text, output_path, timeout_seconds=timeout_seconds
        )
