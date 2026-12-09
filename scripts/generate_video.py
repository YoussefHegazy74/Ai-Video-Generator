#!/usr/bin/env python
"""Generate a complete lesson or a fast representative 60-second preview."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import platform
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_video_generator.agents.orchestration.workflow_orchestrator import (
    PipelineError,
    WorkflowOrchestrator,
)
from ai_video_generator.agents.scene_packaging import ScenePromptBuilder
from ai_video_generator.core.settings import Settings
from ai_video_generator.integrations.llm_provider import (
    OpenCodeGoClient,
    UsageLimitError,
)
from ai_video_generator.prompts import PROJECT_POLICY_VERSION
from ai_video_generator.tts.edge_tts_provider import EdgeTTSService
from ai_video_generator.video.remotion_renderer import RemotionRenderer


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _node_version(node_bin: Path) -> str:
    try:
        result = subprocess.run(
            [str(node_bin), "--version"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        return result.stdout.strip() or "unknown"
    except Exception:
        return "unavailable"


def _git_commit() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=30,
        )
        return result.stdout.strip() or "unknown"
    except Exception:
        return "unavailable"


def _write_json(path: Path, payload: object) -> None:
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def resolve_mode_defaults(
    mode: str,
    filename: str | None,
    lesson_id: str | None,
    duration: float | None,
) -> tuple[str, str, float | None]:
    """Resolve isolated filenames and duration defaults for each mode."""
    if mode == "preview":
        return (
            filename
            or "deep_learning_intermediate_whiteboard_preview_60s.mp4",
            lesson_id
            or "deep_learning_intermediate_whiteboard_preview_60s",
            duration or 60.0,
        )
    return (
        filename or "deep_learning_intermediate_whiteboard.mp4",
        lesson_id or "deep_learning_intermediate_whiteboard",
        None,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        default=str(ROOT / "data/uploads/deep_learning_guide.pdf"),
        help="Input PDF or DOCX",
    )
    parser.add_argument(
        "--output-dir",
        default=str(ROOT / "data/generated"),
        help="Directory for the final MP4",
    )
    parser.add_argument(
        "--mode",
        choices=("full", "preview"),
        default="full",
        help="full = complete lesson; preview = ~60-second representative render.",
    )
    parser.add_argument(
        "--filename",
        default=None,
        help=(
            "Final MP4 filename. Defaults to the full or preview filename for "
            "the selected mode."
        ),
    )
    parser.add_argument(
        "--lesson-id",
        default=None,
        help="Artifact directory name. Defaults to the selected mode.",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=None,
        help=(
            "Optional preferred duration in seconds. Full mode defaults to "
            "automatic; preview mode defaults to 60."
        ),
    )
    parser.add_argument(
        "--scenes",
        type=int,
        default=None,
        help="Optional exact scene count (3-18); default is automatic.",
    )
    parser.add_argument("--language", default="en")
    parser.add_argument("--audience", default="intermediate")
    parser.add_argument(
        "--style",
        default="none",
        help="Analogy style: none, football, cooking, or gaming.",
    )
    parser.add_argument("--custom-guidance", default="")
    parser.add_argument("--voice", default="")
    parser.add_argument("--width", type=int, default=0)
    parser.add_argument("--height", type=int, default=0)
    parser.add_argument("--fps", type=int, default=0)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    mode = args.mode
    filename, lesson_id, preview_seconds = resolve_mode_defaults(
        mode, args.filename, args.lesson_id, args.duration
    )
    started_at = datetime.now(timezone.utc)
    started_clock = time.time()
    input_path = Path(args.input).resolve()
    if not input_path.is_file():
        print(f"Input document not found: {input_path}", file=sys.stderr)
        return 2
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    lesson_dir = output_dir / lesson_id
    lesson_dir.mkdir(parents=True, exist_ok=True)
    video_path = output_dir / filename
    error_path = lesson_dir / "error.json"

    try:
        settings = Settings.load()
        if args.voice:
            settings.tts_voice_en = args.voice
        if args.width:
            settings.video_width = args.width
        if args.height:
            settings.video_height = args.height
        if args.fps:
            settings.video_fps = args.fps

        print("=" * 72, flush=True)
        print(
            f"AI Educational Video Generator - {mode.upper()} run",
            flush=True,
        )
        print(f"Input: {input_path}", flush=True)
        print(f"Lesson directory: {lesson_dir}", flush=True)
        print(f"Final video: {video_path}", flush=True)
        print(
            f"Provider: OpenCode Go | model={settings.opencode_go_model} | "
            f"embeddings={settings.opencode_go_embedding_model}",
            flush=True,
        )
        if mode == "preview":
            duration_label = f"~{preview_seconds:.0f}s preview"
        else:
            duration_label = (
                f"{args.duration:.0f}s preferred"
                if args.duration is not None
                else "automatic"
            )
        print(
            f"Video: {settings.video_width}x{settings.video_height} @ "
            f"{settings.video_fps}fps | duration={duration_label}",
            flush=True,
        )
        print("=" * 72, flush=True)

        logging.basicConfig(
            level=logging.INFO,
            format="[%(levelname)s] %(name)s: %(message)s",
            stream=sys.stderr,
        )
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("httpcore").setLevel(logging.WARNING)
        client = OpenCodeGoClient(
            settings,
            read_timeout_seconds=settings.opencode_go_generation_timeout_seconds,
        )
        tts = EdgeTTSService(settings)
        renderer = RemotionRenderer(settings)
        orchestrator = WorkflowOrchestrator(settings, client, tts, renderer)
        if mode == "preview":
            final_state = orchestrator.run_preview(
                pdf_path=input_path,
                lesson_id=lesson_id,
                lesson_dir=lesson_dir,
                video_path=video_path,
                target_duration_seconds=preview_seconds,
                audience_level=args.audience,
                language=args.language,
                teaching_style=args.style,
                custom_guidance=args.custom_guidance,
            )
        else:
            final_state = orchestrator.run(
                pdf_path=input_path,
                lesson_id=lesson_id,
                lesson_dir=lesson_dir,
                video_path=video_path,
                target_duration_seconds=args.duration,
                audience_level=args.audience,
                language=args.language,
                teaching_style=args.style,
                scene_count=args.scenes,
                custom_guidance=args.custom_guidance,
            )

        artifacts = final_state["scene_artifacts"]
        lesson_plan = final_state["lesson_plan"]
        scene_packages = []
        narration = []
        for artifact in artifacts:
            prompt = ScenePromptBuilder().build(artifact.package)
            scene_packages.append(
                {
                    "sequence": artifact.sequence,
                    "scene": artifact.scene.to_dict(),
                    "planning_result": artifact.planning_result.to_dict(),
                    "visual_result": artifact.visual_result.to_dict(),
                    "package": artifact.package.to_dict(),
                    "prompt": prompt.to_dict(),
                    "audio": artifact.audio.to_dict() if artifact.audio else None,
                }
            )
            if artifact.audio:
                narration.append(artifact.audio.to_dict())
        _write_json(lesson_dir / "scene_packages.json", scene_packages)
        _write_json(lesson_dir / "narration_manifest.json", narration)

        validation = final_state.get("validation", {})
        visual_qa = final_state.get("visual_qa", {})
        coverage = final_state.get("planner_coverage") or {}
        finished_at = datetime.now(timezone.utc)
        metadata = {
            "status": "success",
            "mode": mode,
            "started_at": started_at.isoformat(),
            "finished_at": finished_at.isoformat(),
            "elapsed_seconds": round(time.time() - started_clock, 2),
            "preview": final_state.get("preview"),
            "planner_coverage": {
                "status": coverage.get("status"),
                "mode": coverage.get("mode"),
                "processed_chunks": coverage.get("processed_chunks"),
                "total_chunks": coverage.get("total_chunks"),
                "uncovered_sections": coverage.get("uncovered_sections", []),
                "intentionally_excluded_sections": coverage.get(
                    "intentionally_excluded_sections", []
                ),
                "uncovered_concepts": [
                    item.get("title")
                    for item in coverage.get("uncovered_concepts", [])
                ],
            },
            "input": {
                "path": str(input_path),
                "size_bytes": input_path.stat().st_size,
                "sha256": _sha256(input_path),
                "pages": final_state["document"].page_count,
                "characters": final_state["document"].total_chars,
            },
            "lesson": {
                "lesson_id": lesson_plan.lesson_id,
                "title": lesson_plan.title,
                "scenes": len(lesson_plan.scenes),
                "duration_mode": (
                    "preview"
                    if mode == "preview"
                    else "preferred"
                    if args.duration is not None
                    else "automatic"
                ),
                "target_duration_seconds": (
                    preview_seconds if mode == "preview" else args.duration
                ),
                "planned_scene_duration_seconds": round(
                    lesson_plan.total_target_duration_seconds, 3
                ),
                "actual_video_duration_seconds": validation.get(
                    "duration_seconds"
                ),
                "language": args.language,
                "audience": args.audience,
                "teaching_style": args.style,
            },
            "generation_policy": {
                "version": PROJECT_POLICY_VERSION,
                "source": "src/ai_video_generator/prompts/policy.py",
            },
            "provider": settings.redacted_summary(),
            "tts": {
                "provider": artifacts[0].audio.provider if artifacts and artifacts[0].audio else "unknown",
                "voice": settings.tts_voice_en,
            },
            "video": {
                "path": str(video_path),
                "width": validation.get("width"),
                "height": validation.get("height"),
                "fps": validation.get("fps"),
                "video_codec": validation.get("video_codec"),
                "audio_codec": validation.get("audio_codec"),
                "size_bytes": validation.get("size_bytes"),
            },
            "usage": client.usage_summary(),
            "environment": {
                "python": platform.python_version(),
                "platform": platform.platform(),
                "node": _node_version(settings.node_bin),
                "git_commit": _git_commit(),
                "ffmpeg": settings.ffmpeg_exe,
            },
            "validation": validation,
            "visual_qa": {
                "path": str(lesson_dir / "qa" / "visual_qa.json"),
                "passed": visual_qa.get("passed"),
                "frames_inspected": len(
                    visual_qa.get("frames_inspected", [])
                ),
                "issues": visual_qa.get("issues", []),
                "manual_review_required": visual_qa.get(
                    "manual_review", {}
                ).get("required"),
            },
        }
        _write_json(lesson_dir / "run_metadata.json", metadata)
        client.close()

        print("=" * 72, flush=True)
        print("SUCCESS", flush=True)
        print(f"Final MP4: {video_path}", flush=True)
        print(
            f"Duration: {validation.get('duration_seconds')}s | "
            f"Resolution: {validation.get('width')}x{validation.get('height')} | "
            f"FPS: {validation.get('fps')} | "
            f"Audio: {validation.get('audio_codec')}",
            flush=True,
        )
        print(
            f"Go usage: {client.usage_summary()['calls']} chat calls, "
            f"{client.usage_summary()['prompt_tokens']} prompt tokens, "
            f"{client.usage_summary()['completion_tokens']} completion tokens, "
            f"allowance={client.usage_summary()['total_allowance']:.6f}",
            flush=True,
        )
        print("=" * 72, flush=True)
        return 0
    except UsageLimitError as exc:
        message = f"OpenCode Go usage guard stopped the run: {exc}"
        print(message, file=sys.stderr)
        _write_json(
            error_path,
            {
                "status": "stopped",
                "type": type(exc).__name__,
                "message": str(exc),
                "at": datetime.now(timezone.utc).isoformat(),
            },
        )
        return 3
    except PipelineError as exc:
        print(f"Pipeline failed: {exc}", file=sys.stderr)
        _write_json(
            error_path,
            {
                "status": "failed",
                "type": type(exc).__name__,
                "message": str(exc),
                "at": datetime.now(timezone.utc).isoformat(),
            },
        )
        return 1
    except Exception as exc:
        trace = traceback.format_exc()
        print(f"Unhandled failure: {type(exc).__name__}: {exc}", file=sys.stderr)
        print(trace, file=sys.stderr)
        (lesson_dir / "error.log").write_text(trace, encoding="utf-8")
        _write_json(
            error_path,
            {
                "status": "failed",
                "type": type(exc).__name__,
                "message": str(exc),
                "at": datetime.now(timezone.utc).isoformat(),
            },
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
