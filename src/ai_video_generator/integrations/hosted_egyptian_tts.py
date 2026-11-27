"""Hosted Egyptian Arabic TTS adapters (Gradio Spaces).

These adapters call public Hugging Face Spaces that run Egyptian-specific
models. They never fall back to Edge. A missing/ sleeping Space or an HTTP error
raises ``TtsUnavailableError`` so poor-quality narration is not mistaken for a
successful generation.

No credential is required for the public Spaces, but an optional HF token can be
supplied through ``HF_TOKEN`` for rate limits or private deployments. Tokens are
never logged.
"""

from __future__ import annotations

import concurrent.futures
import json
import os
import re
import tempfile
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import Any

from ai_video_generator.core.exceptions import TtsUnavailableError
import numpy as np

from ai_video_generator.integrations.narration_synthesizer import (
    _read_wav_mono,
    _trim_pcm_silence,
    _write_pcm_wav,
)

NAMA_SPACE_ID = "omarelshehy/NAMAA-Egyptian-Voice"
NAMA_MODEL_ID = "NAMAA-Space/NAMAA-Egyptian-TTS"
VOICETUT_SPACE_ID = "mohammedaly22/VoiceTut-TTS"
VOICETUT_MODEL_ID = "mohammedaly22/VoiceTut-TTS"
HOSTED_EGYPTIAN_TTS_VERSION = "hosted_egyptian_tts_v1"

_SSE_DATA = re.compile(r"^data:\s*(.+)$", re.MULTILINE)


def _space_host(space_id: str) -> str:
    return f"https://{space_id.replace('/', '-').replace('.', '-').lower()}.hf.space"


class GradioSpaceClient:
    """Minimal Gradio 5 call client with bounded retries and no SDK dependency."""

    def __init__(
        self,
        space_id: str,
        *,
        timeout_seconds: float = 300.0,
        token_env: str = "HF_TOKEN",
    ) -> None:
        self.space_id = space_id
        self.host = _space_host(space_id)
        self.timeout_seconds = float(timeout_seconds)
        self.token_env = token_env

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
            "User-Agent": "ai-video-generator-egyptian-tts/1.0",
        }
        token = os.environ.get(self.token_env)
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def call(self, endpoint: str, data: list[Any]) -> list[Any]:
        path = endpoint if endpoint.startswith("/") else f"/{endpoint}"
        payload = json.dumps({"data": data}, ensure_ascii=False).encode("utf-8")
        last_error: Exception | None = None
        for attempt in range(1, 4):
            try:
                request = urllib.request.Request(
                    f"{self.host}/gradio_api/call{path}",
                    data=payload,
                    headers=self._headers(),
                    method="POST",
                )
                with urllib.request.urlopen(
                    request, timeout=min(60.0, self.timeout_seconds)
                ) as response:
                    body = json.loads(response.read().decode("utf-8"))
                event_id = body.get("event_id")
                if not event_id:
                    raise TtsUnavailableError(
                        f"{self.space_id} did not return a Gradio event id",
                        details={"response": str(body)[:300]},
                    )
                stream_request = urllib.request.Request(
                    f"{self.host}/gradio_api/call{path}/{event_id}",
                    headers=self._headers(),
                    method="GET",
                )
                with urllib.request.urlopen(
                    stream_request, timeout=self.timeout_seconds
                ) as stream:
                    raw = stream.read().decode("utf-8", "replace")
                return self._parse_sse(raw)
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", "replace")[:500]
                if exc.code in {401, 403}:
                    raise TtsUnavailableError(
                        f"{self.space_id} rejected the request; check HF_TOKEN "
                        "or Space visibility.",
                        details={"status": exc.code, "body": detail},
                    ) from exc
                if exc.code == 429:
                    raise TtsUnavailableError(
                        f"{self.space_id} rate limit reached; not retrying "
                        "indefinitely.",
                        details={"status": exc.code, "body": detail},
                    ) from exc
                last_error = exc
            except TtsUnavailableError:
                raise
            except Exception as exc:  # network, timeout, malformed body
                last_error = exc
            if attempt < 3:
                time.sleep(1.5 * attempt)
        raise TtsUnavailableError(
            f"{self.space_id} call failed after bounded retries: {last_error}",
            cause=last_error if isinstance(last_error, Exception) else None,
        )

    def _parse_sse(self, raw: str) -> list[Any]:
        events = re.split(r"\n\n+", raw)
        last_data: list[Any] | None = None
        for event in events:
            lines = event.splitlines()
            kind = next(
                (line[7:].strip() for line in lines if line.startswith("event:")),
                "",
            )
            match = _SSE_DATA.search(event)
            if match is None:
                continue
            try:
                payload = json.loads(match.group(1))
            except json.JSONDecodeError as exc:
                raise TtsUnavailableError(
                    f"{self.space_id} returned malformed SSE data",
                    cause=exc,
                ) from exc
            if kind == "error":
                raise TtsUnavailableError(
                    f"{self.space_id} returned an error event",
                    details={"payload": str(payload)[:500]},
                )
            if kind == "complete":
                if not isinstance(payload, list):
                    raise TtsUnavailableError(
                        f"{self.space_id} returned an unexpected completion shape"
                    )
                return payload
            last_data = payload if isinstance(payload, list) else last_data
        if last_data is not None:
            return last_data
        raise TtsUnavailableError(f"{self.space_id} returned no completion event")

    def download(self, file_data: dict[str, Any], output_path: Path) -> None:
        url = file_data.get("url")
        if not url:
            raise TtsUnavailableError(
                f"{self.space_id} returned no downloadable audio URL"
            )
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url, timeout=self.timeout_seconds) as response:
            payload = response.read()
        if not payload:
            raise TtsUnavailableError(f"{self.space_id} returned empty audio")
        output_path.write_bytes(payload)


def _chunk_text(text: str, max_chars: int) -> list[str]:
    """Split at Arabic/English sentence boundaries, then words, under a limit."""
    cleaned = " ".join(text.split())
    if not cleaned:
        return []
    sentences = re.split(r"(?<=[.!?؟])\s+", cleaned)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        if not sentence:
            continue
        if current and len(current) + 1 + len(sentence) > max_chars:
            chunks.append(current)
            current = sentence
        elif not current:
            current = sentence
        else:
            current = f"{current} {sentence}"
        while len(current) > max_chars:
            split_at = current.rfind(" ", 0, max_chars)
            if split_at <= 0:
                split_at = max_chars
            chunks.append(current[:split_at].strip())
            current = current[split_at:].strip()
    if current:
        chunks.append(current)
    return [chunk for chunk in chunks if chunk]


class _HostedEgyptianNarrator:
    name = "hosted_egyptian"
    space_id = ""
    model_id = ""
    endpoint = ""
    max_chars = 300
    pause_ms = 140
    voice_label = "default"

    def __init__(self, *, timeout_seconds: float = 300.0) -> None:
        self.timeout_seconds = float(timeout_seconds)
        self.client = GradioSpaceClient(
            self.space_id, timeout_seconds=self.timeout_seconds
        )

    def available(self) -> bool:
        # Public Spaces are reachable without credentials. A sleeping/private
        # Space raises a typed error at synthesis time rather than silently
        # falling back to Edge.
        return True

    @property
    def cache_identity(self) -> dict[str, Any]:
        return {
            "narrator": self.name,
            "space": self.space_id,
            "model": self.model_id,
            "endpoint": self.endpoint,
            "voice": self.voice_label,
            "max_chars": self.max_chars,
            "pause_ms": self.pause_ms,
            "version": HOSTED_EGYPTIAN_TTS_VERSION,
        }

    def _request_data(self, text: str) -> list[Any]:
        raise NotImplementedError

    def _synthesize(self, text: str, output_path: Path) -> None:
        chunks = _chunk_text(text, self.max_chars)
        if not chunks:
            raise TtsUnavailableError(
                f"{self.space_id} received empty narration text"
            )
        pieces: list[Any] = []
        sample_rate = 24000
        with tempfile.TemporaryDirectory(
            prefix="aivg-hosted-egyptian-"
        ) as directory:
            temp = Path(directory)
            for index, chunk in enumerate(chunks):
                result = self.client.call(self.endpoint, self._request_data(chunk))
                file_data = next(
                    (
                        item
                        for item in result
                        if isinstance(item, dict) and item.get("url")
                    ),
                    None,
                )
                if file_data is None:
                    raise TtsUnavailableError(
                        f"{self.space_id} returned no audio file for chunk {index}"
                    )
                raw = temp / f"chunk-{index}.wav"
                self.client.download(file_data, raw)
                audio, sample_rate = _read_wav_mono(raw)
                audio = _trim_pcm_silence(audio, sample_rate)
                if pieces:
                    pieces.append(
                        np.zeros(
                            int(sample_rate * self.pause_ms / 1000.0),
                            dtype="float32",
                        )
                    )
                if audio.size:
                    pieces.append(audio)
        if not pieces:
            raise TtsUnavailableError(
                f"{self.space_id} produced no usable audio"
            )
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
                    f"{self.space_id} narration timed out after "
                    f"{timeout_seconds:.1f}s",
                    details={"timeout_seconds": timeout_seconds},
                    cause=exc,
                ) from exc
            except TtsUnavailableError:
                raise
            except Exception as exc:
                raise TtsUnavailableError(
                    f"{self.space_id} narration failed: {exc}",
                    cause=exc,
                ) from exc


class NamaaSpaceNarrator(_HostedEgyptianNarrator):
    """NAMAA Egyptian Chatterbox fine-tune (default female reference voice).

    The public Space truncates input to 300 characters, so this adapter chunks
    by sentence and concatenates PCM with a short pause.
    """

    name = "namaa_space"
    space_id = NAMA_SPACE_ID
    model_id = NAMA_MODEL_ID
    endpoint = "/generate_tts_audio"
    max_chars = 280
    voice_label = "default_female"

    def __init__(
        self,
        *,
        space_id: str = NAMA_SPACE_ID,
        timeout_seconds: float = 300.0,
    ) -> None:
        self.space_id = space_id
        super().__init__(timeout_seconds=timeout_seconds)

    def _request_data(self, text: str) -> list[Any]:
        return [text, None, 0.5, 0.8, 0, 0.5]


class VoiceTutSpaceNarrator(_HostedEgyptianNarrator):
    """VoiceTut Egyptian OmniVoice adapter with built-in voices."""

    name = "voicetut_space"
    space_id = VOICETUT_SPACE_ID
    model_id = VOICETUT_MODEL_ID
    endpoint = "/synthesize"
    max_chars = 2500

    def __init__(
        self,
        *,
        speaker: str = "Ahmed",
        language: str = "arz",
        num_step: int = 32,
        guidance: float = 2.5,
        speed: float = 1.0,
        normalize: bool = True,
        timeout_seconds: float = 300.0,
    ) -> None:
        super().__init__(timeout_seconds=timeout_seconds)
        self.speaker = speaker
        self.language = language
        self.num_step = int(num_step)
        self.guidance = float(guidance)
        self.speed = float(speed)
        self.normalize = bool(normalize)
        self.voice_label = speaker

    @property
    def cache_identity(self) -> dict[str, Any]:
        identity = super().cache_identity
        identity.update(
            {
                "speaker": self.speaker,
                "language": self.language,
                "num_step": self.num_step,
                "guidance": self.guidance,
                "speed": self.speed,
                "normalize": self.normalize,
            }
        )
        return identity

    def _request_data(self, text: str) -> list[Any]:
        return [
            text,
            self.language,
            "builtin",
            self.speaker,
            None,
            "",
            self.num_step,
            self.guidance,
            self.speed,
            self.normalize,
        ]


__all__ = [
    "GradioSpaceClient",
    "HOSTED_EGYPTIAN_TTS_VERSION",
    "NAMA_MODEL_ID",
    "NAMA_SPACE_ID",
    "NamaaSpaceNarrator",
    "VOICETUT_MODEL_ID",
    "VOICETUT_SPACE_ID",
    "VoiceTutSpaceNarrator",
]
