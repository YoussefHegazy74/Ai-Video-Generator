"""Actual final-MP4 inspection for the educational benchmark.

Checks technical integrity, samples every scene at beginning/middle/end, writes
reproducible frames under the job's evaluation directory, detects blank/black
frames and edge clipping, and verifies that rendered source figures appear in
the final video. It does not claim semantic quality from pixels alone.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from PIL import Image, ImageChops, ImageStat

from ai_video_generator.video.media_probe import FFmpegTools, MediaProbeError

from .evidence import BenchmarkEvidence, SceneEvidence


@dataclass(frozen=True, slots=True)
class VideoCheck:
    check_id: str
    status: str  # pass | warning | fail | needs_review | not_applicable
    severity: str  # info | warning | error | critical
    message: str
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "check_id": self.check_id,
            "status": self.status,
            "severity": self.severity,
            "message": self.message,
            "details": self.details,
        }


@dataclass(slots=True)
class VideoEvaluation:
    checks: tuple[VideoCheck, ...] = ()
    frames: tuple[str, ...] = ()
    metrics: dict[str, Any] = field(default_factory=dict)
    media_path: str | None = None

    @property
    def status(self) -> str:
        if any(c.status == "fail" for c in self.checks):
            return "fail"
        if any(c.status == "needs_review" for c in self.checks):
            return "needs_review"
        if any(c.status == "warning" for c in self.checks):
            return "warning"
        if not self.checks or all(c.status == "not_applicable" for c in self.checks):
            return "not_applicable"
        return "pass"

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "media_path": self.media_path,
            "frames": list(self.frames),
            "metrics": self.metrics,
            "checks": [check.to_dict() for check in self.checks],
        }


def _scene_entries(evidence: BenchmarkEvidence) -> list[dict[str, Any]]:
    assembly = evidence.assembly or {}
    entries = [
        dict(item)
        for item in assembly.get("scenes") or []
        if isinstance(item, Mapping) and item.get("scene_id")
    ]
    if entries:
        return entries
    # Fall back to scene-set target durations when no assembly manifest exists.
    return [
        {
            "scene_id": scene.scene_id,
            "duration_seconds": scene.measured_duration_seconds
            or scene.target_duration_seconds
            or 1.0,
        }
        for scene in evidence.scenes
    ]


def _scene_manifest(
    evidence: BenchmarkEvidence, scene_id: str
) -> tuple[dict[str, Any] | None, Path | None]:
    scene = evidence.scene_by_id(scene_id)
    if scene is None:
        return None, None
    key = ((scene.media.get("manifest") or {}).get("artifact_key")) if scene.media else None
    candidates: list[Path] = []
    if evidence.job_dir is not None:
        if key:
            prefix = f"jobs/{evidence.job_dir.name}/"
            relative = str(key)[len(prefix):] if str(key).startswith(prefix) else str(key)
            candidates.append(evidence.job_dir / relative)
        candidates.extend((evidence.job_dir / "scenes").glob("*/manifest.json"))
    for path in candidates:
        if not path.is_file():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(payload, dict) and payload.get("scene_id") == scene_id:
            return payload, path
    return None, None


def _background_pixel(image: Image.Image) -> tuple[int, int, int]:
    width, height = image.size
    samples = [
        image.getpixel((1, 1)),
        image.getpixel((width - 2, 1)),
        image.getpixel((1, height - 2)),
        image.getpixel((width - 2, height - 2)),
    ]
    return tuple(sorted(channel)[len(samples) // 2] for channel in zip(*samples))  # type: ignore[return-value]


def _edge_ink_ratio(image: Image.Image) -> float:
    width, height = image.size
    rgb = image.convert("RGB")
    background = _background_pixel(rgb)

    def differs(pixel: tuple[int, int, int]) -> bool:
        return sum(abs(pixel[index] - background[index]) for index in range(3)) > 60

    pixels = rgb.load()
    border = max(2, int(min(width, height) * 0.02))
    # The bottom 18% is a reserved assembly/progress band, not scene content.
    bottom_limit = int(height * 0.82)
    samples = 0
    ink = 0
    for x in range(width):
        for y in range(border):
            samples += 1
            ink += int(differs(pixels[x, y]))
    for y in range(border, bottom_limit):
        for x in list(range(border)) + list(range(max(border, width - border), width)):
            samples += 1
            ink += int(differs(pixels[x, y]))
    return ink / max(1, samples)


def _frame_stddev(image: Image.Image) -> float:
    return float(ImageStat.Stat(image.convert("L")).stddev[0])


def _compare_source_figure(
    frame: Image.Image,
    evidence: BenchmarkEvidence,
    scene: SceneEvidence,
    manifest: Mapping[str, Any] | None,
) -> list[VideoCheck]:
    checks: list[VideoCheck] = []
    if not scene.source_figures:
        return checks
    records = (manifest or {}).get("source_figure_renders") or []
    figure_records = [
        item
        for item in records
        if isinstance(item, Mapping) and item.get("image_rect")
    ]
    if not figure_records:
        checks.append(
            VideoCheck(
                "video.source_figure",
                "needs_review",
                "warning",
                "Source figure is declared but no renderer placement was found.",
                {"scene_id": scene.scene_id},
            )
        )
        return checks
    if evidence.job_dir is None:
        return checks
    for record in figure_records:
        figure_id = str(record.get("figure_id") or "?")
        artifact_key = None
        for figure in scene.source_figures:
            if figure.get("figure_id") == figure_id:
                artifact_key = figure.get("artifact_key")
                break
        if not artifact_key:
            checks.append(
                VideoCheck(
                    "video.source_figure",
                    "needs_review",
                    "warning",
                    f"Source figure {figure_id} has no artifact key.",
                    {"scene_id": scene.scene_id},
                )
            )
            continue
        source_path = (evidence.job_dir / str(artifact_key)).resolve()
        try:
            source_path.relative_to(evidence.job_dir.resolve())
        except ValueError:
            checks.append(
                VideoCheck(
                    "video.source_figure",
                    "fail",
                    "error",
                    f"Source figure {figure_id} path escapes the job root.",
                    {"scene_id": scene.scene_id},
                )
            )
            continue
        if not source_path.is_file():
            checks.append(
                VideoCheck(
                    "video.source_figure",
                    "fail",
                    "error",
                    f"Source figure {figure_id} asset is missing.",
                    {"scene_id": scene.scene_id},
                )
            )
            continue
        rect = record.get("image_rect")
        try:
            left, top, right, bottom = (float(item) for item in rect)
        except Exception:
            continue
        width, height = frame.size
        crop_box = (
            max(0, int(left * width)),
            max(0, int(top * height)),
            min(width, int(right * width)),
            min(height, int(bottom * height)),
        )
        if crop_box[2] <= crop_box[0] or crop_box[3] <= crop_box[1]:
            checks.append(
                VideoCheck(
                    "video.source_figure",
                    "fail",
                    "error",
                    f"Source figure {figure_id} has an empty render rectangle.",
                    {"scene_id": scene.scene_id, "image_rect": rect},
                )
            )
            continue
        try:
            with Image.open(source_path) as source:
                source_rgb = source.convert("RGB").resize(
                    (crop_box[2] - crop_box[0], crop_box[3] - crop_box[1]),
                    Image.LANCZOS,
                )
            crop = frame.crop(crop_box).convert("RGB")
            difference = ImageChops.difference(crop, source_rgb)
            mean_difference = float(ImageStat.Stat(difference.convert("L")).mean[0])
        except Exception as exc:
            checks.append(
                VideoCheck(
                    "video.source_figure",
                    "needs_review",
                    "warning",
                    f"Could not compare source figure {figure_id}: {exc}",
                    {"scene_id": scene.scene_id},
                )
            )
            continue
        status = "pass" if mean_difference <= 55 else "fail"
        checks.append(
            VideoCheck(
                "video.source_figure",
                status,
                "error" if status == "fail" else "info",
                (
                    f"Source figure {figure_id} appears in the final frame."
                    if status == "pass"
                    else f"Source figure {figure_id} region does not match the source image."
                ),
                {
                    "scene_id": scene.scene_id,
                    "mean_absolute_difference": round(mean_difference, 3),
                    "image_rect": rect,
                },
            )
        )
    return checks


def evaluate_final_video(
    evidence: BenchmarkEvidence,
    *,
    media_tools: FFmpegTools | None = None,
    output_dir: Path | str | None = None,
) -> VideoEvaluation:
    checks: list[VideoCheck] = []
    frames: list[str] = []
    metrics: dict[str, Any] = {}
    path = evidence.final_video
    if evidence.job_dir is None:
        return VideoEvaluation(
            checks=(
                VideoCheck(
                    "video.integrity",
                    "not_applicable",
                    "info",
                    "No media job directory was supplied.",
                ),
            )
        )
    if path is None or not path.is_file() or path.stat().st_size <= 0:
        return VideoEvaluation(
            checks=(
                VideoCheck(
                    "video.integrity",
                    "fail",
                    "critical",
                    "Final MP4 is missing or empty.",
                    {"job_dir": str(evidence.job_dir)},
                ),
            )
        )
    tools = media_tools or FFmpegTools()
    try:
        info = tools.probe(path)
    except MediaProbeError as exc:
        return VideoEvaluation(
            checks=(
                VideoCheck(
                    "video.integrity",
                    "fail",
                    "critical",
                    "Final MP4 cannot be probed or decoded.",
                    {"error": exc.message},
                ),
            ),
            media_path=str(path),
        )
    metrics.update(
        {
            "duration_seconds": info.duration_seconds,
            "video_codec": info.video.codec_name if info.video else None,
            "audio_codec": info.audio.codec_name if info.audio else None,
            "width": info.video.width if info.video else None,
            "height": info.video.height if info.video else None,
            "fps": info.video.fps if info.video else None,
            "video_streams": info.video_streams,
            "audio_streams": info.audio_streams,
        }
    )
    checks.append(
        VideoCheck(
            "video.video_stream",
            "pass" if info.video_streams > 0 else "fail",
            "error" if info.video_streams == 0 else "info",
            "Video stream is present." if info.video_streams else "Video stream is missing.",
        )
    )
    checks.append(
        VideoCheck(
            "video.audio_stream",
            "pass" if info.audio_streams > 0 else "fail",
            "error" if info.audio_streams == 0 else "info",
            "Audio stream is present." if info.audio_streams else "Audio stream is missing.",
        )
    )
    assembly = evidence.assembly or {}
    actual_duration = float(assembly.get("duration_seconds") or info.duration_seconds)
    tolerance = float(
        (assembly.get("options") or {}).get("duration_tolerance_seconds") or 1.5
    )
    delta = abs(info.duration_seconds - actual_duration)
    checks.append(
        VideoCheck(
            "video.duration",
            "pass" if delta <= tolerance else "fail",
            "error" if delta > tolerance else "info",
            f"Measured duration differs from assembly manifest by {delta:.3f}s.",
            {"measured": info.duration_seconds, "manifest": actual_duration},
        )
    )
    verification = assembly.get("verification") or {}
    if verification.get("audio_not_silent") is False:
        checks.append(
            VideoCheck(
                "video.audio_silence",
                "fail",
                "critical",
                "Assembly verification reports silent audio.",
            )
        )
    elif verification.get("audio_not_silent") is True:
        checks.append(
            VideoCheck(
                "video.audio_silence",
                "pass",
                "info",
                "Assembly verification reports non-silent audio.",
            )
        )
    else:
        checks.append(
            VideoCheck(
                "video.audio_silence",
                "needs_review",
                "warning",
                "Audio non-silence could not be verified from the assembly manifest.",
            )
        )
    try:
        black = tools.detect_black(path)
        ratio = black.total_black_seconds / max(info.duration_seconds, 1e-6)
        metrics["black_ratio"] = ratio
        checks.append(
            VideoCheck(
                "video.black_frames",
                "fail" if ratio > 0.35 else "warning" if ratio > 0.15 else "pass",
                "error" if ratio > 0.35 else "warning" if ratio > 0.15 else "info",
                f"Black-frame coverage is {ratio:.1%}.",
                {"black_seconds": black.total_black_seconds, "ratio": ratio},
            )
        )
    except MediaProbeError as exc:
        checks.append(
            VideoCheck(
                "video.black_frames",
                "needs_review",
                "warning",
                "Black-frame detection failed.",
                {"error": exc.message},
            )
        )

    scene_entries = _scene_entries(evidence)
    if not assembly.get("scene_order"):
        checks.append(
            VideoCheck(
                "video.scene_order",
                "needs_review",
                "warning",
                "Assembly manifest has no scene order to compare.",
            )
        )
    else:
        expected_order = [scene.scene_id for scene in evidence.scenes]
        observed_order = list(assembly.get("scene_order") or [])
        checks.append(
            VideoCheck(
                "video.scene_order",
                "pass" if observed_order == expected_order else "fail",
                "error" if observed_order != expected_order else "info",
                "Final scene order matches the runtime scene set."
                if observed_order == expected_order
                else "Final scene order differs from the runtime scene set.",
                {"expected": expected_order, "observed": observed_order},
            )
        )
    intro_duration = 0.0
    options = assembly.get("options") or {}
    if assembly.get("intro_included"):
        intro_duration = float(options.get("intro_duration_seconds") or 0.0)
    cursor = intro_duration
    frame_root = (
        Path(output_dir)
        if output_dir is not None
        else (evidence.job_dir / "quality" / "evaluation")
    )
    frame_root.mkdir(parents=True, exist_ok=True)
    sampled_scenes = 0
    for entry in scene_entries:
        scene_id = str(entry.get("scene_id") or "")
        duration = float(entry.get("duration_seconds") or 0.0)
        if duration <= 0:
            continue
        scene = evidence.scene_by_id(scene_id)
        if scene is None:
            continue
        sampled_scenes += 1
        manifest, _manifest_path = _scene_manifest(evidence, scene_id)
        for label, fraction in (("start", 0.1), ("mid", 0.5), ("end", 0.88)):
            timestamp = min(
                max(0.0, cursor + duration * fraction),
                max(0.0, info.duration_seconds - 0.05),
            )
            frame_path = frame_root / f"{scene_id}-{label}.png"
            try:
                tools.extract_frame(path, timestamp, frame_path)
                with Image.open(frame_path) as image:
                    rgb = image.convert("RGB")
                    stddev = _frame_stddev(rgb)
                    edge = _edge_ink_ratio(rgb)
                frames.append(str(frame_path))
                if stddev < 3.0:
                    checks.append(
                        VideoCheck(
                            "video.blank_frame",
                            "fail",
                            "error",
                            f"Scene {scene_id} {label} frame is blank.",
                            {"timestamp": timestamp, "stddev": stddev},
                        )
                    )
                elif stddev < 6.0:
                    checks.append(
                        VideoCheck(
                            "video.blank_frame",
                            "warning",
                            "warning",
                            f"Scene {scene_id} {label} frame is nearly blank.",
                            {"timestamp": timestamp, "stddev": stddev},
                        )
                    )
                else:
                    checks.append(
                        VideoCheck(
                            "video.blank_frame",
                            "pass",
                            "info",
                            f"Scene {scene_id} {label} frame has visible content.",
                            {"timestamp": timestamp, "stddev": stddev},
                        )
                    )
                if edge > 0.16:
                    checks.append(
                        VideoCheck(
                            "video.edge_clipping",
                            "warning",
                            "warning",
                            f"Scene {scene_id} {label} frame has ink near the frame edge.",
                            {"timestamp": timestamp, "edge_ink_ratio": edge},
                        )
                    )
                else:
                    checks.append(
                        VideoCheck(
                            "video.edge_clipping",
                            "pass",
                            "info",
                            f"Scene {scene_id} {label} frame respects the edge margin.",
                            {"timestamp": timestamp, "edge_ink_ratio": edge},
                        )
                    )
                if label == "mid" and scene.source_figures:
                    with Image.open(frame_path) as full_frame:
                        checks.extend(
                            _compare_source_figure(
                                full_frame.convert("RGB"),
                                evidence,
                                scene,
                                manifest,
                            )
                        )
            except (MediaProbeError, OSError, ValueError) as exc:
                checks.append(
                    VideoCheck(
                        "video.frame_extraction",
                        "fail",
                        "error",
                        f"Could not extract scene {scene_id} {label} frame: {exc}",
                        {"timestamp": timestamp},
                    )
                )
        cursor += duration
    metrics["scenes_sampled"] = sampled_scenes
    metrics["frames_extracted"] = len(frames)
    return VideoEvaluation(
        checks=tuple(checks),
        frames=tuple(frames),
        metrics=metrics,
        media_path=str(path),
    )


__all__ = [
    "VideoCheck",
    "VideoEvaluation",
    "evaluate_final_video",
]
