#!/usr/bin/env python
"""Render the visual-design prototype without touching full lesson videos.

Produces static frames, short silent animation clips, baseline v2 frames, and
contact sheets for the richer semantic compositions. No TTS, no paid API, and
no full-video assembly.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_video_generator.integrations.deterministic_whiteboard_provider import (  # noqa: E402
    DeterministicWhiteboardProvider,
)
from ai_video_generator.integrations.visual_storytelling import (  # noqa: E402
    COMPOSITION_CONCEPTS,
    build_composition_visual,
)
from ai_video_generator.video.generation_contract import SceneSpec  # noqa: E402

CONCEPTS = (
    "spam",
    "spam_compare",
    "house_price",
    "neural_network",
    "confusion_matrix",
    "lifecycle",
)
LANGUAGES = ("en", "ar-EG")
FRAME_TIMES = (0.25, 0.55, 0.90)
CLIP_SECONDS = 8.0
CLIP_FPS = 12
WIDTH = 960
HEIGHT = 540

BASELINE_JOBS = {
    "en": ROOT / "artifacts/jobs/ml-english-30min-20261122-v8-story",
    "ar-EG": ROOT / "artifacts/jobs/ml-arabic-30min-20261122-v2-story",
}
BASELINE_KIND = {
    "spam": ("spam", "spam compare"),
    "spam_compare": ("spam compare",),
    "house_price": ("house",),
    "neural_network": ("network",),
    "confusion_matrix": ("confusion",),
    "lifecycle": ("deployment",),
}


def _scene(concept: str, language: str) -> SceneSpec:
    visual = build_composition_visual(
        concept,
        language=language,
        duration=CLIP_SECONDS,
        reveal_fraction=0.55,
    )
    caption = COMPOSITION_CONCEPTS[concept]["ar" if language.startswith("ar") else "en"]
    return SceneSpec(
        scene_id=f"proto-{concept}",
        scene_index=0,
        title=caption,
        learning_objective="Review a semantic visual composition.",
        narration=COMPOSITION_CONCEPTS[concept]["narration"],
        visual=visual,
        target_duration_seconds=CLIP_SECONDS,
        language=language,
    )


def _baseline_frame(
    concept: str, language: str, destination: Path
) -> dict[str, object] | None:
    job = BASELINE_JOBS[language]
    scene_set_path = job / "scene_set.json"
    if not scene_set_path.is_file():
        return None
    payload = json.loads(scene_set_path.read_text(encoding="utf-8"))
    kinds = BASELINE_KIND.get(concept, (concept,))
    chosen = None
    fallback = None
    for scene in payload["scenes"]:
        for event in scene["visual"]["story_events"]:
            kind = event["objective"].split(" visual:")[0]
            if kind in kinds:
                chosen = (scene, event)
                break
            text = (
                event.get("narration_excerpt", "")
                + " "
                + event.get("objective", "")
            ).casefold()
            if concept == "house_price" and any(
                term in text for term in ("house", "price", "بيت", "سعر", "عقار")
            ):
                fallback = (scene, event)
        if chosen:
            break
    target = chosen or fallback
    if concept == "house_price" and language == "en":
        # English v2 had no dedicated house template; its most representative
        # baseline is the property table, not a later unrelated concept card.
        for scene in payload["scenes"]:
            if scene["scene_id"] != "scene-001":
                continue
            for event in scene["visual"]["story_events"]:
                if 100.0 <= float(event["start_seconds"]) <= 120.0:
                    target = (scene, event)
                    break
    if target is None:
        return None
    scene, event = target
    scene_id = scene["scene_id"]
    matches = sorted((job / "scenes").glob(f"*-{scene_id}/video.mp4"))
    if not matches:
        return None
    scene_video = matches[0]
    midpoint = (float(event["start_seconds"]) + float(event["end_seconds"])) / 2.0
    destination.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            shutil.which("ffmpeg") or "ffmpeg",
            "-y",
            "-v",
            "error",
            "-ss",
            f"{midpoint:.3f}",
            "-i",
            str(scene_video),
            "-frames:v",
            "1",
            str(destination),
        ],
        check=True,
    )
    return {
        "scene_id": scene_id,
        "scene_video": str(scene_video),
        "seconds": round(midpoint, 3),
        "objective": event.get("objective"),
        "visual_type": event.get("visual_type"),
    }


def _render_frames(
    provider: DeterministicWhiteboardProvider,
    scene: SceneSpec,
    destination: Path,
) -> list[dict[str, object]]:
    destination.mkdir(parents=True, exist_ok=True)
    records = []
    for time_fraction in FRAME_TIMES:
        path = destination / f"frame_{int(time_fraction * 100):02d}.png"
        provider._render_frame(scene, time_fraction).save(path)
        records.append(
            {
                "fraction": time_fraction,
                "seconds": round(time_fraction * CLIP_SECONDS, 3),
                "path": str(path.relative_to(ROOT)),
            }
        )
    return records


def _render_clip(
    provider: DeterministicWhiteboardProvider,
    scene: SceneSpec,
    destination: Path,
) -> dict[str, object]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required for prototype clips")
    destination.parent.mkdir(parents=True, exist_ok=True)
    frame_count = int(CLIP_SECONDS * CLIP_FPS)
    command = [
        ffmpeg,
        "-y",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{WIDTH}x{HEIGHT}",
        "-r",
        str(CLIP_FPS),
        "-i",
        "-",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(destination),
    ]
    process = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    assert process.stdin is not None
    try:
        for index in range(frame_count):
            progress = index / max(1, frame_count - 1)
            image = provider._render_frame(scene, progress)
            process.stdin.write(image.convert("RGB").tobytes())
    finally:
        process.stdin.close()
        stderr = process.stderr.read().decode("utf-8", "replace") if process.stderr else ""
        process.wait()
    if process.returncode != 0:
        raise RuntimeError(f"Prototype clip failed: {stderr[-1000:]}")
    return {
        "path": str(destination.relative_to(ROOT)),
        "duration_seconds": CLIP_SECONDS,
        "fps": CLIP_FPS,
        "frames": frame_count,
        "silent": True,
    }


def _label(image: Image.Image, text: str) -> Image.Image:
    canvas = Image.new("RGB", (image.width, image.height + 22), (255, 255, 255))
    canvas.paste(image, (0, 0))
    draw = ImageDraw.Draw(canvas)
    draw.text((5, image.height + 4), text, fill=(0, 0, 0))
    return canvas


def _contact_sheet(
    rows: list[tuple[str, list[tuple[str, Path | None]]]],
    destination: Path,
) -> None:
    thumb_w, thumb_h = 420, 236
    columns = max(len(items) for _, items in rows)
    sheet = Image.new(
        "RGB",
        (columns * thumb_w, len(rows) * (thumb_h + 24)),
        (255, 255, 255),
    )
    for row_index, (row_label, items) in enumerate(rows):
        for column_index, (item_label, path) in enumerate(items):
            x = column_index * thumb_w
            y = row_index * (thumb_h + 24)
            if path is not None and path.is_file():
                image = Image.open(path).convert("RGB").resize((thumb_w, thumb_h))
                sheet.paste(image, (x, y))
            draw = ImageDraw.Draw(sheet)
            draw.text(
                (x + 5, y + thumb_h + 4),
                f"{row_label} | {item_label}",
                fill=(0, 0, 0),
            )
    destination.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(destination)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        default=str(ROOT / "artifacts/visual_design_upgrade/prototype"),
    )
    parser.add_argument("--skip-clips", action="store_true")
    args = parser.parse_args(argv)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    provider = DeterministicWhiteboardProvider(
        None, None, width=WIDTH, height=HEIGHT, fps=CLIP_FPS
    )
    manifest: dict[str, object] = {
        "renderer": "deterministic_whiteboard",
        "width": WIDTH,
        "height": HEIGHT,
        "clip_seconds": CLIP_SECONDS,
        "clip_fps": CLIP_FPS,
        "concepts": list(CONCEPTS),
        "languages": list(LANGUAGES),
        "items": [],
    }

    by_language: dict[str, list[tuple[str, list[tuple[str, Path | None]]]]] = {
        language: [] for language in LANGUAGES
    }
    for language in LANGUAGES:
        for concept in CONCEPTS:
            scene = _scene(concept, language)
            concept_dir = output / "frames" / concept / language
            frames = _render_frames(provider, scene, concept_dir)
            baseline_path = output / "before" / f"{concept}_{language}.png"
            baseline = _baseline_frame(concept, language, baseline_path)
            clip = None
            if not args.skip_clips:
                clip = _render_clip(
                    provider,
                    scene,
                    output / "clips" / f"{concept}_{language}.mp4",
                )
            manifest["items"].append(
                {
                    "concept": concept,
                    "language": language,
                    "caption": COMPOSITION_CONCEPTS[concept][
                        "ar" if language.startswith("ar") else "en"
                    ],
                    "visual_type": COMPOSITION_CONCEPTS[concept]["visual_type"],
                    "action_count": len(scene.visual.drawing_actions),
                    "story_events": len(scene.visual.story_events),
                    "frames": frames,
                    "clip": clip,
                    "baseline": baseline,
                    "baseline_path": (
                        str(baseline_path.relative_to(ROOT))
                        if baseline_path.is_file()
                        else None
                    ),
                }
            )
            by_language[language].append(
                (
                    concept,
                    [
                        ("v2 baseline", baseline_path if baseline_path.is_file() else None),
                        ("new 25%", Path(frames[0]["path"])),
                        ("new 55%", Path(frames[1]["path"])),
                        ("new 90%", Path(frames[2]["path"])),
                    ],
                )
            )
        _contact_sheet(
            by_language[language],
            output / f"contact_sheet_{language}.png",
        )

    (output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps({"output": str(output), "items": len(manifest["items"])}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
