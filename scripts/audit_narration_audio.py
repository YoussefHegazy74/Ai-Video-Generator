#!/usr/bin/env python
"""Audit final benchmark audio: levels, pauses, rate, and A/V sync.

This is an automated audit. It cannot prove dialect authenticity or
pronunciation quality; those rows are explicitly marked pending human review.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

BENCHMARKS = {
    "en-5min-v6": ("longform-en-5min-v6-20261120", "en"),
    "en-10min-v4": ("longform-en-10min-v4-20261120", "en"),
    "ar-5min-v4i": ("longform-ar-5min-v4i-20261120", "ar-EG"),
    "ar-10min-v1": ("longform-ar-10min-v1-20261120", "ar-EG"),
}


def _probe(path: Path) -> dict:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration,size,bit_rate:stream=index,codec_type,codec_name,duration,sample_rate,channels",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    return json.loads(result.stdout or "{}")


def _decode(path: Path, target: Path) -> None:
    result = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "24000",
            "-c:a",
            "pcm_s16le",
            str(target),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip()[-500:])


def _audio_metrics(path: Path, word_count: int) -> dict:
    with wave.open(str(path), "rb") as handle:
        rate = handle.getframerate()
        channels = handle.getnchannels()
        frames = handle.readframes(handle.getnframes())
    audio = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
    duration = len(audio) / rate
    rms = float(np.sqrt(np.mean(audio**2))) if len(audio) else 0.0
    peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
    frame_size = max(1, int(rate * 0.02))
    usable = audio[: len(audio) - (len(audio) % frame_size)]
    frames_rms = (
        np.sqrt(np.mean(usable.reshape(-1, frame_size) ** 2, axis=1))
        if usable.size
        else np.array([0.0])
    )
    silent = frames_rms < 10 ** (-40 / 20.0)
    max_pause = 0.0
    run = 0
    for flag in silent:
        run = run + 1 if flag else 0
        max_pause = max(max_pause, run * 0.02)
    voiced = max(0.1, duration * (1.0 - float(np.mean(silent))))
    return {
        "duration_seconds": round(duration, 3),
        "sample_rate": rate,
        "channels": channels,
        "rms_dbfs": round(20 * np.log10(max(rms, 1e-9)), 2),
        "peak_dbfs": round(20 * np.log10(max(peak, 1e-9)), 2),
        "clipping_ratio": round(float(np.mean(np.abs(audio) >= 0.999)), 6),
        "silence_ratio": round(float(np.mean(silent)), 4),
        "max_pause_seconds": round(max_pause, 3),
        "words": word_count,
        "words_per_voiced_second": round(word_count / voiced, 2)
        if word_count
        else None,
    }


def _word_count(job_id: str) -> int:
    path = ROOT / "artifacts" / "long_form" / job_id / "long_form_manifest.json"
    if not path.is_file():
        return 0
    manifest = json.loads(path.read_text(encoding="utf-8"))
    words = 0
    for chapter in manifest.get("chapters") or []:
        job = chapter.get("job_id")
        if not job:
            continue
        scene_set = ROOT / "artifacts" / "jobs" / job / "scene_set.json"
        if not scene_set.is_file():
            continue
        payload = json.loads(scene_set.read_text(encoding="utf-8"))
        for scene in payload.get("scenes") or []:
            words += len(str(scene.get("narration") or "").split())
    return words


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir", default="artifacts/audio_quality/audit-v1-20261120"
    )
    args = parser.parse_args(argv)
    output = (ROOT / args.output_dir).resolve()
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    with tempfile.TemporaryDirectory(prefix="aivg-audit-") as directory:
        temp = Path(directory)
        for name, (job_id, language) in BENCHMARKS.items():
            video = ROOT / "artifacts" / "jobs" / job_id / "final" / "final.mp4"
            if not video.is_file():
                rows.append({"name": name, "status": "missing", "path": str(video)})
                continue
            wav = temp / f"{name}.wav"
            _decode(video, wav)
            words = _word_count(job_id)
            probe = _probe(video)
            streams = {
                stream.get("codec_type"): stream
                for stream in probe.get("streams") or []
            }
            video_duration = float((streams.get("video") or {}).get("duration") or 0)
            audio_duration = float((streams.get("audio") or {}).get("duration") or 0)
            metrics = _audio_metrics(wav, words)
            metrics.update(
                {
                    "name": name,
                    "status": "generated",
                    "job_id": job_id,
                    "language": language,
                    "path": str(video),
                    "size_bytes": video.stat().st_size,
                    "sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
                    "video_duration_seconds": round(video_duration, 3),
                    "audio_stream_duration_seconds": round(audio_duration, 3),
                    "av_sync_delta_seconds": round(abs(video_duration - audio_duration), 3),
                }
            )
            rows.append(metrics)
    report = {
        "benchmark_id": "audit-v1-20261120",
        "method": "ffprobe + FFmpeg decode + 20 ms RMS silence detection",
        "limitations": (
            "Automated checks do not prove Egyptian dialect authenticity, "
            "prosody naturalness, or English term pronunciation."
        ),
        "human_listening": "PENDING",
        "rows": rows,
    }
    (output / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    lines = [
        "# Narration Audio Audit v1",
        "",
        "**Human listening review: PENDING.** Automated metrics only.",
        "",
        "| Benchmark | Duration | RMS | Peak | Silence | Max pause | Words/s | A/V delta |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        if row.get("status") != "generated":
            lines.append(f"| {row['name']} | MISSING | — | — | — | — | — | — |")
            continue
        lines.append(
            f"| {row['name']} | {row['duration_seconds']} s | {row['rms_dbfs']} dB | "
            f"{row['peak_dbfs']} dB | {row['silence_ratio']:.1%} | "
            f"{row['max_pause_seconds']} s | {row['words_per_voiced_second']} | "
            f"{row['av_sync_delta_seconds']} s |"
        )
    lines.extend(
        [
            "",
            "## Independent dimensions",
            "",
            "| Dimension | Result |",
            "|---|---|",
            "| Egyptian accent authenticity | PENDING human listening |",
            "| Naturalness / prosody | PENDING human listening |",
            "| English technical pronunciation | PENDING human listening / ASR |",
            "| Arabic articulation | PENDING human listening |",
            "| Rhythm and stress | PENDING human listening |",
            "| Pauses and breathing-like phrasing | Measured above; naturalness pending |",
            "| Mathematical expression pronunciation | PENDING human listening |",
            "| Chapter consistency | PENDING human listening |",
            "| Abrupt transitions / discontinuities | Waveform/level audit only |",
            "| A/V synchronization | Measured above |",
        ]
    )
    (output / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "rows": rows}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
