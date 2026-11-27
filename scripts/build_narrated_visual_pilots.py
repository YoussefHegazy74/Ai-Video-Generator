#!/usr/bin/env python
"""Build two short narrated pilots using approved audio and rich compositions.

The pilots reuse existing narration WAVs byte-for-byte at the decoded-PCM level.
No TTS is called and no full lesson is rendered.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import wave
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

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
    _calibration,
    _comparison,
    _concept,
    _confusion,
    _data_quality,
    _emphasis,
    _error_analysis,
    _house,
    _metrics,
    _panel_fill,
    _price_label,
    _spam_compare,
    _split,
    _subgroup_gap,
    _summary,
    _terms,
    _text_action,
    _workflow,
)
from ai_video_generator.video.generation_contract import SceneSpec, VisualSpec  # noqa: E402
from ai_video_generator.video.media_probe import FFmpegTools  # noqa: E402

WIDTH = 960
HEIGHT = 540
FPS = 15
REVEAL_FRACTION = 0.40

EN_SOURCE = ROOT / "artifacts/final_videos/machine-learning-english/audio/narration.wav"
AR_SOURCE = ROOT / "artifacts/final_videos/machine-learning-arabic/audio/narration.wav"
EN_SCENE_SET = ROOT / "artifacts/jobs/ml-english-30min-20261122-v7/scene_set.json"
AR_SCENE_SET = ROOT / "artifacts/jobs/ml-arabic-30min-20261122-v1/scene_set.json"


@dataclass(frozen=True, slots=True)
class Act:
    start: float
    end: float
    composition: str
    excerpt: str
    reveal_fraction: float | None = None


@dataclass(frozen=True, slots=True)
class Pilot:
    key: str
    language: str
    title: str
    source_audio: Path
    start: float
    end: float
    transcript: str
    captions: tuple[tuple[str, float], ...]
    acts: tuple[Act, ...]


def _source_text(scene_set: Path, scene_id: str, segment_ids: tuple[str, ...]) -> str:
    payload = json.loads(scene_set.read_text(encoding="utf-8"))
    scene = next(item for item in payload["scenes"] if item["scene_id"] == scene_id)
    texts = {
        segment["segment_id"]: segment["text"]
        for segment in scene.get("narration_segments") or []
    }
    return " ".join(texts[segment_id] for segment_id in segment_ids).strip()


def _build_pilots() -> dict[str, Pilot]:
    en_text = _source_text(EN_SCENE_SET, "scene-001", ("seg-5",))
    ar_source_text = _source_text(AR_SCENE_SET, "scene-002", ("seg-10", "seg-11"))
    marker = "التقييم الجيد بيجمع أكثر من رقم"
    if marker not in ar_source_text:
        raise RuntimeError("Arabic pilot transcript marker not found")
    ar_text = ar_source_text.split(marker)[0] + marker + "."

    en = Pilot(
        key="en",
        language="en",
        title="House Price Prediction",
        source_audio=EN_SOURCE,
        start=221.8,
        end=289.95,
        transcript=en_text,
        captions=(
            ("House-price example", 0.0),
            ("Label: sale price", 13.6),
            ("Split, fit, predict", 15.8),
            ("MAE and error analysis", 27.5),
        ),
        acts=(
            Act(0.0, 13.6, "house_features", "For a house-price model, the inputs are size, age, and rooms."),
            Act(13.6, 15.8, "price_label", "The label is the sale price: the answer we want to predict."),
            Act(15.8, 21.9, "split", "We split the rows into a training set and a test set before scaling."),
            Act(21.9, 27.5, "workflow", "House data becomes features, a regression model produces a price prediction."),
            Act(27.5, 34.4, "metrics", "The mean absolute error tells us the average size of the mistake in the same currency as the price."),
            Act(34.4, 45.9, "error_analysis", "If the error is large, we inspect the worst rows: small apartments or renovated houses."),
            Act(45.9, 60.6, "data_quality", "Those observations point to a missing feature, a data problem, or a label definition problem."),
            Act(60.6, 68.15, "comparison", "Predicting the exact price is regression; predicting whether a house is affordable is classification."),
        ),
    )
    ar = Pilot(
        key="ar-EG",
        language="ar-EG",
        title="مصفوفة الارتباك والمعايرة",
        source_audio=AR_SOURCE,
        start=1030.25,
        end=1117.0,
        transcript=ar_text,
        captions=(
            ("مثال 100 إيميل", 0.0),
            ("Precision وRecall وF1", 18.0),
            ("Calibration والمجموعات", 48.75),
        ),
        acts=(
            Act(0.0, 35.0, "confusion", "عندنا 100 إيميل، والـ Confusion Matrix بتفصل TP وFP وFN وTN، والـ Precision وRecall بيقيسوا الأخطاء المختلفة."),
            Act(35.0, 48.75, "metrics", "الـ F1 بيوازن Precision وRecall، واختيار الـ Metric قرار منتج مبني على الدليل."),
            Act(48.75, 73.75, "calibration", "الـ Calibration بتقارن الاحتمال المتوقع بالتكرار الملاحظ: 0.9 لازم يكون صح حوالي 90%.", reveal_fraction=0.85),
            Act(73.75, 83.0, "subgroup_gap", "الـ ROC AUC مفيد للمقارنة، لكنه ممكن يخفي أداء ضعيف لمجموعة معينة."),
            Act(83.0, 86.75, "summary", "التقييم الجيد بيجمع أكثر من رقم: Confusion Matrix وSubgroups وCalibration وفحص يدوي للأخطاء."),
        ),
    )
    return {"en": en, "ar-EG": ar}


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _extract_audio(
    ffmpeg: str, source: Path, destination: Path, start: float, end: float
) -> dict[str, object]:
    duration = end - start
    destination.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-ss",
            f"{start:.3f}",
            "-t",
            f"{duration:.3f}",
            "-i",
            str(source),
            "-ac",
            "1",
            "-ar",
            "24000",
            "-c:a",
            "pcm_s16le",
            str(destination),
        ],
        check=True,
    )
    with wave.open(str(destination), "rb") as handle:
        actual_duration = handle.getnframes() / handle.getframerate()
        pcm = handle.readframes(handle.getnframes())
    # Decode the same source window independently and compare the PCM bytes.
    verification = subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-ss",
            f"{start:.3f}",
            "-t",
            f"{duration:.3f}",
            "-i",
            str(source),
            "-f",
            "s16le",
            "-ac",
            "1",
            "-ar",
            "24000",
            "-",
        ],
        check=True,
        stdout=subprocess.PIPE,
    ).stdout
    if pcm != verification:
        raise RuntimeError("Pilot audio extraction changed the approved PCM samples")
    return {
        "source_path": str(source),
        "source_sha256": _sha256_file(source),
        "start_seconds": start,
        "end_seconds": end,
        "requested_duration_seconds": round(duration, 3),
        "extracted_path": str(destination),
        "extracted_sha256": _sha256_file(destination),
        "pcm_sha256": _sha256_bytes(pcm),
        "duration_seconds": round(actual_duration, 3),
        "pcm_matches_independent_extraction": True,
    }


def _composition(
    builder: _Builder,
    composition: str,
    segment_id: str,
    start_fraction: float,
    end_fraction: float,
    excerpt: str,
    language: str,
) -> None:
    terms = _terms(excerpt)
    args = (builder, segment_id, start_fraction, end_fraction, excerpt, terms)
    if composition == "house":
        _house(*args, language=language)
    elif composition == "house_features":
        _house(*args, language=language, show_prediction=False)
    elif composition == "price_label":
        _price_label(*args, language=language)
    elif composition == "split":
        _split(*args, include_validation=False)
    elif composition == "workflow":
        _workflow(*args)
    elif composition == "metrics":
        _metrics(*args, mae_only=language == "en" and "mean absolute error" in excerpt.casefold())
    elif composition == "concept":
        _concept(*args)
    elif composition == "error_analysis":
        _error_analysis(*args, language=language)
    elif composition == "data_quality":
        _data_quality(*args, language=language)
    elif composition == "emphasis":
        _emphasis(*args)
    elif composition == "comparison":
        _comparison(*args)
    elif composition == "spam_compare":
        _spam_compare(*args, language=language)
    elif composition == "confusion":
        _confusion(*args, language=language)
    elif composition == "calibration":
        _calibration(*args, language=language)
    elif composition == "subgroup_gap":
        _subgroup_gap(*args, language=language)
    elif composition == "summary":
        _summary(
            *args,
            labels=(
                "مصفوفة الارتباك",
                "المجموعات",
                "المعايرة",
            )
            if language.startswith("ar")
            else ("Confusion matrix", "Subgroups", "Calibration"),
        )
    else:
        raise ValueError(f"Unknown pilot composition: {composition}")


def _visual_type(composition: str) -> str:
    return {
        "house": "illustration",
        "house_features": "illustration",
        "price_label": "illustration",
        "split": "chart",
        "workflow": "workflow",
        "metrics": "chart",
        "concept": "concept",
        "error_analysis": "chart",
        "data_quality": "workflow",
        "subgroup_gap": "chart",
        "emphasis": "emphasis",
        "comparison": "comparison",
        "spam_compare": "comparison",
        "confusion": "chart",
        "calibration": "chart",
        "summary": "summary",
    }[composition]


def _build_visual(pilot: Pilot) -> VisualSpec:
    duration = pilot.end - pilot.start
    builder = _Builder("pilot", reveal_fraction=REVEAL_FRACTION)
    captions: dict[float, list[str]] = {}
    for caption, at in pilot.captions:
        captions[round(at, 2)] = _text_action(
            builder,
            event_id=f"caption-{int(at)}",
            segment_id="seg-1",
            text=caption,
            start=at / duration,
            end=min(1.0, (at + 2.6) / duration),
            language=pilot.language,
        )
    for act in pilot.acts:
        builder.reveal_fraction = (
            act.reveal_fraction
            if act.reveal_fraction is not None
            else REVEAL_FRACTION
        )
        start_fraction = act.start / duration
        end_fraction = act.end / duration
        _panel_fill(
            builder,
            event_id=f"bg-{int(act.start)}",
            segment_id="seg-1",
            start=start_fraction,
            end=end_fraction,
            instant=True,
        )
        builder.instant_remaining = (
            10 if act.composition == "calibration" else 5
        )
        before = len(builder.actions)
        _composition(
            builder,
            act.composition,
            "seg-1",
            start_fraction,
            end_fraction,
            act.excerpt,
            pilot.language,
        )
        action_ids = [
            action.action_id for action in builder.actions[before:]
        ]
        action_ids = captions.get(round(act.start, 2), []) + action_ids
        builder.record_event(
            segment_id="seg-1",
            start_fraction=start_fraction,
            end_fraction=end_fraction,
            start_seconds=act.start,
            end_seconds=act.end,
            objective=f"{act.composition} composition: {act.excerpt[:100]}",
            visual_type=_visual_type(act.composition),
            key_terms=_terms(act.excerpt),
            excerpt=act.excerpt,
            action_ids=action_ids,
        )
    return VisualSpec(
        instructions=[
            "Narrated visual-design pilot",
            *[
                f"{event.start_seconds:.1f}-{event.end_seconds:.1f}s: {event.visual_type}"
                for event in builder.events
            ],
        ],
        text_elements=[],
        drawing_steps=[event.objective for event in builder.events],
        drawing_actions=builder.actions,
        story_events=builder.events,
        highlight_cues=[],
    )


def _extract_frames(
    ffmpeg: str, video: Path, destination: Path, duration: float
) -> list[dict[str, object]]:
    fractions = (0.03, 0.12, 0.25, 0.40, 0.55, 0.70, 0.85, 0.97)
    destination.mkdir(parents=True, exist_ok=True)
    frames = []
    for fraction in fractions:
        seconds = max(0.0, min(duration - 0.1, duration * fraction))
        path = destination / f"frame_{int(fraction * 100):02d}.png"
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-v",
                "error",
                "-ss",
                f"{seconds:.3f}",
                "-i",
                str(video),
                "-frames:v",
                "1",
                str(path),
            ],
            check=True,
        )
        frames.append(
            {
                "fraction": fraction,
                "seconds": round(seconds, 3),
                "path": str(path.relative_to(ROOT)),
            }
        )
    return frames


def _contact_sheet(
    frames: list[dict[str, object]], destination: Path, label: str
) -> None:
    thumbs = [Image.open(ROOT / frame["path"]).convert("RGB") for frame in frames]
    thumb_w, thumb_h = 480, 270
    sheet = Image.new("RGB", (4 * thumb_w, 2 * (thumb_h + 22)), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    for index, (frame, image) in enumerate(zip(frames, thumbs)):
        x = (index % 4) * thumb_w
        y = (index // 4) * (thumb_h + 22)
        sheet.paste(image.resize((thumb_w, thumb_h)), (x, y))
        draw.text(
            (x + 5, y + thumb_h + 4),
            f"{label} {frame['seconds']}s",
            fill=(0, 0, 0),
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(destination)


def _comparison_sheet(
    en_frames: list[dict[str, object]],
    ar_frames: list[dict[str, object]],
    destination: Path,
) -> None:
    thumb_w, thumb_h = 360, 203
    sheet = Image.new("RGB", (4 * thumb_w, 2 * (thumb_h + 22)), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    for row, (label, frames) in enumerate(
        (("English", en_frames), ("Arabic", ar_frames))
    ):
        for index, frame in enumerate(frames[:4]):
            image = Image.open(ROOT / frame["path"]).convert("RGB")
            x = index * thumb_w
            y = row * (thumb_h + 22)
            sheet.paste(image.resize((thumb_w, thumb_h)), (x, y))
            draw.text(
                (x + 5, y + thumb_h + 4),
                f"{label} {frame['seconds']}s",
                fill=(0, 0, 0),
            )
    destination.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(destination)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        default=str(ROOT / "artifacts/visual_design_upgrade/pilot-v2"),
    )
    parser.add_argument("--skip-render", action="store_true")
    args = parser.parse_args(argv)
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise SystemExit("ffmpeg and ffprobe are required")
    media = FFmpegTools(ffmpeg, ffprobe)
    media.ensure_available()
    pilots = _build_pilots()
    manifest: dict[str, object] = {"pilots": {}}
    rendered = {}
    for key, pilot in pilots.items():
        pilot_dir = output / key
        pilot_dir.mkdir(parents=True, exist_ok=True)
        source_excerpt = pilot_dir / "source_excerpt.wav"
        audio = _extract_audio(
            ffmpeg,
            pilot.source_audio,
            source_excerpt,
            pilot.start,
            pilot.end,
        )
        duration = float(audio["duration_seconds"])
        visual = _build_visual(pilot)
        scene = SceneSpec(
            scene_id="pilot",
            scene_index=0,
            title=pilot.title,
            learning_objective="Evaluate a narrated semantic composition pilot.",
            narration=pilot.transcript,
            speech_narration=pilot.transcript,
            narration_segments=[
                {
                    "segment_id": "seg-1",
                    "text": pilot.transcript,
                    "speech_text": pilot.transcript,
                    "visual_text": pilot.transcript,
                    "estimated_duration_seconds": duration,
                }
            ],
            visual=visual,
            target_duration_seconds=duration,
            language=pilot.language,
        )
        record = {
            "key": key,
            "language": pilot.language,
            "title": pilot.title,
            "audio": audio,
            "duration_seconds": round(duration, 3),
            "transcript": pilot.transcript,
            "acts": [
                {
                    "start_seconds": act.start,
                    "end_seconds": act.end,
                    "composition": act.composition,
                    "visual_type": _visual_type(act.composition),
                    "excerpt": act.excerpt,
                }
                for act in pilot.acts
            ],
            "captions": [
                {"text": text, "start_seconds": start}
                for text, start in pilot.captions
            ],
            "action_count": len(visual.drawing_actions),
            "story_events": len(visual.story_events),
        }
        if not args.skip_render:
            narrator = PreRecordedNarrator({"pilot": source_excerpt}, language=pilot.language)
            narrator.current_scene_id = "pilot"
            provider = DeterministicWhiteboardProvider(
                media, narrator, width=WIDTH, height=HEIGHT, fps=FPS
            )
            request = GenerationRequest(
                job_id=f"pilot-{key}",
                scene=scene,
                requested_duration_seconds=duration,
                selected_duration_seconds=duration,
                scene_count=1,
                output_dir=pilot_dir,
                timeout_seconds=1800.0,
                idempotency_key=f"pilot-{key}",
            )
            clip = provider.generate(request)
            video_path = pilot_dir / "pilot.mp4"
            if clip.video_path.resolve() != video_path.resolve():
                shutil.copyfile(clip.video_path, video_path)
            info = media.probe(video_path)
            frames = _extract_frames(ffmpeg, video_path, pilot_dir / "frames", duration)
            _contact_sheet(frames, pilot_dir / "contact_sheet.png", key)
            record.update(
                {
                    "video_path": str(video_path.relative_to(ROOT)),
                    "video_duration_seconds": round(info.duration_seconds, 3),
                    "video": {
                        "width": info.video.width if info.video else None,
                        "height": info.video.height if info.video else None,
                        "fps": FPS,
                        "has_audio": info.audio is not None,
                    },
                    "frames": frames,
                    "contact_sheet": str(
                        (pilot_dir / "contact_sheet.png").relative_to(ROOT)
                    ),
                    "audio_reuse": narrator.reuse_manifest(),
                }
            )
            rendered[key] = frames
        manifest["pilots"][key] = record
    if len(rendered) == 2:
        _comparison_sheet(
            rendered["en"],
            rendered["ar-EG"],
            output / "comparison_sheet.png",
        )
    (output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps({"output": str(output), "pilots": list(manifest["pilots"])}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
