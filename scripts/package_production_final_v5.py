#!/usr/bin/env python
"""Package V5 clean and captioned bilingual outputs."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _run(command: list[str]) -> None:
    subprocess.run(command, check=True)


def _probe(path: Path) -> dict:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries",
            "format=duration,size,bit_rate:stream=index,codec_name,codec_type,width,height,r_frame_rate,avg_frame_rate,sample_rate,channels,bit_rate",
            "-of", "json", str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--subtitles-dir", required=True)
    parser.add_argument("--timeline-dir", required=True)
    args = parser.parse_args(argv)
    render_dir = Path(args.render_dir).resolve()
    output_dir = Path(args.output_dir).resolve()
    subtitles_dir = Path(args.subtitles_dir).resolve()
    timeline_dir = Path(args.timeline_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    summary = {"languages": {}}
    for language, folder, subtitle_name, subtitle_lang in (
        ("en", "english", "english", "eng"),
        ("ar-EG", "arabic", "arabic", "ara"),
    ):
        pilot_video = render_dir / language / "pilot.mp4"
        pilot_audio = render_dir / language / "pilot_narration.wav"
        if not pilot_video.is_file() or not pilot_audio.is_file():
            raise SystemExit(f"missing render for {language}: {pilot_video}")
        target_dir = output_dir / folder
        target_dir.mkdir(parents=True, exist_ok=True)
        audio_dir = output_dir / "audio"
        audio_dir.mkdir(parents=True, exist_ok=True)
        master_audio = audio_dir / f"{folder}_final_narration.wav"
        master_report = audio_dir / f"{folder}_mastering_report.json"
        timeline = timeline_dir / language / "timeline.json"
        _run(
            [
                str(ROOT / ".venv/bin/python"),
                str(ROOT / "scripts/master_production_final_v5_audio.py"),
                "--language", language,
                "--source", str(pilot_audio),
                "--output", str(master_audio),
                "--report", str(master_report),
                "--timeline", str(timeline),
            ]
        )
        clean = target_dir / "final.mp4"
        duration = _probe(master_audio)["format"]["duration"]
        _run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(pilot_video),
                "-i", str(master_audio),
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-ar", "48000", "-ac", "2",
                "-t", f"{float(duration):.3f}",
                "-movflags", "+faststart",
                str(clean),
            ]
        )
        srt = subtitles_dir / f"{subtitle_name}.srt"
        captioned = target_dir / "final_with_captions.mp4"
        _run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(clean),
                "-i", str(srt),
                "-map", "0:v:0", "-map", "0:a:0", "-map", "1:s:0",
                "-c:v", "copy", "-c:a", "copy", "-c:s", "mov_text",
                "-metadata:s:s:0", f"language={subtitle_lang}",
                "-metadata:s:s:0", f"title={folder.capitalize()}",
                "-movflags", "+faststart",
                str(captioned),
            ]
        )
        summary["languages"][language] = {
            "clean_video": str(clean.relative_to(ROOT)),
            "clean_sha256": _sha256(clean),
            "clean_bytes": clean.stat().st_size,
            "clean_probe": _probe(clean),
            "captioned_video": str(captioned.relative_to(ROOT)),
            "captioned_sha256": _sha256(captioned),
            "captioned_bytes": captioned.stat().st_size,
            "captioned_probe": _probe(captioned),
            "audio_master": str(master_audio.relative_to(ROOT)),
            "audio_sha256": _sha256(master_audio),
            "audio_bytes": master_audio.stat().st_size,
            "subtitles": {
                "srt": str(srt.relative_to(ROOT)),
                "srt_sha256": _sha256(srt),
                "vtt": str((subtitles_dir / f"{subtitle_name}.vtt").relative_to(ROOT)),
                "vtt_sha256": _sha256(subtitles_dir / f"{subtitle_name}.vtt"),
            },
            "mastering_report": str(master_report.relative_to(ROOT)),
        }

    (output_dir / "render_manifest.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
