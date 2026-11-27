"""Tests for measured TTS duration probing."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_video_generator.integrations.narration_probe import NarrationDurationProbe
from ai_video_generator.video.media_probe import FFmpegTools

from tests.helpers import FakeNarrator


def test_probe_returns_measured_wav_duration(tmp_path: Path):
    narrator = FakeNarrator(duration_seconds=1.5)
    probe = NarrationDurationProbe(narrator, FFmpegTools(), timeout_seconds=30)

    measured = probe("A short narration sample.")

    assert measured == pytest.approx(1.5, abs=0.1)
    assert narrator.calls
    assert narrator.calls[0][0] == "A short narration sample."


def test_probe_normalizes_math_before_synthesis(tmp_path: Path):
    narrator = FakeNarrator(duration_seconds=1.0)
    probe = NarrationDurationProbe(narrator, FFmpegTools(), timeout_seconds=30)

    probe("1/2 plus 1/4 equals 3/4")

    spoken = narrator.calls[0][0]
    assert "one half" in spoken
    assert "one quarter" in spoken
