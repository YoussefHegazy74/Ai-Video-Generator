"""Hosted Gemini TTS narration for Egyptian Arabic.

The adapter uses the exact request shape verified in
``scripts/run_gemini_egyptian_tts_eval.py``:

* model ``gemini-3.8-flash-tts`` on the ``v1beta`` Interactions API;
* a verbatim text transcript with ``speech_metadata.style`` annotations;
* single-speaker ``speech_config`` with the selected Egyptian voice.

Only the documented free tier is used. There is no paid endpoint, automatic
provider fallback, or retry loop. A quota/rate-limit response fails immediately
with ``TtsUnavailableError`` so callers never hammer the API. The API key is read
from ``GEMINI_API_KEY`` (or the already-loaded ``AppSettings``) and is never
logged.
"""

from __future__ import annotations

import base64
import concurrent.futures
import importlib.util
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from ai_video_generator.core.exceptions import TtsUnavailableError
from ai_video_generator.integrations.narration_synthesizer import (
    _read_wav_mono,
    _trim_pcm_silence,
    _validate_wav,
    _write_pcm_wav,
    narration_version_identity,
)
from ai_video_generator.integrations.speech_text import split_speech_chunks

GEMINI_TTS_VERSION = "gemini_tts_v1"
GEMINI_TTS_MODEL = "gemini-3.8-flash-tts"
GEMINI_TTS_API_VERSION = "v1beta"
GEMINI_TTS_VOICE_AR = "ar-eg-training-8"
GEMINI_TTS_STYLE_AR = (
    "warm Egyptian teacher explaining a technical concept to a student, "
    "natural conversational Egyptian Arabic, moderate pace, clear and "
    "confident delivery; keep standard English technical terms in English"
)
GEMINI_TTS_CHUNK_CHARS = 2200
GEMINI_TTS_CHUNK_PAUSE_MS = 180
GEMINI_TTS_MAX_CHUNKS = 8

_QUOTA_MARKERS = ("resource_exhausted", "quota", "rate limit", "429")
_AUTH_MARKERS = (
    "unauthenticated",
    "permission_denied",
    "api key",
    "401",
    "403",
)


def _status_code(exc: BaseException) -> int | None:
    for name in ("status_code", "code", "status"):
        value = getattr(exc, name, None)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
        if isinstance(value, str) and value.isdigit():
            return int(value)
    response = getattr(exc, "response", None)
    for name in ("status_code", "status"):
        value = getattr(response, name, None)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    match = re.search(r"\b(429|401|403|400)\b", str(exc))
    return int(match.group(1)) if match else None


def _audio_payload(interaction: Any) -> bytes:
    """Extract decoded WAV bytes from an Interactions response."""
    output = getattr(interaction, "output_audio", None)
    if output is None and isinstance(interaction, dict):
        output = interaction.get("output_audio")
    data = output.get("data") if isinstance(output, dict) else getattr(
        output, "data", None
    )
    if not data:
        raise TtsUnavailableError(
            "Gemini TTS returned no audio for a narration chunk"
        )
    try:
        payload = base64.b64decode(data, validate=False)
    except Exception as exc:  # malformed provider payload
        raise TtsUnavailableError(
            "Gemini TTS returned undecodable audio data",
            cause=exc,
        ) from exc
    if not payload:
        raise TtsUnavailableError("Gemini TTS returned empty audio data")
    return payload


class GeminiTTSNarrator:
    """Single-speaker Gemini TTS with explicit Egyptian voice selection."""

    name = "gemini_tts"
    preserve_english_terms = True

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = GEMINI_TTS_MODEL,
        voice: str = GEMINI_TTS_VOICE_AR,
        language: str = "ar-EG",
        style: str = GEMINI_TTS_STYLE_AR,
        api_version: str = GEMINI_TTS_API_VERSION,
        chunk_chars: int = GEMINI_TTS_CHUNK_CHARS,
        chunk_pause_ms: int = GEMINI_TTS_CHUNK_PAUSE_MS,
        max_chunks: int = GEMINI_TTS_MAX_CHUNKS,
        request_interval_seconds: float = 0.0,
        client: Any | None = None,
        key_env: str = "GEMINI_API_KEY",
    ) -> None:
        if language != "ar-EG":
            raise ValueError("Gemini TTS narrator is configured for ar-EG only")
        if not 300 <= int(chunk_chars) <= 12000:
            raise ValueError("chunk_chars must be between 300 and 12000")
        if not 0 <= int(chunk_pause_ms) <= 1000:
            raise ValueError("chunk_pause_ms must be between 0 and 1000")
        if not 1 <= int(max_chunks) <= 20:
            raise ValueError("max_chunks must be between 1 and 20")
        if not 0.0 <= float(request_interval_seconds) <= 120.0:
            raise ValueError(
                "request_interval_seconds must be between 0 and 120"
            )
        self.api_key = api_key
        self.model = model
        self.voice = voice
        self.language = language
        self.style = style
        self.api_version = api_version
        self.chunk_chars = int(chunk_chars)
        self.chunk_pause_ms = int(chunk_pause_ms)
        self.max_chunks = int(max_chunks)
        self.request_interval_seconds = float(request_interval_seconds)
        self.key_env = key_env
        self._client = client
        self.last_request_count = 0

    @property
    def _resolved_key(self) -> str | None:
        return self.api_key or os.environ.get(self.key_env) or None

    def available(self) -> bool:
        return bool(self._resolved_key) and (
            self._client is not None
            or importlib.util.find_spec("google.genai") is not None
        )

    @property
    def cache_identity(self) -> dict[str, Any]:
        return {
            "narrator": self.name,
            "provider": "gemini_developer_api",
            "model": self.model,
            "api_version": self.api_version,
            "voice": self.voice,
            "language": self.language,
            "style": self.style,
            "chunking": "sentence_arabic_v1_trimmed",
            "chunk_chars": self.chunk_chars,
            "chunk_pause_ms": self.chunk_pause_ms,
            "max_chunks": self.max_chunks,
            "request_interval_seconds": self.request_interval_seconds,
            "version": GEMINI_TTS_VERSION,
            "narration_versions": narration_version_identity(),
        }

    def _create_client(self) -> Any:
        key = self._resolved_key
        if not key:
            raise TtsUnavailableError(
                "GEMINI_API_KEY is missing; Gemini Arabic narration is "
                "unavailable. No fallback provider was used.",
                details={"key_env": self.key_env},
            )
        try:
            from google import genai
        except ImportError as exc:
            raise TtsUnavailableError(
                "google-genai is not installed; Gemini Arabic narration is "
                "unavailable.",
                cause=exc,
            ) from exc
        return genai.Client(
            api_key=key,
            http_options={"api_version": self.api_version},
        )

    def _map_error(self, exc: BaseException) -> TtsUnavailableError:
        status = _status_code(exc)
        text = str(exc).casefold()
        details = {
            "error_class": type(exc).__name__,
            "status": status,
        }
        if status == 429 or any(marker in text for marker in _QUOTA_MARKERS):
            return TtsUnavailableError(
                "Gemini TTS free-tier quota or rate limit reached. The request "
                "was not retried and no paid or fallback provider was used.",
                details=details,
                cause=exc,
            )
        if status in {401, 403} or any(
            marker in text for marker in _AUTH_MARKERS
        ):
            return TtsUnavailableError(
                "Gemini TTS authentication failed; verify GEMINI_API_KEY.",
                details=details,
                cause=exc,
            )
        if status == 400:
            return TtsUnavailableError(
                "Gemini TTS rejected the request; the model, voice, API "
                "version, or audio configuration may be unsupported.",
                details=details,
                cause=exc,
            )
        return TtsUnavailableError(
            f"Gemini TTS request failed: {type(exc).__name__}",
            details=details,
            cause=exc,
        )

    def _request(self, client: Any, chunk: str) -> bytes:
        try:
            interaction = client.interactions.create(
                model=self.model,
                input=[
                    {
                        "type": "user_input",
                        "content": [
                            {
                                "type": "text",
                                "text": chunk,
                                "annotations": [
                                    {
                                        "type": "speech_metadata",
                                        "style": self.style,
                                    }
                                ],
                            }
                        ],
                    }
                ],
                response_format={"type": "audio"},
                generation_config={
                    "speech_config": [{"voice": self.voice}]
                },
            )
            return _audio_payload(interaction)
        except TtsUnavailableError:
            raise
        except Exception as exc:
            raise self._map_error(exc) from exc

    def _synthesize(self, text: str, output_path: Path) -> None:
        chunks = split_speech_chunks(text, max_chars=self.chunk_chars)
        if not chunks:
            raise TtsUnavailableError("Gemini TTS received empty narration text")
        if len(chunks) > self.max_chunks:
            raise TtsUnavailableError(
                "Gemini TTS narration needs more chunks than the configured "
                "ceiling; refusing to fragment the lesson or bypass quotas.",
                details={
                    "chunks": len(chunks),
                    "max_chunks": self.max_chunks,
                    "chunk_chars": self.chunk_chars,
                },
            )
        client = self._client or self._create_client()
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        self.last_request_count = 0
        with tempfile.TemporaryDirectory(prefix="aivg-gemini-tts-") as directory:
            temp = Path(directory)
            payloads: list[bytes] = []
            for index, chunk in enumerate(chunks):
                if index and self.request_interval_seconds:
                    import time

                    time.sleep(self.request_interval_seconds)
                payload = self._request(client, chunk)
                raw = temp / f"chunk-{index}.wav"
                raw.write_bytes(payload)
                _validate_wav(raw)
                payloads.append(payload)
                self.last_request_count += 1
            if len(payloads) == 1:
                # Preserve the provider's natural lead-in/tail for single-chunk
                # narration instead of trimming a valid complete file.
                output_path.write_bytes(payloads[0])
                return
            pieces: list[Any] = []
            sample_rate: int | None = None
            for index in range(len(payloads)):
                audio, rate = _read_wav_mono(temp / f"chunk-{index}.wav")
                if sample_rate is None:
                    sample_rate = rate
                elif rate != sample_rate:
                    raise TtsUnavailableError(
                        "Gemini TTS chunk sample rates differ; refusing to "
                        "concatenate incompatible audio.",
                        details={"first_rate": sample_rate, "chunk_rate": rate},
                    )
                audio = _trim_pcm_silence(audio, rate)
                if not audio.size:
                    raise TtsUnavailableError(
                        f"Gemini TTS chunk {index} contains no usable audio"
                    )
                if pieces and self.chunk_pause_ms:
                    import numpy as np

                    pieces.append(
                        np.zeros(
                            int(rate * self.chunk_pause_ms / 1000.0),
                            dtype="float32",
                        )
                    )
                pieces.append(audio)
            if sample_rate is None or not pieces:
                raise TtsUnavailableError("Gemini TTS produced no usable audio")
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
                    f"Gemini TTS narration timed out after {timeout_seconds:.1f}s",
                    details={"timeout_seconds": timeout_seconds},
                    cause=exc,
                ) from exc
            except TtsUnavailableError:
                raise
            except Exception as exc:
                raise TtsUnavailableError(
                    f"Gemini TTS narration failed: {exc}",
                    cause=exc,
                ) from exc
        _validate_wav(Path(output_path))


__all__ = [
    "GEMINI_TTS_API_VERSION",
    "GEMINI_TTS_CHUNK_CHARS",
    "GEMINI_TTS_CHUNK_PAUSE_MS",
    "GEMINI_TTS_MAX_CHUNKS",
    "GEMINI_TTS_MODEL",
    "GEMINI_TTS_STYLE_AR",
    "GEMINI_TTS_VERSION",
    "GEMINI_TTS_VOICE_AR",
    "GeminiTTSNarrator",
]
