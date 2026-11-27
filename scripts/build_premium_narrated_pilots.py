#!/usr/bin/env python
"""Render short premium narrated pilots from approved audio only.

The pilot source windows and audio extraction are shared with the existing
pilot-v2 builder. No TTS is called; the learned narrator copies the approved
PCM window byte-for-byte.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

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
    _calibration,
    _data_quality,
    _error_analysis,
    _panel_fill,
    _premium_composition,
    _premium_focus_actions,
    _premium_house,
    _premium_metrics,
    _professionalize_actions,
    _split,
    _subgroup_gap,
    _summary,
    _terms,
)
from ai_video_generator.video.generation_contract import SceneSpec  # noqa: E402
from ai_video_generator.video.media_probe import FFmpegTools  # noqa: E402
from ai_video_generator.video.visual_coverage import analyze_video_frames  # noqa: E402
from scripts.build_narrated_visual_pilots import (  # noqa: E402
    Pilot,
    _build_pilots,
    _extract_audio,
)

WIDTH = 960
HEIGHT = 540
FPS = 15
REVEAL = 0.42

_ACT_TO_KIND = {
    "house": "house",
    "house_features": "house",
    "price_label": "house",
    "split": "split",
    "workflow": "workflow",
    "metrics": "metrics",
    "error_analysis": "chart",
    "data_quality": "dataset",
    "comparison": "comparison",
    "spam_compare": "comparison",
    "confusion": "confusion",
    "calibration": "calibration",
    "subgroup_gap": "chart",
    "summary": "summary",
    "concept": "concept",
}

_VISUAL_TYPE = {
    "house": "illustration",
    "split": "chart",
    "workflow": "workflow",
    "metrics": "chart",
    "chart": "chart",
    "dataset": "concept",
    "comparison": "comparison",
    "confusion": "chart",
    "calibration": "chart",
    "summary": "summary",
    "concept": "concept",
}


def _build_premium_visual(pilot: Pilot, *, professional: bool = False):
    duration = pilot.end - pilot.start
    builder = _Builder(
        "professional-pilot" if professional else "premium-pilot",
        reveal_fraction=0.84 if professional else REVEAL,
    )
    for act in pilot.acts:
        kind = _ACT_TO_KIND[act.composition]
        start_fraction = act.start / duration
        end_fraction = act.end / duration
        _panel_fill(
            builder,
            event_id=f"bg-{int(act.start)}",
            segment_id="seg-1",
            start=start_fraction,
            end=end_fraction,
            instant=True,
            fill="#FFFFFF",
            border="#DCE3EE",
        )
        terms = _terms(act.excerpt)
        focus_ids = _premium_focus_actions(
            builder,
            event_id=f"bg-{int(act.start)}",
            segment_id="seg-1",
            text=act.excerpt,
            kind=kind,
            start=start_fraction,
            end=end_fraction,
            language=pilot.language,
            beat_number=len(builder.events) + 1,
            terms=terms,
            rapid_text=professional,
        )
        builder.instant_remaining = 2
        before = len(builder.actions)
        lowered = act.excerpt.casefold()
        if act.composition == "error_analysis":
            _error_analysis(
                builder,
                "seg-1",
                start_fraction,
                end_fraction,
                act.excerpt,
                terms,
                language=pilot.language,
            )
        elif kind == "house":
            _premium_house(
                builder,
                "seg-1",
                start_fraction,
                end_fraction,
                act.excerpt,
                terms,
                language=pilot.language,
                show_prediction=act.composition == "price_label"
                or any(
                    term in lowered
                    for term in ("predict", "prediction", "estimate", "fit", "regression", "error")
                ),
            )
        elif kind == "split":
            _split(builder, "seg-1", start_fraction, end_fraction, act.excerpt, terms)
        elif kind == "metrics":
            _premium_metrics(
                builder,
                "seg-1",
                start_fraction,
                end_fraction,
                act.excerpt,
                terms,
                mae_only=(
                    ("mae" in lowered or "mean absolute error" in lowered)
                    and not any(
                        term in lowered
                        for term in ("rmse", "root mean squared", "mean squared", "mse")
                    )
                ),
                language=pilot.language,
            )
        elif kind == "error_analysis":
            _error_analysis(
                builder,
                "seg-1",
                start_fraction,
                end_fraction,
                act.excerpt,
                terms,
                language=pilot.language,
            )
        elif kind == "dataset":
            _data_quality(
                builder,
                "seg-1",
                start_fraction,
                end_fraction,
                act.excerpt,
                terms,
                language=pilot.language,
            )
        elif kind == "calibration":
            _calibration(
                builder,
                "seg-1",
                start_fraction,
                end_fraction,
                act.excerpt,
                terms,
                language=pilot.language,
            )
        elif kind == "chart" and act.composition == "subgroup_gap":
            _subgroup_gap(
                builder,
                "seg-1",
                start_fraction,
                end_fraction,
                act.excerpt,
                terms,
                language=pilot.language,
            )
        elif kind == "summary":
            _summary(
                builder,
                "seg-1",
                start_fraction,
                end_fraction,
                act.excerpt,
                terms,
                labels=(
                    ("مصفوفة الارتباك", "المجموعات", "المعايرة")
                    if pilot.language.startswith("ar")
                    else ("Confusion matrix", "Subgroups", "Calibration")
                ),
            )
        else:
            _premium_composition(
                builder,
                kind,
                "seg-1",
                start_fraction,
                end_fraction,
                act.excerpt,
                terms,
                language=pilot.language,
            )
        if professional:
            _professionalize_actions(
                builder, before, start_fraction, end_fraction
            )
        action_ids = focus_ids + [
            action.action_id for action in builder.actions[before:]
        ]
        builder.record_event(
            segment_id="seg-1",
            start_fraction=start_fraction,
            end_fraction=end_fraction,
            start_seconds=act.start,
            end_seconds=act.end,
            objective=f"Premium {act.composition}: {act.excerpt[:100]}",
            visual_type=_VISUAL_TYPE[kind],
            key_terms=terms,
            excerpt=act.excerpt,
            action_ids=action_ids,
        )
    return builder


def _frames(ffmpeg: str, video: Path, pilot: Pilot, destination: Path) -> list[dict]:
    destination.mkdir(parents=True, exist_ok=True)
    times = []
    for act in pilot.acts:
        times.append(act.start + (act.end - act.start) * 0.62)
    times.append(min(pilot.end - pilot.start - 0.2, pilot.end - pilot.start - 0.2))
    frames = []
    for index, seconds in enumerate(times):
        path = destination / f"frame_{index:02d}.png"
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
                "seconds": round(seconds, 3),
                "path": str(path.relative_to(ROOT)),
            }
        )
    return frames


def _contact(frames: list[dict], destination: Path, label: str) -> None:
    tw, th = 480, 270
    cols = 4
    rows = (len(frames) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * (th + 26)), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 14)
    for index, frame in enumerate(frames):
        image = Image.open(ROOT / frame["path"]).convert("RGB")
        x = (index % cols) * tw
        y = (index // cols) * (th + 26)
        sheet.paste(image.resize((tw, th)), (x, y))
        draw.text((x + 6, y + th + 5), f"{label}  {frame['seconds']}s", fill=(15, 23, 42), font=font)
    destination.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(destination)


def _before_after_pilots(manifest: dict[str, object], output: Path, ffmpeg: str) -> None:
    timestamps = {
        "en": (5.0, 30.0, 64.0),
        "ar-EG": (10.0, 40.0, 60.0),
    }
    tw, th = 480, 270
    sheet = Image.new("RGB", (3 * tw, 4 * (th + 26)), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 14
    )
    row_index = 0
    for key in ("en", "ar-EG"):
        pilot = manifest["pilots"][key]
        new_video = ROOT / pilot["video_path"]
        old_video = ROOT / "artifacts/visual_design_upgrade/pilot-v2" / key / "pilot.mp4"
        for label, source in (("BEFORE", old_video), ("PREMIUM", new_video)):
            for column, seconds in enumerate(timestamps[key]):
                destination = (
                    output
                    / "comparison_frames"
                    / f"{key}_{label.lower()}_{int(seconds):03d}.png"
                )
                destination.parent.mkdir(parents=True, exist_ok=True)
                subprocess.run(
                    [
                        ffmpeg, "-y", "-v", "error", "-ss", f"{seconds:.3f}",
                        "-i", str(source), "-frames:v", "1", str(destination),
                    ],
                    check=True,
                )
                image = Image.open(destination).convert("RGB")
                x = column * tw
                y = row_index * (th + 26)
                sheet.paste(image.resize((tw, th)), (x, y))
                draw.text(
                    (x + 6, y + th + 5),
                    f"{label}  {key}  {seconds:.0f}s",
                    fill=(15, 23, 42),
                    font=font,
                )
            row_index += 1
    sheet.save(output / "before_after_comparison.png")

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        default=str(ROOT / "artifacts/premium_visual_upgrade/pilots"),
    )
    parser.add_argument(
        "--professional",
        action="store_true",
        help="Apply professional-v3 motion and progressive reveal timing.",
    )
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
    comparison_frames: dict[str, list[dict]] = {}
    for key, pilot in pilots.items():
        pilot_dir = output / key
        pilot_dir.mkdir(parents=True, exist_ok=True)
        source_excerpt = pilot_dir / "source_excerpt.wav"
        audio = _extract_audio(ffmpeg, pilot.source_audio, source_excerpt, pilot.start, pilot.end)
        duration = float(audio["duration_seconds"])
        builder = _build_premium_visual(pilot, professional=args.professional)
        scene = SceneSpec(
            scene_id="premium-pilot",
            scene_index=0,
            title=pilot.title,
            learning_objective="Review premium visual and narration synchronization.",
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
            visual={
                "background_color": "#FBFAF6",
                "accent_color": "#1D4ED8",
                "instructions": ["Premium narrated pilot"],
                "text_elements": [],
                "drawing_steps": [event.objective for event in builder.events],
                "drawing_actions": [action.model_dump(mode="json") for action in builder.actions],
                "story_events": [event.model_dump(mode="json") for event in builder.events],
                "highlight_cues": [],
            },
            target_duration_seconds=duration,
            language=pilot.language,
        )
        narrator = PreRecordedNarrator({"premium-pilot": source_excerpt}, language=pilot.language)
        narrator.current_scene_id = "premium-pilot"
        provider = DeterministicWhiteboardProvider(
            media,
            narrator,
            width=WIDTH,
            height=HEIGHT,
            fps=FPS,
            premium_visuals=True,
        )
        text_records = provider.audit_scene_text(scene)
        semantic_records = []
        for event in builder.events:
            focus = next(
                (
                    action
                    for action in builder.actions
                    if action.action_id in event.action_ids
                    and action.semantic_role == "focus_statement"
                ),
                None,
            )
            detail = next(
                (
                    action
                    for action in builder.actions
                    if action.action_id in event.action_ids
                    and action.semantic_role == "focus_detail"
                ),
                None,
            )
            focus_text = (focus.text if focus else "") or ""
            normalized = "".join(
                char for char in focus_text.casefold() if char.isalnum() or char == " "
            )
            normalized_excerpt = "".join(
                char
                for char in event.narration_excerpt.casefold()
                if char.isalnum() or char == " "
            )
            semantic_records.append(
                {
                    "event_id": event.event_id,
                    "start_seconds": event.start_seconds,
                    "end_seconds": event.end_seconds,
                    "visual_type": event.visual_type,
                    "focus_statement": focus_text,
                    "detail": (detail.text if detail else None),
                    "focus_start_seconds": (
                        round(focus.start_fraction * duration, 3)
                        if focus is not None
                        else None
                    ),
                    "focus_lag_seconds": (
                        round(
                            focus.start_fraction * duration - event.start_seconds,
                            3,
                        )
                        if focus is not None
                        else None
                    ),
                    "derived_from_narration": bool(
                        focus_text and normalized in normalized_excerpt
                    ),
                }
            )
        (pilot_dir / "semantic_sync.json").write_text(
            json.dumps(semantic_records, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (pilot_dir / "scene.json").write_text(
            scene.model_dump_json(indent=2), encoding="utf-8"
        )
        request = GenerationRequest(
            job_id=f"premium-pilot-{key}",
            scene=scene,
            requested_duration_seconds=duration,
            selected_duration_seconds=duration,
            scene_count=1,
            output_dir=pilot_dir,
            timeout_seconds=1800.0,
            idempotency_key=f"premium-pilot-{key}",
        )
        clip = provider.generate(request)
        video_path = pilot_dir / "pilot.mp4"
        if clip.video_path.resolve() != video_path.resolve():
            shutil.copyfile(clip.video_path, video_path)
        info = media.probe(video_path)
        frames = _frames(ffmpeg, video_path, pilot, pilot_dir / "frames")
        _contact(frames, pilot_dir / "contact_sheet.png", "Premium " + key)
        coverage = analyze_video_frames(video_path)
        (pilot_dir / "coverage_video.json").write_text(
            json.dumps(coverage.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (pilot_dir / "coverage_video.md").write_text(
            coverage.to_markdown(), encoding="utf-8"
        )
        (pilot_dir / "text_integrity.json").write_text(
            json.dumps(text_records, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        missing_labels = sum(
            1
            for record in text_records
            if record.get("kind") == "label" and not record.get("fits")
        )
        integrity_lines = [
            "# Premium Pilot Text Integrity",
            "",
            f"- Records checked: {len(text_records)}",
            f"- Missing labels: {missing_labels}",
            f"- Ellipsis present: {any('…' in str(record.get('text') or '') for record in text_records)}",
            f"- Minimum text font size: {min((record.get('font_size') or 0) for record in text_records if record.get('kind') != 'label')} px (render scale)",
            f"- Focus statements derived from narration: {sum(1 for record in semantic_records if record['derived_from_narration'])}/{len(semantic_records)}",
            f"- Maximum focus lag: {max((record['focus_lag_seconds'] or 0) for record in semantic_records):.3f}s",
        ]
        (pilot_dir / "text_integrity.md").write_text(
            "\n".join(integrity_lines) + "\n", encoding="utf-8"
        )
        manifest["pilots"][key] = {
            "key": key,
            "language": pilot.language,
            "title": pilot.title,
            "video_path": str(video_path.relative_to(ROOT)),
            "duration_seconds": round(info.duration_seconds, 3),
            "audio": audio,
            "audio_reuse": narrator.reuse_manifest(),
            "acts": [
                {
                    "start_seconds": act.start,
                    "end_seconds": act.end,
                    "composition": act.composition,
                    "excerpt": act.excerpt,
                }
                for act in pilot.acts
            ],
            "frames": frames,
            "contact_sheet": str((pilot_dir / "contact_sheet.png").relative_to(ROOT)),
            "coverage": coverage.to_dict(),
            "text_integrity": str((pilot_dir / "text_integrity.json").relative_to(ROOT)),
            "semantic_sync": str((pilot_dir / "semantic_sync.json").relative_to(ROOT)),
            "scene": str((pilot_dir / "scene.json").relative_to(ROOT)),
            "derived_focus_statements": sum(
                1 for record in semantic_records if record["derived_from_narration"]
            ),
            "max_focus_lag_seconds": max(
                (record["focus_lag_seconds"] or 0) for record in semantic_records
            ),
            "missing_labels": missing_labels,
            "action_count": len(builder.actions),
            "story_events": len(builder.events),
        }
        comparison_frames[key] = frames
    (output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    _before_after_pilots(manifest, output, ffmpeg)
    print(json.dumps({"output": str(output), "pilots": list(manifest["pilots"])}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
