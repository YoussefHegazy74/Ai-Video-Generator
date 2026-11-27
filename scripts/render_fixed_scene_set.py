#!/usr/bin/env python
"""Render an existing SceneSet through the production runtime pipeline.

Used when planning is complete but a provider quota prevents another planning
call. The scene set is preserved except for optional removal of drawing actions
whose labels cannot be rendered.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_video_generator.core.settings import load_settings  # noqa: E402
from ai_video_generator.services.pipeline_factory import (  # noqa: E402
    build_runtime_pipeline,
)
from ai_video_generator.video.generation_contract import SceneSet  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene-set", required=True)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--drop-diagram-actions", action="store_true")
    parser.add_argument("--drop-coordinate-actions", action="store_true")
    parser.add_argument("--width", type=int, default=960)
    parser.add_argument("--height", type=int, default=540)
    parser.add_argument("--fps", type=int, default=15)
    parser.add_argument("--pace", type=float, default=0.88)
    parser.add_argument("--min-scene", type=float, default=300.0)
    parser.add_argument("--max-scene", type=float, default=420.0)
    parser.add_argument("--tolerance", type=float, default=35.0)
    args = parser.parse_args(argv)

    payload = json.loads(Path(args.scene_set).read_text(encoding="utf-8"))
    for scene in payload.get("scenes") or []:
        for key in (
            "status",
            "media",
            "generation",
            "validation",
            "failure",
            "retry",
            "created_at",
            "updated_at",
        ):
            scene.pop(key, None)
    if args.drop_coordinate_actions:
        for scene in payload.get("scenes") or []:
            visual = scene.get("visual") or {}
            actions = visual.get("drawing_actions") or []
            visual["drawing_actions"] = [
                action
                for action in actions
                if str(action.get("action_id")) not in {
                    "x-axis",
                    "y-axis",
                    "point1",
                    "point2",
                }
            ]
            visual["text_elements"] = [
                item
                for item in visual.get("text_elements") or []
                if "(3,4)" not in str(item.get("text") or "")
                and "(8,6)" not in str(item.get("text") or "")
            ]
            scene["visual"] = visual
    if args.drop_diagram_actions:
        for scene in payload.get("scenes") or []:
            if scene.get("scene_id") != "scene-003":
                continue
            visual = scene.get("visual") or {}
            actions = visual.get("drawing_actions") or []
            visual["drawing_actions"] = [
                action
                for action in actions
                if action.get("action_type") in {"write_text", "write_equation"}
            ]
            visual["text_elements"] = [
                item
                for item in visual.get("text_elements") or []
                if "(3,4)" not in str(item.get("text") or "")
                and "(8,6)" not in str(item.get("text") or "")
            ]
            scene["visual"] = visual
    scene_set = SceneSet.model_validate(payload)

    settings = load_settings(
        config_dir=ROOT / "config", project_root=ROOT, load_dotenv_file=True
    )
    settings = settings.model_copy(
        update={
            "provider": settings.provider.model_copy(
                update={
                    "whiteboard": settings.provider.whiteboard.model_copy(
                        update={
                            "width": args.width,
                            "height": args.height,
                            "fps": args.fps,
                        }
                    )
                }
            ),
            "assembly": settings.assembly.model_copy(
                update={
                    "width": args.width,
                    "height": args.height,
                    "fps": args.fps,
                }
            ),
            "planning": settings.planning.model_copy(
                update={
                    "min_scene_duration_seconds": args.min_scene,
                    "max_scene_duration_seconds": args.max_scene,
                }
            ),
            "validation": settings.validation.model_copy(
                update={
                    "min_scene_duration_seconds": args.min_scene,
                    "max_scene_duration_seconds": args.max_scene,
                    "duration_failure_tolerance_seconds": args.tolerance,
                    "duration_warning_tolerance_seconds": min(
                        8.0, args.tolerance / 2
                    ),
                }
            ),
            "generation": settings.generation.model_copy(
                update={
                    "max_attempts": 1,
                    "timeout_seconds": 1800.0,
                }
            ),
        }
    )
    components = build_runtime_pipeline(
        settings,
        language="en",
        scene_cache_enabled=False,
    )
    components.media_tools.ensure_available()
    job = components.orchestrator.run(scene_set, job_id=args.job_id)
    print(
        json.dumps(
            {
                "job_id": args.job_id,
                "status": job.status.value,
                "final_video": (
                    str(job.final_video_path)
                    if getattr(job, "final_video_path", None)
                    else None
                ),
                "completed_scenes": job.completed_scenes,
            },
            indent=2,
        )
    )
    return 0 if job.status.value in {"completed", "warning"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
