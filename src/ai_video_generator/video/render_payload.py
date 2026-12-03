"""Project validated scene packages and real audio timing into Remotion props."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from ..models.lesson_plan import LessonPlan, SceneBrief
from ..models.scene_planning import ScenePlanningResult
from ..models.visual_planning import VisualPlanningResult
from ..prompts import (
    KEY_TAKEAWAY_FONT_SIZE,
    MAX_OPAQUE_LABEL_BACKGROUND,
    MAX_VISIBLE_LABELS,
    MIN_PANEL_BODY_FONT_SIZE,
    MIN_TAKEAWAY_FONT_SIZE,
    PANEL_TITLE_FONT_SIZE,
    PROJECT_POLICY_VERSION,
)
from ..tts.edge_tts_provider import SceneAudio
from .scene_contract import ScenePackage


def _display_text(value: str | None) -> str | None:
    if value is None:
        return None
    return " ".join(value.replace("\ufffd", '"').split())


@dataclass(slots=True)
class SceneArtifact:
    sequence: int
    scene: SceneBrief
    planning_result: ScenePlanningResult
    visual_result: VisualPlanningResult
    package: ScenePackage
    audio: SceneAudio | None = None


_STOPWORDS = {
    "the",
    "a",
    "an",
    "and",
    "or",
    "of",
    "to",
    "in",
    "on",
    "for",
    "with",
    "is",
    "are",
    "as",
    "by",
    "that",
    "this",
    "from",
    "into",
    "it",
    "its",
    "be",
    "can",
    "then",
    "than",
    "each",
    "these",
    "those",
    "we",
    "you",
    "our",
}


def _keywords(text: str) -> set[str]:
    tokens = re.findall(r"[A-Za-z0-9_\u0600-\u06ff]+", text.lower())
    return {
        token
        for token in tokens
        if token not in _STOPWORDS
        and (
            len(token) >= 4
            or bool(re.search(r"[\u0600-\u06ff]", token))
        )
    }


def _boundary_list(segment_audio, segment) -> list[tuple[float, float, str]]:
    boundaries = list(getattr(segment_audio, "sentence_boundaries", ()) or ())
    if not boundaries:
        return [(0.0, float(segment_audio.duration_seconds), segment.text)]
    return [
        (float(boundary.start_seconds), float(boundary.duration_seconds), boundary.text)
        for boundary in boundaries
    ]


def _match_boundary(text: str, boundaries: list[tuple[float, float, str]]) -> int | None:
    words = _keywords(text)
    if not words or not boundaries:
        return None
    best_index: int | None = None
    best_score = 0
    for index, (_, _, boundary_text) in enumerate(boundaries):
        boundary_words = _keywords(boundary_text)
        score = len(words & boundary_words)
        if score > best_score:
            best_score = score
            best_index = index
    return best_index


def _action_payloads(
    package: ScenePackage,
    *,
    fps: int,
    segment_starts: dict[str, int],
    segment_frames: dict[str, int],
    audio_by_id: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, tuple[int, int]]]:
    actions = sorted(package.whiteboard.drawing.actions, key=lambda item: item.order)
    handwriting_by_action = {
        cue.action_id: cue.mode.value for cue in package.whiteboard.handwriting.cues
    }
    segment_by_id = {segment.segment_id: segment for segment in package.script.segments}
    payloads: list[dict[str, Any]] = []
    action_timing: dict[str, tuple[int, int]] = {}

    actions_by_segment: dict[str, list[Any]] = {}
    for action in actions:
        actions_by_segment.setdefault(action.segment_id, []).append(action)

    for segment_id, segment_actions in actions_by_segment.items():
        seg_start = segment_starts.get(segment_id, 0)
        seg_frames = segment_frames.get(segment_id, max(1, fps * 3))
        segment = segment_by_id.get(segment_id)
        segment_audio = audio_by_id.get(segment_id)
        if segment is None or segment_audio is None:
            continue
        boundaries = _boundary_list(segment_audio, segment)
        boundary_frames = []
        for start_seconds, duration_seconds, text in boundaries:
            b_start = max(0, round(start_seconds * fps))
            b_frames = max(1, round(duration_seconds * fps))
            boundary_frames.append((b_start, b_frames, text))

        # Assign actions to the sentence that mentions their label, using the
        # measured Edge TTS sentence boundaries. Shape-only actions inherit the
        # sentence of the nearest text action, with a short lead so the drawing
        # begins just before its label appears.
        assigned: dict[str, int] = {}
        previous_boundary: int | None = None
        for index, action in enumerate(segment_actions):
            matched = _match_boundary(action.text or "", boundaries)
            if matched is None:
                if action.text:
                    matched = min(
                        len(boundaries) - 1,
                        round(index * max(0, len(boundaries) - 1) / max(1, len(segment_actions) - 1)),
                    )
                elif previous_boundary is not None:
                    matched = previous_boundary
                else:
                    next_text = next(
                        (
                            candidate
                            for candidate in segment_actions[index + 1 :]
                            if candidate.text
                        ),
                        None,
                    )
                    if next_text is not None:
                        matched = _match_boundary(next_text.text or "", boundaries)
                    if matched is None:
                        matched = 0
            assigned[action.action_id] = matched
            previous_boundary = matched

        boundary_groups: dict[int, list[Any]] = {}
        for action in segment_actions:
            boundary_groups.setdefault(assigned[action.action_id], []).append(action)

        desired_starts: dict[str, int] = {}
        for boundary_index, group in boundary_groups.items():
            b_start, b_frames, _ = boundary_frames[boundary_index]
            group = sorted(group, key=lambda item: item.order)
            shape_index = 0
            text_index = 0
            for action in group:
                text = action.text or ""
                is_shape = action.action_type.value.startswith("draw_")
                desired = max(round(0.8 * fps), round(len(text) * 0.32 * fps / 10))
                desired = min(desired, round(2.2 * fps))
                if is_shape:
                    # Draw shapes just before/with the sentence that explains
                    # them, in action order, rather than spreading a label to the
                    # end of the sentence.
                    start = b_start - round(0.8 * fps) + shape_index * round(0.28 * fps)
                    shape_index += 1
                else:
                    start = b_start + round(0.15 * fps) + text_index * round(0.32 * fps)
                    text_index += 1
                start = max(0, min(start, max(0, seg_frames - 6)))
                available = max(6, seg_frames - start - round(0.1 * fps))
                duration = max(6, min(desired, available))
                desired_starts[action.action_id] = start
                action_timing[action.action_id] = (duration, boundary_index)

        # Preserve requested drawing order even when sentence matching assigns
        # two actions to nearly the same time.
        last_start = 0
        for action in sorted(segment_actions, key=lambda item: item.order):
            duration, boundary_index = action_timing[action.action_id]
            start = max(desired_starts[action.action_id], last_start)
            start = min(start, max(0, seg_frames - 6))
            available = max(6, seg_frames - start - round(0.1 * fps))
            duration = max(6, min(duration, available))
            last_start = start + min(round(0.2 * fps), max(0, available - 1))
            action_timing[action.action_id] = (seg_start + start, duration)
            payloads.append(
                {
                    "actionId": action.action_id,
                    "actionType": action.action_type.value,
                    "segmentId": action.segment_id,
                    "regionId": action.region_id,
                    "order": action.order,
                    "text": _display_text(action.text),
                    "points": [
                        {"x": point.x, "y": point.y} for point in action.points
                    ],
                    "handwritingMode": handwriting_by_action.get(action.action_id),
                    "strokeWidth": action.stroke_width,
                    "rows": action.rows,
                    "columns": action.columns,
                    "semanticRole": (
                        action.semantic_role.value
                        if action.semantic_role is not None
                        else None
                    ),
                    "revealStartFrame": seg_start + start,
                    "revealDurationInFrames": duration,
                    "syncBoundaryIndex": boundary_index,
                }
            )
    return payloads, action_timing


def _highlight_payloads(
    package: ScenePackage,
    *,
    fps: int,
    segment_starts: dict[str, int],
    action_timing: dict[str, tuple[int, int]],
    scene_frames: int,
) -> list[dict[str, Any]]:
    highlights: list[dict[str, Any]] = []
    for cue in package.whiteboard.highlights.cues:
        target = action_timing.get(cue.target_action_id)
        if target is None:
            continue
        target_start, target_duration = target
        seg_start = segment_starts.get(cue.segment_id, target_start)
        start = max(seg_start, target_start + target_duration)
        start = min(start, max(0, scene_frames - 8))
        duration = min(round(2.6 * fps), max(8, scene_frames - start - 4))
        highlights.append(
            {
                "highlightId": cue.highlight_id,
                "targetActionId": cue.target_action_id,
                "segmentId": cue.segment_id,
                "style": cue.style.value,
                "startFrame": start,
                "durationInFrames": duration,
            }
        )
    return highlights


def build_render_props(
    *,
    lesson_plan: LessonPlan,
    artifacts: list[SceneArtifact],
    width: int,
    height: int,
    fps: int,
    language: str,
    source_title: str | None = None,
    title_seconds: float = 4.0,
    segment_gap_seconds: float = 0.18,
    scene_tail_seconds: float = 0.8,
    generation_mode: str = "full",
) -> dict[str, Any]:
    if not artifacts:
        raise ValueError("At least one scene artifact is required")
    gap_frames = max(0, round(segment_gap_seconds * fps))
    tail_frames = max(1, round(scene_tail_seconds * fps))
    scenes: list[dict[str, Any]] = []

    for artifact in artifacts:
        package = artifact.package
        audio = artifact.audio
        if audio is None:
            raise ValueError(f"scene {package.scene_id} has no audio timing")
        audio_by_id = {segment.segment_id: segment for segment in audio.segments}
        if set(audio_by_id) != {segment.segment_id for segment in package.script.segments}:
            raise ValueError(
                f"scene {package.scene_id} audio segments do not match script segments"
            )

        cursor = 0
        segment_starts: dict[str, int] = {}
        segment_frames: dict[str, int] = {}
        audio_segments: list[dict[str, Any]] = []
        for index, segment in enumerate(package.script.segments):
            segment_audio = audio_by_id[segment.segment_id]
            duration_frames = max(1, round(segment_audio.duration_seconds * fps))
            segment_starts[segment.segment_id] = cursor
            segment_frames[segment.segment_id] = duration_frames
            audio_segments.append(
                {
                    "segmentId": segment.segment_id,
                    "src": segment_audio.relative_path,
                    "startFrame": cursor,
                    "durationInFrames": duration_frames,
                    "durationSeconds": round(segment_audio.duration_seconds, 4),
                    "text": _display_text(segment.text),
                    "keyPointIds": list(segment.key_point_ids),
                    "sentenceBoundaries": [
                        boundary.to_dict()
                        for boundary in segment_audio.sentence_boundaries
                    ],
                }
            )
            cursor += duration_frames
            if index < len(package.script.segments) - 1:
                cursor += gap_frames
        scene_frames = cursor + tail_frames

        actions, action_timing = _action_payloads(
            package,
            fps=fps,
            segment_starts=segment_starts,
            segment_frames=segment_frames,
            audio_by_id=audio_by_id,
        )
        highlights = _highlight_payloads(
            package,
            fps=fps,
            segment_starts=segment_starts,
            action_timing=action_timing,
            scene_frames=scene_frames,
        )
        visual_items = [
            {
                "visualId": item.visual_id,
                "purpose": item.purpose.value,
                "kind": item.kind.value,
                "description": item.description,
                "exactText": list(item.exact_text),
                "accessibilityNotes": list(item.accessibility_notes),
            }
            for item in package.visual.items
        ]
        explanations = [
            {
                "explanationId": card.explanation_id,
                "segmentIds": list(card.segment_ids),
                "title": _display_text(card.title),
                "definition": _display_text(card.definition),
                "howItWorks": [
                    _display_text(step) for step in card.how_it_works
                ],
                "keyTerms": [
                    _display_text(term) for term in card.key_terms
                ],
                "relationship": _display_text(card.relationship),
                "formula": _display_text(card.formula),
                "example": _display_text(card.example),
                "takeaway": _display_text(card.takeaway),
                "whyItMatters": _display_text(card.why_it_matters),
            }
            for card in package.visual.explanations
        ]

        scenes.append(
            {
                "sceneId": package.scene_id,
                "sequence": artifact.sequence,
                "title": artifact.scene.title,
                "objective": artifact.scene.objective,
                "durationInFrames": scene_frames,
                "audioSegments": audio_segments,
                "actions": actions,
                "highlights": highlights,
                "visualItems": visual_items,
                "explanations": explanations,
                "mainConcept": _display_text(
                    getattr(artifact.scene, "main_concept", None)
                ),
                "visualFocus": _display_text(
                    getattr(artifact.scene, "visual_focus", None)
                ),
                "keyPoints": [
                    {
                        "keyPointId": point.key_point_id,
                        "text": _display_text(point.text),
                        "importance": point.importance.value,
                        "sourceIds": list(point.source_ids),
                    }
                    for point in package.script.key_points
                ],
                "layout": package.whiteboard.layout.to_dict(),
                "continuity": package.whiteboard.continuity.to_dict(),
                "presentationNotes": list(package.whiteboard.presentation_notes),
            }
        )

    title_frames = max(1, round(title_seconds * fps))
    total_frames = title_frames + sum(scene["durationInFrames"] for scene in scenes)
    return {
        "lessonId": lesson_plan.lesson_id,
        "lessonTitle": lesson_plan.title,
        "sourceTitle": source_title or lesson_plan.title,
        "language": language,
        "generationMode": generation_mode,
        "generationPolicyVersion": PROJECT_POLICY_VERSION,
        "annotationStyle": {
            "backgroundOpacity": 0.0,
            "maxOpaqueBackground": MAX_OPAQUE_LABEL_BACKGROUND,
            "maxVisibleLabels": MAX_VISIBLE_LABELS,
            "leaderLines": True,
            "shapeAvoidance": True,
        },
        "typography": {
            "panelTitleFontSize": PANEL_TITLE_FONT_SIZE,
            "takeawayFontSize": KEY_TAKEAWAY_FONT_SIZE,
            "minTakeawayFontSize": MIN_TAKEAWAY_FONT_SIZE,
            "panelBodyMinFontSize": MIN_PANEL_BODY_FONT_SIZE,
        },
        "syncMode": "sentence_boundary",
        "width": width,
        "height": height,
        "fps": fps,
        "titleDurationInFrames": title_frames,
        "totalDurationInFrames": total_frames,
        "durationSeconds": round(total_frames / fps, 3),
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "scenes": scenes,
    }


__all__ = ["SceneArtifact", "build_render_props"]
