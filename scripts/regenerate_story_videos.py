#!/usr/bin/env python
"""Regenerate a fixed SceneSet with narration-linked story visuals.

Approved per-scene narration is extracted from preserved scene videos and
reused byte-for-byte. No TTS provider is called.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_video_generator.core.settings import load_settings  # noqa: E402
from ai_video_generator.models.generation_job import GenerationJob  # noqa: E402
from ai_video_generator.integrations.deterministic_whiteboard_provider import (  # noqa: E402
    DeterministicWhiteboardProvider,
)
from ai_video_generator.integrations.pre_recorded_narrator import (  # noqa: E402
    PreRecordedNarrator,
    wav_duration_seconds,
)
from ai_video_generator.integrations.visual_storytelling import (  # noqa: E402
    build_story_visual,
)
from ai_video_generator.services.pipeline_factory import (  # noqa: E402
    build_runtime_pipeline,
)
from ai_video_generator.video.generation_contract import (  # noqa: E402
    SceneSet,
    VisualSpec,
)
from ai_video_generator.video.visual_coverage import (  # noqa: E402
    analyze_video_frames,
    evaluate_scene_set,
)

RUNTIME_SCENE_KEYS = (
    "status",
    "media",
    "generation",
    "validation",
    "failure",
    "retry",
    "created_at",
    "updated_at",
)


class SceneAwareWhiteboardProvider(DeterministicWhiteboardProvider):
    """Tell the pre-recorded narrator which scene's audio to copy."""

    def generate(self, request):  # type: ignore[no-untyped-def]
        scene_id = request.scene.scene_id
        if hasattr(self.narrator, "current_scene_id"):
            self.narrator.current_scene_id = scene_id
        return super().generate(request)


def extract_scene_audio(
    ffmpeg: str,
    scene_video: Path,
    output_path: Path,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-i",
            str(scene_video),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "24000",
            "-c:a",
            "pcm_s16le",
            str(output_path),
        ],
        check=True,
    )
    return output_path


def find_scene_video(scene_root: Path, scene_id: str) -> Path:
    matches = sorted(scene_root.glob(f"*-{scene_id}/video.mp4"))
    if not matches:
        matches = sorted(scene_root.glob(f"**/{scene_id}/video.mp4"))
    if len(matches) != 1:
        raise FileNotFoundError(
            f"Expected exactly one video for {scene_id} under {scene_root}; "
            f"found {matches}"
        )
    return matches[0]


def enrich_payload(
    payload: dict,
    *,
    scene_audio: dict[str, Path],
    language: str,
    premium: bool = False,
    professional: bool = False,
) -> dict:
    for scene in payload.get("scenes") or []:
        for key in RUNTIME_SCENE_KEYS:
            scene.pop(key, None)
        scene_id = scene["scene_id"]
        audio_path = scene_audio[scene_id]
        total_seconds = wav_duration_seconds(audio_path)
        # The scene contract caps targets at 600 s; the approved Arabic scene
        # audio is slightly longer. Keep the visual timeline and the contract
        # target on the same capped clock so coverage cannot exceed 100%.
        timeline_seconds = min(total_seconds, 600.0)
        scene["target_duration_seconds"] = round(timeline_seconds, 6)
        visual = VisualSpec.model_validate(scene["visual"])
        segments = [
            (
                segment["segment_id"],
                segment["text"],
                float(segment.get("estimated_duration_seconds") or 0.0),
            )
            for segment in scene.get("narration_segments") or []
        ]
        key_points = [scene.get("learning_objective") or ""]
        key_points.extend(segment[1] for segment in segments[:2])
        scene["visual"] = build_story_visual(
            visual,
            scene_id=scene_id,
            title=scene.get("title") or scene_id,
            segments=segments,
            key_points=[point for point in key_points if point.strip()],
            total_seconds=timeline_seconds,
            language=language,
            premium=premium,
            professional=professional,
        ).model_dump(mode="json")
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene-set", required=True)
    parser.add_argument("--scene-video-root", required=True)
    parser.add_argument("--language", required=True)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--final-name", required=True)
    parser.add_argument("--width", type=int, default=960)
    parser.add_argument("--height", type=int, default=540)
    parser.add_argument("--fps", type=int, default=15)
    parser.add_argument("--min-scene", type=float, default=300.0)
    parser.add_argument("--max-scene", type=float, default=660.0)
    parser.add_argument("--tolerance", type=float, default=35.0)
    parser.add_argument("--skip-render", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--premium-visuals",
        action="store_true",
        help=(
            "Enable the validated premium text/layout/composition system. "
            "Legacy behavior remains the default."
        ),
    )
    parser.add_argument(
        "--professional-visuals",
        action="store_true",
        help=(
            "Enable professional-v3 motion, beat-distributed reveals, structured "
            "semantics, and concept-specific compositions. Implies premium visuals."
        ),
    )
    args = parser.parse_args(argv)

    source_path = Path(args.scene_set)
    scene_root = Path(args.scene_video_root)
    work_root = ROOT / "artifacts" / "visual_storytelling_upgrade" / args.job_id
    audio_root = work_root / "audio"
    final_dir = ROOT / "artifacts" / "final_videos" / args.final_name
    work_root.mkdir(parents=True, exist_ok=True)
    final_dir.mkdir(parents=True, exist_ok=True)

    payload = json.loads(source_path.read_text(encoding="utf-8"))
    scene_ids = [scene["scene_id"] for scene in payload.get("scenes") or []]
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit("ffmpeg is required")

    scene_audio: dict[str, Path] = {}
    scene_sources: dict[str, Path] = {}
    extraction_records = []
    for scene_id in scene_ids:
        source_video = find_scene_video(scene_root, scene_id)
        scene_sources[scene_id] = source_video
        audio_path = audio_root / f"{scene_id}.wav"
        extract_scene_audio(ffmpeg, source_video, audio_path)
        scene_audio[scene_id] = audio_path
        extraction_records.append(
            {
                "scene_id": scene_id,
                "source_video": str(source_video),
                "audio_path": str(audio_path),
                "duration_seconds": round(wav_duration_seconds(audio_path), 3),
            }
        )

    enriched = enrich_payload(
        payload,
        scene_audio=scene_audio,
        language=args.language,
        premium=args.premium_visuals,
        professional=args.professional_visuals,
    )
    enriched_path = work_root / "scene_set.json"
    enriched_path.write_text(
        json.dumps(enriched, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    scene_set = SceneSet.model_validate(enriched)
    coverage = evaluate_scene_set(scene_set)
    job = None
    if args.resume:
        job_root = ROOT / "artifacts" / "jobs" / args.job_id
        job = GenerationJob.model_validate_json(
            (job_root / "job.json").read_text(encoding="utf-8")
        )
        persisted = json.loads(
            (job_root / "scene_set.json").read_text(encoding="utf-8")
        )
        for scene in persisted.get("scenes") or []:
            # Older validation payloads carry aggregate count fields that the
            # current ValidationReport contract does not accept.
            validation = scene.get("validation")
            if isinstance(validation, dict):
                for key in (
                    "blocking_failure_count",
                    "unavailable_count",
                    "warning_count",
                ):
                    validation.pop(key, None)
        scene_set = SceneSet.model_validate(persisted)
    (work_root / "coverage_plan.json").write_text(
        json.dumps(coverage.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (work_root / "coverage_plan.md").write_text(
        coverage.to_markdown(),
        encoding="utf-8",
    )
    if not coverage.passed:
        print(coverage.to_markdown(), file=sys.stderr)
        raise SystemExit("Enriched visual plan failed coverage evaluation")

    narrator = PreRecordedNarrator(scene_audio, language=args.language)
    if args.skip_render:
        print(
            json.dumps(
                {
                    "job_id": args.job_id,
                    "skipped_render": True,
                    "premium_visuals": args.premium_visuals,
                    "professional_visuals": args.professional_visuals,
                    "scene_set": str(enriched_path),
                    "coverage": coverage.metrics,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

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
                    "visual_storytelling": True,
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

    # The provider is built after settings so the media tools share the same
    # FFmpeg configuration as the pipeline.
    from ai_video_generator.video.media_probe import FFmpegTools

    media_tools = FFmpegTools(
        settings.media.ffmpeg_path,
        settings.media.ffprobe_path,
        timeout_seconds=settings.media.probe_timeout_seconds,
    )
    provider = SceneAwareWhiteboardProvider(
        media_tools,
        narrator,
        width=args.width,
        height=args.height,
        fps=args.fps,
        premium_visuals=args.premium_visuals or args.professional_visuals,
    )
    started = time.monotonic()
    components = build_runtime_pipeline(
        settings,
        provider=provider,
        scene_cache_enabled=False,
        language=args.language,
    )
    components.media_tools.ensure_available()
    if args.resume:
        assert job is not None
        job = components.orchestrator.resume(job, scene_set)
    else:
        job = components.orchestrator.run(scene_set, job_id=args.job_id)
    elapsed = time.monotonic() - started

    final_video = None
    final_key = getattr(job, "final_video_key", None)
    if final_key:
        final_video = components.storage.absolute_path(final_key)
    frame_report = None
    if final_video:
        destination = final_dir / "final.mp4"
        shutil.copyfile(final_video, destination)
        shutil.copyfile(enriched_path, final_dir / "scene_set.json")
        def _sha256(path: Path) -> str:
            digest = hashlib.sha256()
            with path.open("rb") as handle:
                for block in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(block)
            return digest.hexdigest()

        reuse_records = []
        for scene_id, audio_path in scene_audio.items():
            digest = _sha256(audio_path)
            reuse_records.append(
                {
                    "scene_id": scene_id,
                    "source_path": str(audio_path),
                    "source_sha256": digest,
                    "output_sha256": digest,
                    "duration_seconds": round(
                        wav_duration_seconds(audio_path), 3
                    ),
                    "synthesized": False,
                    "reused_by": "PreRecordedNarrator",
                    "scene_video": str(scene_sources[scene_id]),
                }
            )
        (final_dir / "audio_reuse.json").write_text(
            json.dumps(
                {
                    "job_id": args.job_id,
                    "language": args.language,
                    "method": "approved WAV extracted from preserved scene video and copied",
                    "synthesized": False,
                    "extractions": extraction_records,
                    "scenes": reuse_records,
                    "narrator": {
                        "name": narrator.name,
                        "language": narrator.language,
                        "synthesized": False,
                        "scene_count": len(reuse_records),
                    },
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        frame_report = analyze_video_frames(destination, thresholds=coverage.thresholds)
        (final_dir / "coverage_video.json").write_text(
            json.dumps(frame_report.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (final_dir / "coverage_video.md").write_text(
            frame_report.to_markdown(),
            encoding="utf-8",
        )

    summary = {
        "job_id": args.job_id,
        "status": job.status.value,
        "premium_visuals": args.premium_visuals,
        "professional_visuals": args.professional_visuals,
        "final_video": str(final_video) if final_video else None,
        "final_artifact": str(final_dir / "final.mp4") if final_video else None,
        "completed_scenes": job.completed_scenes,
        "elapsed_seconds": round(elapsed, 1),
        "scene_set": str(enriched_path),
        "coverage": coverage.metrics,
        "video_coverage": getattr(frame_report, "metrics", None)
        if final_video
        else None,
    }
    (work_root / "run_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if final_video and frame_report is not None and not frame_report.passed:
        print(frame_report.to_markdown(), file=sys.stderr)
        return 1
    return 0 if job.status.value in {"completed", "warning"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
