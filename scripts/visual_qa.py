#!/usr/bin/env python
"""Run post-render visual QA on an existing lesson."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_video_generator.core.settings import Settings
from ai_video_generator.video.visual_qa import VisualQAError, run_visual_qa


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--lesson-dir",
        default=str(ROOT / "data/generated/deep_learning_intermediate_whiteboard_v2"),
    )
    parser.add_argument("--video", default="")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    lesson_dir = Path(args.lesson_dir).resolve()
    video = Path(args.video).resolve() if args.video else (
        lesson_dir.parent / f"{lesson_dir.name}.mp4"
    )
    props = json.loads((lesson_dir / "render_props.json").read_text(encoding="utf-8"))
    validation = json.loads(
        (lesson_dir / "validation.json").read_text(encoding="utf-8")
    )
    settings = Settings.load()
    try:
        report = run_visual_qa(
            video=video,
            props=props,
            validation=validation,
            ffmpeg_exe=settings.ffmpeg_exe,
            output_dir=lesson_dir,
            project_root=settings.project_root,
        )
    except VisualQAError as exc:
        print(f"Visual QA failed: {exc}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "passed": report["passed"],
                "frames": len(report["frames_inspected"]),
                "issues": report["issues"],
                "report": str(lesson_dir / "qa" / "visual_qa.json"),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
