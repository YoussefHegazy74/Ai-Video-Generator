"""Reuse approved narration audio when only the visual plan changes.

The narrator protocol is deliberately small: ``synthesize`` receives the text
and a destination path. This adapter ignores synthesis and copies a previously
approved per-scene WAV instead. The provider sets ``current_scene_id`` before
each scene, so a scene's audio cannot be confused with another scene's text.
"""

from __future__ import annotations

import hashlib
import shutil
import wave
from pathlib import Path
from typing import Mapping

from ai_video_generator.core.exceptions import TtsUnavailableError


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def wav_duration_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as handle:
        frame_rate = handle.getframerate()
        frames = handle.getnframes()
    if frame_rate <= 0 or frames <= 0:
        raise TtsUnavailableError(
            "Pre-recorded narration WAV has no audio frames",
            details={"path": str(path)},
        )
    return frames / float(frame_rate)


class PreRecordedNarrator:
    """Narration adapter that copies approved audio without any TTS call."""

    name = "pre_recorded"
    preserve_english_terms = True
    strategy = "single"

    def __init__(
        self,
        scene_audio: Mapping[str, Path],
        *,
        language: str = "en",
    ) -> None:
        self.scene_audio = {
            scene_id: Path(path) for scene_id, path in scene_audio.items()
        }
        self.language = language
        self.current_scene_id: str | None = None
        self.reuse: list[dict[str, object]] = []
        missing = [
            scene_id
            for scene_id, path in self.scene_audio.items()
            if not path.is_file()
        ]
        if missing:
            raise FileNotFoundError(
                "Missing approved narration WAV(s): " + ", ".join(sorted(missing))
            )

    def available(self) -> bool:
        return bool(self.scene_audio) and all(
            path.is_file() for path in self.scene_audio.values()
        )

    def synthesize(
        self,
        text: str,
        output_path: Path,
        *,
        timeout_seconds: float = 60.0,
    ) -> None:
        del timeout_seconds
        if self.current_scene_id is None:
            raise TtsUnavailableError(
                "PreRecordedNarrator requires the provider to set current_scene_id"
            )
        source = self.scene_audio.get(self.current_scene_id)
        if source is None:
            raise TtsUnavailableError(
                "No approved narration audio for scene",
                details={"scene_id": self.current_scene_id},
            )
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, output_path)
        self.reuse.append(
            {
                "scene_id": self.current_scene_id,
                "source_path": str(source),
                "source_sha256": _sha256(source),
                "output_path": str(output_path),
                "output_sha256": _sha256(output_path),
                "duration_seconds": round(wav_duration_seconds(source), 3),
                "synthesized": False,
                "text_sha256": hashlib.sha256(
                    text.encode("utf-8")
                ).hexdigest(),
            }
        )

    def reuse_manifest(self) -> dict[str, object]:
        return {
            "narrator": self.name,
            "language": self.language,
            "synthesized": False,
            "scenes": list(self.reuse),
        }


__all__ = ["PreRecordedNarrator", "wav_duration_seconds"]
