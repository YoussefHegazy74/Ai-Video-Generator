#!/usr/bin/env python
"""Evaluate visual coverage for a storyboard scene set and optional video."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_video_generator.video.visual_coverage import (  # noqa: E402
    CoverageThresholds,
    analyze_video_frames,
    evaluate_scene_set,
    load_scene_set,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene-set", required=True)
    parser.add_argument("--video")
    parser.add_argument("--json-output")
    parser.add_argument("--markdown-output")
    parser.add_argument("--sample-fps", type=float, default=0.2)
    args = parser.parse_args(argv)

    thresholds = CoverageThresholds(frame_sample_fps=args.sample_fps)
    scene_set = load_scene_set(args.scene_set)
    report = evaluate_scene_set(scene_set, thresholds)
    if args.video:
        report = analyze_video_frames(
            Path(args.video), report=report, thresholds=thresholds
        )

    payload = json.dumps(report.to_dict(), ensure_ascii=False, indent=2)
    if args.json_output:
        Path(args.json_output).write_text(payload + "\n", encoding="utf-8")
    if args.markdown_output:
        Path(args.markdown_output).write_text(
            report.to_markdown(), encoding="utf-8"
        )
    print(report.to_markdown())
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
