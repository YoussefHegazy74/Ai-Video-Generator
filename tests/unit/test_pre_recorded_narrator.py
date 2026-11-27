"""Tests for approved-narration reuse without TTS synthesis."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from ai_video_generator.core.exceptions import TtsUnavailableError
from ai_video_generator.integrations.pre_recorded_narrator import (
    PreRecordedNarrator,
    wav_duration_seconds,
)

from tests.helpers import _write_wav


def _wav(path: Path, duration: float = 1.5) -> Path:
    _write_wav(path, duration_seconds=duration)
    return path


def test_pre_recorded_narrator_copies_approved_audio(tmp_path: Path):
    source = _wav(tmp_path / "approved.wav", duration=1.25)
    narrator = PreRecordedNarrator({"scene-001": source}, language="en")
    narrator.current_scene_id = "scene-001"
    destination = tmp_path / "scene" / "narration.wav"

    narrator.synthesize("unrelated text", destination)

    assert destination.read_bytes() == source.read_bytes()
    assert wav_duration_seconds(destination) == pytest.approx(1.25, abs=0.01)
    manifest = narrator.reuse_manifest()
    assert manifest["synthesized"] is False
    record = manifest["scenes"][0]
    assert record["synthesized"] is False
    assert record["source_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert record["output_sha256"] == record["source_sha256"]


def test_pre_recorded_narrator_requires_scene_context(tmp_path: Path):
    narrator = PreRecordedNarrator(
        {"scene-001": _wav(tmp_path / "approved.wav")}
    )
    with pytest.raises(TtsUnavailableError):
        narrator.synthesize("text", tmp_path / "out.wav")


def test_pre_recorded_narrator_rejects_missing_audio(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        PreRecordedNarrator({"scene-001": tmp_path / "missing.wav"})


def test_pre_recorded_narrator_reports_available(tmp_path: Path):
    narrator = PreRecordedNarrator(
        {"scene-001": _wav(tmp_path / "approved.wav")}
    )
    assert narrator.available()
    assert narrator.name == "pre_recorded"
