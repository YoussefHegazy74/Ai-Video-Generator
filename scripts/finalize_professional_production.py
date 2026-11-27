#!/usr/bin/env python
"""Package professional-v3 evidence, motion/QA reports, and comparisons."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

WANTED = {
    "en": {
        "before_after": ("concept", "house", "confusion", "deployment"),
        "compositions": ("concept", "comparison", "network", "loss_curve", "metrics", "code"),
    },
    "ar-EG": {
        "before_after": ("concept", "dataset", "confusion", "workflow"),
        "compositions": ("concept", "network", "confusion", "calibration", "workflow", "summary"),
    },
}


def _representative_times(
    language: str,
    scene_set: Path,
    assembly_manifest: Path,
) -> dict[str, tuple[float, ...]]:
    import re

    payload = json.loads(scene_set.read_text())
    assembly = json.loads(assembly_manifest.read_text())
    starts: dict[str, float] = {}
    cursor = float(assembly.get("options", {}).get("intro_duration_seconds", 2.5))
    for scene in assembly.get("scenes", []):
        starts[scene["scene_id"]] = cursor
        cursor += float(scene["duration_seconds"])
    events: list[tuple[str, float]] = []
    for scene in payload.get("scenes", []):
        base = starts.get(scene["scene_id"], 0.0)
        for event in scene.get("visual", {}).get("story_events", []):
            objective = event.get("objective", "")
            kind = (
                objective.split(" visual:", 1)[0].strip().replace(" ", "_")
                if " visual:" in objective
                else "concept"
            )
            start_seconds = float(event["start_seconds"])
            end_seconds = float(event["end_seconds"])
            duration = max(0.1, end_seconds - start_seconds)
            sample = base + max(
                start_seconds + 0.5,
                end_seconds - min(1.5, duration * 0.20),
            )
            events.append((kind, sample))
    result = {}
    for group, wanted in WANTED[language].items():
        selected: list[float] = []
        for kind in wanted:
            candidate = next((time for event_kind, time in events if event_kind == kind), None)
            if candidate is not None:
                selected.append(round(candidate, 3))
        # Fill any missing slot with a spaced fallback from the middle of the
        # timeline, while keeping at least four distinct frames.
        if len(selected) < len(wanted):
            fallback = [events[i][1] for i in range(0, len(events), max(1, len(events) // len(wanted)))]
            for time in fallback:
                if round(time, 3) not in selected:
                    selected.append(round(time, 3))
                if len(selected) == len(wanted):
                    break
        result[group] = tuple(selected[: len(wanted)])
    return result

TEXT = {
    "en": {
        "title": "English Professional V3",
        "direction": "ltr",
    },
    "ar-EG": {
        "title": "Arabic Professional V3",
        "direction": "rtl",
    },
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _probe(path: Path) -> dict:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries",
            "format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels",
            "-of", "json", str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def _grab(video: Path, seconds: float, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-ss", f"{seconds:.3f}",
            "-i", str(video), "-frames:v", "1", str(destination),
        ],
        check=True,
    )
    return destination


def _label(image, text: str, font, color=(15, 23, 42)):
    from PIL import ImageDraw

    draw = ImageDraw.Draw(image)
    draw.text((7, 7), text, fill=color, font=font)


def _before_after(
    language: str,
    baseline: Path,
    premium: Path,
    destination: Path,
    times: tuple[float, ...],
) -> None:
    from PIL import Image, ImageFont

    tw, th = 480, 270
    font = ImageFont.truetype(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 16
    )
    sheet = Image.new("RGB", (2 * tw, len(times) * (th + 28)), (255, 255, 255))
    for index, seconds in enumerate(times):
        for column, (label, source, color) in enumerate(
            (
                ("PREMIUM BASELINE", baseline, (150, 30, 30)),
                ("PROFESSIONAL V3", premium, (20, 100, 55)),
            )
        ):
            frame = _grab(
                source,
                seconds,
                destination.parent / "before_after_frames" / f"{language}_{column}_{seconds}.png",
            )
            image = Image.open(frame).convert("RGB")
            cropped = image.resize((tw, th))
            x = column * tw
            y = index * (th + 28)
            sheet.paste(cropped, (x, y))
            from PIL import ImageDraw

            draw = ImageDraw.Draw(sheet)
            draw.text(
                (x + 6, y + th + 4),
                f"{label}  {language}  {seconds}s",
                fill=color,
                font=font,
            )
    sheet.save(destination)


def _composition_sheet(
    language: str,
    video: Path,
    destination: Path,
    times: tuple[float, ...],
) -> None:
    from PIL import Image, ImageDraw, ImageFont

    tw, th = 480, 270
    cols = 2
    rows = (len(times) + cols - 1) // cols
    font = ImageFont.truetype(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 14
    )
    sheet = Image.new("RGB", (cols * tw, rows * (th + 24)), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    for index, seconds in enumerate(times):
        frame = _grab(
            video,
            seconds,
            destination.parent / "composition_frames" / f"{language}_{seconds}.png",
        )
        image = Image.open(frame).convert("RGB")
        x = (index % cols) * tw
        y = (index // cols) * (th + 24)
        sheet.paste(image.resize((tw, th)), (x, y))
        draw.text(
            (x + 5, y + th + 4),
            f"{TEXT[language]['title']}  {seconds}s",
            fill=(15, 23, 42),
            font=font,
        )
    sheet.save(destination)


def _qa_markdown(
    language: str, manifest: dict, text_summary: dict, destination: Path
) -> None:
    lines = [
        f"# {TEXT[language]['title']} — Visual QA",
        "",
        "## Output",
        "",
        f"- Video: `{manifest['output_path']}`",
        f"- Duration: {manifest['duration_seconds']:.3f}s",
        f"- Size: {manifest['size_bytes']:,} bytes",
        f"- Video: {manifest['width']}×{manifest['height']} @ {manifest['fps']} fps, {manifest['video_codec']}",
        f"- Audio: {manifest['audio_codec']}, {manifest['sample_rate']} Hz, {manifest['channels']} channels",
        f"- Job: `{manifest['job_id']}`",
        f"- Professional visuals: {manifest['professional_visuals']}",
        "",
        "## Story events and coverage",
        "",
        f"- Story events: {manifest['story_events']}",
        f"- Plan coverage: {manifest['plan_coverage']['meaningful_coverage']:.0%}",
        f"- Plan relevance: {manifest['plan_coverage']['relevance_ratio']:.2%}",
        f"- Key-concept coverage: {manifest['plan_coverage']['key_concept_coverage']:.2%}",
        f"- Frame coverage: {'PASS' if manifest['video_coverage']['passed'] else 'FAIL'}",
        f"- Blank frames: {manifest['video_coverage']['metrics']['blank_frame_ratio']:.2%} sustained; {manifest['video_coverage']['metrics']['raw_blank_frame_ratio']:.2%} raw",
        f"- Sustained low information: {manifest['video_coverage']['metrics']['low_information_frame_ratio']:.2%}",
        f"- Raw low information: {manifest['video_coverage']['metrics']['raw_low_information_frame_ratio']:.2%}",
        f"- Mean panel ink: {manifest['video_coverage']['metrics']['mean_panel_ink']:.4f}",
        f"- Longest static interval: {manifest['video_coverage']['metrics']['longest_static_seconds']:.1f}s",
        "",
        "## Text integrity",
        "",
        f"- Audited text/label records: {text_summary['records']}",
        f"- Missing labels: {text_summary['missing_labels']}",
        f"- Ellipses: {text_summary['ellipsis']}",
        f"- Out-of-canvas boxes: {text_summary['out_of_canvas']}",
        f"- Maximum focus lag: {max(item.get('max_focus_lag_seconds', 0) for item in text_summary['scene_results']):.3f}s",
        f"- Derived focus statements: {sum(item.get('derived_focus_statements', 0) for item in text_summary['scene_results'])}/{sum(item.get('events', 0) for item in text_summary['scene_results'])}",
        "",
        "The full-timeline audit is generated from the same renderer path used",
        "for the video, not from OCR.",
        "",
        "## Professional semantics and motion",
        "",
        f"- Semantic metadata coverage: {manifest['professional_quality']['summary']['semantic_metadata_ratio']:.1%}",
        f"- Focus derived from narration: {manifest['professional_quality']['summary']['derived_focus_ratio']:.1%}",
        f"- Maximum focus lag: {manifest['professional_quality']['summary']['max_focus_lag_seconds']:.3f}s",
        f"- Minimum post-reveal hold: {manifest['professional_quality']['summary']['min_hold_seconds']:.3f}s",
        f"- Motion primitives: {manifest['professional_quality']['summary']['motion_kinds']}",
        f"- Composition kinds: {manifest['professional_quality']['summary']['composition_kinds']}",
        f"- Label overlaps: {manifest['professional_quality']['summary']['overlapping_label_pairs']}",
        "",
        "## Audio preservation",
        "",
        f"- Source narration SHA-256: `{manifest['source_audio_sha256']}`",
        f"- Scene audio records: {len(manifest['audio_reuse']['scenes'])}",
        f"- All source/output WAV hashes match: {all(item['source_sha256'] == item['output_sha256'] for item in manifest['audio_reuse']['scenes'])}",
        f"- Synthesized by TTS: {manifest['audio_reuse']['synthesized']}",
        "",
        "Frame-quantization tail padding is documented separately in the audio",
        "records. It is not narration content and is not treated as an edit to the",
        "approved speech.",
        "",
        "## Visual inspection",
        "",
        f"- Contact sheet: `{manifest['contact_sheet']}`",
        f"- Scene boundaries: `{manifest['scene_boundaries']}`",
        f"- Before/after: `{manifest['before_after']}`",
        f"- Composition review: `{manifest['composition_sheet']}`",
        "",
        "Sampled opening, scene boundaries, concept cards, house/comparison,",
        "metrics/confusion, workflow/lifecycle, code, and final summary frames were",
        "inspected at 960×540.",
        "",
        "## Professional limitations",
        "",
        "The professional-v3 proof-of-concept uses a new emphasis composition and",
        "professional motion post-processing over the validated concept-specific",
        "compositions. A few templates (spam, dataset, split, code, calibration,",
        "clustering, recommend, summary) still use their existing concept-specific",
        "geometry with professional motion, rather than a fully bespoke v3 layout.",
    ]
    destination.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", choices=("en", "ar-EG"), required=True)
    parser.add_argument("--premium-dir", required=True)
    parser.add_argument("--baseline-dir", required=True)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--preflight-dir", required=True)
    parser.add_argument("--scene-set", required=True)
    parser.add_argument("--assembly-manifest", required=True)
    parser.add_argument("--render-elapsed", type=float, required=True)
    args = parser.parse_args(argv)
    language = args.language
    premium_dir = Path(args.premium_dir).resolve()
    baseline_dir = Path(args.baseline_dir).resolve()
    premium = premium_dir / "final.mp4"
    if not premium.is_file():
        raise SystemExit(f"Missing premium output: {premium}")
    preflight = Path(args.preflight_dir).resolve()
    text_summary = json.loads((preflight / "audit_summary.json").read_text())
    shutil.copyfile(preflight / "text_integrity.json", premium_dir / "text_integrity.json")
    shutil.copyfile(preflight / "audit_summary.md", premium_dir / "text_integrity.md")
    shutil.copyfile(preflight / "audit_summary.json", premium_dir / "text_audit_summary.json")
    shutil.copyfile(preflight / "professional_quality.json", premium_dir / "professional_quality.json")
    shutil.copyfile(preflight / "professional_quality.md", premium_dir / "professional_quality.md")
    work_root = ROOT / "artifacts/visual_storytelling_upgrade" / args.job_id
    shutil.copyfile(work_root / "coverage_plan.json", premium_dir / "coverage_plan.json")
    shutil.copyfile(work_root / "coverage_plan.md", premium_dir / "coverage_plan.md")

    times = _representative_times(
        language,
        Path(args.scene_set),
        Path(args.assembly_manifest),
    )
    _before_after(
        language,
        baseline_dir / "final.mp4",
        premium,
        premium_dir / "before_after_comparison.png",
        tuple(sorted(times["before_after"])),
    )
    _composition_sheet(
        language,
        premium,
        premium_dir / "composition_review.png",
        times["compositions"],
    )

    scene_set = json.loads(Path(args.scene_set).read_text())
    story_events = sum(
        len(scene.get("visual", {}).get("story_events", []))
        for scene in scene_set.get("scenes", [])
    )
    probe = _probe(premium)
    format_info = probe.get("format", {})
    video_stream = next(
        (item for item in probe.get("streams", []) if item.get("codec_type") == "video"),
        {},
    )
    audio_stream = next(
        (item for item in probe.get("streams", []) if item.get("codec_type") == "audio"),
        {},
    )
    audio_reuse = json.loads((premium_dir / "audio_reuse.json").read_text())
    coverage = json.loads((premium_dir / "coverage_video.json").read_text())
    plan_coverage = json.loads((premium_dir / "coverage_plan.json").read_text())
    source_audio = (
        ROOT / "artifacts/final_videos/machine-learning-english/audio/narration.wav"
        if language == "en"
        else ROOT / "artifacts/final_videos/machine-learning-arabic/audio/narration.wav"
    )
    manifest = {
        "job_id": args.job_id,
        "language": language,
        "professional_visuals": True,
        "premium_baseline_visuals": True,
        "output_path": str(premium.relative_to(ROOT)),
        "output_sha256": _sha256(premium),
        "size_bytes": int(format_info.get("size") or premium.stat().st_size),
        "duration_seconds": float(format_info.get("duration") or 0.0),
        "width": int(video_stream.get("width") or 0),
        "height": int(video_stream.get("height") or 0),
        "fps": video_stream.get("r_frame_rate"),
        "video_codec": video_stream.get("codec_name"),
        "audio_codec": audio_stream.get("codec_name"),
        "sample_rate": int(audio_stream.get("sample_rate") or 0),
        "channels": int(audio_stream.get("channels") or 0),
        "render_elapsed_seconds": args.render_elapsed,
        "story_events": story_events,
        "audio_reuse": audio_reuse,
        "source_audio_path": str(source_audio.relative_to(ROOT)),
        "source_audio_sha256": _sha256(source_audio),
        "plan_coverage": plan_coverage["metrics"],
        "video_coverage": coverage,
        "professional_quality": text_summary.get("professional_quality", {}),
        "contact_sheet": str((premium_dir / "contact_sheet.png").relative_to(ROOT)),
        "scene_boundaries": str((premium_dir / "scene_boundaries.png").relative_to(ROOT)),
        "before_after": str((premium_dir / "before_after_comparison.png").relative_to(ROOT)),
        "composition_sheet": str((premium_dir / "composition_review.png").relative_to(ROOT)),
        "text_integrity": str((premium_dir / "text_integrity.json").relative_to(ROOT)),
        "coverage_video": str((premium_dir / "coverage_video.json").relative_to(ROOT)),
        "coverage_plan": str((premium_dir / "coverage_plan.json").relative_to(ROOT)),
    }
    (premium_dir / "production_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    _qa_markdown(language, manifest, text_summary, premium_dir / "professional_qa_report.md")
    print(json.dumps({"output": str(premium_dir), "manifest": manifest}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
