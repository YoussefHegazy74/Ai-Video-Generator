#!/usr/bin/env python
"""Audit one assembled educational video and extract representative frames."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def _run(args: list[str], *, timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def _probe(path: Path) -> dict:
    result = _run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration,size,bit_rate:stream=index,codec_type,codec_name,"
            "width,height,r_frame_rate,sample_rate,channels,duration",
            "-of",
            "json",
            str(path),
        ]
    )
    return json.loads(result.stdout or "{}")


def _decode_audio(video: Path, target: Path) -> None:
    result = _run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(video),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "24000",
            "-c:a",
            "pcm_s16le",
            str(target),
        ],
        timeout=600,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip()[-800:])


def _audio_metrics(path: Path) -> dict:
    with wave.open(str(path), "rb") as handle:
        rate = handle.getframerate()
        channels = handle.getnchannels()
        audio = np.frombuffer(
            handle.readframes(handle.getnframes()), dtype="<i2"
        ).astype(np.float32) / 32768.0
    duration = len(audio) / rate
    rms = float(np.sqrt(np.mean(audio**2))) if len(audio) else 0.0
    peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
    frame = max(1, int(rate * 0.02))
    usable = audio[: len(audio) - len(audio) % frame]
    frames_rms = (
        np.sqrt(np.mean(usable.reshape(-1, frame) ** 2, axis=1))
        if usable.size
        else np.zeros(1, dtype=np.float32)
    )
    silent = frames_rms < 10 ** (-40 / 20.0)
    max_pause = 0.0
    run = 0
    for flag in silent:
        run = run + 1 if flag else 0
        max_pause = max(max_pause, run * 0.02)
    return {
        "duration_seconds": round(duration, 3),
        "sample_rate": rate,
        "channels": channels,
        "rms_dbfs": round(20 * np.log10(max(rms, 1e-9)), 2),
        "peak_dbfs": round(20 * np.log10(max(peak, 1e-9)), 2),
        "clipping_ratio": round(float(np.mean(np.abs(audio) >= 0.999)), 6),
        "silence_ratio": round(float(np.mean(silent)), 4),
        "max_pause_seconds": round(max_pause, 3),
    }


def _black_intervals(video: Path) -> list[dict]:
    result = _run(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(video),
            "-vf",
            "blackdetect=d=0.5:pix_th=0.10",
            "-an",
            "-f",
            "null",
            "-",
        ],
        timeout=1200,
    )
    intervals = []
    for match in re.finditer(
        r"black_start:([0-9.]+) black_end:([0-9.]+) black_duration:([0-9.]+)",
        result.stderr,
    ):
        intervals.append(
            {
                "start": float(match.group(1)),
                "end": float(match.group(2)),
                "duration": float(match.group(3)),
            }
        )
    return intervals


def _frames(video: Path, duration: float, output_dir: Path) -> list[dict]:
    output_dir.mkdir(parents=True, exist_ok=True)
    points = [0.02, 0.15, 0.50, 0.85, 0.98]
    rows = []
    for index, fraction in enumerate(points, 1):
        timestamp = min(max(0.0, duration * fraction), max(0.0, duration - 0.5))
        target = output_dir / f"frame-{index:02d}-{fraction:.2f}.png"
        result = _run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-ss",
                f"{timestamp:.3f}",
                "-i",
                str(video),
                "-frames:v",
                "1",
                str(target),
            ]
        )
        rows.append(
            {
                "fraction": fraction,
                "timestamp_seconds": round(timestamp, 3),
                "path": str(target) if result.returncode == 0 else None,
                "ok": result.returncode == 0 and target.is_file(),
            }
        )
    return rows


def _scene_summary(job_dir: Path) -> dict:
    path = job_dir / "scene_set.json"
    if not path.is_file():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    scenes = payload.get("scenes") or []
    rows = []
    for scene in scenes:
        rows.append(
            {
                "scene_id": scene.get("scene_id"),
                "index": scene.get("scene_index"),
                "target_seconds": scene.get("target_duration_seconds"),
                "narration_words": len(str(scene.get("narration") or "").split()),
            }
        )
    return {"scene_count": len(rows), "scenes": rows}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--label", required=True)
    args = parser.parse_args(argv)

    job_dir = ROOT / "artifacts" / "jobs" / args.job_id
    video = job_dir / "final" / "final.mp4"
    output_dir = (ROOT / args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    if not video.is_file():
        raise SystemExit(f"final video missing: {video}")

    probe = _probe(video)
    streams = {
        str(stream.get("codec_type")): stream
        for stream in probe.get("streams") or []
    }
    video_stream = streams.get("video") or {}
    audio_stream = streams.get("audio") or {}
    duration = float((probe.get("format") or {}).get("duration") or 0)
    with tempfile.TemporaryDirectory(prefix="aivg-final-audit-") as temp:
        wav = Path(temp) / "audio.wav"
        _decode_audio(video, wav)
        audio_metrics = _audio_metrics(wav)
    report = {
        "label": args.label,
        "job_id": args.job_id,
        "video": str(video),
        "size_bytes": video.stat().st_size,
        "sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
        "format": probe.get("format") or {},
        "video_stream": video_stream,
        "audio_stream": audio_stream,
        "duration_seconds": round(duration, 3),
        "audio_metrics": audio_metrics,
        "black_intervals": _black_intervals(video),
        "frames": _frames(video, duration, output_dir / "frames"),
        "scenes": _scene_summary(job_dir),
    }
    report_path = output_dir / "qa_report.json"
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "label": args.label,
                "video": str(video),
                "duration_seconds": report["duration_seconds"],
                "resolution": (
                    f"{video_stream.get('width')}x{video_stream.get('height')}"
                ),
                "fps": video_stream.get("r_frame_rate"),
                "audio": audio_stream.get("codec_name"),
                "frames": [row["path"] for row in report["frames"]],
                "black_intervals": len(report["black_intervals"]),
                "scenes": report["scenes"].get("scene_count"),
                "qa_report": str(report_path),
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
