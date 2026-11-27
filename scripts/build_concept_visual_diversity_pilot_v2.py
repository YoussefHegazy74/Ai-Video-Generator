#!/usr/bin/env python
"""Build the v2 English and Egyptian Arabic teaching-pace pilots.

The v2 pilot keeps the concept-specific geometry from v1 but changes the
editorial unit: each concept is taught in three spoken beats, the diagram is
built across those beats, and the completed diagram is held while the takeaway
is spoken. Audio is cut from the approved narration by
``generate_concept_pilot_v2_audio_approved.py``; no TTS is called.

No production video, v1 pilot, approved narration, or prior report is touched.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import wave
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "src"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from ai_video_generator.integrations.audiovisual_generation_provider import (  # noqa: E402
    GenerationRequest,
)
from ai_video_generator.integrations.deterministic_whiteboard_provider import (  # noqa: E402
    DeterministicWhiteboardProvider,
)
from ai_video_generator.integrations.pre_recorded_narrator import (  # noqa: E402
    PreRecordedNarrator,
)
from ai_video_generator.integrations.visual_storytelling import (  # noqa: E402
    _Builder,
    _panel_fill,
    _professional_composition,
    _terms,
    _text_action,
)
from ai_video_generator.video.concept_registry import concept_by_id  # noqa: E402
from ai_video_generator.video.lesson_continuity import (  # noqa: E402
    FINAL_HOLD_SECONDS,
    TRANSITION_PAUSE_SECONDS,
    continuity_hold_seconds,
)
from ai_video_generator.video.generation_contract import (  # noqa: E402
    DrawingActionSpec,
    DrawingRegion,
    SceneSpec,
    VisualSpec,
)
from ai_video_generator.video.media_probe import FFmpegTools  # noqa: E402
from ai_video_generator.video.professional_quality import (  # noqa: E402
    evaluate_professional_scenes,
)
from ai_video_generator.video.visual_coverage import analyze_video_frames  # noqa: E402
from ai_video_generator.video.visual_diversity import (  # noqa: E402
    evaluate_visual_diversity,
)
from ai_video_generator.video.visual_pacing import (  # noqa: E402
    evaluate_visual_pacing,
)
from scripts.concept_pilot_v2_plan import (  # noqa: E402
    CONCEPTS,
    ConceptLesson,
    focus_for,
)

WIDTH = 960
HEIGHT = 540
FPS = 15
OUTPUT = ROOT / "artifacts/concept_visual_diversity_pilot_v2"

_TITLE = DrawingRegion(
    region_id="v2-title", kind="content", x=0.045, y=0.235, width=0.405, height=0.150
)
_PHASE1 = DrawingRegion(
    region_id="v2-phase1", kind="content", x=0.045, y=0.398, width=0.405, height=0.080
)
_PHASE2 = DrawingRegion(
    region_id="v2-phase2", kind="content", x=0.045, y=0.480, width=0.405, height=0.080
)
_PHASE3 = DrawingRegion(
    region_id="v2-phase3", kind="content", x=0.045, y=0.562, width=0.405, height=0.080
)
_TAKE = DrawingRegion(
    region_id="v2-take-body", kind="content", x=0.045, y=0.655, width=0.405, height=0.135
)


CONCEPT_FOCUS: dict[str, dict[str, str]] = {
    "dataset": {
        "en": "Each example is a sample",
        "ar-EG": "كل مثال اسمه Sample",
    },
    "data_collection": {
        "en": "Collect data that match the real use case",
        "ar-EG": "اجمع Data تمثل الاستخدام الحقيقي",
    },
    "data_preprocessing": {
        "en": "Data quality and bias deserve as much attention",
        "ar-EG": "القيم الناقصة والـ Outliers",
    },
    "leakage": {
        "en": "information from the test set or the future",
        "ar-EG": "معلومات من الـ Test أو من المستقبل",
    },
    "linear_regression": {
        "en": "We fit a simple linear regression",
        # Keep the mixed-script phrase starting with the Latin term. The spoken
        # "بنfit" prefix splits across bidi boundaries and reads as "بن" + "fit"
        # at opposite ends of the headline.
        "ar-EG": "Linear Regression بسيط",
    },
    "classification": {
        "en": "Classification predicts a category",
        "ar-EG": "الخط مش هيمشي على كل نقطة",
    },
    "neural_network": {
        "en": "A forward pass carries the input",
        "ar-EG": "الـ Forward Pass بيمرر الـ Input",
    },
    "training": {
        "en": "Start with random weights",
        "ar-EG": "ابدأ بـ Weights عشوائية",
    },
    "gradient_descent": {
        "en": "Gradient descent computes the slope",
        "ar-EG": "الـ Gradient Descent بيحسب ميل الـ Loss",
    },
    "overfitting": {
        "en": "Overfitting means learning details",
        "ar-EG": "الـ Overfitting معناه",
    },
    "precision_recall": {
        "en": "Precision is fifteen divided by twenty",
        "ar-EG": "الـ Precision = 15 ÷ 20",
    },
    "calibration": {
        "en": "predicted probabilities match observed frequencies",
        "ar-EG": "الـ Calibration سؤال مختلف عن الـ Ranking",
    },
    "clustering": {
        "en": "Clustering groups samples that are similar",
        "ar-EG": "الـ Clustering بيجمع Samples متشابهة",
    },
    "deployment": {
        "en": "Deployment adds latency, traffic, privacy",
        "ar-EG": "النشر بيضيف Latency وTraffic",
    },
}

_SENTENCE_RE = re.compile(r"(?<=[.!?؟])\s+|\n+")


@dataclass(slots=True)
class ConceptTimeline:
    lesson: ConceptLesson
    index: int
    start: float
    end: float
    speech_end: float
    sentence_starts: list[float]
    sentence_ends: list[float]
    audio_path: Path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_audio_manifest(language: str, path: Path | str | None = None) -> dict:
    path = Path(path) if path is not None else OUTPUT / "audio_approved_manifest.json"
    if not path.is_file():
        raise SystemExit(
            f"missing {path}; run generate_concept_pilot_v2_audio_approved.py first"
        )
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if language not in manifest.get("languages", {}):
        raise SystemExit(f"audio manifest has no {language} narration")
    return manifest


def _timeline(
    language: str,
    manifest: dict,
    concepts=CONCEPTS,
) -> tuple[list[ConceptTimeline], dict]:
    language_manifest = manifest["languages"][language]
    by_id = {
        concept["concept_id"]: concept
        for concept in language_manifest["concepts"]
    }
    cursor = 0.0
    timeline: list[ConceptTimeline] = []
    for index, lesson in enumerate(concepts):
        record = by_id.get(lesson.concept_id)
        if record is None:
            raise RuntimeError(f"audio manifest missing {lesson.concept_id}")
        sentences = record["sentences"]
        if len(sentences) != 3:
            raise RuntimeError(
                f"{lesson.concept_id} has {len(sentences)} sentences, expected 3"
            )
        if [sentence["sentence"] for sentence in sentences] != list(
            lesson.sentences(language)
        ):
            raise RuntimeError(
                f"{lesson.concept_id}: manifest sentence text/order does not "
                "match the active plan module"
            )
        gap = float(manifest["sentence_gap_seconds"])
        starts: list[float] = []
        ends: list[float] = []
        local = cursor
        for sentence_index, sentence in enumerate(sentences):
            starts.append(local)
            local += float(sentence["duration_seconds"])
            ends.append(local)
            if sentence_index < len(sentences) - 1:
                local += gap
        speech_end = local
        if abs((speech_end - cursor) - float(record["speech_seconds"])) > 0.02:
            raise RuntimeError(
                f"{lesson.concept_id} sentence timing does not match manifest"
            )
        # V5 continuity: the approved WAV still contains the legacy appended
        # hold. Use a short transition pause (or final hold) for the timeline
        # and trim the legacy hold during audio assembly.
        hold_seconds = continuity_hold_seconds(index, len(concepts))
        end = speech_end + hold_seconds
        timeline.append(
            ConceptTimeline(
                lesson=lesson,
                index=index,
                start=cursor,
                end=end,
                speech_end=speech_end,
                sentence_starts=starts,
                sentence_ends=ends,
                audio_path=ROOT / record["audio"]["path"],
            )
        )
        cursor = end
    return timeline, language_manifest


def _concat_concepts(
    timeline: list["ConceptTimeline"],
    destination: Path,
) -> float:
    """Concatenate approved speech with V5 continuity timing.

    The approved concept WAVs each contain a legacy 3-second silent hold. This
    function keeps the spoken passage exactly, trims the appended hold, joins
    concepts with a short transition pause, and gives the last concept a brief
    natural tail. It never regenerates narration.
    """
    import numpy as np

    with wave.open(str(timeline[0].audio_path), "rb") as handle:
        params = handle.getparams()
    channels = params.nchannels
    sample_width = params.sampwidth
    rate = params.framerate
    if sample_width != 2:
        raise RuntimeError("continuity assembly expects 16-bit PCM concept audio")
    # V6 uses verified sentence spans with source-silence guards.  Keep the
    # outer fade in that silence, not in the first/last phoneme.
    fade_frames = max(1, int(round(0.005 * rate)))
    silence_frame = b"\x00" * sample_width * channels

    with wave.open(str(destination), "wb") as out:
        out.setparams(params)
        for index, concept in enumerate(timeline):
            with wave.open(str(concept.audio_path), "rb") as handle:
                frames = handle.readframes(handle.getnframes())
            speech_seconds = max(0.0, concept.speech_end - concept.start)
            speech_frames = int(round(speech_seconds * rate))
            frames = frames[: speech_frames * sample_width * channels]
            samples = np.frombuffer(frames, dtype=np.int16).reshape(-1, channels).copy()
            if samples.size:
                fade = min(fade_frames, samples.shape[0])
                ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)[:, None]
                samples[:fade] = (samples[:fade] * ramp).astype(np.int16)
                samples[-fade:] = (samples[-fade:] * ramp[::-1]).astype(np.int16)
            out.writeframes(samples.astype(np.int16).tobytes())
            hold = continuity_hold_seconds(index, len(timeline))
            out.writeframes(silence_frame * int(round(hold * rate)))
    with wave.open(str(destination), "rb") as handle:
        return handle.getnframes() / handle.getframerate()


def _scaffold(
    builder: _Builder,
    concept: ConceptTimeline,
    *,
    language: str,
    total_seconds: float,
) -> list[str]:
    lesson = concept.lesson
    start = concept.start / total_seconds
    end = concept.end / total_seconds
    sentence_fracs = [
        value / total_seconds for value in concept.sentence_starts
    ]
    actions: list[str] = []
    actions.extend(
        _text_action(
            builder,
            event_id=f"v2-{concept.index}-title",
            segment_id=f"seg-{concept.index:02d}",
            text=CONCEPT_FOCUS.get(lesson.concept_id, {}).get(
                language,
                lesson.focus(language)
                if hasattr(lesson, "focus")
                else focus_for(lesson.concept_id, language),
            ),
            start=start,
            end=end,
            language=language,
            region=_TITLE,
            semantic_role="focus_statement",
            t0=0.0,
            t1=0.0,
            instant=True,
        )
    )
    for phase_index, (cue, phase_start) in enumerate(
        zip(lesson.phases(language), sentence_fracs, strict=True)
    ):
        region = (_PHASE1, _PHASE2, _PHASE3)[phase_index]
        actions.extend(
            _text_action(
                builder,
                event_id=f"v2-{concept.index}-phase{phase_index + 1}",
                segment_id=f"seg-{concept.index:02d}",
                text=f"{phase_index + 1}  {cue}",
                start=phase_start,
                end=end,
                language=language,
                region=region,
                semantic_role="focus_detail",
                t0=0.0,
                t1=0.0,
                instant=True,
            )
        )
    return actions


def _map_time(value: float, anchors: list[tuple[float, float]]) -> float:
    value = max(0.0, min(1.0, value))
    for (left_x, left_y), (right_x, right_y) in zip(anchors, anchors[1:]):
        if left_x <= value <= right_x:
            span = max(1e-9, right_x - left_x)
            return left_y + (value - left_x) / span * (right_y - left_y)
    return anchors[-1][1]


def _schedule_actions(
    builder: _Builder,
    start_index: int,
    *,
    concept: ConceptTimeline,
    total_seconds: float,
) -> None:
    p1_start, p1_end = concept.sentence_starts[0], concept.sentence_ends[0]
    p2_start, p2_end = concept.sentence_starts[1], concept.sentence_ends[1]
    p3_start, p3_end = concept.sentence_starts[2], concept.speech_end
    anchors = [
        (0.0, p1_start),
        (0.33, p1_end),
        (0.34, p2_start),
        (0.66, p2_end),
        (0.67, p3_start),
        (1.0, p3_end),
    ]
    minimum_motion = 0.55
    for action in builder.actions[start_index:]:
        raw_start = (action.start_fraction * total_seconds - concept.start) / max(
            1e-9, concept.end - concept.start
        )
        raw_end = (action.end_fraction * total_seconds - concept.start) / max(
            1e-9, concept.end - concept.start
        )
        mapped_start = _map_time(raw_start, anchors)
        mapped_end = _map_time(raw_end, anchors)
        if mapped_end < mapped_start + minimum_motion:
            mapped_end = mapped_start + minimum_motion
        if mapped_end > concept.speech_end:
            mapped_end = concept.speech_end
        if mapped_start > concept.speech_end - minimum_motion:
            mapped_start = max(concept.start, concept.speech_end - minimum_motion)
            mapped_end = concept.speech_end
        action.start_fraction = round(mapped_start / total_seconds, 6)
        action.end_fraction = round(mapped_end / total_seconds, 6)


def _apply_motion(action: DrawingActionSpec) -> None:
    action.easing = "ease_out"
    if action.action_type in {"write_text", "write_equation"}:
        return
    if action.action_type == "draw_circle":
        action.motion = "scale_in"
        return
    if action.action_type in {"draw_line", "draw_arrow", "draw_path", "erase"}:
        action.motion = "draw"
        return
    if action.action_type == "draw_rectangle" and len(action.points) == 2:
        width = abs(action.points[1].x - action.points[0].x)
        height = abs(action.points[1].y - action.points[0].y)
        if height > width * 1.8:
            action.motion = "grow_up"
        elif width > height * 3.0:
            action.motion = "grow_right"
        elif width * height > 0.055:
            action.motion = "slide_up"
        elif width * height > 0.022:
            action.motion = "fade"
        else:
            action.motion = "scale_in"


def _build_visual(
    timeline: list[ConceptTimeline],
    *,
    language: str,
    total_seconds: float,
) -> tuple[VisualSpec, _Builder, list[dict]]:
    builder = _Builder("concept-pilot-v2", reveal_fraction=0.95)
    event_rows: list[dict] = []
    for concept in timeline:
        definition = concept_by_id(concept.lesson.concept_id)
        if definition is None:
            raise RuntimeError(
                f"no concept registry entry for {concept.lesson.concept_id}"
            )
        start = concept.start / total_seconds
        end = concept.end / total_seconds
        segment_id = f"seg-{concept.index:02d}"
        _panel_fill(
            builder,
            event_id=f"v2-{concept.index}-bg",
            segment_id=segment_id,
            start=start,
            end=end,
            instant=True,
            fill="#FFFFFF",
            border="#DCE3EE",
        )
        scaffold_ids = _scaffold(
            builder, concept, language=language, total_seconds=total_seconds
        )
        full_text = " ".join(concept.lesson.sentences(language))
        terms = _terms(full_text)
        builder.reveal_fraction = 0.95
        before = len(builder.actions)
        # Start the first two structural shapes at the act boundary. This
        # removes the blank right-panel gap while keeping the rest progressive.
        builder.instant_remaining = 6 if definition.composition == "loss_curve" else 2
        _professional_composition(
            builder,
            definition.composition,
            segment_id,
            start,
            end,
            full_text,
            terms,
            language=language,
        )
        builder.instant_remaining = 0
        _schedule_actions(
            builder,
            before,
            concept=concept,
            total_seconds=total_seconds,
        )
        for action in builder.actions[before:]:
            _apply_motion(action)
        composition_ids = [
            action.action_id for action in builder.actions[before:]
        ]
        action_ids = scaffold_ids + composition_ids
        builder.record_event(
            segment_id=segment_id,
            start_fraction=start,
            end_fraction=end,
            start_seconds=concept.start,
            end_seconds=concept.end,
            objective=f"{definition.composition} visual: {full_text[:120]}",
            visual_type=concept.lesson.visual_type,  # type: ignore[arg-type]
            key_terms=terms,
            excerpt=full_text,
            action_ids=action_ids,
            concept=definition.label,
            concept_id=definition.concept_id,
            composition_family=definition.family,
            unsupported_concept=False,
            relationships=definition.relationships,
            expected_understanding=concept.lesson.takeaway(language),
            visual_intent=definition.purpose,
            semantic_source="narration+design",
        )
        event_rows.append(
            {
                "concept_id": concept.lesson.concept_id,
                "concept_label": concept.lesson.label(language),
                "composition": definition.composition,
                "family": definition.family,
                "title": concept.lesson.title(language),
                "phases": list(concept.lesson.phases(language)),
                "takeaway": concept.lesson.takeaway(language),
                "start_seconds": round(concept.start, 3),
                "end_seconds": round(concept.end, 3),
                "speech_end_seconds": round(concept.speech_end, 3),
                "sentence_starts": [
                    round(value, 3) for value in concept.sentence_starts
                ],
                "sentence_ends": [
                    round(value, 3) for value in concept.sentence_ends
                ],
                "audio_path": str(concept.audio_path.relative_to(ROOT)),
                "audio_sha256": _sha256(concept.audio_path),
                "narration": full_text,
                "sentences": list(concept.lesson.sentences(language)),
            }
        )
    visual = VisualSpec(
        background_color="#FBFAF6",
        accent_color="#1D4ED8",
        instructions=["Concept visual diversity pilot v2: teaching pace"],
        text_elements=[],
        drawing_steps=[event.objective for event in builder.events],
        drawing_actions=builder.actions,
        story_events=builder.events,
        highlight_cues=[],
    )
    return visual, builder, event_rows


def _scene(
    *,
    timeline: list[ConceptTimeline],
    visual: VisualSpec,
    language: str,
    total_seconds: float,
) -> SceneSpec:
    narration = " ".join(
        " ".join(concept.lesson.sentences(language)) for concept in timeline
    )
    return SceneSpec(
        scene_id="pilot-v2",
        scene_index=0,
        title=(
            "مقدمة تعلّم الآلة: مفاهيم بسرعة مفهومة"
            if language == "ar-EG"
            else "Machine Learning Concepts: A Teaching-Pace Pilot"
        ),
        learning_objective=(
            "Validate concept-specific visuals with narration-aware pacing."
        ),
        narration=narration,
        speech_narration=narration,
        narration_segments=[
            {
                "segment_id": f"seg-{concept.index:02d}",
                "text": " ".join(concept.lesson.sentences(language)),
                "speech_text": " ".join(concept.lesson.sentences(language)),
                "visual_text": " ".join(concept.lesson.sentences(language)),
                "estimated_duration_seconds": concept.end - concept.start,
            }
            for concept in timeline
        ],
        visual=visual,
        target_duration_seconds=total_seconds,
        language=language,
    )


def _frame(
    provider: DeterministicWhiteboardProvider,
    scene: SceneSpec,
    seconds: float,
    destination: Path,
) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    progress = max(0.001, min(0.999, seconds / scene.target_duration_seconds))
    image = provider._render_frame(scene, progress)
    image.save(destination)
    return destination


def _contact_sheet(
    rows: list[dict],
    frames: list[Path],
    destination: Path,
) -> None:
    tile_w, tile_h = 400, 225
    columns = 3
    row_count = (len(frames) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * tile_w, row_count * (tile_h + 24)), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 12)
    for index, (row, frame) in enumerate(zip(rows, frames)):
        image = Image.open(frame).convert("RGB").resize((tile_w, tile_h))
        x = (index % columns) * tile_w
        y = (index // columns) * (tile_h + 24)
        sheet.paste(image, (x, y))
        label = f"{index + 1:02d} {row['concept_id']}  {row['start_seconds']:.1f}-{row['end_seconds']:.1f}s"
        draw.text((x + 5, y + tile_h + 4), label, fill=(0, 0, 0), font=font)
    sheet.save(destination)


def _progression_sheet(
    provider: DeterministicWhiteboardProvider,
    scene: SceneSpec,
    rows: list[dict],
    destination: Path,
) -> list[dict]:
    choose = [
        row
        for row in rows
        if row["concept_id"]
        in {
            "data_preprocessing",
            "linear_regression",
            "neural_network",
            "gradient_descent",
            "precision_recall",
            "deployment",
        }
    ]
    fractions = (0.16, 0.42, 0.68, 0.92)
    tile_w, tile_h = 320, 180
    sheet = Image.new(
        "RGB",
        (len(fractions) * tile_w, len(choose) * (tile_h + 24)),
        (255, 255, 255),
    )
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 12)
    records: list[dict] = []
    for row_index, row in enumerate(choose):
        for column, fraction in enumerate(fractions):
            seconds = row["start_seconds"] + (
                row["end_seconds"] - row["start_seconds"]
            ) * fraction
            frame = destination.parent / "progression_frames" / (
                f"{row['concept_id']}_{int(fraction * 100):02d}.png"
            )
            _frame(provider, scene, seconds, frame)
            image = Image.open(frame).convert("RGB").resize((tile_w, tile_h))
            x = column * tile_w
            y = row_index * (tile_h + 24)
            sheet.paste(image, (x, y))
            draw.text(
                (x + 5, y + tile_h + 4),
                f"{row['concept_id']} {fraction:.0%}",
                fill=(0, 0, 0),
                font=font,
            )
            records.append(
                {
                    "concept_id": row["concept_id"],
                    "fraction": fraction,
                    "seconds": round(seconds, 3),
                    "path": str(frame.relative_to(ROOT)),
                }
            )
    sheet.save(destination)
    return records


def _before_after_sheet(
    rows: list[dict],
    v1_manifest: dict,
    v1_language_dir: Path,
    destination: Path,
) -> list[dict]:
    language_key = "ar-EG" if v1_language_dir.name == "ar-EG" else "en"
    v1_pilot = v1_manifest.get("pilots", {}).get(language_key, {})
    v1_by_concept = {
        row["concept_id"]: row for row in v1_pilot.get("frames", [])
    }
    choose = [
        "dataset",
        "data_preprocessing",
        "linear_regression",
        "neural_network",
        "gradient_descent",
        "deployment",
    ]
    tile_w, tile_h = 480, 270
    selected = [row for row in rows if row["concept_id"] in choose]
    sheet = Image.new(
        "RGB", (2 * tile_w, len(selected) * (tile_h + 28)), (255, 255, 255)
    )
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 13)
    records: list[dict] = []
    for row_index, row in enumerate(selected):
        concept_id = row["concept_id"]
        old = v1_by_concept.get(concept_id)
        if old is None:
            continue
        old_path = v1_language_dir / "frames" / Path(old["path"]).name
        if not old_path.is_file():
            continue
        new_path = (
            destination.parent
            / "before_after_frames"
            / f"{concept_id}_v2.png"
        )
        new_path.parent.mkdir(parents=True, exist_ok=True)
        seconds = max(row["start_seconds"] + 0.1, row["speech_end_seconds"] - 0.10)
        # The v2 frame is rendered from the already-built visual through the
        # provider in the caller; this helper only composes the sheet.
        new_path = destination.parent / "completed_frames" / f"{concept_id}.png"
        for column, (label, path) in enumerate(
            (("V1 / ONE BEAT", old_path), ("V2 / THREE BEATS + HOLD", new_path))
        ):
            image = Image.open(path).convert("RGB").resize((tile_w, tile_h))
            x = column * tile_w
            y = row_index * (tile_h + 28)
            sheet.paste(image, (x, y))
            draw.text(
                (x + 6, y + tile_h + 5),
                f"{label}  {concept_id}",
                fill=(0, 0, 0),
                font=font,
            )
        records.append(
            {
                "concept_id": concept_id,
                "v1_frame": str(old_path.relative_to(ROOT)),
                "v2_frame": str(new_path.relative_to(ROOT)),
                "v2_completed_seconds": round(seconds, 3),
            }
        )
    sheet.save(destination)
    return records


def _timeline_markdown(rows: list[dict], language: str) -> str:
    lines = [
        f"# V2 Timeline — {language}",
        "",
        "Sentence boundaries are measured from separately synthesized approved-voice "
        "clips. This is sentence-level timing, not word-level forced alignment.",
        "",
        "| # | Concept | Start | Speech end | Hold ends | Reveal window | Hold | Beats |",
        "| ---: | --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for index, row in enumerate(rows, start=1):
        lines.append(
            f"| {index} | {row['concept_id']} | {row['start_seconds']:.2f}s | "
            f"{row['speech_end_seconds']:.2f}s | {row['end_seconds']:.2f}s | "
            f"{row['start_seconds']:.2f}-{row['speech_end_seconds']:.2f}s | "
            f"{row['end_seconds'] - row['speech_end_seconds']:.2f}s | "
            f"{' / '.join(row['sentences'])} |"
        )
    return "\n".join(lines) + "\n"


def _audio_markdown(manifest: dict, language: str) -> str:
    record = manifest["languages"][language]
    label = "V3" if str(manifest.get("schema_version", "")).startswith("3.") else "V2"
    lines = [
        f"# {label} Audio — {language}",
        "",
        "- Source: **approved narration re-cut only; no TTS audio is used.**",
        f"- Provider: `{record['provider']}`",
        f"- Voice: `{record['voice']}`",
        f"- Approved scene set: `{record['scene_set']}`",
        f"- Scene-set SHA-256: `{record['scene_set_sha256']}`",
        f"- Sentence clips: "
        f"{sum(len(concept['sentences']) for concept in record['concepts'])}",
        f"- Sentence gap: {manifest['sentence_gap_seconds']} s",
        f"- V5 continuity: {TRANSITION_PAUSE_SECONDS:.2f}s between concepts; "
        f"{FINAL_HOLD_SECONDS:.2f}s final tail. Legacy 3s appended holds are "
        "trimmed; no narration is regenerated.",
        f"- Target RMS: {manifest['target_rms_dbfs']} dBFS",
        *(
            [
                f"- Internal pauses over "
                f"{manifest['internal_pause_min_compress_seconds']:.2f}s are "
                f"capped at {manifest['internal_pause_max_seconds']:.2f}s.",
                "- The approved spoken passage is preserved; only the legacy "
                "appended silence is replaced by the V5 transition pause.",
            ]
            if "internal_pause_max_seconds" in manifest
            else []
        ),
        "",
        "| Concept | Speech | Event | Source scenes |",
        "| --- | ---: | ---: | --- |",
    ]
    concept_count = len(record["concepts"])
    for index, concept in enumerate(record["concepts"]):
        scenes = sorted(
            {sentence["source_scene"] for sentence in concept["sentences"]}
        )
        event_seconds = float(concept["speech_seconds"]) + continuity_hold_seconds(
            index, concept_count
        )
        lines.append(
            f"| {concept['concept_id']} | {concept['speech_seconds']:.2f}s | "
            f"{event_seconds:.2f}s | {', '.join(scenes)} |"
        )
    lines.extend(
        [
            "",
            "## Source-audio integrity",
            "",
            "| Scene | SHA-256 |",
            "| --- | --- |",
        ]
    )
    for scene, digest in sorted(record["source_audio_sha256"].items()):
        lines.append(f"| {scene} | `{digest}` |")
    lines.extend(
        [
            "",
            "## Sentence boundaries",
            "",
            "| Concept | Beat | Source | Source seconds | Clip seconds | "
            "Start snap | End snap |",
            "| --- | ---: | --- | --- | ---: | ---: | ---: |",
        ]
    )
    for concept in record["concepts"]:
        for index, sentence in enumerate(concept["sentences"], start=1):
            start_snap = (
                f"{sentence['start_snap_seconds']:.2f}s"
                if sentence.get("start_snap_seconds") is not None
                else "continuous"
            )
            end_snap = (
                f"{sentence['end_snap_seconds']:.2f}s"
                if sentence.get("end_snap_seconds") is not None
                else "continuous"
            )
            lines.append(
                f"| {concept['concept_id']} | {index} | "
                f"{sentence['source_scene']}/{sentence['source_segment']} | "
                f"{sentence['source_scene_start']:.2f}-"
                f"{sentence['source_scene_end']:.2f} | "
                f"{sentence['duration_seconds']:.2f} | {start_snap} | {end_snap} |"
            )
    lines.extend(
        [
            "",
            "Boundaries are transcript estimates snapped to detected silences. "
            "This is sentence-level timing, not word-level forced alignment. "
            "No approved source WAV was modified; only new clips were written."
            + (
                " An abandoned TTS experiment is retained under "
                "`audio_tts_experiment_unused/`; it is not referenced by this pilot."
                if not str(manifest.get("schema_version", "")).startswith("3.")
                else ""
            ),
        ]
    )
    return "\n".join(lines) + "\n"


def _teaching_markdown(
    rows: list[dict],
    language: str,
    *,
    v1_summary: dict | None,
    report_label: str = "V2",
) -> str:
    total_words = sum(len(row["narration"].split()) for row in rows)
    total_sentences = sum(len(row["sentences"]) for row in rows)
    total_seconds = sum(row["end_seconds"] - row["start_seconds"] for row in rows)
    lines = [
        f"# {report_label} Teaching Quality — {language}",
        "",
        "## Structure",
        "",
        "Each concept uses three spoken beats: definition, mechanism or example, "
        "and why it matters. The left panel exposes those three beats as numbered "
        "cues and reveals a short takeaway during the comprehension hold.",
        "",
        f"- Concepts: {len(rows)}",
        f"- Spoken sentences: {total_sentences}",
        f"- Spoken words: {total_words}",
        f"- Average words per concept: {total_words / max(1, len(rows)):.1f}",
        f"- Average event seconds: {total_seconds / max(1, len(rows)):.2f}",
        f"- Average speech rate: {total_words / max(1e-9, total_seconds):.2f} words/s",
        "",
        "## Per-concept teaching chain",
        "",
        "| Concept | Beat 1 (what) | Beat 2 (how/example) | Beat 3 (why) | Takeaway |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        sentences = row["sentences"]
        lines.append(
            f"| {row['concept_id']} | {sentences[0]} | {sentences[1]} | "
            f"{sentences[2]} | {row['takeaway']} |"
        )
    lines.extend(
        [
            "",
            "## Comparison with the v1 pilot",
            "",
        ]
    )
    if v1_summary:
        lines.extend(
            [
                f"- v1 English average event: {v1_summary.get('en_average', 0):.2f}s, "
                "one sentence per concept.",
                f"- v1 Arabic average event: {v1_summary.get('ar_average', 0):.2f}s, "
                "one sentence per concept.",
                f"- v2 event count: {len(rows)}; each has three sentences and a "
                "completed-diagram hold.",
                "- The v2 comparison is editorial, not a claim that longer is always "
                "better. The target is enough time to explain and inspect a concept.",
            ]
        )
    else:
        lines.append("- v1 manifest was unavailable for comparison.")
    lines.extend(
        [
            "",
            "## Grounding and limits",
            "",
            "- The scripts reuse facts, examples, and terminology from the approved "
            "Machine Learning lesson; no new factual claim was introduced.",
            "- The Arabic is natural Egyptian Arabic with standard English technical "
            "terms preserved.",
            "- The two languages are pedagogically equivalent, not literal translations.",
            "- Sentence timing is measured from separate approved-audio clips. It is not word-level "
            "forced alignment, and the report does not claim word-level sync.",
        ]
    )
    return "\n".join(lines) + "\n"


def _v1_summary() -> dict | None:
    path = ROOT / "artifacts/concept_visual_diversity_pilot/manifest.json"
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    pilots = payload.get("pilots", {})
    if "en" not in pilots or "ar-EG" not in pilots:
        return None

    def average(language: str) -> float:
        events = pilots[language].get("events", [])
        if not events:
            return 0.0
        return sum(
            float(event["end_seconds"]) - float(event["start_seconds"])
            for event in events
        ) / len(events)

    return {"en_average": average("en"), "ar_average": average("ar-EG")}


def _render_language(
    language: str,
    *,
    output: Path,
    stills_only: bool,
    skip_render: bool,
    audio_manifest_path: Path | str | None = None,
    concepts=CONCEPTS,
    width: int = WIDTH,
    height: int = HEIGHT,
    fps: int = FPS,
) -> dict:
    manifest = _load_audio_manifest(language, audio_manifest_path)
    timeline, language_manifest = _timeline(language, manifest, concepts)
    total_seconds = timeline[-1].end
    visual, builder, rows = _build_visual(
        timeline, language=language, total_seconds=total_seconds
    )
    pilot_dir = output / language
    pilot_dir.mkdir(parents=True, exist_ok=True)
    audio_path = pilot_dir / "pilot_narration.wav"
    actual_duration = _concat_concepts(timeline, audio_path)
    if abs(actual_duration - total_seconds) > 0.05:
        raise RuntimeError(
            f"{language} concatenated audio is {actual_duration:.3f}s, "
            f"timeline says {total_seconds:.3f}s"
        )
    scene = _scene(
        timeline=timeline,
        visual=visual,
        language=language,
        total_seconds=total_seconds,
    )
    media = FFmpegTools(shutil.which("ffmpeg"), shutil.which("ffprobe"))
    media.ensure_available()
    narrator = PreRecordedNarrator({"pilot-v2": audio_path}, language=language)
    narrator.current_scene_id = "pilot-v2"
    provider = DeterministicWhiteboardProvider(
        media,
        narrator,
        width=width,
        height=height,
        fps=fps,
        premium_visuals=True,
    )
    text_records = provider.audit_scene_text(scene)
    completed: list[dict] = []
    completed_dir = pilot_dir / "completed_frames"
    for row in rows:
        seconds = max(row["start_seconds"] + 0.1, row["speech_end_seconds"] - 0.10)
        path = completed_dir / f"{row['concept_id']}.png"
        _frame(provider, scene, seconds, path)
        completed.append(
            {
                "concept_id": row["concept_id"],
                "seconds": round(seconds, 3),
                "path": str(path.relative_to(ROOT)),
            }
        )
    _contact_sheet(rows, [ROOT / item["path"] for item in completed], pilot_dir / "contact_sheet.png")
    progression = _progression_sheet(provider, scene, rows, pilot_dir / "progression.png")

    v1_manifest_path = ROOT / "artifacts/concept_visual_diversity_pilot/manifest.json"
    v1_manifest = (
        json.loads(v1_manifest_path.read_text(encoding="utf-8"))
        if v1_manifest_path.is_file()
        else {}
    )
    before_after = _before_after_sheet(
        rows,
        v1_manifest,
        ROOT / "artifacts/concept_visual_diversity_pilot" / language,
        pilot_dir / "before_after.png",
    )

    (pilot_dir / "timeline.json").write_text(
        json.dumps(
            {
                "language": language,
                "total_seconds": round(total_seconds, 3),
                "audio_path": str(audio_path.relative_to(ROOT)),
                "audio_sha256": _sha256(audio_path),
                "concepts": rows,
                "progression": progression,
                "completed_frames": completed,
                "before_after": before_after,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (pilot_dir / "timeline.md").write_text(
        _timeline_markdown(rows, language), encoding="utf-8"
    )
    (pilot_dir / "audio_report.md").write_text(
        _audio_markdown(manifest, language), encoding="utf-8"
    )
    (pilot_dir / "text_integrity.json").write_text(
        json.dumps(text_records, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    quality = evaluate_professional_scenes(
        [scene], text_records_by_scene={"pilot-v2": text_records}
    )
    diversity = evaluate_visual_diversity([scene])
    pacing = evaluate_visual_pacing(
        [scene], text_records_by_scene={"pilot-v2": text_records}
    )
    (pilot_dir / "professional_quality.json").write_text(
        json.dumps(quality.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (pilot_dir / "professional_quality.md").write_text(
        quality.to_markdown(), encoding="utf-8"
    )
    (pilot_dir / "visual_diversity.json").write_text(
        json.dumps(diversity.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (pilot_dir / "visual_diversity.md").write_text(
        diversity.to_markdown(), encoding="utf-8"
    )
    (pilot_dir / "pacing_report.json").write_text(
        json.dumps(pacing.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (pilot_dir / "pacing_report.md").write_text(
        pacing.to_markdown(), encoding="utf-8"
    )

    result = {
        "language": language,
        "duration_seconds": round(total_seconds, 3),
        "concept_count": len(rows),
        "action_count": len(builder.actions),
        "audio": {
            "path": str(audio_path.relative_to(ROOT)),
            "sha256": _sha256(audio_path),
            "synthesized_for_v2": False,
            "approved_voice_configuration": {
                "provider": language_manifest["provider"],
                "voice": language_manifest["voice"],
                "scene_set": language_manifest["scene_set"],
                "scene_set_sha256": language_manifest["scene_set_sha256"],
            },
            "sentence_clip_count": sum(
                len(concept["sentences"])
                for concept in language_manifest["concepts"]
            ),
        },
        "events": rows,
        "completed_frames": completed,
        "progression": progression,
        "before_after": before_after,
        "contact_sheet": str((pilot_dir / "contact_sheet.png").relative_to(ROOT)),
        "progression_sheet": str((pilot_dir / "progression.png").relative_to(ROOT)),
        "before_after_sheet": str((pilot_dir / "before_after.png").relative_to(ROOT)),
        "quality": quality.to_dict(),
        "diversity": diversity.to_dict(),
        "pacing": pacing.to_dict(),
    }

    if stills_only or skip_render:
        return result

    request = GenerationRequest(
        job_id=f"concept-diversity-v2-{language}",
        scene=scene,
        requested_duration_seconds=total_seconds,
        selected_duration_seconds=total_seconds,
        scene_count=1,
        output_dir=pilot_dir,
        timeout_seconds=3600.0,
        idempotency_key=f"concept-diversity-v2-{language}",
    )
    clip = provider.generate(request)
    video = pilot_dir / "pilot.mp4"
    if clip.video_path.resolve() != video.resolve():
        shutil.copyfile(clip.video_path, video)
    info = media.probe(video)
    coverage = analyze_video_frames(video)
    result["video_path"] = str(video.relative_to(ROOT))
    result["video_sha256"] = _sha256(video)
    result["video_probe"] = {
        "duration_seconds": round(info.duration_seconds, 3),
        "width": info.video.width if info.video else None,
        "height": info.video.height if info.video else None,
        "fps": info.video.fps if info.video else None,
        "video_codec": info.video.codec_name if info.video else None,
        "audio_codec": info.audio.codec_name if info.audio else None,
    }
    result["coverage"] = coverage.to_dict()
    (pilot_dir / "coverage.json").write_text(
        json.dumps(coverage.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(OUTPUT))
    parser.add_argument("--language", choices=("en", "ar-EG", "both"), default="both")
    parser.add_argument("--stills-only", action="store_true")
    parser.add_argument("--skip-render", action="store_true")
    parser.add_argument(
        "--audio-manifest",
        default=None,
        help="optional approved-audio manifest path",
    )
    parser.add_argument(
        "--plan-module",
        default="scripts.concept_pilot_v2_plan",
        help="module providing CONCEPTS for this pilot",
    )
    parser.add_argument("--width", type=int, default=WIDTH)
    parser.add_argument("--height", type=int, default=HEIGHT)
    parser.add_argument("--fps", type=int, default=FPS)
    args = parser.parse_args(argv)
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    import importlib

    plan_module = importlib.import_module(args.plan_module)
    concepts = plan_module.CONCEPTS
    languages = ("en", "ar-EG") if args.language == "both" else (args.language,)
    manifest_path = output / "manifest.json"
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            manifest = {}
    else:
        manifest = {}
    manifest.setdefault("schema_version", "2.0")
    manifest.setdefault(
        "created_for", "teaching depth, slower pacing, stronger sentence-level sync"
    )
    manifest.setdefault(
        "preserved_inputs",
        {
            "v1_pilot": "artifacts/concept_visual_diversity_pilot",
            "professional_v3": "artifacts/final_videos/*-professional-v3/final.mp4",
            "approved_audio_manifest": "artifacts/concept_visual_diversity_pilot/manifest.json",
            "v2_audio_policy": "approved narration re-cut; no TTS",
        },
    )
    manifest.setdefault("pilots", {})
    for language in languages:
        print(json.dumps({"building": language}, ensure_ascii=False), flush=True)
        result = _render_language(
            language,
            output=output,
            stills_only=args.stills_only,
            skip_render=args.skip_render,
            audio_manifest_path=args.audio_manifest,
            concepts=concepts,
            width=args.width,
            height=args.height,
            fps=args.fps,
        )
        manifest["pilots"][language] = result
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        v1 = _v1_summary()
        (output / language / "teaching_quality.md").write_text(
            _teaching_markdown(
                result["events"],
                language,
                v1_summary=v1,
                report_label=(
                    "V3"
                    if str(manifest.get("schema_version", "")).startswith("3.")
                    else "V2"
                ),
            ),
            encoding="utf-8",
        )
    print(
        json.dumps(
            {
                "output": str(output),
                "pilots": {
                    language: {
                        "duration_seconds": pilot["duration_seconds"],
                        "video_path": pilot.get("video_path"),
                        "pacing_passed": pilot["pacing"]["passed"],
                        "diversity_passed": pilot["diversity"]["passed"],
                    }
                    for language, pilot in manifest["pilots"].items()
                },
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
