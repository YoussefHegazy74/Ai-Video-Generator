#!/usr/bin/env python
"""Build English and Egyptian Arabic SRT/VTT captions from approved timings."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "src"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from ai_video_generator.video.captions import (  # noqa: E402
    build_caption_cues,
    to_srt,
    to_vtt,
    validate_cues,
)
from ai_video_generator.video.lesson_continuity import (  # noqa: E402
    FINAL_HOLD_SECONDS,
    TRANSITION_PAUSE_SECONDS,
    continuity_concepts,
)

DEFAULT_MANIFEST = ROOT / "artifacts/production_readiness_v3/audio_approved_manifest.json"
DEFAULT_OUTPUT = ROOT / "artifacts/production_final_v4/subtitles"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio-manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument(
        "--continuity",
        action="store_true",
        help="use V5 continuity timing instead of the legacy appended holds",
    )
    parser.add_argument(
        "--transition-seconds",
        type=float,
        default=TRANSITION_PAUSE_SECONDS,
        help="inter-concept pause used with --continuity",
    )
    parser.add_argument(
        "--final-hold-seconds",
        type=float,
        default=FINAL_HOLD_SECONDS,
        help="final tail used with --continuity",
    )
    args = parser.parse_args(argv)
    manifest = json.loads(Path(args.audio_manifest).read_text(encoding="utf-8"))
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    summary = {"languages": {}}
    for language, name in (("en", "english"), ("ar-EG", "arabic")):
        record = manifest["languages"][language]
        concepts = record["concepts"]
        if args.continuity:
            concepts = continuity_concepts(
                concepts,
                transition_seconds=args.transition_seconds,
                final_hold_seconds=args.final_hold_seconds,
            )
        duration = sum(float(concept["event_seconds"]) for concept in concepts)
        cues = build_caption_cues(
            concepts,
            language=language,
            sentence_gap_seconds=float(manifest.get("sentence_gap_seconds") or 0.0),
        )
        errors = validate_cues(cues, duration=duration)
        if errors:
            raise SystemExit(f"{language} caption validation failed: {errors}")
        srt_path = output / f"{name}.srt"
        vtt_path = output / f"{name}.vtt"
        srt_path.write_text(to_srt(cues), encoding="utf-8")
        vtt_path.write_text(to_vtt(cues), encoding="utf-8")
        max_line = max(
            (len(line) for cue in cues for line in cue.text.splitlines()), default=0
        )
        summary["languages"][language] = {
            "audio_manifest": str(Path(args.audio_manifest)),
            "duration_seconds": round(duration, 3),
            "cues": len(cues),
            "max_line_chars": max_line,
            "first_start_seconds": cues[0].start if cues else None,
            "last_end_seconds": cues[-1].end if cues else None,
            "srt": str(srt_path),
            "vtt": str(vtt_path),
            "validation": "PASS",
            "continuity": bool(args.continuity),
            "transition_seconds": (
                args.transition_seconds if args.continuity else None
            ),
            "final_hold_seconds": (
                args.final_hold_seconds if args.continuity else None
            ),
        }
    (output / "captions_manifest.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
