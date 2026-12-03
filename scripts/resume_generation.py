#!/usr/bin/env python
"""Resume a v3 lesson from its saved lesson plan and per-scene checkpoints.

The first full run persisted the lesson plan and narration audio but not the
in-memory scene plans. This script adds deterministic scene checkpoints. On a
rerun it skips every scene whose checkpoint is complete, then renders, validates,
and runs the post-render visual QA gate.
"""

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
    WorkflowOrchestrator,
)
from ai_video_generator.agents.scene_packaging import ScenePromptBuilder, ScenePackager
from ai_video_generator.agents.scene_planning.errors import (
    AgentOutputError,
    ScenePlanningError,
)
from ai_video_generator.agents.scripting import ScriptAgent
from ai_video_generator.agents.visual_design import VisualDesignAgent
from ai_video_generator.agents.whiteboard import WhiteboardDirectorAgent
from ai_video_generator.core.settings import Settings
from ai_video_generator.ingestion import chunk_document, load_document
from ai_video_generator.integrations.llm_provider import OpenCodeGoClient
from ai_video_generator.models.lesson_plan import LessonPlan
from ai_video_generator.models.scene import ScenePlanningInput
from ai_video_generator.models.scene_planning import ScenePlanningResult
from ai_video_generator.models.visual_planning import VisualPlanningResult
from ai_video_generator.prompts import PROJECT_POLICY_VERSION
from ai_video_generator.tts import EdgeTTSService
from ai_video_generator.video.checkpoints import (
    CheckpointError,
    load_resume_checkpoints,
    normalize_language,
    sha256_file,
    write_resume_manifest,
)
from ai_video_generator.video.render_payload import SceneArtifact, build_render_props
from ai_video_generator.video.remotion_renderer import RemotionRenderer
from ai_video_generator.video.scene_contract import ScenePackage
from ai_video_generator.video.scene_timing import DurationLimits
from ai_video_generator.video.validation import validate_mp4
from ai_video_generator.video.visual_qa import VisualQAError, run_visual_qa


def _write_json(path: Path, payload: object) -> None:
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )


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


def _retry(label: str, fn, *, attempts: int = 2):
    """Retry retryable output validation errors only.

    The provider client owns transient transport retries; retrying an
    exhausted provider call here would multiply HTTP attempts.
    """
    last_output_error: AgentOutputError | None = None
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except AgentOutputError as exc:
            last_output_error = exc
            print(
                f"      {label} attempt {attempt}/{attempts} failed "
                f"(output_validation): {str(exc)[:900]}",
                flush=True,
            )
            if attempt < attempts:
                time.sleep(1.5 * attempt)
        except ScenePlanningError:
            raise
    raise RuntimeError(
        f"{label} failed after {attempts} output-validation attempts: "
        f"{last_output_error}"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        default=str(ROOT / "data/uploads/deep_learning_guide.pdf"),
    )
    parser.add_argument(
        "--lesson-dir",
        default=str(
            ROOT
            / "data/generated/deep_learning_intermediate_whiteboard_v3"
        ),
    )
    parser.add_argument(
        "--filename",
        default="deep_learning_intermediate_whiteboard_v3.mp4",
    )
    parser.add_argument("--language", default="en")
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument(
        "--expected-source-sha256",
        default="",
        help="Reject the resume if the input hash differs from the job source.",
    )
    parser.add_argument("--generation-job-id", default="")
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate the source/checkpoints/manifest and exit before provider or renderer use.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    started_at = datetime.now(timezone.utc)
    started_clock = time.time()
    input_path = Path(args.input).resolve()
    lesson_dir = Path(args.lesson_dir).resolve()
    video_path = lesson_dir.parent / args.filename
    error_path = lesson_dir / "error.json"
    if not args.validate_only and error_path.is_file():
        # Preserve the prior failed attempt's diagnostic before writing a new
        # error file for this resume attempt.
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        error_path.replace(lesson_dir / f"error.previous-{stamp}.json")

    logging.basicConfig(
        level=logging.INFO,
        format="[%(levelname)s] %(name)s: %(message)s",
        stream=sys.stderr,
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    settings = Settings.load()
    settings.video_width = args.width
    settings.video_height = args.height
    settings.video_fps = args.fps
    expected_source_sha256 = args.expected_source_sha256.strip() or sha256_file(
        input_path
    )
    lesson_plan_path = lesson_dir / "lesson_plan.json"

    try:
        if video_path.exists():
            raise RuntimeError(
                "The final video already exists; refusing to overwrite it."
            )
        lesson_plan = LessonPlan.from_dict(
            json.loads(lesson_plan_path.read_text(encoding="utf-8"))
        )
        WorkflowOrchestrator._validate_plan_quality(lesson_plan)
        if normalize_language(lesson_plan.preferences.language) != normalize_language(
            args.language
        ):
            raise CheckpointError(
                "The lesson plan language does not match the requested language."
            )
        document = load_document(str(input_path))
        chunks = chunk_document(document)
        selection = load_resume_checkpoints(
            lesson_dir=lesson_dir,
            lesson_plan=lesson_plan,
            lesson_plan_path=lesson_plan_path,
            settings=settings,
            expected_source_sha256=expected_source_sha256,
            expected_language=args.language,
            source_path=input_path,
            generation_job_id=args.generation_job_id,
        )
        if not args.validate_only:
            write_resume_manifest(
                settings=settings,
                lesson_plan=lesson_plan,
                lesson_plan_path=lesson_plan_path,
                lesson_dir=lesson_dir,
                source_sha256=expected_source_sha256,
                language=args.language,
                generation_job_id=args.generation_job_id,
                adopted_legacy=selection.adopted_legacy,
            )
    except Exception as exc:
        _write_json(
            error_path,
            {
                "status": "failed",
                "type": type(exc).__name__,
                "message": str(exc),
                "at": datetime.now(timezone.utc).isoformat(),
                "traceback": traceback.format_exc(),
            },
        )
        print(f"Resume validation failed: {exc}", flush=True)
        traceback.print_exc()
        return 1

    artifacts: list[SceneArtifact] = list(selection.artifacts)
    previous_whiteboard = selection.previous_whiteboard
    completed_ids = {artifact.package.scene_id for artifact in artifacts}
    for artifact in artifacts:
        print(
            f"[resume] Reusing checkpoint {artifact.package.scene_id} "
            f"({artifact.audio.total_duration_seconds:.1f}s audio)",
            flush=True,
        )
    print(
        f"[resume] Reusing {len(artifacts)} completed scenes; "
        f"next scene index={selection.next_scene_index + 1}",
        flush=True,
    )
    if args.validate_only:
        print(
            f"[resume] Validation passed for {len(lesson_plan.scenes)} scenes "
            f"({len(artifacts)} reusable); no provider or renderer started.",
            flush=True,
        )
        return 0
    checkpoint_dir = lesson_dir / "scene_artifacts"
    checkpoint_dir.mkdir(parents=True, exist_ok=True)

    client = OpenCodeGoClient(
        settings,
        read_timeout_seconds=settings.opencode_go_generation_timeout_seconds,
    )
    try:
        client.check_usage_limits()
        tts = EdgeTTSService(settings)
        renderer = RemotionRenderer(settings)
        for scene in lesson_plan.scenes[selection.next_scene_index:]:
            print(
                f"[{scene.sequence}/{len(lesson_plan.scenes)}] Generating "
                f"{scene.scene_id}: {scene.title}",
                flush=True,
            )
            planning_input = ScenePlanningInput(
                lesson_id=lesson_plan.lesson_id,
                scene=scene,
                preferences=lesson_plan.preferences,
                selected_pages=lesson_plan.selected_pages,
            )
            script = _retry(
                f"ScriptAgent[{scene.scene_id}]",
                lambda: ScriptAgent(client).generate(planning_input),
            )
            print(
                f"      script segments={len(script.segments)} "
                f"estimated={script.estimated_duration_seconds:.1f}s",
                flush=True,
            )

            def generate_visual():
                candidate = VisualDesignAgent(client).generate_for_scene(
                    planning_input, script
                )
                WorkflowOrchestrator._validate_visual_quality(
                    candidate, script, scene
                )
                return candidate

            visual = _retry(
                f"VisualDesignAgent[{scene.scene_id}]",
                generate_visual,
            )
            print(
                f"      visual items={len(visual.plan.items)} "
                f"explanations={len(visual.plan.explanations)}",
                flush=True,
            )

            def generate_whiteboard():
                candidate = WhiteboardDirectorAgent(client).generate_for_scene(
                    planning_input,
                    script,
                    previous_plan=previous_whiteboard,
                    visual_plan=visual.plan,
                )
                WorkflowOrchestrator._validate_whiteboard_quality(
                    candidate, script, scene
                )
                return candidate

            whiteboard = _retry(
                f"WhiteboardDirectorAgent[{scene.scene_id}]",
                generate_whiteboard,
            )
            print(
                f"      whiteboard regions={len(whiteboard.layout.regions)} "
                f"actions={len(whiteboard.drawing.actions)}",
                flush=True,
            )
            planning_result = ScenePlanningResult(
                lesson_id=lesson_plan.lesson_id,
                scene=scene,
                script=script,
                whiteboard=whiteboard,
            )
            package = ScenePackager().package(
                planning_result,
                visual,
                DurationLimits(minimum_seconds=20.0, maximum_seconds=300.0),
            )
            audio = tts.synthesize_scene(package, lesson_dir)
            artifact = SceneArtifact(
                sequence=scene.sequence,
                scene=scene,
                planning_result=planning_result,
                visual_result=visual,
                package=package,
                audio=audio,
            )
            WorkflowOrchestrator._save_scene_artifact(artifact, lesson_dir)
            artifacts.append(artifact)
            previous_whiteboard = whiteboard
            print(
                f"      audio segments={len(audio.segments)} "
                f"duration={audio.total_duration_seconds:.1f}s | checkpoint saved",
                flush=True,
            )

        print("[render] Building Remotion props and rendering MP4", flush=True)
        props = build_render_props(
            lesson_plan=lesson_plan,
            artifacts=artifacts,
            width=settings.video_width,
            height=settings.video_height,
            fps=settings.video_fps,
            language=args.language,
            source_title=document.title,
            title_seconds=4.0,
            segment_gap_seconds=0.18,
            scene_tail_seconds=0.8,
        )
        props_path = lesson_dir / "render_props.json"
        _write_json(props_path, props)
        print(
            f"      planned_video_duration={props['durationSeconds']:.1f}s "
            f"frames={props['totalDurationInFrames']}",
            flush=True,
        )
        renderer.render(
            props_path=props_path,
            public_dir=lesson_dir,
            output_path=video_path,
            log_path=lesson_dir / "render.log",
        )

        print("[validate] Checking final MP4", flush=True)
        validation = validate_mp4(
            video_path,
            ffmpeg_exe=settings.ffmpeg_exe,
            expected_width=settings.video_width,
            expected_height=settings.video_height,
            expected_fps=settings.video_fps,
            minimum_duration_seconds=30.0,
        )
        _write_json(lesson_dir / "validation.json", validation)
        if not validation["valid"]:
            raise RuntimeError(
                "Final MP4 validation failed: "
                + json.dumps(validation.get("checks", {}), ensure_ascii=False)
            )
        print(
            f"      valid MP4: duration={validation.get('duration_seconds')}s "
            f"resolution={validation.get('width')}x{validation.get('height')} "
            f"fps={validation.get('fps')} audio={validation.get('audio_codec')}",
            flush=True,
        )

        print("[qa] Running post-render visual quality review", flush=True)
        try:
            qa = run_visual_qa(
                video=video_path,
                props=props,
                validation=validation,
                ffmpeg_exe=settings.ffmpeg_exe,
                output_dir=lesson_dir,
                project_root=settings.project_root,
            )
        except VisualQAError as exc:
            raise RuntimeError(f"Post-render visual QA failed: {exc}") from exc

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

        finished_at = datetime.now(timezone.utc)
        metadata = {
            "status": "success",
            "mode": "full",
            "started_at": started_at.isoformat(),
            "finished_at": finished_at.isoformat(),
            "elapsed_seconds": round(time.time() - started_clock, 2),
            "resume": {
                "reused_checkpoints": sorted(completed_ids),
                "regenerated_scenes": [
                    artifact.package.scene_id
                    for artifact in artifacts
                    if artifact.package.scene_id not in completed_ids
                ],
                "lesson_plan_reused": True,
                "planning_llm_calls": 0,
                "embedding_calls": 0,
            },
            "input": {
                "path": str(input_path),
                "size_bytes": input_path.stat().st_size,
                "sha256": _sha256(input_path),
                "pages": document.page_count,
                "characters": document.total_chars,
            },
            "lesson": {
                "lesson_id": lesson_plan.lesson_id,
                "title": lesson_plan.title,
                "scenes": len(lesson_plan.scenes),
                "duration_mode": "automatic",
                "target_duration_seconds": None,
                "planned_scene_duration_seconds": round(
                    lesson_plan.total_target_duration_seconds, 3
                ),
                "actual_video_duration_seconds": validation.get(
                    "duration_seconds"
                ),
                "language": args.language,
                "audience": lesson_plan.preferences.audience_level.value,
                "teaching_style": lesson_plan.preferences.teaching_style,
            },
            "generation_policy": {
                "version": PROJECT_POLICY_VERSION,
                "source": "src/ai_video_generator/prompts/policy.py",
            },
            "provider": settings.redacted_summary(),
            "tts": {
                "provider": artifacts[0].audio.provider,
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
                "sha256": _sha256(video_path),
            },
            "usage": client.usage_summary(),
            "validation": validation,
            "visual_qa": {
                "path": str(lesson_dir / "qa" / "visual_qa.json"),
                "passed": qa.get("passed"),
                "frames_inspected": len(qa.get("frames_inspected", [])),
                "issues": qa.get("issues", []),
                "manual_review_required": qa.get("manual_review", {}).get(
                    "required"
                ),
            },
            "environment": {
                "python": platform.python_version(),
                "platform": platform.platform(),
                "node": _node_version(settings.node_bin),
                "git_commit": _git_commit(),
            },
        }
        _write_json(lesson_dir / "run_metadata.json", metadata)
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
            f"Visual QA: frames={len(qa.get('frames_inspected', []))} "
            f"issues={len(qa.get('issues', []))}",
            flush=True,
        )
        print("=" * 72, flush=True)
        return 0
    except Exception as exc:
        finished_at = datetime.now(timezone.utc)
        _write_json(
            error_path,
            {
                "status": "failed",
                "type": type(exc).__name__,
                "message": str(exc),
                "at": finished_at.isoformat(),
                "traceback": traceback.format_exc(),
            },
        )
        print(f"Pipeline failed: {exc}", flush=True)
        traceback.print_exc()
        return 1
    finally:
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())
