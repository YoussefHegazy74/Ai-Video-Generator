#!/usr/bin/env python
"""Extract representative frames and a contact sheet from a production video."""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
FRACTIONS = (
    0.01, 0.07, 0.13, 0.20, 0.27, 0.34, 0.42,
    0.50, 0.58, 0.66, 0.74, 0.82, 0.90, 0.97,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--scene-boundaries", default=None)
    args = parser.parse_args(argv)
    video = Path(args.video)
    output = Path(args.output)
    frames_dir = output / "review_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=nw=1:nk=1", str(video),
        ],
        check=True, capture_output=True, text=True,
    )
    duration = float(probe.stdout.strip())
    frames = []
    for fraction in FRACTIONS:
        t = max(0.0, min(duration - 0.1, duration * fraction))
        path = frames_dir / f"frame_{int(fraction*100):02d}.png"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(video), "-ss", f"{t:.3f}",
             "-frames:v", "1", str(path)],
            check=True,
        )
        frames.append((t, path))
    tw, th = 420, 236
    cols = 4
    rows = (len(frames) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * (th + 22)), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    for index, (t, path) in enumerate(frames):
        image = Image.open(path).convert("RGB").resize((tw, th))
        x = (index % cols) * tw
        y = (index // cols) * (th + 22)
        sheet.paste(image, (x, y))
        draw.text((x + 5, y + th + 4), f"{args.label} {t:.1f}s", fill=(0, 0, 0))
    sheet.save(output / "contact_sheet.png")
    if args.scene_boundaries:
        boundaries = [float(value) for value in args.scene_boundaries.split(",")]
        boundary_dir = output / "scene_boundaries"
        boundary_dir.mkdir(parents=True, exist_ok=True)
        images = []
        for boundary in boundaries:
            for offset in (-0.8, 0.8):
                t = max(0.0, min(duration - 0.1, boundary + offset))
                path = boundary_dir / f"boundary_{boundary:.1f}{offset:+.1f}.png"
                subprocess.run(
                    ["ffmpeg", "-y", "-v", "error", "-i", str(video), "-ss",
                     f"{t:.3f}", "-frames:v", "1", str(path)], check=True,
                )
                images.append((boundary, offset, t, path))
        bsheet = Image.new("RGB", (4 * 360, ((len(images)+3)//4) * 224), (255,255,255))
        bdraw = ImageDraw.Draw(bsheet)
        for index, (boundary, offset, t, path) in enumerate(images):
            image = Image.open(path).convert("RGB").resize((360, 202))
            x = (index % 4) * 360; y = (index // 4) * 224
            bsheet.paste(image, (x, y))
            bdraw.text((x + 4, y + 204), f"{args.label} scene {boundary:.1f}s {offset:+.1f}", fill=(0,0,0))
        bsheet.save(output / "scene_boundaries.png")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
