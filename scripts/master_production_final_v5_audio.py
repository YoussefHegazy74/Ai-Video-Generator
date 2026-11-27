#!/usr/bin/env python
"""Create the V5 production audio master.

English applies the validated V4 technical mastering (20 Hz high-pass and the
clustering-concept +2 dB level match). Arabic keeps the approved narration
unchanged. Both outputs receive the renderer's 0.25 s tail so the derived master
matches the muxed video duration. The source WAV is never modified.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_wav(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as handle:
        channels = handle.getnchannels()
        rate = handle.getframerate()
        data = np.frombuffer(handle.readframes(handle.getnframes()), dtype="<i2")
    if channels != 1:
        raise SystemExit(f"{path} must be mono, got {channels} channels")
    return data.astype(np.float32), rate


def _write_wav(path: Path, data: np.ndarray, rate: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(np.clip(data, -32768, 32767).astype("<i2").tobytes())


def _dc_block(source: Path, destination: Path) -> None:
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(source),
            "-af", "highpass=f=20:poles=2",
            "-c:a", "pcm_s16le",
            str(destination),
        ],
        check=True,
    )


def _process_cluster(source: Path, destination: Path, start: float, duration: float) -> None:
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(source),
            "-ss", f"{start:.6f}",
            "-t", f"{duration:.6f}",
            "-af", "volume=2.0dB,alimiter=limit=0.89:attack=5:release=50:level=disabled",
            "-c:a", "pcm_s16le",
            str(destination),
        ],
        check=True,
    )


def _loudness(path: Path) -> dict:
    result = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
            "-af", "ebur128=peak=true", "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
    )
    import re

    values = re.findall(r"I:\s+(-?[0-9.]+) LUFS", result.stderr)
    peaks = re.findall(r"Peak:\s+(-?[0-9.]+) dBFS", result.stderr)
    return {
        "integrated_lufs": float(values[-1]) if values else None,
        "true_peak_dbfs": float(peaks[-1]) if peaks else None,
    }


def _concept_window(timeline_path: Path, concept_id: str) -> tuple[float, float]:
    payload = json.loads(timeline_path.read_text(encoding="utf-8"))
    concept = next(
        item for item in payload["concepts"] if item["concept_id"] == concept_id
    )
    start = float(concept["start_seconds"])
    duration = float(concept["speech_end_seconds"]) - start
    return start, duration


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", choices=("en", "ar-EG"), required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--timeline", required=True)
    parser.add_argument("--tail-seconds", type=float, default=0.25)
    args = parser.parse_args(argv)
    source = Path(args.source)
    output = Path(args.output)
    report = Path(args.report)
    timeline = Path(args.timeline)

    payload = {
        "language": args.language,
        "source": str(source),
        "source_sha256": _sha256(source),
        "output": str(output),
        "renderer_tail_seconds": float(args.tail_seconds),
    }

    if args.language == "ar-EG":
        data, rate = _read_wav(source)
        tail = np.zeros(int(round(args.tail_seconds * rate)), dtype=data.dtype)
        _write_wav(output, np.concatenate([data, tail]), rate)
        payload["operation"] = "approved narration copy + renderer tail"
        payload["output_sha256"] = _sha256(output)
        payload["loudness"] = _loudness(output)
    else:
        with tempfile.TemporaryDirectory(prefix="v5_master_") as temp:
            temp_dir = Path(temp)
            dc_path = temp_dir / "dc.wav"
            _dc_block(source, dc_path)
            start, duration = _concept_window(timeline, "clustering")
            cluster_path = temp_dir / "cluster.wav"
            _process_cluster(dc_path, cluster_path, start, duration)
            full, rate = _read_wav(dc_path)
            segment, segment_rate = _read_wav(cluster_path)
            if rate != segment_rate:
                raise SystemExit("sample-rate mismatch")
            left = int(round(start * rate))
            count = min(segment.size, int(round(duration * rate)))
            if left + count > full.size:
                raise SystemExit("clustering segment exceeds master audio")
            full[left : left + count] = segment[:count]
            tail = np.zeros(int(round(args.tail_seconds * rate)), dtype=full.dtype)
            _write_wav(output, np.concatenate([full, tail]), rate)
            payload.update(
                {
                    "operation": "DC high-pass + clustering concept level match + renderer tail",
                    "dc_highpass_hz": 20,
                    "clustering_gain_db": 2.0,
                    "clustering_limiter_ceiling_dbfs": -1.0,
                    "clustering_start_seconds": round(start, 4),
                    "clustering_duration_seconds": round(duration, 4),
                    "output_sha256": _sha256(output),
                    "loudness": _loudness(output),
                    "clustering_loudness": _loudness(cluster_path),
                }
            )

    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
