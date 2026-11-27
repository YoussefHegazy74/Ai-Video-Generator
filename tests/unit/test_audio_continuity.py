"""Tests for conservative audio continuity and A/V sync checks."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from ai_video_generator.integrations.narration_synthesizer import _write_pcm_wav
from ai_video_generator.video.audio_continuity import (
    compress_internal_silences,
    decode_audio,
    evaluate_continuity,
    find_silences,
)


def _tone(seconds: float, rate: int = 24000, hz: float = 440.0) -> np.ndarray:
    t = np.arange(int(rate * seconds), dtype=np.float32) / rate
    return (0.24 * np.sin(2 * np.pi * hz * t)).astype(np.float32)


def _silence(seconds: float, rate: int = 24000) -> np.ndarray:
    return np.zeros(int(rate * seconds), dtype=np.float32)


def _voiced_samples(samples: np.ndarray) -> int:
    return int(np.count_nonzero(np.abs(samples) > 0.01))


def test_long_internal_pause_is_capped_without_removing_speech():
    samples = np.concatenate([_tone(1.0), _silence(0.9), _tone(1.0)])
    result = compress_internal_silences(
        samples,
        24000,
        max_silence_seconds=0.32,
        min_silence_seconds=0.45,
    )

    assert result.edits
    assert result.removed_seconds == pytest.approx(0.58, abs=0.02)
    assert _voiced_samples(result.samples) == pytest.approx(
        _voiced_samples(samples), abs=10
    )
    internal = [
        interval
        for interval in find_silences(result.samples, 24000, min_duration_seconds=0.2)
        if interval.start > 0.5 and interval.end < result.final_duration - 0.5
    ]
    assert max(interval.duration for interval in internal) <= 0.35


def test_adjacent_pause_fragments_are_merged_before_compression():
    # Two 0.5 s silences separated by a 20 ms low-level blip are one audible gap.
    samples = np.concatenate(
        [
            _tone(0.8),
            _silence(0.5),
            _tone(0.02) * 0.001,
            _silence(0.5),
            _tone(0.8),
        ]
    )
    result = compress_internal_silences(
        samples,
        24000,
        max_silence_seconds=0.32,
        min_silence_seconds=0.42,
    )

    assert len(result.edits) == 1
    assert result.edits[0].original_duration == pytest.approx(1.02, abs=0.03)
    assert result.removed_seconds == pytest.approx(0.70, abs=0.03)


def test_short_natural_pause_is_preserved():
    samples = np.concatenate([_tone(1.0), _silence(0.30), _tone(1.0)])
    result = compress_internal_silences(samples, 24000)

    assert result.edits == []
    assert result.final_duration == pytest.approx(2.30, abs=0.01)


def test_leading_and_trailing_silence_are_not_compressed():
    samples = np.concatenate([_silence(0.5), _tone(1.0), _silence(0.5)])
    result = compress_internal_silences(samples, 24000)

    assert result.edits == []
    assert result.final_duration == pytest.approx(2.0, abs=0.01)


def test_find_silences_reports_exact_interval():
    samples = np.concatenate([_tone(0.5), _silence(0.8), _tone(0.5)])
    intervals = find_silences(samples, 24000, min_duration_seconds=0.4)

    assert len(intervals) == 1
    assert intervals[0].start == pytest.approx(0.5, abs=0.03)
    assert intervals[0].end == pytest.approx(1.3, abs=0.03)


def _write_media(tmp_path: Path, samples: np.ndarray) -> tuple[Path, Path]:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("ffmpeg and ffprobe are required")
    wav = tmp_path / "master.wav"
    _write_pcm_wav(wav, [samples], 24000)
    video = tmp_path / "final.mp4"
    duration = samples.size / 24000.0
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"color=c=white:s=320x180:d={duration:.3f}",
            "-i",
            str(wav),
            "-filter_complex",
            "[1:a]apad=pad_dur=0.20,aresample=48000[a]",
            "-map",
            "0:v:0",
            "-map",
            "[a]",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-t",
            f"{duration:.3f}",
            "-movflags",
            "+faststart",
            str(video),
        ],
        check=True,
    )
    return wav, video


def test_av_sync_and_continuity_pass_for_compressed_audio(tmp_path: Path):
    samples = np.concatenate([_tone(1.0), _silence(0.9), _tone(1.0)])
    compressed = compress_internal_silences(
        samples, 24000, max_silence_seconds=0.32
    ).samples
    wav, video = _write_media(tmp_path, compressed)
    manifest = {
        "concepts": [
            {
                "concept_id": "demo",
                "sentences": [{"duration_seconds": compressed.size / 24000.0}],
                "event_seconds": compressed.size / 24000.0,
            }
        ]
    }
    report = evaluate_continuity(
        master_audio=wav,
        final_video=video,
        language_manifest=manifest,
        sentence_gap_seconds=0.0,
    )

    assert report.passed, report.errors
    assert report.metrics["audio_packet_gaps_over_threshold"] == 0
    assert abs(report.metrics["start_delta_seconds"]) <= 0.05
    assert abs(report.metrics["duration_delta_seconds"]) <= 0.10
    assert report.metrics["present_segment_count"] == 1


def test_missing_expected_segment_is_reported(tmp_path: Path):
    samples = np.concatenate([_tone(1.0), _silence(1.0)])
    wav, video = _write_media(tmp_path, samples)
    manifest = {
        "concepts": [
            {
                "concept_id": "demo",
                "sentences": [
                    {"duration_seconds": 1.0},
                    {"duration_seconds": 0.5},
                ],
                "event_seconds": 2.0,
            }
        ]
    }
    report = evaluate_continuity(
        master_audio=wav,
        final_video=video,
        language_manifest=manifest,
        sentence_gap_seconds=0.5,
    )

    assert not report.passed
    assert report.metrics["present_segment_count"] < 2
    assert any("missing or silent" in error for error in report.errors)


def test_sentence_boundary_pause_is_not_flagged_as_internal(tmp_path: Path):
    samples = np.concatenate([_tone(1.0), _silence(0.6), _tone(1.0)])
    wav, video = _write_media(tmp_path, samples)
    manifest = {
        "concepts": [
            {
                "concept_id": "demo",
                "sentences": [
                    {"duration_seconds": 1.3},
                    {"duration_seconds": 1.3},
                ],
                "event_seconds": 2.6,
            }
        ]
    }
    report = evaluate_continuity(
        master_audio=wav,
        final_video=video,
        language_manifest=manifest,
        sentence_gap_seconds=0.0,
        sentence_boundary_times=[1.3],
    )

    assert report.passed, report.errors
    assert report.metrics["sentence_boundary_pause_count"] >= 1
    assert report.metrics["long_internal_silence_count"] == 0


def test_av_sync_reports_long_internal_pause(tmp_path: Path):
    samples = np.concatenate([_tone(1.0), _silence(0.9), _tone(1.0)])
    wav, video = _write_media(tmp_path, samples)
    manifest = {
        "concepts": [
            {
                "concept_id": "demo",
                "sentences": [{"duration_seconds": samples.size / 24000.0}],
                "event_seconds": samples.size / 24000.0,
            }
        ]
    }
    report = evaluate_continuity(
        master_audio=wav,
        final_video=video,
        language_manifest=manifest,
        sentence_gap_seconds=0.0,
    )

    assert not report.passed
    assert report.metrics["long_internal_silence_count"] >= 1
