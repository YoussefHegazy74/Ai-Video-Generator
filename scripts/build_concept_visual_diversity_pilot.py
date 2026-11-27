#!/usr/bin/env python
"""Build English and Egyptian Arabic concept-diversity pilots from approved audio.

The pilot deliberately uses one real narration sentence per concept so that the
right-side composition is evaluated against the actual concept, not synthetic
labels. Audio is cut from the preserved approved per-scene WAVs at detected
silence boundaries; no TTS is called.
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
    _premium_focus_actions,
    _professional_composition,
    _professionalize_actions,
    _terms,
)
from ai_video_generator.video.concept_registry import concept_by_id  # noqa: E402
from ai_video_generator.video.generation_contract import SceneSpec  # noqa: E402
from ai_video_generator.video.media_probe import FFmpegTools  # noqa: E402
from ai_video_generator.video.professional_quality import (  # noqa: E402
    evaluate_professional_scenes,
)
from ai_video_generator.video.visual_coverage import analyze_video_frames  # noqa: E402
from ai_video_generator.video.visual_diversity import (  # noqa: E402
    evaluate_visual_diversity,
)

WIDTH = 960
HEIGHT = 540
FPS = 15
GAP_SECONDS = 0.25
_SENTENCE_RE = re.compile(r"(?<=[.!?؟])\s+|\n+")


@dataclass(frozen=True, slots=True)
class ConceptEntry:
    concept_id: str
    scene_id: str
    segment_id: str
    marker: str


EN_ENTRIES = (
    ConceptEntry("data_collection", "scene-005", "seg-1", "Collect data that match"),
    ConceptEntry("data_preprocessing", "scene-004", "seg-1", "A clean pipeline splits first"),
    ConceptEntry("dataset", "scene-001", "seg-3", "A dataset is a collection of examples"),
    ConceptEntry("linear_regression", "scene-001", "seg-5", "We fit a simple linear regression"),
    ConceptEntry("classification", "scene-002", "seg-1", "Classification predicts a category"),
    ConceptEntry("neural_network", "scene-003", "seg-1", "A neural network is a flexible model"),
    ConceptEntry("training", "scene-003", "seg-5", "A small training loop makes the mechanics concrete"),
    ConceptEntry("overfitting", "scene-003", "seg-4", "Overfitting means learning details"),
    ConceptEntry("evaluation_metrics", "scene-004", "seg-3", "Regression metrics include"),
    ConceptEntry("confusion_matrix", "scene-004", "seg-2", "A confusion matrix separates"),
    ConceptEntry("precision_recall", "scene-004", "seg-5", "Precision is fifteen divided"),
    ConceptEntry("gradient_descent", "scene-003", "seg-2", "Gradient descent computes"),
    ConceptEntry("clustering", "scene-002", "seg-3", "Clustering groups samples"),
    ConceptEntry("deployment", "scene-005", "seg-4", "Deployment adds latency"),
    ConceptEntry("inference", "scene-003", "seg-1", "Inference is using the trained model"),
    ConceptEntry("generalization", "scene-003", "seg-4", "Generalization is the ability"),
    ConceptEntry("leakage", "scene-004", "seg-1", "Data leakage occurs"),
    ConceptEntry("bias", "scene-004", "seg-4", "Bias can enter"),
)

AR_ENTRIES = (
    ConceptEntry("data_collection", "scene-001", "seg-11", "جمع الـ Labels مكلف"),
    ConceptEntry("data_preprocessing", "scene-002", "seg-12", "لازم الـ Preprocessing يتعمل"),
    ConceptEntry("dataset", "scene-001", "seg-3", "الـ Dataset مجموعة من الأمثلة"),
    ConceptEntry("linear_regression", "scene-001", "seg-7", "بنfit Linear Regression"),
    ConceptEntry("classification", "scene-001", "seg-5", "الـ Classification بيتوقع فئة"),
    ConceptEntry("neural_network", "scene-002", "seg-1", "الـ Neural Network Model مرن"),
    ConceptEntry("training", "scene-002", "seg-5", "تعالوا نشوف Training Loop"),
    ConceptEntry("overfitting", "scene-002", "seg-4", "الـ Overfitting معناه"),
    ConceptEntry("evaluation_metrics", "scene-002", "seg-11", "التقييم الجيد بيجمع"),
    ConceptEntry("confusion_matrix", "scene-002", "seg-10", "خلينا نحسب Confusion Matrix"),
    ConceptEntry("precision_recall", "scene-002", "seg-10", "الـ Precision = 15"),
    ConceptEntry("gradient_descent", "scene-002", "seg-2", "الـ Gradient Descent بيحسب"),
    ConceptEntry("clustering", "scene-001", "seg-6", "الـ Clustering بيجمع"),
    ConceptEntry("deployment", "scene-003", "seg-4", "النشر بيضيف Latency"),
    ConceptEntry("inference", "scene-002", "seg-1", "الـ Inference هو استخدام"),
    ConceptEntry("generalization", "scene-001", "seg-10", "الـ Generalization هي الاختبار"),
    ConceptEntry("leakage", "scene-002", "seg-9", "الـ Data Leakage بيحصل"),
    ConceptEntry("bias", "scene-003", "seg-6", "جودة الـ Data والـ Bias"),
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_RE.split(text) if part.strip()]


def _find_entry(
    payload: dict, entry: ConceptEntry
) -> tuple[dict, dict, str, int, int]:
    scene = next(item for item in payload["scenes"] if item["scene_id"] == entry.scene_id)
    segment = next(
        item for item in scene["narration_segments"] if item["segment_id"] == entry.segment_id
    )
    sentences = _sentences(segment["text"])
    for index, sentence in enumerate(sentences):
        if entry.marker.casefold() in sentence.casefold():
            return scene, segment, sentence, index, len(sentences)
    raise RuntimeError(f"marker not found: {entry.marker!r}")


def _silences(audio: Path) -> list[tuple[float, float]]:
    result = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-nostats", "-i", str(audio),
            "-af", "silencedetect=noise=-35dB:d=0.10", "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    starts = [float(value) for value in re.findall(r"silence_start: ([0-9.]+)", result.stderr)]
    ends = [float(value) for value in re.findall(r"silence_end: ([0-9.]+)", result.stderr)]
    return list(zip(starts, ends))


def _snap(value: float, choices: list[float], tolerance: float) -> float | None:
    if not choices:
        return None
    closest = min(choices, key=lambda item: abs(item - value))
    return closest if abs(closest - value) <= tolerance else None


def _clip_for_entry(
    entry: ConceptEntry,
    *,
    payload: dict,
    scene_audio: dict[str, Path],
    output: Path,
    ffmpeg: str,
) -> dict:
    scene, segment, sentence, sentence_index, sentence_count = _find_entry(payload, entry)
    audio = scene_audio[entry.scene_id]
    with wave.open(str(audio), "rb") as handle:
        scene_duration = handle.getnframes() / handle.getframerate()
    segments = scene["narration_segments"]
    estimates = [float(item.get("estimated_duration_seconds") or 0.0) for item in segments]
    total_est = max(1e-6, sum(estimates))
    offset_est = sum(estimates[: segments.index(segment)])
    seg_start = scene_duration * offset_est / total_est
    seg_duration = scene_duration * estimates[segments.index(segment)] / total_est
    sentence_lengths = [max(1, len(part)) for part in _sentences(segment["text"])]
    before_chars = sum(sentence_lengths[:sentence_index])
    total_chars = max(1, sum(sentence_lengths))
    sentence_start = seg_start + seg_duration * before_chars / total_chars
    sentence_end = seg_start + seg_duration * (before_chars + sentence_lengths[sentence_index]) / total_chars
    silences = _silences(audio)
    silence_ends = [end for _, end in silences]
    silence_starts = [start for start, _ in silences]
    snapped_start = _snap(sentence_start, silence_ends, 2.0)
    snapped_end = _snap(sentence_end, silence_starts, 2.2)
    start = max(0.0, snapped_start if snapped_start is not None else sentence_start)
    end = min(scene_duration, snapped_end if snapped_end is not None else sentence_end)
    if end - start < 2.5:
        end = min(scene_duration, start + max(2.5, sentence_end - sentence_start))
    if end - start > 16.0:
        end = start + 16.0
    duration = max(1.0, end - start)
    clip = output / f"{entry.concept_id}.wav"
    subprocess.run(
        [
            ffmpeg, "-y", "-v", "error", "-ss", f"{start:.3f}",
            "-t", f"{duration:.3f}", "-i", str(audio),
            "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(clip),
        ],
        check=True,
    )
    with wave.open(str(clip), "rb") as handle:
        actual = handle.getnframes() / handle.getframerate()
        pcm = handle.readframes(handle.getnframes())
    return {
        "concept_id": entry.concept_id,
        "scene_id": entry.scene_id,
        "segment_id": entry.segment_id,
        "sentence": sentence,
        "sentence_index": sentence_index,
        "sentence_count": sentence_count,
        "scene_audio": str(audio.relative_to(ROOT)),
        "source_scene_start": round(start, 3),
        "source_scene_end": round(end, 3),
        "clip_path": str(clip.relative_to(ROOT)),
        "clip_sha256": _sha256(clip),
        "clip_pcm_sha256": hashlib.sha256(pcm).hexdigest(),
        "duration_seconds": round(actual, 3),
        "boundary_method": "silence-snapped estimate from approved narration",
    }


def _concat_clips(clips: list[Path], destination: Path) -> float:
    with wave.open(str(clips[0]), "rb") as handle:
        params = handle.getparams()
    silence = b"\x00\x00" * int(params.framerate * GAP_SECONDS)
    with wave.open(str(destination), "wb") as out:
        out.setparams(params)
        for index, clip in enumerate(clips):
            with wave.open(str(clip), "rb") as handle:
                out.writeframes(handle.readframes(handle.getnframes()))
            if index < len(clips) - 1:
                out.writeframes(silence)
    with wave.open(str(destination), "rb") as handle:
        return handle.getnframes() / handle.getframerate()


def _build_visual(entries: list[dict], destination: Path, language: str) -> tuple:
    duration = sum(item["duration_seconds"] for item in entries) + GAP_SECONDS * (len(entries) - 1)
    builder = _Builder("concept-diversity", reveal_fraction=0.84)
    cursor = 0.0
    event_rows = []
    for index, item in enumerate(entries):
        definition = concept_by_id(item["concept_id"])
        if definition is None:
            raise RuntimeError(f"unknown concept {item['concept_id']}")
        clip_duration = item["duration_seconds"]
        start = cursor / duration
        end = (cursor + clip_duration) / duration
        _panel_fill(
            builder,
            event_id=f"bg{index}",
            segment_id=f"seg-{index:02d}",
            start=start,
            end=end,
            instant=True,
            fill="#FFFFFF",
            border="#DCE3EE",
        )
        terms = _terms(item["sentence"])
        focus_ids = _premium_focus_actions(
            builder,
            event_id=f"bg{index}",
            segment_id=f"seg-{index:02d}",
            text=item["sentence"],
            kind=definition.composition,
            start=start,
            end=end,
            language=language,
            beat_number=index + 1,
            terms=terms,
            rapid_text=True,
        )
        builder.instant_remaining = 2
        before = len(builder.actions)
        _professional_composition(
            builder,
            definition.composition,
            f"seg-{index:02d}",
            start,
            end,
            item["sentence"],
            terms,
            language=language,
        )
        _professionalize_actions(builder, before, start, end)
        action_ids = focus_ids + [
            action.action_id for action in builder.actions[before:]
        ]
        builder.record_event(
            segment_id=f"seg-{index:02d}",
            start_fraction=start,
            end_fraction=end,
            start_seconds=cursor,
            end_seconds=cursor + clip_duration,
            objective=f"{definition.composition} visual: {item['sentence'][:120]}",
            visual_type={
                "data_collection": "workflow",
                "preprocessing": "workflow",
                "feature_engineering": "workflow",
                "linear_regression": "chart",
                "classification": "chart",
                "gradient_descent": "chart",
                "training": "workflow",
                "inference": "workflow",
                "generalization": "chart",
                "leakage": "workflow",
                "precision_recall": "chart",
                "confusion_matrix": "chart",
                "clustering": "illustration",
                "deployment": "workflow",
                "dataset": "concept",
            }.get(definition.concept_id, "concept"),
            key_terms=terms,
            excerpt=item["sentence"],
            action_ids=action_ids,
            concept=definition.label,
            concept_id=definition.concept_id,
            composition_family=definition.family,
            relationships=definition.relationships,
            expected_understanding=item["sentence"],
            visual_intent=definition.purpose,
            semantic_source="narration+design",
        )
        event_rows.append(
            {
                **item,
                "concept": definition.label,
                "composition": definition.composition,
                "family": definition.family,
                "start_seconds": round(cursor, 3),
                "end_seconds": round(cursor + clip_duration, 3),
            }
        )
        cursor += clip_duration + GAP_SECONDS

    from ai_video_generator.video.generation_contract import VisualSpec

    visual = VisualSpec(
        background_color="#FBFAF6",
        accent_color="#1D4ED8",
        instructions=["Concept visual diversity pilot"],
        text_elements=[],
        drawing_steps=[event.objective for event in builder.events],
        drawing_actions=builder.actions,
        story_events=builder.events,
        highlight_cues=[],
    )
    return visual, builder, event_rows, duration


def _frames(video: Path, entries: list[dict], ffmpeg: str, destination: Path) -> list[dict]:
    destination.mkdir(parents=True, exist_ok=True)
    frames = []
    for index, item in enumerate(entries):
        seconds = item["start_seconds"] + item["duration_seconds"] * 0.72
        path = destination / f"{index:02d}_{item['concept_id']}.png"
        subprocess.run(
            [
                ffmpeg, "-y", "-v", "error", "-ss", f"{seconds:.3f}",
                "-i", str(video), "-frames:v", "1", str(path),
            ],
            check=True,
        )
        frames.append({"concept_id": item["concept_id"], "seconds": round(seconds, 3), "path": str(path.relative_to(ROOT))})
    return frames


def _contact_sheet(frames: list[dict], destination: Path) -> None:
    tw, th = 400, 225
    cols = 3
    rows = (len(frames) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * (th + 22)), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 12)
    for index, frame in enumerate(frames):
        image = Image.open(ROOT / frame["path"]).convert("RGB").resize((tw, th))
        x = (index % cols) * tw
        y = (index // cols) * (th + 22)
        sheet.paste(image, (x, y))
        draw.text((x + 5, y + th + 4), f"{index:02d} {frame['concept_id']} {frame['seconds']}s", fill=(0, 0, 0), font=font)
    sheet.save(destination)


def _progression(video: Path, entries: list[dict], ffmpeg: str, destination: Path) -> None:
    choose = [item for item in entries if item["concept_id"] in {"data_collection", "preprocessing", "linear_regression", "gradient_descent", "confusion_matrix", "deployment"}][:6]
    tw, th = 400, 225
    sheet = Image.new("RGB", (3 * tw, len(choose) * (th + 22)), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 12)
    for row, item in enumerate(choose):
        for col, fraction in enumerate((0.10, 0.40, 0.75)):
            seconds = item["start_seconds"] + item["duration_seconds"] * fraction
            path = destination.parent / "progression_frames" / f"{item['concept_id']}_{int(fraction*100)}.png"
            path.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{seconds:.3f}", "-i", str(video), "-frames:v", "1", str(path)], check=True)
            image = Image.open(path).convert("RGB").resize((tw, th))
            x = col * tw
            y = row * (th + 22)
            sheet.paste(image, (x, y))
            draw.text((x + 5, y + th + 4), f"{item['concept_id']} {fraction:.0%}", fill=(0, 0, 0), font=font)
    sheet.save(destination)


def _before_after(video: Path, entries: list[dict], baseline: Path, ffmpeg: str, destination: Path) -> None:
    choose = [item for item in entries if item["concept_id"] in {"data_collection", "preprocessing", "linear_regression", "confusion_matrix"}]
    tw, th = 480, 270
    sheet = Image.new("RGB", (2 * tw, len(choose) * (th + 26)), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 13)
    for row, item in enumerate(choose):
        new_path = destination.parent / "before_after_frames" / f"{item['concept_id']}_new.png"
        old_path = destination.parent / "before_after_frames" / f"{item['concept_id']}_old.png"
        new_path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{item['start_seconds'] + item['duration_seconds']*0.7:.3f}", "-i", str(video), "-frames:v", "1", str(new_path)], check=True)
        # Source absolute time in the old full production video.
        old_time = item.get("source_absolute_seconds", item.get("scene_start_absolute", 0.0) + item["source_scene_start"])
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{old_time:.3f}", "-i", str(baseline), "-frames:v", "1", str(old_path)], check=True)
        for col, (label, path) in enumerate((("V3 BASELINE", old_path), ("DIVERSITY PILOT", new_path))):
            image = Image.open(path).convert("RGB").resize((tw, th))
            x = col * tw
            y = row * (th + 26)
            sheet.paste(image, (x, y))
            draw.text((x + 6, y + th + 5), f"{label}  {item['concept_id']}", fill=(0, 0, 0), font=font)
    sheet.save(destination)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(ROOT / "artifacts/concept_visual_diversity_pilot"))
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
    manifest = {"pilots": {}}
    for language, entries, job, baseline, scene_set_path, asm_path in (
        (
            "en", EN_ENTRIES, "ml-english-30min-20261125-professional-v3-final",
            ROOT / "artifacts/final_videos/machine-learning-english-professional-v3/final.mp4",
            ROOT / "artifacts/final_videos/machine-learning-english-professional-v3/scene_set.json",
            ROOT / "artifacts/jobs/ml-english-30min-20261125-professional-v3-final/final/assembly_manifest.json",
        ),
        (
            "ar-EG", AR_ENTRIES, "ml-arabic-30min-20261125-professional-v3-final",
            ROOT / "artifacts/final_videos/machine-learning-arabic-professional-v3/final.mp4",
            ROOT / "artifacts/final_videos/machine-learning-arabic-professional-v3/scene_set.json",
            ROOT / "artifacts/jobs/ml-arabic-30min-20261125-professional-v3-final/final/assembly_manifest.json",
        ),
    ):
        pilot_dir = output / language
        pilot_dir.mkdir(parents=True, exist_ok=True)
        payload = json.loads(scene_set_path.read_text())
        assembly = json.loads(asm_path.read_text())
        starts = {}
        cursor = float(assembly.get("options", {}).get("intro_duration_seconds", 2.5))
        for scene in assembly["scenes"]:
            starts[scene["scene_id"]] = cursor
            cursor += float(scene["duration_seconds"])
        scene_audio = {
            scene["scene_id"]: ROOT / "artifacts/visual_storytelling_upgrade" / job / "audio" / f"{scene['scene_id']}.wav"
            for scene in payload["scenes"]
        }
        clip_dir = pilot_dir / "audio_clips"
        clip_dir.mkdir(parents=True, exist_ok=True)
        clips = []
        for entry in entries:
            record = _clip_for_entry(entry, payload=payload, scene_audio=scene_audio, output=clip_dir, ffmpeg=ffmpeg)
            record["scene_start_absolute"] = starts[entry.scene_id]
            record["source_absolute_seconds"] = starts[entry.scene_id] + record["source_scene_start"]
            clips.append(record)
        concat_wav = pilot_dir / "pilot_approved_concat.wav"
        duration = _concat_clips([ROOT / item["clip_path"] for item in clips], concat_wav)
        visual, builder, event_rows, timeline = _build_visual(clips, pilot_dir, language)
        narration = " ".join(item["sentence"] for item in clips)
        scene = SceneSpec(
            scene_id="pilot",
            scene_index=0,
            title="Concept Visual Diversity Pilot",
            learning_objective="Validate concept-specific visual diversity.",
            narration=narration,
            speech_narration=narration,
            narration_segments=[
                {
                    "segment_id": f"seg-{index:02d}",
                    "text": item["sentence"],
                    "speech_text": item["sentence"],
                    "visual_text": item["sentence"],
                    "estimated_duration_seconds": item["duration_seconds"],
                }
                for index, item in enumerate(clips)
            ],
            visual=visual,
            target_duration_seconds=duration,
            language=language,
        )
        text_records = None
        coverage = None
        if not args.skip_render:
            narrator = PreRecordedNarrator({"pilot": concat_wav}, language=language)
            narrator.current_scene_id = "pilot"
            provider = DeterministicWhiteboardProvider(
                media, narrator, width=WIDTH, height=HEIGHT, fps=FPS,
                premium_visuals=True,
            )
            text_records = provider.audit_scene_text(scene)
            request = GenerationRequest(
                job_id=f"concept-diversity-{language}",
                scene=scene,
                requested_duration_seconds=duration,
                selected_duration_seconds=duration,
                scene_count=1,
                output_dir=pilot_dir,
                timeout_seconds=1800.0,
                idempotency_key=f"concept-diversity-{language}",
            )
            clip = provider.generate(request)
            video = pilot_dir / "pilot.mp4"
            if clip.video_path.resolve() != video.resolve():
                shutil.copyfile(clip.video_path, video)
            info = media.probe(video)
            coverage = analyze_video_frames(video)
            frames = _frames(video, event_rows, ffmpeg, pilot_dir / "frames")
            _contact_sheet(frames, pilot_dir / "contact_sheet.png")
            _progression(video, event_rows, ffmpeg, pilot_dir / "progression.png")
            _before_after(video, event_rows, baseline, ffmpeg, pilot_dir / "before_after.png")
            manifest["pilots"][language] = {
                "video_path": str(video.relative_to(ROOT)),
                "duration_seconds": round(info.duration_seconds, 3),
                "audio": {
                    "concat_path": str(concat_wav.relative_to(ROOT)),
                    "concat_sha256": _sha256(concat_wav),
                    "clips": clips,
                    "synthesized": False,
                },
                "events": event_rows,
                "frames": frames,
                "coverage": coverage.to_dict(),
                "contact_sheet": str((pilot_dir / "contact_sheet.png").relative_to(ROOT)),
                "progression": str((pilot_dir / "progression.png").relative_to(ROOT)),
                "before_after": str((pilot_dir / "before_after.png").relative_to(ROOT)),
                "text_integrity": text_records,
                "action_count": len(builder.actions),
            }
        if text_records is not None:
            quality = evaluate_professional_scenes([scene], text_records_by_scene={"pilot": text_records})
            diversity = evaluate_visual_diversity([scene])
            (pilot_dir / "professional_quality.json").write_text(json.dumps(quality.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
            (pilot_dir / "professional_quality.md").write_text(quality.to_markdown(), encoding="utf-8")
            (pilot_dir / "visual_diversity.json").write_text(json.dumps(diversity.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
            (pilot_dir / "visual_diversity.md").write_text(diversity.to_markdown(), encoding="utf-8")
            (pilot_dir / "text_integrity.json").write_text(json.dumps(text_records, ensure_ascii=False, indent=2), encoding="utf-8")
            manifest["pilots"][language]["quality"] = quality.to_dict()
            manifest["pilots"][language]["diversity"] = diversity.to_dict()
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(output), "pilots": list(manifest["pilots"])}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
