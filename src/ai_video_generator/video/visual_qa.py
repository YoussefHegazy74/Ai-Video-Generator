"""Post-render visual quality assurance for generated lessons.

The gate extracts representative frames from the final MP4, measures scene
activity and progressive change, scans user-visible data for forbidden scene
counters, and checks audio/timeline consistency. It cannot replace human visual
review of typography, overlap, or semantic relevance; those remain explicitly
marked as manual-review items in the report.
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from ..prompts import (
    MAX_CONTENT_REGIONS,
    MAX_OPAQUE_LABEL_BACKGROUND,
    MAX_PAGE_ACTIONS,
    MAX_SEGMENT_ACTIONS,
    MAX_VISIBLE_LABELS,
    MIN_PANEL_BODY_FONT_SIZE,
    MIN_SHAPE_ACTION_RATIO,
    MIN_TAKEAWAY_FONT_SIZE,
    PREVIEW_MAX_SECONDS,
    PREVIEW_MIN_SECONDS,
    find_counter_patterns,
    policy_version_at_least,
)

_SOURCE_COUNTER_PATTERNS = (
    re.compile(r"\bScene\s+\d+"),
    re.compile(r"\bSCENE-\d+"),
    re.compile(r"\bsceneCount\b"),
    re.compile(r"\b\d+\s*/\s*\d+\s*scenes?\b", re.IGNORECASE),
)


class VisualQAError(RuntimeError):
    """Raised when the rendered video fails the automated quality gate."""


@dataclass(frozen=True, slots=True)
class FrameSample:
    scene_number: int
    phase: str
    time_seconds: float
    path: Path
    brightness: float
    variance: float
    edge_density: float
    width: int
    height: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "scene_number": self.scene_number,
            "phase": self.phase,
            "time_seconds": round(self.time_seconds, 3),
            "path": str(self.path),
            "brightness": round(self.brightness, 3),
            "variance": round(self.variance, 3),
            "edge_density": round(self.edge_density, 5),
            "width": self.width,
            "height": self.height,
        }


def _extract_frame(
    video: Path, time_seconds: float, output: Path, ffmpeg_exe: str
) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [
            ffmpeg_exe,
            "-y",
            "-ss",
            f"{max(0.0, time_seconds):.3f}",
            "-i",
            str(video),
            "-frames:v",
            "1",
            "-update",
            "1",
            str(output),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    if result.returncode != 0 or not output.is_file():
        raise VisualQAError(
            f"Could not extract QA frame at {time_seconds:.2f}s: "
            f"{result.stderr[-500:]}"
        )


def _metrics(path: Path) -> tuple[float, float, float, int, int]:
    image = cv2.imread(str(path))
    if image is None:
        raise VisualQAError(f"Could not read QA frame: {path}")
    height, width = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    brightness = float(gray.mean())
    variance = float(gray.var())
    edges = cv2.Canny(gray, 80, 160)
    edge_density = float((edges > 0).mean())
    return brightness, variance, edge_density, width, height


def _frame_diff(first: Path, second: Path) -> float:
    a = cv2.imread(str(first))
    b = cv2.imread(str(second))
    if a is None or b is None:
        raise VisualQAError("Could not compare QA frames")
    if a.shape != b.shape:
        b = cv2.resize(b, (a.shape[1], a.shape[0]))
    return float(np.abs(a.astype(np.int16) - b.astype(np.int16)).mean() / 255.0)


def _scene_timestamps(props: dict[str, Any]) -> list[dict[str, Any]]:
    fps = int(props["fps"])
    title_seconds = float(props["titleDurationInFrames"]) / fps
    cursor = title_seconds
    scenes: list[dict[str, Any]] = []
    for scene in props["scenes"]:
        duration = float(scene["durationInFrames"]) / fps
        scenes.append(
            {
                "sequence": int(scene["sequence"]),
                "title": scene["title"],
                "start": cursor,
                "duration": duration,
                "end": cursor + duration,
                "scene": scene,
            }
        )
        cursor += duration
    return scenes


def _iter_user_text(props: dict[str, Any]):
    yield str(props.get("lessonTitle") or "")
    yield str(props.get("sourceTitle") or "")
    for scene in props.get("scenes", []):
        yield str(scene.get("title") or "")
        yield str(scene.get("objective") or "")
        for segment in scene.get("audioSegments", []):
            yield str(segment.get("text") or "")
        for action in scene.get("actions", []):
            yield str(action.get("text") or "")
        for item in scene.get("visualItems", []):
            yield str(item.get("description") or "")
            for text in item.get("exactText", []):
                yield str(text)
        for card in scene.get("explanations", []):
            for field in (
                "title",
                "definition",
                "takeaway",
                "relationship",
                "formula",
                "example",
                "whyItMatters",
            ):
                yield str(card.get(field) or "")
            for step in card.get("howItWorks", []):
                yield str(step)
            for term in card.get("keyTerms", []):
                yield str(term)
        for point in scene.get("keyPoints", []):
            yield str(point.get("text") or "")


def _source_counter_hits(project_root: Path) -> list[str]:
    hits: list[str] = []
    source_dir = project_root / "remotion" / "src"
    if not source_dir.is_dir():
        return hits
    for path in sorted(source_dir.glob("*.tsx")) + sorted(source_dir.glob("*.ts")):
        if path.name in {"types.ts"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for pattern in _SOURCE_COUNTER_PATTERNS:
            for match in pattern.finditer(text):
                hits.append(f"{path.name}: {match.group(0)}")
    return hits


def _layout_metrics(scene: dict[str, Any]) -> dict[str, Any]:
    layout = scene.get("layout") or {}
    regions = layout.get("regions") or []
    content = [
        region
        for region in regions
        if isinstance(region, dict) and region.get("kind") != "title"
    ]
    areas = [
        max(0.0, float(region.get("width") or 0.0))
        * max(0.0, float(region.get("height") or 0.0))
        for region in content
    ]
    total_area = sum(areas)
    dominant_index = max(range(len(areas)), key=areas.__getitem__) if areas else None
    dominant = content[dominant_index] if dominant_index is not None else None
    dominant_area = areas[dominant_index] if dominant_index is not None else 0.0
    left = [region for region in content if float(region.get("x") or 0.0) < 0.5]
    right = [region for region in content if float(region.get("x") or 0.0) >= 0.5]
    top = [region for region in content if float(region.get("y") or 0.0) < 0.5]
    bottom = [region for region in content if float(region.get("y") or 0.0) >= 0.5]
    return {
        "content_region_count": len(content),
        "dominant_region_share": round(
            dominant_area / total_area, 4
        ) if total_area else 0.0,
        "dominant_region_width": round(
            float((dominant or {}).get("width") or 0.0), 4
        ),
        "dominant_region_height": round(
            float((dominant or {}).get("height") or 0.0), 4
        ),
        "grid_2x2": (
            len(content) >= 4
            and len(left) >= 2
            and len(right) >= 2
            and len(top) >= 2
            and len(bottom) >= 2
        ),
    }


def _panel_metrics(scene: dict[str, Any]) -> dict[str, Any]:
    explanations = scene.get("explanations") or []
    segment_ids = {
        str(segment.get("segmentId"))
        for segment in scene.get("audioSegments", [])
    }
    covered: set[str] = set()
    overlaps = 0
    incomplete = 0
    for card in explanations:
        card_segments = {
            str(item)
            for item in (
                card.get("segmentIds")
                or card.get("segment_ids")
                or []
            )
        }
        if covered & card_segments:
            overlaps += 1
        covered.update(card_segments)
        steps = card.get("howItWorks") or card.get("how_it_works") or []
        terms = card.get("keyTerms") or card.get("key_terms") or []
        why = card.get("whyItMatters") or card.get("why_it_matters") or ""
        if (
            not str(card.get("definition") or "").strip()
            or len(steps) < 2
            or not terms
            or not str(card.get("takeaway") or "").strip()
            or not str(why).strip()
        ):
            incomplete += 1
    return {
        "card_count": len(explanations),
        "covered_segment_count": len(covered),
        "missing_segment_ids": sorted(segment_ids - covered),
        "overlap_count": overlaps,
        "incomplete_card_count": incomplete,
        "covers_all_segments": bool(segment_ids) and not (segment_ids - covered),
    }


def _diagram_metrics(scene: dict[str, Any]) -> dict[str, Any]:
    actions = scene.get("actions") or []
    shape_actions = [
        action
        for action in actions
        if str(action.get("actionType", "")).startswith("draw_")
    ]
    shape_types = sorted(
        {str(action.get("actionType")) for action in shape_actions}
    )
    rich_types = {
        "draw_curve",
        "draw_axis",
        "draw_grid",
        "draw_polygon",
        "draw_dot",
    }
    per_segment: dict[str, int] = {}
    for action in actions:
        segment_id = str(action.get("segmentId"))
        per_segment[segment_id] = per_segment.get(segment_id, 0) + 1
    return {
        "action_count": len(actions),
        "shape_action_count": len(shape_actions),
        "shape_ratio": round(
            len(shape_actions) / len(actions), 4
        ) if actions else 0.0,
        "shape_types": shape_types,
        "rich_primitive_count": len(
            [action for action in shape_actions if action.get("actionType") in rich_types]
        ),
        "anchored_label_count": len(
            [action for action in actions if action.get("actionType") == "write_label"]
        ),
        "strip_label_count": len(
            [action for action in actions if action.get("actionType") == "write_text"]
        ),
        "max_actions_per_segment": max(per_segment.values()) if per_segment else 0,
    }


def _presentation_metrics(props: dict[str, Any]) -> dict[str, Any]:
    annotation_style = props.get("annotationStyle") or {}
    typography = props.get("typography") or {}
    try:
        background_opacity = float(
            annotation_style.get("backgroundOpacity") or 0.0
        )
    except (TypeError, ValueError):
        background_opacity = 1.0
    try:
        takeaway_font = float(typography.get("takeawayFontSize") or 0.0)
    except (TypeError, ValueError):
        takeaway_font = 0.0
    try:
        body_font = float(typography.get("panelBodyMinFontSize") or 0.0)
    except (TypeError, ValueError):
        body_font = 0.0
    try:
        max_labels = int(annotation_style.get("maxVisibleLabels") or 0)
    except (TypeError, ValueError):
        max_labels = 0
    return {
        "generation_mode": str(props.get("generationMode") or "full"),
        "background_opacity": round(background_opacity, 3),
        "takeaway_font_size": round(takeaway_font, 2),
        "panel_body_min_font_size": round(body_font, 2),
        "max_visible_labels": max_labels,
        "shape_avoidance": bool(annotation_style.get("shapeAvoidance")),
        "leader_lines": bool(annotation_style.get("leaderLines")),
    }


def _label_metrics(scene: dict[str, Any]) -> dict[str, Any]:
    labels = [
        action
        for action in scene.get("actions", [])
        if str(action.get("actionType")) == "write_label"
    ]
    edge_anchors = []
    for action in labels:
        points = action.get("points") or []
        if not points:
            continue
        point = points[0]
        x = float(point.get("x") or 0.0)
        y = float(point.get("y") or 0.0)
        if x < 0.03 or x > 0.97 or y < 0.03 or y > 0.97:
            edge_anchors.append(action.get("actionId"))
    return {
        "anchored_label_count": len(labels),
        "edge_anchor_count": len(edge_anchors),
        "edge_anchor_action_ids": edge_anchors,
        "density_exceeded": len(labels) > MAX_VISIBLE_LABELS,
    }


def run_visual_qa(
    *,
    video: Path,
    props: dict[str, Any],
    validation: dict[str, Any],
    ffmpeg_exe: str,
    output_dir: Path,
    project_root: Path,
) -> dict[str, Any]:
    if not video.is_file():
        raise VisualQAError(f"Video does not exist: {video}")
    if not ffmpeg_exe:
        raise VisualQAError("FFmpeg is not available for visual QA")
    qa_dir = output_dir / "qa"
    frames_dir = qa_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    issues: list[dict[str, Any]] = []
    scenes = _scene_timestamps(props)
    samples: list[FrameSample] = []
    policy_version = str(props.get("generationPolicyVersion") or "2.0.0")
    policy_v3 = policy_version_at_least(policy_version)
    policy_v4 = policy_version_at_least(policy_version, "4.0.0")
    presentation = _presentation_metrics(props)
    if policy_v4:
        if presentation["takeaway_font_size"] < MIN_TAKEAWAY_FONT_SIZE:
            issues.append(
                {
                    "severity": "critical",
                    "code": "takeaway_font_too_small",
                    "message": "Key takeaway font is below the readable "
                    f"threshold ({presentation['takeaway_font_size']} < "
                    f"{MIN_TAKEAWAY_FONT_SIZE})",
                    "time_seconds": None,
                }
            )
        if (
            presentation["panel_body_min_font_size"]
            < MIN_PANEL_BODY_FONT_SIZE
        ):
            issues.append(
                {
                    "severity": "warning",
                    "code": "panel_body_font_too_small",
                    "message": "Panel body text falls below the readability "
                    "threshold",
                    "time_seconds": None,
                }
            )
        if (
            presentation["background_opacity"]
            > MAX_OPAQUE_LABEL_BACKGROUND
        ):
            issues.append(
                {
                    "severity": "warning",
                    "code": "opaque_annotation_background",
                    "message": "Annotation background opacity exceeds the "
                    "policy limit",
                    "time_seconds": None,
                }
            )
        if presentation["max_visible_labels"] > MAX_VISIBLE_LABELS:
            issues.append(
                {
                    "severity": "warning",
                    "code": "annotation_density",
                    "message": "Visible-label budget exceeds the policy limit",
                    "time_seconds": None,
                }
            )
        if presentation["generation_mode"] == "preview":
            preview_duration = float(
                validation.get("duration_seconds") or 0.0
            )
            if not (
                PREVIEW_MIN_SECONDS
                <= preview_duration
                <= PREVIEW_MAX_SECONDS
            ):
                issues.append(
                    {
                        "severity": "critical",
                        "code": "preview_duration_out_of_range",
                        "message": "Preview duration "
                        f"{preview_duration:.2f}s is outside "
                        f"{PREVIEW_MIN_SECONDS:.0f}-{PREVIEW_MAX_SECONDS:.0f}s",
                        "time_seconds": None,
                    }
                )
            if len(scenes) != 1:
                issues.append(
                    {
                        "severity": "warning",
                        "code": "preview_scope",
                        "message": "Preview should contain one representative "
                        f"scene, found {len(scenes)}",
                        "time_seconds": None,
                    }
                )

    def sample(scene_number: int, phase: str, time_s: float) -> FrameSample:
        path = frames_dir / f"scene_{scene_number:02d}_{phase}.jpg"
        _extract_frame(video, time_s, path, ffmpeg_exe)
        brightness, variance, edge_density, width, height = _metrics(path)
        item = FrameSample(
            scene_number=scene_number,
            phase=phase,
            time_seconds=time_s,
            path=path,
            brightness=brightness,
            variance=variance,
            edge_density=edge_density,
            width=width,
            height=height,
        )
        samples.append(item)
        if width != int(props["width"]) or height != int(props["height"]):
            issues.append(
                {
                    "severity": "critical",
                    "code": "frame_resolution",
                    "message": f"Scene {scene_number} {phase} frame is "
                    f"{width}x{height}, expected {props['width']}x{props['height']}",
                    "time_seconds": round(time_s, 3),
                }
            )
        return item

    title_sample = sample(
        0,
        "title",
        min(2.0, max(0.5, float(props["titleDurationInFrames"]) / int(props["fps"]) / 2)),
    )
    if title_sample.variance < 18 or title_sample.edge_density < 0.0005:
        issues.append(
            {
                "severity": "critical",
                "code": "blank_title_frame",
                "message": "Title frame looks empty",
                "time_seconds": round(title_sample.time_seconds, 3),
            }
        )
    scene_reports: list[dict[str, Any]] = []
    for scene in scenes:
        early_t = scene["start"] + scene["duration"] * 0.12
        mid_t = scene["start"] + scene["duration"] * 0.48
        late_t = scene["start"] + scene["duration"] * 0.82
        early = sample(scene["sequence"], "early", early_t)
        mid = sample(scene["sequence"], "mid", mid_t)
        late = sample(scene["sequence"], "late", late_t)
        early_mid = _frame_diff(early.path, mid.path)
        mid_late = _frame_diff(mid.path, late.path)
        early_late = _frame_diff(early.path, late.path)
        scene_data = scene["scene"]
        actions = scene_data.get("actions", [])
        shape_actions = [
            action
            for action in actions
            if str(action.get("actionType", "")).startswith("draw_")
        ]
        segments = scene_data.get("audioSegments", [])
        action_segments = {str(action.get("segmentId")) for action in actions}
        missing_segments = [
            segment.get("segmentId")
            for segment in segments
            if str(segment.get("segmentId")) not in action_segments
        ]
        boundary_count = sum(
            len(segment.get("sentenceBoundaries", [])) for segment in segments
        )
        layout_metrics = _layout_metrics(scene_data)
        panel_metrics = _panel_metrics(scene_data)
        diagram_metrics = _diagram_metrics(scene_data)
        label_metrics = _label_metrics(scene_data)
        if policy_v4 and label_metrics["density_exceeded"]:
            issues.append(
                {
                    "severity": "warning",
                    "code": "annotation_density_scene",
                    "message": f"Scene {scene['sequence']} has "
                    f"{label_metrics['anchored_label_count']} anchored labels; "
                    f"the policy budget is {MAX_VISIBLE_LABELS}",
                    "time_seconds": round(early_t, 3),
                }
            )
        if policy_v4 and label_metrics["edge_anchor_count"]:
            issues.append(
                {
                    "severity": "warning",
                    "code": "label_outside_canvas_risk",
                    "message": f"Scene {scene['sequence']} has labels anchored "
                    "near the canvas edge; verify they stay visible",
                    "time_seconds": round(early_t, 3),
                }
            )
        if policy_v3:
            if layout_metrics["grid_2x2"]:
                issues.append(
                    {
                        "severity": "critical",
                        "code": "multi_concept_layout",
                        "message": f"Scene {scene['sequence']} uses a 2x2 "
                        "independent-card grid instead of one dominant "
                        "illustration",
                        "time_seconds": round(early_t, 3),
                    }
                )
            if (
                layout_metrics["content_region_count"] > MAX_CONTENT_REGIONS
                or layout_metrics["dominant_region_share"] < 0.50
                or layout_metrics["dominant_region_width"] < 0.50
                or layout_metrics["dominant_region_height"] < 0.38
            ):
                issues.append(
                    {
                        "severity": "critical",
                        "code": "weak_dominant_illustration",
                        "message": f"Scene {scene['sequence']} does not have one "
                        "dominant illustration "
                        f"(regions={layout_metrics['content_region_count']}, "
                        f"share={layout_metrics['dominant_region_share']:.0%}, "
                        f"size={layout_metrics['dominant_region_width']:.2f}x"
                        f"{layout_metrics['dominant_region_height']:.2f})",
                        "time_seconds": round(early_t, 3),
                    }
                )
            if panel_metrics["card_count"] == 0:
                issues.append(
                    {
                        "severity": "critical",
                        "code": "panel_missing",
                        "message": f"Scene {scene['sequence']} has no Key Idea "
                        "explanation cards",
                        "time_seconds": round(early_t, 3),
                    }
                )
            elif not panel_metrics["covers_all_segments"]:
                issues.append(
                    {
                        "severity": "critical",
                        "code": "panel_not_synchronized",
                        "message": f"Scene {scene['sequence']} Key Idea panel "
                        "does not cover narration segments: "
                        f"{panel_metrics['missing_segment_ids']}",
                        "time_seconds": round(early_t, 3),
                    }
                )
            if panel_metrics["incomplete_card_count"]:
                issues.append(
                    {
                        "severity": "warning",
                        "code": "panel_incomplete",
                        "message": f"Scene {scene['sequence']} has "
                        f"{panel_metrics['incomplete_card_count']} explanation "
                        "card(s) missing definition, steps, terms, takeaway, or "
                        "why-it-matters text",
                        "time_seconds": round(early_t, 3),
                    }
                )
            if (
                diagram_metrics["action_count"] >= 12
                and (
                    len(diagram_metrics["shape_types"]) < 3
                    or diagram_metrics["rich_primitive_count"] == 0
                )
            ):
                issues.append(
                    {
                        "severity": "warning",
                        "code": "diagram_too_generic",
                        "message": f"Scene {scene['sequence']} has a large but "
                        "generic diagram (types="
                        f"{diagram_metrics['shape_types']}, rich="
                        f"{diagram_metrics['rich_primitive_count']})",
                        "time_seconds": round(early_t, 3),
                    }
                )
            if diagram_metrics["anchored_label_count"] < 2:
                issues.append(
                    {
                        "severity": "warning",
                        "code": "few_anchored_labels",
                        "message": f"Scene {scene['sequence']} has "
                        f"{diagram_metrics['anchored_label_count']} anchored "
                        "component labels; the dominant illustration may be "
                        "unreadable without callouts",
                        "time_seconds": round(early_t, 3),
                    }
                )
            if diagram_metrics["max_actions_per_segment"] > MAX_SEGMENT_ACTIONS:
                issues.append(
                    {
                        "severity": "warning",
                        "code": "segment_action_overload",
                        "message": f"Scene {scene['sequence']} has "
                        f"{diagram_metrics['max_actions_per_segment']} actions in "
                        "one narration segment",
                        "time_seconds": round(early_t, 3),
                    }
                )
            if diagram_metrics["shape_ratio"] < MIN_SHAPE_ACTION_RATIO:
                issues.append(
                    {
                        "severity": "warning",
                        "code": "low_drawing_ratio",
                        "message": f"Scene {scene['sequence']} has only "
                        f"{diagram_metrics['shape_ratio']:.0%} drawing actions",
                        "time_seconds": round(early_t, 3),
                    }
                )
            if not str(scene_data.get("mainConcept") or "").strip():
                issues.append(
                    {
                        "severity": "warning",
                        "code": "missing_main_concept",
                        "message": f"Scene {scene['sequence']} has no explicit "
                        "main concept metadata",
                        "time_seconds": round(early_t, 3),
                    }
                )
        blank_samples = [
            sample_item.phase
            for sample_item in (early, mid, late)
            if sample_item.variance < 18 or sample_item.edge_density < 0.0005
        ]
        if len(blank_samples) == 3:
            issues.append(
                {
                    "severity": "critical",
                    "code": "blank_or_inactive_scene",
                    "message": f"Scene {scene['sequence']} has no visual content "
                    "in any sampled frame",
                    "time_seconds": round(early_t, 3),
                }
            )
        elif blank_samples:
            issues.append(
                {
                    "severity": "warning",
                    "code": "inactive_scene_sample",
                    "message": f"Scene {scene['sequence']} has an inactive "
                    f"early/mid/late sample: {blank_samples}",
                    "time_seconds": round(early_t, 3),
                }
            )
        progressive = max(early_mid, mid_late, early_late)
        if progressive < 0.0015:
            issues.append(
                {
                    "severity": "critical",
                    "code": "no_progressive_drawing",
                    "message": f"Scene {scene['sequence']} shows almost no visual "
                    f"change between samples (diff={progressive:.5f})",
                    "time_seconds": round(early_t, 3),
                }
            )
        if not shape_actions:
            issues.append(
                {
                    "severity": "warning",
                    "code": "no_shape_drawing",
                    "message": f"Scene {scene['sequence']} has no shape/relationship "
                    "drawing actions",
                    "time_seconds": round(early_t, 3),
                }
            )
        if missing_segments:
            issues.append(
                {
                    "severity": "critical",
                    "code": "segment_without_visual",
                    "message": f"Scene {scene['sequence']} has narration segments "
                    f"without drawing actions: {missing_segments}",
                    "time_seconds": round(early_t, 3),
                }
            )
        scene_reports.append(
            {
                "sequence": scene["sequence"],
                "title": scene["title"],
                "start_seconds": round(scene["start"], 3),
                "duration_seconds": round(scene["duration"], 3),
                "frame_diff_early_mid": round(early_mid, 6),
                "frame_diff_mid_late": round(mid_late, 6),
                "frame_diff_early_late": round(early_late, 6),
                "progressive_change": round(progressive, 6),
                "main_concept": scene_data.get("mainConcept"),
                "action_count": len(actions),
                "shape_action_count": len(shape_actions),
                "segment_count": len(segments),
                "segments_without_actions": missing_segments,
                "sentence_boundary_count": boundary_count,
                "inactive_samples": blank_samples,
                "layout": layout_metrics,
                "panel": panel_metrics,
                "diagram": diagram_metrics,
                "labels": label_metrics,
            }
        )

    sample(
        max(1, len(scenes)),
        "conclusion",
        max(0.0, float(props["totalDurationInFrames"]) / int(props["fps"]) - 1.5),
    )

    counter_hits = []
    for text in _iter_user_text(props):
        for match in find_counter_patterns(text):
            counter_hits.append(match)
    source_hits = _source_counter_hits(project_root)
    if counter_hits or source_hits:
        issues.append(
            {
                "severity": "critical",
                "code": "scene_counter_detected",
                "message": "Forbidden scene counter text detected",
                "matches": sorted(set(counter_hits + source_hits)),
                "time_seconds": None,
            }
        )

    expected_duration = float(props["totalDurationInFrames"]) / int(props["fps"])
    actual_duration = float(validation.get("duration_seconds") or 0)
    if abs(expected_duration - actual_duration) > 1.0:
        issues.append(
            {
                "severity": "critical",
                "code": "duration_mismatch",
                "message": f"Rendered duration {actual_duration:.2f}s does not match "
                f"planned {expected_duration:.2f}s",
                "time_seconds": None,
            }
        )
    if not validation.get("valid"):
        issues.append(
            {
                "severity": "critical",
                "code": "technical_validation_failed",
                "message": "FFmpeg technical validation did not pass",
                "time_seconds": None,
            }
        )

    critical = [item for item in issues if item["severity"] == "critical"]
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "video": str(video),
        "passed": not critical,
        "technical_validation": validation,
        "frames_inspected": [item.to_dict() for item in samples],
        "scenes": scene_reports,
        "checks": {
            "frame_count": len(samples),
            "scene_count": len(scenes),
            "policy_version": str(props.get("generationPolicyVersion") or ""),
            "generation_mode": presentation["generation_mode"],
            "takeaway_font_size": presentation["takeaway_font_size"],
            "panel_body_min_font_size": presentation[
                "panel_body_min_font_size"
            ],
            "annotation_background_opacity": presentation[
                "background_opacity"
            ],
            "max_visible_labels": presentation["max_visible_labels"],
            "preview_duration_ok": (
                presentation["generation_mode"] == "preview"
                and PREVIEW_MIN_SECONDS
                <= float(validation.get("duration_seconds") or 0.0)
                <= PREVIEW_MAX_SECONDS
            ),
            "counter_text_hits": sorted(set(counter_hits)),
            "source_counter_hits": sorted(set(source_hits)),
            "duration_expected": round(expected_duration, 3),
            "duration_actual": round(actual_duration, 3),
            "grid_2x2_scenes": [
                scene_report["sequence"]
                for scene_report in scene_reports
                if scene_report["layout"]["grid_2x2"]
            ],
            "weak_dominant_scenes": [
                scene_report["sequence"]
                for scene_report in scene_reports
                if scene_report["layout"]["dominant_region_share"] < 0.50
            ],
            "panel_complete_scenes": [
                scene_report["sequence"]
                for scene_report in scene_reports
                if scene_report["panel"]["covers_all_segments"]
                and scene_report["panel"]["card_count"] > 0
            ],
            "rich_diagram_scenes": [
                scene_report["sequence"]
                for scene_report in scene_reports
                if scene_report["diagram"]["rich_primitive_count"] > 0
                and len(scene_report["diagram"]["shape_types"]) >= 3
            ],
        },
        "issues": issues,
        "manual_review": {
            "required": True,
            "checked_items": [
                "title and section labels",
                "one main concept per page",
                "dominant illustration detail and relevance",
                "labels covering important drawing components",
                "annotation background transparency and density",
                "text overlap, clipping, and canvas bounds",
                "diagram cropping and label readability",
                "Key takeaway font size and readability",
                "Key Idea panel completeness and usefulness",
                "panel/narration synchronization",
                "scene counter absence",
                "narration/drawing/panel relevance",
                "progressive drawing sequence",
                "transitions",
            ],
            "note": (
                "Automated checks cover frame activity, progressive change, "
                "page-focus geometry, panel coverage, drawing-richness metadata, "
                "counter text, resolution, duration, and audio/timeline "
                "consistency. Whether a diagram is educationally meaningful, "
                "labels are readable, and the panel is genuinely useful still "
                "requires visual inspection of the extracted frames."
            ),
        },
    }
    qa_dir.mkdir(parents=True, exist_ok=True)
    (qa_dir / "visual_qa.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        f"[qa] frames={len(samples)} scenes={len(scenes)} "
        f"critical={len(critical)} warnings="
        f"{len([item for item in issues if item['severity'] == 'warning'])}",
        flush=True,
    )
    if critical:
        raise VisualQAError(
            "Visual QA failed: "
            + "; ".join(item["message"] for item in critical[:4])
        )
    return report


__all__ = ["VisualQAError", "run_visual_qa"]
