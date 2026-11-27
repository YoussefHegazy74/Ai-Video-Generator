"""Audio-continuity diagnostics and conservative silence compression.

The functions here distinguish three kinds of non-speech interval:

* sentence gaps inserted by an editor;
* completed-diagram holds after a concept;
* pauses inside a sentence.

Only the third kind is compressed, and only when it is longer than a natural
pause. Speech samples are never removed. Long TTS/prosody pauses are shortened
to a fixed natural pause, with the removed time reported so a caller can add it
back to a comprehension hold.
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

import numpy as np


@dataclass(frozen=True, slots=True)
class SilenceInterval:
    start: float
    end: float

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)


@dataclass(slots=True)
class SilenceEdit:
    start: float
    end: float
    original_duration: float
    kept_duration: float
    removed_duration: float


@dataclass(slots=True)
class CompressionResult:
    samples: np.ndarray
    sample_rate: int
    edits: list[SilenceEdit] = field(default_factory=list)
    original_duration: float = 0.0
    final_duration: float = 0.0

    @property
    def removed_seconds(self) -> float:
        return sum(edit.removed_duration for edit in self.edits)


@dataclass(slots=True)
class StreamTiming:
    stream: str
    first_pts: float | None
    last_pts: float | None
    packet_count: int
    max_packet_gap: float | None
    min_packet_gap: float | None
    packet_gaps_over_threshold: int


@dataclass(slots=True)
class ContinuityReport:
    passed: bool = False
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)
    silences: list[dict] = field(default_factory=list)
    audio_timing: StreamTiming | None = None
    video_timing: StreamTiming | None = None

    def to_dict(self) -> dict:
        from dataclasses import asdict

        return {
            "passed": self.passed,
            "errors": self.errors,
            "warnings": self.warnings,
            "metrics": self.metrics,
            "silences": self.silences,
            "audio_timing": asdict(self.audio_timing)
            if self.audio_timing
            else None,
            "video_timing": asdict(self.video_timing)
            if self.video_timing
            else None,
        }

    def to_markdown(self) -> str:
        data = self.to_dict()
        m = data["metrics"]
        lines = [
            "# Audio Continuity and A/V Sync Report",
            "",
            f"**Status:** {'PASS' if data['passed'] else 'FAIL'}",
            "",
            "## Measured",
            "",
            f"- Audio duration: {m.get('audio_duration_seconds')} s",
            f"- Video duration: {m.get('video_duration_seconds')} s",
            f"- Duration delta: {m.get('duration_delta_seconds')} s",
            f"- Audio start PTS: {m.get('audio_start_pts')} s",
            f"- Video start PTS: {m.get('video_start_pts')} s",
            f"- Start delta: {m.get('start_delta_seconds')} s",
            f"- Audio packets: {m.get('audio_packet_count')}",
            f"- Maximum audio packet gap: "
            f"{m.get('max_audio_packet_gap')} s",
            f"- Audio packet gaps over threshold: "
            f"{m.get('audio_packet_gaps_over_threshold')}",
            f"- Long internal silences: {m.get('long_internal_silence_count')}",
            f"- Intentional holds: {m.get('hold_count')}",
            f"- Sentence-boundary gaps: {m.get('sentence_gap_count')}",
            f"- Preserved short pauses: {m.get('preserved_pause_count')}",
            f"- Expected speech segments present: "
            f"{m.get('present_segment_count')}/{m.get('expected_segment_count')}",
            "",
        ]
        if data["errors"]:
            lines.extend(["## Errors", "", *[f"- {x}" for x in data["errors"]]])
        if data["warnings"]:
            lines.extend(
                ["## Warnings", "", *[f"- {x}" for x in data["warnings"]]]
            )
        lines.extend(
            [
                "",
                "## Non-speech intervals",
                "",
                "| Start | End | Duration | Classification |",
                "| ---: | ---: | ---: | --- |",
            ]
        )
        for item in data["silences"]:
            lines.append(
                f"| {item['start']:.3f} | {item['end']:.3f} | "
                f"{item['duration']:.3f} | {item['classification']} |"
            )
        return "\n".join(lines) + "\n"


def decode_audio(path: Path, *, sample_rate: int = 24000) -> np.ndarray:
    result = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(path),
            "-map",
            "0:a:0",
            "-f",
            "f32le",
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            "-",
        ],
        capture_output=True,
        check=True,
    )
    return np.frombuffer(result.stdout, dtype="<f4").astype(np.float32)


def probe_duration(path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=nw=1:nk=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(result.stdout.strip())


def find_silences(
    samples: np.ndarray,
    sample_rate: int,
    *,
    threshold_dbfs: float = -45.0,
    min_duration_seconds: float = 0.20,
    merge_gap_seconds: float = 0.0,
) -> list[SilenceInterval]:
    values = np.asarray(samples, dtype=np.float32).reshape(-1)
    if values.size == 0:
        return []
    frame = max(1, int(sample_rate * 0.02))
    usable = values[: values.size - (values.size % frame)]
    rms = np.sqrt(np.mean(usable.reshape(-1, frame) ** 2, axis=1))
    silent = rms < 10.0 ** (threshold_dbfs / 20.0)
    intervals: list[SilenceInterval] = []
    index = 0
    while index < silent.size:
        if not silent[index]:
            index += 1
            continue
        start = index
        while index < silent.size and silent[index]:
            index += 1
        end = index
        start_seconds = start * frame / sample_rate
        end_seconds = min(values.size / sample_rate, end * frame / sample_rate)
        if end_seconds - start_seconds >= min_duration_seconds:
            intervals.append(SilenceInterval(start_seconds, end_seconds))
    if merge_gap_seconds > 0 and len(intervals) > 1:
        merged: list[SilenceInterval] = [intervals[0]]
        for interval in intervals[1:]:
            if interval.start - merged[-1].end <= merge_gap_seconds:
                merged[-1] = SilenceInterval(
                    merged[-1].start, max(merged[-1].end, interval.end)
                )
            else:
                merged.append(interval)
        intervals = merged
    return intervals


def compress_internal_silences(
    samples: np.ndarray,
    sample_rate: int,
    *,
    max_silence_seconds: float = 0.32,
    threshold_dbfs: float = -45.0,
    min_silence_seconds: float = 0.45,
    edge_guard_seconds: float = 0.08,
) -> CompressionResult:
    values = np.asarray(samples, dtype=np.float32).reshape(-1)
    original_duration = values.size / float(sample_rate)
    intervals = find_silences(
        values,
        sample_rate,
        threshold_dbfs=threshold_dbfs,
        min_duration_seconds=min_silence_seconds,
        merge_gap_seconds=0.06,
    )
    chunks: list[np.ndarray] = []
    join_samples: list[int] = []
    edits: list[SilenceEdit] = []
    cursor = 0.0
    for interval in intervals:
        if interval.start <= edge_guard_seconds:
            continue
        if interval.end >= original_duration - edge_guard_seconds:
            continue
        if interval.duration <= max_silence_seconds:
            continue
        keep = max_silence_seconds
        keep_end = min(interval.end, interval.start + keep)
        kept_duration = keep_end - interval.start
        keep_end_sample = int(round(keep_end * sample_rate))
        cursor_sample = int(round(cursor * sample_rate))
        chunks.append(values[cursor_sample:keep_end_sample])
        join_samples.append(sum(chunk.size for chunk in chunks))
        cursor = interval.end
        edits.append(
            SilenceEdit(
                start=round(interval.start, 4),
                end=round(interval.end, 4),
                original_duration=round(interval.duration, 4),
                kept_duration=round(kept_duration, 4),
                removed_duration=round(interval.duration - kept_duration, 4),
            )
        )
    chunks.append(values[int(round(cursor * sample_rate)) :])
    result = np.concatenate(chunks) if chunks else values
    # Short symmetric fades at silence-to-silence joins prevent encoder clicks.
    fade = max(1, int(sample_rate * 0.004))
    for join in join_samples:
        if fade < join < result.size - fade:
            ramp = np.linspace(1.0, 0.0, fade, dtype=np.float32)
            result[join - fade : join] *= ramp
            result[join : join + fade] *= ramp[::-1]
    return CompressionResult(
        samples=result,
        sample_rate=sample_rate,
        edits=edits,
        original_duration=round(original_duration, 4),
        final_duration=round(result.size / float(sample_rate), 4),
    )


def _probe_packets(path: Path, stream: str) -> StreamTiming:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            stream,
            "-show_entries",
            "packet=pts_time,duration_time",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    packets = json.loads(result.stdout).get("packets", [])
    pts = sorted(
        float(packet["pts_time"])
        for packet in packets
        if packet.get("pts_time") not in {None, "N/A"}
    )
    diffs = [round(b - a, 6) for a, b in zip(pts, pts[1:])]
    expected = 1024 / 48000 if stream.startswith("a") else 1 / 15
    return StreamTiming(
        stream=stream,
        first_pts=round(pts[0], 6) if pts else None,
        last_pts=round(pts[-1], 6) if pts else None,
        packet_count=len(pts),
        max_packet_gap=max(diffs) if diffs else None,
        min_packet_gap=min(diffs) if diffs else None,
        packet_gaps_over_threshold=sum(
            1 for diff in diffs if diff > expected * 1.5
        ),
    )


def _expected_intervals(
    language_manifest: dict,
    *,
    sentence_gap_seconds: float,
) -> tuple[list[tuple[float, float, str]], list[tuple[float, float, str]], list[tuple[float, float, str]]]:
    speech: list[tuple[float, float, str]] = []
    sentence_gaps: list[tuple[float, float, str]] = []
    holds: list[tuple[float, float, str]] = []
    cursor = 0.0
    for concept in language_manifest["concepts"]:
        start = cursor
        sentence_start = start
        for index, sentence in enumerate(concept["sentences"]):
            end = sentence_start + float(sentence["duration_seconds"])
            speech.append((sentence_start, end, f"{concept['concept_id']}:s{index + 1}"))
            if index < len(concept["sentences"]) - 1:
                if sentence_gap_seconds > 0:
                    gap_end = end + sentence_gap_seconds
                    sentence_gaps.append(
                        (end, gap_end, f"{concept['concept_id']}:gap{index + 1}")
                    )
                    sentence_start = gap_end
                else:
                    sentence_start = end
            else:
                sentence_start = end
        speech_end = sentence_start
        event_end = start + float(concept["event_seconds"])
        holds.append((speech_end, event_end, f"{concept['concept_id']}:hold"))
        cursor = event_end
    return speech, sentence_gaps, holds


def _classify(
    interval: SilenceInterval,
    *,
    speech: list[tuple[float, float, str]],
    sentence_gaps: list[tuple[float, float, str]],
    holds: list[tuple[float, float, str]],
    sentence_boundary_times: Iterable[float] | None = None,
    sentence_boundary_tolerance_seconds: float = 0.35,
    tolerance: float = 0.20,
) -> tuple[str, str | None]:
    hold_tolerance = max(tolerance, 0.50)
    for start, end, label in holds:
        if (
            abs(interval.start - start) <= hold_tolerance
            and abs(interval.end - end) <= hold_tolerance
        ):
            return "intentional_hold", label
    for start, end, label in sentence_gaps:
        if abs(interval.start - start) <= tolerance and abs(interval.end - end) <= tolerance:
            return "sentence_gap", label
    if sentence_boundary_times:
        midpoint = (interval.start + interval.end) / 2.0
        if any(
            abs(midpoint - boundary) <= sentence_boundary_tolerance_seconds
            for boundary in sentence_boundary_times
        ):
            return "sentence_boundary_pause", None
    for start, end, label in speech:
        if start + 0.15 < interval.start and interval.end < end - 0.15:
            return "internal_pause", label
    return "boundary_or_unclassified", None


def evaluate_continuity(
    *,
    master_audio: Path,
    final_video: Path,
    language_manifest: dict,
    sentence_gap_seconds: float,
    internal_pause_max_seconds: float = 0.45,
    sentence_boundary_times: Iterable[float] | None = None,
    sentence_boundary_tolerance_seconds: float = 0.35,
) -> ContinuityReport:
    report = ContinuityReport()
    audio = decode_audio(final_video)
    audio_duration = audio.size / 24000.0
    video_duration = probe_duration(final_video)
    master_duration = probe_duration(master_audio)
    audio_timing = _probe_packets(final_video, "a:0")
    video_timing = _probe_packets(final_video, "v:0")
    report.audio_timing = audio_timing
    report.video_timing = video_timing

    start_delta = (
        (audio_timing.first_pts or 0.0) - (video_timing.first_pts or 0.0)
    )
    audio_end = (audio_timing.last_pts or 0.0) + 1024 / 48000
    duration_delta = audio_end - (video_timing.last_pts or 0.0)
    result = find_silences(
        audio, 24000, threshold_dbfs=-45.0, min_duration_seconds=0.20
    )
    speech, sentence_gaps, holds = _expected_intervals(
        language_manifest, sentence_gap_seconds=sentence_gap_seconds
    )
    records = []
    counts: dict[str, int] = {}
    for interval in result:
        classification, label = _classify(
            interval,
            speech=speech,
            sentence_gaps=sentence_gaps,
            holds=holds,
            sentence_boundary_times=sentence_boundary_times,
            sentence_boundary_tolerance_seconds=sentence_boundary_tolerance_seconds,
        )
        counts[classification] = counts.get(classification, 0) + 1
        records.append(
            {
                "start": round(interval.start, 3),
                "end": round(interval.end, 3),
                "duration": round(interval.duration, 3),
                "classification": classification,
                "label": label,
            }
        )
    long_internal = [
        row
        for row in records
        if row["classification"] == "internal_pause"
        and row["duration"] > internal_pause_max_seconds
    ]
    expected_segments = speech
    present_segments = 0
    threshold = 10 ** (-45 / 20)
    for start, end, _ in expected_segments:
        start_sample = max(0, int(round(start * 24000)))
        end_sample = min(audio.size, int(round(end * 24000)))
        segment = audio[start_sample:end_sample]
        if segment.size == 0:
            continue
        frame = max(1, int(24000 * 0.02))
        usable = segment[: segment.size - (segment.size % frame)]
        if usable.size == 0:
            continue
        rms = np.sqrt(np.mean(usable.reshape(-1, frame) ** 2, axis=1))
        if float(np.max(rms)) > threshold:
            present_segments += 1

    report.metrics = {
        "audio_duration_seconds": round(audio_duration, 3),
        "master_audio_duration_seconds": round(master_duration, 3),
        "video_duration_seconds": round(video_duration, 3),
        "duration_delta_seconds": round(duration_delta, 3),
        "audio_start_pts": audio_timing.first_pts,
        "video_start_pts": video_timing.first_pts,
        "start_delta_seconds": round(start_delta, 3),
        "audio_packet_count": audio_timing.packet_count,
        "video_packet_count": video_timing.packet_count,
        "max_audio_packet_gap": audio_timing.max_packet_gap,
        "audio_packet_gaps_over_threshold": audio_timing.packet_gaps_over_threshold,
        "max_video_packet_gap": video_timing.max_packet_gap,
        "video_packet_gaps_over_threshold": video_timing.packet_gaps_over_threshold,
        "hold_count": counts.get("intentional_hold", 0),
        "sentence_gap_count": counts.get("sentence_gap", 0),
        "sentence_boundary_pause_count": counts.get(
            "sentence_boundary_pause", 0
        ),
        "internal_pause_count": counts.get("internal_pause", 0),
        "long_internal_silence_count": len(long_internal),
        "preserved_pause_count": counts.get("internal_pause", 0)
        - len(long_internal),
        "unclassified_count": counts.get("boundary_or_unclassified", 0),
        "expected_segment_count": len(expected_segments),
        "present_segment_count": present_segments,
    }
    report.silences = records

    if audio_timing.packet_gaps_over_threshold:
        report.errors.append(
            "audio packet timestamps contain gaps over 1.5x the AAC frame duration"
        )
    if abs(start_delta) > 0.05:
        report.errors.append(
            f"audio/video start delta is {start_delta:.3f}s (limit 0.050s)"
        )
    if abs(duration_delta) > 0.10:
        report.errors.append(
            f"audio/video end delta is {duration_delta:.3f}s (limit 0.100s)"
        )
    if abs(audio_duration - video_duration) > 0.10:
        report.errors.append(
            f"decoded audio/video duration delta is "
            f"{audio_duration - video_duration:.3f}s (limit 0.100s)"
        )
    if present_segments < len(expected_segments):
        report.errors.append(
            f"{len(expected_segments) - present_segments} expected speech "
            "segment(s) are missing or silent"
        )
    if long_internal:
        report.errors.append(
            f"{len(long_internal)} internal pause(s) exceed "
            f"{internal_pause_max_seconds:.2f}s"
        )
    if counts.get("intentional_hold", 0) != len(holds):
        report.warnings.append(
            f"detected {counts.get('intentional_hold', 0)} holds, "
            f"expected {len(holds)}"
        )
    report.passed = not report.errors
    return report


__all__ = [
    "CompressionResult",
    "ContinuityReport",
    "SilenceEdit",
    "SilenceInterval",
    "StreamTiming",
    "compress_internal_silences",
    "decode_audio",
    "evaluate_continuity",
    "find_silences",
    "probe_duration",
]
