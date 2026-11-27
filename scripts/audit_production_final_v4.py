#!/usr/bin/env python
"""Audit the production-final V4 renders and preservation invariants."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "src"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from ai_video_generator.video.audio_continuity import evaluate_continuity  # noqa: E402
from ai_video_generator.video.captions import build_caption_cues, validate_cues  # noqa: E402
from ai_video_generator.video.semantic_visual_audit import (  # noqa: E402
    evaluate_semantic_visuals,
)
from scripts.audit_production_readiness_v3 import _build_scene  # noqa: E402

V3 = ROOT / "artifacts/production_readiness_v3"
V4 = ROOT / "artifacts/production_final_v4"
RENDER = V4 / "_render_final"
AUDIT = V4 / "audit"

EXPECTED_V3 = {
    "en/pilot.mp4": "404748c6edee1387d1cc48f86dec6023de0b9b0d7f0b64cdcfa5ee357d64b650",
    "ar-EG/pilot.mp4": "0be9d31da3a644bca7ceeaf59121bef5dc79892328993651095989407fb1b92f",
    "en/pilot_narration.wav": "022dc500d15e546eeb95c475e33979a0006dd855dbc9039345c0160f72babc09",
    "ar-EG/pilot_narration.wav": "10e64cacc295083fa392c183d8d561340201f52474cae9e3282d3d22e9e80474",
}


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
            "format=duration,size,bit_rate:stream=index,codec_name,codec_type,width,height,r_frame_rate,avg_frame_rate,sample_rate,channels,bit_rate",
            "-of", "json", str(path),
        ],
        capture_output=True, text=True, check=True,
    )
    return json.loads(result.stdout)


def _boundary_times(manifest: dict, language: str) -> list[float]:
    boundaries = []
    cursor = 0.0
    for concept in manifest["languages"][language]["concepts"]:
        for index, sentence in enumerate(concept["sentences"]):
            cursor += float(sentence["duration_seconds"])
            if index < len(concept["sentences"]) - 1:
                boundaries.append(cursor)
        cursor += float(concept["hold_seconds"])
    return boundaries


def main() -> int:
    AUDIT.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((V3 / "audio_approved_manifest.json").read_text(encoding="utf-8"))
    render_manifest = json.loads((RENDER / "manifest.json").read_text(encoding="utf-8"))
    summary = {
        "v3_preserved": {},
        "languages": {},
        "subtitles": {},
        "outputs": {},
    }
    for relative, expected in EXPECTED_V3.items():
        actual = _sha256(V3 / relative)
        summary["v3_preserved"][relative] = {
            "expected": expected,
            "actual": actual,
            "unchanged": actual == expected,
        }

    import importlib
    plan_module = importlib.import_module("scripts.production_readiness_v3_plan")
    for language, folder in (("en", "english"), ("ar-EG", "arabic")):
        video = V4 / folder / "final.mp4"
        audio = V4 / folder / "final_narration.wav"
        if not video.is_file() or not audio.is_file():
            raise SystemExit(f"missing final output for {language}: {video}, {audio}")
        continuity = evaluate_continuity(
            master_audio=audio,
            final_video=video,
            language_manifest=manifest["languages"][language],
            sentence_gap_seconds=float(manifest.get("sentence_gap_seconds") or 0.0),
            sentence_boundary_times=_boundary_times(manifest, language),
        )
        (AUDIT / f"audio_continuity_{folder}.json").write_text(
            json.dumps(continuity.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (AUDIT / f"audio_continuity_{folder}.md").write_text(
            continuity.to_markdown(), encoding="utf-8"
        )
        scene = _build_scene(language, plan_module)
        semantic = evaluate_semantic_visuals([scene])
        (AUDIT / f"semantic_visual_audit_{folder}.json").write_text(
            json.dumps(semantic.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (AUDIT / f"semantic_visual_audit_{folder}.md").write_text(
            semantic.to_markdown(), encoding="utf-8"
        )
        pilot = render_manifest["pilots"][language]
        info = _probe(video)
        stream_summary = [
            {
                "index": stream.get("index"),
                "codec_name": stream.get("codec_name"),
                "codec_type": stream.get("codec_type"),
                "width": stream.get("width"),
                "height": stream.get("height"),
                "r_frame_rate": stream.get("r_frame_rate"),
                "sample_rate": stream.get("sample_rate"),
                "channels": stream.get("channels"),
                "bit_rate": stream.get("bit_rate"),
            }
            for stream in info.get("streams", [])
        ]
        subtitles = {}
        for fmt in ("srt", "vtt"):
            path = V4 / "subtitles" / f"{folder}.{fmt}"
            text = path.read_text(encoding="utf-8")
            subtitles[fmt] = {
                "path": str(path.relative_to(ROOT)),
                "bytes": path.stat().st_size,
                "utf8": True,
                "starts_with_index_or_vtt": (
                    text.startswith("1\n") if fmt == "srt" else text.startswith("WEBVTT")
                ),
                "contains_replacement_char": "\ufffd" in text,
            }
        cues = build_caption_cues(
            manifest["languages"][language]["concepts"],
            language=language,
            sentence_gap_seconds=float(manifest.get("sentence_gap_seconds") or 0.0),
        )
        subtitle_errors = validate_cues(
            cues,
            duration=float(
                sum(
                    concept["event_seconds"]
                    for concept in manifest["languages"][language]["concepts"]
                )
            ),
        )
        summary["subtitles"][language] = {
            "cues": len(cues),
            "validation_errors": subtitle_errors,
            "files": subtitles,
        }
        summary["languages"][language] = {
            "video": str(video.relative_to(ROOT)),
            "video_sha256": _sha256(video),
            "video_probe": {
                "duration_seconds": round(float(info["format"]["duration"]), 6),
                "size_bytes": int(info["format"]["size"]),
                "bit_rate": int(info["format"].get("bit_rate") or 0),
                "streams": stream_summary,
            },
            "audio_master": str(audio.relative_to(ROOT)),
            "audio_sha256": _sha256(audio),
            "continuity": continuity.to_dict(),
            "semantic": semantic.to_dict(),
            "pacing": {
                "passed": pilot["pacing"]["passed"],
                "summary": pilot["pacing"]["summary"],
            },
            "diversity": {
                "passed": pilot["diversity"]["passed"],
                "summary": pilot["diversity"]["summary"],
            },
            "quality": {
                "passed": pilot["quality"]["passed"],
                "summary": pilot["quality"].get("summary"),
            },
            "coverage": {
                "passed": pilot["coverage"]["passed"],
                "metrics": pilot["coverage"].get("metrics"),
            },
        }
    summary["outputs"] = {
        "report": str((V4 / "PRODUCTION_FINAL_REPORT.md").relative_to(ROOT)),
        "english": str((V4 / "english" / "final.mp4").relative_to(ROOT)),
        "arabic": str((V4 / "arabic" / "final.mp4").relative_to(ROOT)),
        "subtitles": str((V4 / "subtitles").relative_to(ROOT)),
    }
    (AUDIT / "audit_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (AUDIT / "audit_summary.md").write_text(
        _summary_markdown(summary), encoding="utf-8"
    )
    print(json.dumps({
        "english": summary["languages"]["en"]["video_probe"],
        "arabic": summary["languages"]["ar-EG"]["video_probe"],
        "v3_unchanged": all(row["unchanged"] for row in summary["v3_preserved"].values()),
        "semantic_pass": {
            lang: summary["languages"][lang]["semantic"]["passed"] for lang in ("en", "ar-EG")
        },
        "continuity_pass": {
            lang: summary["languages"][lang]["continuity"]["passed"] for lang in ("en", "ar-EG")
        },
        "subtitle_errors": summary["subtitles"],
    }, ensure_ascii=False, indent=2))
    return 0


def _summary_markdown(summary: dict) -> str:
    lines = [
        "# Production Final V4 — Audit Summary",
        "",
        "## Preservation",
        "",
        "| V3 artifact | Unchanged |",
        "| --- | --- |",
    ]
    for name, row in summary["v3_preserved"].items():
        lines.append(f"| `{name}` | {'YES' if row['unchanged'] else 'NO'} |")
    lines.extend([
        "",
        "## Renders",
        "",
        "| Language | Duration | Resolution | FPS | Video SHA-256 |",
        "| --- | ---: | --- | ---: | --- |",
    ])
    for language, row in summary["languages"].items():
        probe = row["video_probe"]
        video = next((s for s in probe["streams"] if s["codec_type"] == "video"), {})
        lines.append(
            f"| {language} | {probe['duration_seconds']:.3f} s | "
            f"{video.get('width')}x{video.get('height')} | {video.get('r_frame_rate')} | "
            f"`{row['video_sha256'][:16]}…` |"
        )
    lines.extend([
        "",
        "## Continuity",
        "",
        "| Language | Long internal pauses | Boundary pauses | Holds | Missing segments | Packet gaps | Start delta | End delta |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for language, row in summary["languages"].items():
        m = row["continuity"]["metrics"]
        lines.append(
            f"| {language} | {m['long_internal_silence_count']} | "
            f"{m['sentence_boundary_pause_count']} | {m['hold_count']} | "
            f"{m['expected_segment_count'] - m['present_segment_count']} | "
            f"{m['audio_packet_gaps_over_threshold']} | "
            f"{m['start_delta_seconds']:+.3f} s | {m['duration_delta_seconds']:+.3f} s |"
        )
    lines.extend([
        "",
        "## Semantic and layout",
        "",
        "| Language | Semantic audit | Pacing | Diversity | Quality | Coverage |",
        "| --- | --- | --- | --- | --- | --- |",
    ])
    for language, row in summary["languages"].items():
        lines.append(
            f"| {language} | {'PASS' if row['semantic']['passed'] else 'FAIL'} | "
            f"{'PASS' if row['pacing']['passed'] else 'FAIL'} | "
            f"{'PASS' if row['diversity']['passed'] else 'FAIL'} | "
            f"{'PASS' if row['quality']['passed'] else 'FAIL'} | "
            f"{'PASS' if row['coverage']['passed'] else 'FAIL'} |"
        )
    lines.extend([
        "",
        "## Subtitles",
        "",
        "| Language | Cues | Validation errors | SRT | VTT |",
        "| --- | ---: | --- | --- | --- |",
    ])
    for language, row in summary["subtitles"].items():
        lines.append(
            f"| {language} | {row['cues']} | {len(row['validation_errors'])} | "
            f"`{row['files']['srt']['path']}` | `{row['files']['vtt']['path']}` |"
        )
    lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
