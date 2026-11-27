#!/usr/bin/env python
"""Basic V5 render verification: probes, decode, continuity, captions."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "src"):
    import sys

    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from ai_video_generator.video.audio_continuity import evaluate_continuity  # noqa: E402
from ai_video_generator.video.captions import (  # noqa: E402
    build_caption_cues,
    validate_cues,
)
from ai_video_generator.video.lesson_continuity import (  # noqa: E402
    continuity_concepts,
    continuity_total_seconds,
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _probe(path: Path) -> dict:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries",
            "format=duration,size,bit_rate:stream=index,codec_name,codec_type,width,height,r_frame_rate,avg_frame_rate,sample_rate,channels,bit_rate:stream_tags=language,title",
            "-of", "json", str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def _decode(path: Path) -> dict:
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    return {
        "returncode": result.returncode,
        "stderr": result.stderr.strip()[:2000],
    }


def _stream_md5(path: Path, selector: str) -> str:
    result = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-i", str(path),
            "-map", selector, "-c", "copy", "-f", "md5", "-",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def _boundary_times(concepts: list[dict]) -> list[float]:
    boundaries: list[float] = []
    cursor = 0.0
    for concept in concepts:
        for index, sentence in enumerate(concept["sentences"]):
            cursor += float(sentence["duration_seconds"])
            if index < len(concept["sentences"]) - 1:
                boundaries.append(round(cursor, 6))
        cursor += float(concept["hold_seconds"])
    return boundaries


def _caption_file(path: Path, *, fmt: str) -> dict:
    text = path.read_text(encoding="utf-8")
    return {
        "path": str(path.relative_to(ROOT)),
        "bytes": path.stat().st_size,
        "utf8": True,
        "valid_header": text.startswith("1\n") if fmt == "srt" else text.startswith("WEBVTT"),
        "replacement_char": "\ufffd" in text,
        "sha256": _sha256(path),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--subtitles-dir", required=True)
    parser.add_argument("--timeline-dir", required=True)
    parser.add_argument("--audio-manifest", required=True)
    args = parser.parse_args(argv)
    render_dir = Path(args.render_dir).resolve()
    output_dir = Path(args.output_dir).resolve()
    subtitles_dir = Path(args.subtitles_dir).resolve()
    timeline_dir = Path(args.timeline_dir).resolve()
    manifest = json.loads(Path(args.audio_manifest).read_text(encoding="utf-8"))
    summary = {"languages": {}, "captions": {}}

    for language, folder, subtitle_name in (
        ("en", "english", "english"),
        ("ar-EG", "arabic", "arabic"),
    ):
        clean = output_dir / folder / "final.mp4"
        captioned = output_dir / folder / "final_with_captions.mp4"
        master = output_dir / "audio" / f"{folder}_final_narration.wav"
        pilot = render_dir / language / "pilot.mp4"
        if not clean.is_file() or not captioned.is_file() or not master.is_file():
            raise SystemExit(f"missing V5 output for {language}")
        if not pilot.is_file():
            raise SystemExit(f"missing V5 pilot render for {language}")
        timeline = json.loads(
            (timeline_dir / language / "timeline.json").read_text(encoding="utf-8")
        )
        expected_duration = float(timeline["total_seconds"]) + 0.25
        concepts = continuity_concepts(
            manifest["languages"][language]["concepts"]
        )
        boundaries = _boundary_times(concepts)
        continuity = evaluate_continuity(
            master_audio=master,
            final_video=clean,
            language_manifest={"concepts": concepts},
            sentence_gap_seconds=float(manifest.get("sentence_gap_seconds") or 0.0),
            sentence_boundary_times=boundaries,
        )
        clean_probe = _probe(clean)
        captioned_probe = _probe(captioned)
        pilot_probe = _probe(pilot)
        clean_decode = _decode(clean)
        captioned_decode = _decode(captioned)
        captioned_probe_streams = captioned_probe.get("streams", [])
        subtitle_stream = next(
            (stream for stream in captioned_probe_streams if stream.get("codec_type") == "subtitle"),
            None,
        )
        video_stream = next(
            (stream for stream in clean_probe.get("streams", []) if stream.get("codec_type") == "video"),
            None,
        )
        audio_stream = next(
            (stream for stream in clean_probe.get("streams", []) if stream.get("codec_type") == "audio"),
            None,
        )
        cues = build_caption_cues(concepts, language=language)
        caption_errors = validate_cues(
            cues, duration=continuity_total_seconds(concepts)
        )
        captions = {
            fmt: _caption_file(subtitles_dir / f"{subtitle_name}.{fmt}", fmt=fmt)
            for fmt in ("srt", "vtt")
        }
        clean_md5_video = _stream_md5(clean, "0:v:0")
        clean_md5_audio = _stream_md5(clean, "0:a:0")
        captioned_md5_video = _stream_md5(captioned, "0:v:0")
        captioned_md5_audio = _stream_md5(captioned, "0:a:0")
        sentence_texts = [
            sentence["sentence"]
            for concept in concepts
            for sentence in concept["sentences"]
        ]
        summary["languages"][language] = {
            "checks": {
                "video_1920x1080": bool(
                    video_stream
                    and video_stream.get("width") == 1920
                    and video_stream.get("height") == 1080
                ),
                "fps_30": bool(
                    video_stream
                    and video_stream.get("r_frame_rate") == "30/1"
                ),
                "audio_48k_stereo": bool(
                    audio_stream
                    and audio_stream.get("sample_rate") == "48000"
                    and audio_stream.get("channels") == 2
                ),
                "captioned_has_one_subtitle": bool(
                    len(
                        [
                            stream
                            for stream in captioned_probe_streams
                            if stream.get("codec_type") == "subtitle"
                        ]
                    )
                    == 1
                ),
                "clean_captioned_same_video_stream": (
                    clean_md5_video == captioned_md5_video
                ),
                "clean_captioned_same_audio_stream": (
                    clean_md5_audio == captioned_md5_audio
                ),
                "duration_close": abs(
                    float(clean_probe["format"]["duration"])
                    - float(captioned_probe["format"]["duration"])
                )
                < 0.01,
                "duration_matches_timeline_tail": abs(
                    float(clean_probe["format"]["duration"]) - expected_duration
                )
                < 0.05,
                "pilot_matches_final_duration": abs(
                    float(pilot_probe["format"]["duration"])
                    - float(clean_probe["format"]["duration"])
                )
                < 0.06,
                "clean_decode_ok": (
                    clean_decode["returncode"] == 0
                    and not clean_decode["stderr"]
                ),
                "captioned_decode_ok": (
                    captioned_decode["returncode"] == 0
                    and not captioned_decode["stderr"]
                ),
                "subtitle_language_tag": bool(
                    subtitle_stream
                    and subtitle_stream.get("tags", {}).get("language")
                    == ("eng" if language == "en" else "ara")
                ),
                "expected_42_sentences": len(sentence_texts) == 42,
                "unique_sentence_texts": len(set(sentence_texts)) == len(sentence_texts),
                "continuity_segments_42": (
                    continuity.metrics.get("expected_segment_count") == 42
                    and continuity.metrics.get("present_segment_count") == 42
                ),
                "captions_valid": not caption_errors,
            },
            "clean": {
                "path": str(clean.relative_to(ROOT)),
                "bytes": clean.stat().st_size,
                "sha256": _sha256(clean),
                "probe": clean_probe,
                "decode": clean_decode,
                "video_stream": video_stream,
                "audio_stream": audio_stream,
                "video_stream_md5": clean_md5_video,
                "audio_stream_md5": clean_md5_audio,
            },
            "captioned": {
                "path": str(captioned.relative_to(ROOT)),
                "bytes": captioned.stat().st_size,
                "sha256": _sha256(captioned),
                "probe": captioned_probe,
                "decode": captioned_decode,
                "subtitle_stream": subtitle_stream,
                "video_stream_md5": captioned_md5_video,
                "audio_stream_md5": captioned_md5_audio,
            },
            "master_audio": {
                "path": str(master.relative_to(ROOT)),
                "bytes": master.stat().st_size,
                "sha256": _sha256(master),
                "probe": _probe(master),
            },
            "continuity": continuity.to_dict(),
            "captions": {
                "cues": len(cues),
                "validation_errors": caption_errors,
                "files": captions,
            },
        }
        summary["captions"][language] = summary["languages"][language]["captions"]
        (output_dir / "audit").mkdir(parents=True, exist_ok=True)
        (output_dir / "audit" / f"continuity_{folder}.json").write_text(
            json.dumps(continuity.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    failures = {
        language: sorted(
            name for name, passed in row["checks"].items() if not passed
        )
        for language, row in summary["languages"].items()
    }
    summary["failures"] = failures
    output_dir.joinpath("audit").mkdir(parents=True, exist_ok=True)
    (output_dir / "audit" / "render_audit.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if any(failures.values()):
        print(f"V5 audit failures: {failures}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
