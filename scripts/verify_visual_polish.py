#!/usr/bin/env python
"""Verify visual-polish properties of rendered MP4 files.

The verifier is deliberately independent of the production renderer: it reads
final media with FFprobe/FFmpeg and inspects pixels with NumPy/Pillow. It reports
objective media problems separately from heuristic bottom-band observations.

Objective checks (these can produce a nonzero exit code):

* missing video or audio stream;
* FFprobe/FFmpeg decode failure;
* resolution or frame-rate mismatch when expectations are supplied;
* an opaque dark footer band across the bottom of the frame;
* a saturated blue/colored horizontal progress strip in the bottom band.

"Scene X of Y" text is *not* OCR-checked. The verifier saves bottom-band crops
for human review and reports high-contrast edge pixels as a heuristic only.

Example:

    python scripts/verify_visual_polish.py \
        artifacts/jobs/longform-en-5min-v7-20261120/final/final.mp4 \
        --output-dir artifacts/visual_quality/video-visual-polish-v1/check-en

Exit codes: 0 clean, 1 objective visual/media defect, 2 usage or missing input.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Iterable

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_VERSION = "1.0"
TOOL_NAME = "verify_visual_polish"
TOOL_VERSION = "1.0.0"

DEFAULT_FRAME_FRACTIONS = (0.10, 0.35, 0.60, 0.85)
DEFAULT_BAND_FRACTION = 0.18
DEFAULT_DARK_LUMINANCE = 120.0
DEFAULT_AV_DELTA_SECONDS = 0.5

_BLUE_HUE_MIN = 185.0
_BLUE_HUE_MAX = 265.0
_BLUE_SATURATION_MIN = 0.45
_BLUE_VALUE_MIN = 0.18
_STRIP_MIN_WIDTH_FRACTION = 0.04
_STRIP_MAX_HEIGHT_FRACTION = 0.03
_STRIP_MIN_FILL = 0.55
_TEXT_EDGE_THRESHOLD = 35.0
_TEXT_EDGE_RATIO = 0.012


class ProbeError(RuntimeError):
    """Raised when FFprobe cannot read a media file."""


class FrameExtractionError(RuntimeError):
    """Raised when FFmpeg cannot decode a representative frame."""


# ---------------------------------------------------------------------------
# Small numeric helpers
# ---------------------------------------------------------------------------


def _float(value: Any, default: float | None = None) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(result) or math.isinf(result):
        return default
    return result


def _round(value: float | None, digits: int = 4) -> float | None:
    if value is None:
        return None
    return round(float(value), digits)


def _parse_rate(value: Any) -> float | None:
    """Parse FFprobe rational frame rates such as ``12/1`` or ``24000/1001``."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if "/" in text:
        numerator, _, denominator = text.partition("/")
        num = _float(numerator)
        den = _float(denominator)
        if not num or not den:
            return None
        return num / den
    return _float(text)


def _luminance(rgb: np.ndarray) -> np.ndarray:
    return (
        0.2126 * rgb[:, :, 0]
        + 0.7152 * rgb[:, :, 1]
        + 0.0722 * rgb[:, :, 2]
    )


def _rgb_to_hsv(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return hue (degrees), saturation and value for an ``H x W x 3`` array."""
    red = rgb[:, :, 0]
    green = rgb[:, :, 1]
    blue = rgb[:, :, 2]
    maximum = np.max(rgb, axis=2)
    minimum = np.min(rgb, axis=2)
    delta = maximum - minimum
    safe_max = np.where(maximum > 0, maximum, 1.0)
    safe_delta = np.where(delta > 0, delta, 1.0)

    hue = np.zeros_like(maximum)
    red_max = (maximum == red) & (delta > 0)
    green_max = (maximum == green) & (delta > 0)
    blue_max = (maximum == blue) & (delta > 0)
    hue = np.where(
        red_max,
        60.0 * (((green - blue) / safe_delta) % 6.0),
        hue,
    )
    hue = np.where(green_max, 60.0 * (((blue - red) / safe_delta) + 2.0), hue)
    hue = np.where(blue_max, 60.0 * (((red - green) / safe_delta) + 4.0), hue)
    saturation = np.where(maximum > 0, delta / safe_max, 0.0)
    value = maximum / 255.0
    return hue, saturation, value


def _contiguous_runs(mask: Iterable[bool], gap: int = 0) -> list[tuple[int, int]]:
    """Return inclusive ``(start, end)`` runs, optionally tolerating gaps."""
    flags = [bool(item) for item in mask]
    runs: list[tuple[int, int]] = []
    index = 0
    while index < len(flags):
        if not flags[index]:
            index += 1
            continue
        start = index
        last = index
        while index < len(flags):
            if flags[index]:
                last = index
                index += 1
            elif index - last <= gap:
                index += 1
            else:
                break
        runs.append((start, last))
    return runs


def _median_color(rgb: np.ndarray, mask: np.ndarray) -> list[int]:
    pixels = rgb[mask]
    if pixels.size == 0:
        return []
    median = np.median(pixels, axis=0)
    return [int(round(float(channel))) for channel in median]


# ---------------------------------------------------------------------------
# Pixel heuristics
# ---------------------------------------------------------------------------


def detect_dark_footer(
    band_rgb: np.ndarray,
    *,
    frame_height: int,
    dark_luminance: float = DEFAULT_DARK_LUMINANCE,
) -> dict[str, Any]:
    """Detect an opaque dark band that spans the frame and touches the bottom.

    The assembly overlay is a translucent dark navy rectangle, which composites
    to roughly RGB(78, 85, 99) over the light board. Rows containing light text
    still keep at least ~55% dark pixels, so the detector uses row coverage
    rather than requiring a uniform color.
    """
    height, width = band_rgb.shape[:2]
    luminance = _luminance(band_rgb)
    dark = luminance < dark_luminance
    row_coverage = dark.mean(axis=1)
    runs = _contiguous_runs(row_coverage >= 0.55)
    minimum_height = max(6, int(round(frame_height * 0.04)))

    candidates: list[dict[str, Any]] = []
    for start, end in runs:
        if end != height - 1:
            continue  # footer/band must reach the bottom edge
        band_height = end - start + 1
        if band_height < minimum_height:
            continue
        region = dark[start : end + 1]
        column_coverage = region.mean(axis=0)
        width_coverage = float((column_coverage >= 0.50).mean())
        if width_coverage < 0.85:
            continue
        candidates.append(
            {
                "row_start": start,
                "row_end": end,
                "height_px": band_height,
                "height_fraction_of_frame": round(band_height / frame_height, 4),
                "width_coverage": round(width_coverage, 4),
                "dark_pixel_ratio": round(float(region.mean()), 4),
                "median_rgb": _median_color(band_rgb[start : end + 1], region),
                "mean_luminance": round(float(luminance[start : end + 1].mean()), 2),
                "touches_bottom": True,
            }
        )

    if not candidates:
        return {
            "detected": False,
            "dark_pixel_ratio": round(float(dark.mean()), 4),
            "max_row_coverage": round(float(row_coverage.max()), 4),
        }
    best = max(candidates, key=lambda item: item["height_px"])
    best["detected"] = True
    return best


def detect_progress_strip(
    band_rgb: np.ndarray,
    *,
    frame_height: int,
) -> dict[str, Any]:
    """Detect a saturated blue horizontal bar in the bottom search band."""
    height, width = band_rgb.shape[:2]
    hue, saturation, value = _rgb_to_hsv(band_rgb)
    blue = (
        (hue >= _BLUE_HUE_MIN)
        & (hue <= _BLUE_HUE_MAX)
        & (saturation >= _BLUE_SATURATION_MIN)
        & (value >= _BLUE_VALUE_MIN)
    )
    minimum_width = max(8, int(round(width * _STRIP_MIN_WIDTH_FRACTION)))
    minimum_rows = blue.sum(axis=1) >= minimum_width
    max_strip_height = max(8, int(round(frame_height * _STRIP_MAX_HEIGHT_FRACTION)))

    candidates: list[dict[str, Any]] = []
    for start, end in _contiguous_runs(minimum_rows, gap=1):
        strip_height = end - start + 1
        if strip_height > max_strip_height:
            continue
        region = blue[start : end + 1]
        columns = np.flatnonzero(region.any(axis=0))
        if columns.size == 0:
            continue
        left = int(columns[0])
        right = int(columns[-1]) + 1
        span = right - left
        if span / width < _STRIP_MIN_WIDTH_FRACTION:
            continue
        fill = float(region[:, left:right].mean())
        if fill < _STRIP_MIN_FILL:
            continue
        candidates.append(
            {
                "row_start": start,
                "row_end": end,
                "height_px": strip_height,
                "width_px": span,
                "width_fraction": round(span / width, 4),
                "row_fill_ratio": round(fill, 4),
                "median_rgb": _median_color(
                    band_rgb[start : end + 1], region
                ),
            }
        )

    if not candidates:
        return {
            "detected": False,
            "vivid_blue_pixel_ratio": round(float(blue.mean()), 6),
        }
    best = max(candidates, key=lambda item: item["width_px"] * item["height_px"])
    best["detected"] = True
    best["vivid_blue_pixel_ratio"] = round(float(blue.mean()), 6)
    return best


def analyze_text_likeness(
    band_rgb: np.ndarray,
    *,
    frame_height: int,
    footer: dict[str, Any],
    strip: dict[str, Any],
) -> dict[str, Any]:
    """Report high-contrast edges that could be footer text.

    This is intentionally not OCR. It exists to point a human at the saved
    bottom-band crop; a positive result must never fail the verifier.
    """
    height = band_rgb.shape[0]
    luminance = _luminance(band_rgb)
    if footer.get("detected"):
        region_start = int(footer["row_start"])
        region_end = int(footer["row_end"]) + 1
        region_source = "detected_footer_band"
    else:
        region_start = max(0, height - int(round(frame_height * 0.10)))
        region_end = height
        region_source = "bottom_10_percent"

    gradient_x = np.abs(np.diff(luminance, axis=1))
    gradient_y = np.abs(np.diff(luminance, axis=0))
    edges = np.zeros_like(luminance, dtype=bool)
    edges[:, :-1] |= gradient_x >= _TEXT_EDGE_THRESHOLD
    edges[:-1, :] |= gradient_y >= _TEXT_EDGE_THRESHOLD

    # The strip introduces strong horizontal edges of its own; exclude it.
    if strip.get("detected"):
        strip_start = max(0, int(strip["row_start"]) - 2)
        strip_end = min(height, int(strip["row_end"]) + 3)
        edges[strip_start:strip_end, :] = False

    # Ignore the outer two rows so a footer boundary or frame edge is not
    # mistaken for text.
    inner_start = min(region_end, region_start + 2)
    inner_end = max(inner_start, region_end - 2)
    region_edges = edges[inner_start:inner_end, :]
    region_luminance = luminance[inner_start:inner_end, :]
    edge_ratio = float(region_edges.mean()) if region_edges.size else 0.0
    bright_ratio = (
        float((region_luminance > 170.0).mean())
        if region_luminance.size
        else 0.0
    )
    dark_ratio = (
        float((region_luminance < DEFAULT_DARK_LUMINANCE).mean())
        if region_luminance.size
        else 0.0
    )
    detected = edge_ratio >= _TEXT_EDGE_RATIO
    return {
        "detected": detected,
        "region_source": region_source,
        "region_rows": [region_start, region_end],
        "edge_ratio": round(edge_ratio, 6),
        "bright_pixel_ratio": round(bright_ratio, 6),
        "dark_pixel_ratio": round(dark_ratio, 6),
        "note": (
            "Heuristic only; no OCR was performed. Inspect the saved "
            "bottom-band image and contact sheet."
        ),
    }


def analyze_bottom_band(
    image: Image.Image,
    *,
    band_fraction: float = DEFAULT_BAND_FRACTION,
    dark_luminance: float = DEFAULT_DARK_LUMINANCE,
) -> dict[str, Any]:
    """Analyze the bottom band of one frame for polish regressions."""
    rgb = np.asarray(image.convert("RGB"), dtype=np.float32)
    frame_height, frame_width = rgb.shape[:2]
    fraction = min(max(band_fraction, 0.05), 0.50)
    band_top = max(0, int(round(frame_height * (1.0 - fraction))))
    band = rgb[band_top:, :, :]
    footer = detect_dark_footer(
        band, frame_height=frame_height, dark_luminance=dark_luminance
    )
    strip = detect_progress_strip(band, frame_height=frame_height)
    text = analyze_text_likeness(
        band,
        frame_height=frame_height,
        footer=footer,
        strip=strip,
    )
    if footer.get("detected"):
        footer["row_start"] += band_top
        footer["row_end"] += band_top
    if strip.get("detected"):
        strip["row_start"] += band_top
        strip["row_end"] += band_top
    return {
        "frame_width": frame_width,
        "frame_height": frame_height,
        "band_top_px": band_top,
        "band_height_px": frame_height - band_top,
        "band_fraction": round(fraction, 4),
        "dark_footer": footer,
        "progress_strip": strip,
        "text_like": text,
    }


# ---------------------------------------------------------------------------
# Media probing and frame extraction
# ---------------------------------------------------------------------------


def probe_media(path: Path, ffprobe: str = "ffprobe", timeout: float = 60.0) -> dict:
    command = [
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        (
            "format=duration,size,bit_rate,format_name:"
            "stream=index,codec_type,codec_name,width,height,r_frame_rate,"
            "avg_frame_rate,duration,sample_rate,channels,pix_fmt"
        ),
        "-of",
        "json",
        str(path),
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ProbeError(f"FFprobe could not run: {exc}") from exc
    if result.returncode != 0:
        message = (result.stderr or "").strip().splitlines()
        raise ProbeError(message[-1] if message else "FFprobe failed")
    try:
        data = json.loads(result.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise ProbeError(f"FFprobe returned invalid JSON: {exc}") from exc
    if not data.get("streams"):
        raise ProbeError("FFprobe reported no streams")
    return data


def summarize_probe(probe: dict, path: Path) -> dict[str, Any]:
    streams = probe.get("streams") or []
    video = next(
        (item for item in streams if item.get("codec_type") == "video"), None
    )
    audio = next(
        (item for item in streams if item.get("codec_type") == "audio"), None
    )
    format_info = probe.get("format") or {}
    video_duration = _float(video.get("duration")) if video else None
    audio_duration = _float(audio.get("duration")) if audio else None
    format_duration = _float(format_info.get("duration"))
    duration = format_duration or video_duration or audio_duration
    fps_nominal = _parse_rate(video.get("r_frame_rate")) if video else None
    fps_average = _parse_rate(video.get("avg_frame_rate")) if video else None
    fps = fps_nominal if fps_nominal and fps_nominal > 0 else fps_average
    av_delta = None
    if video_duration is not None and audio_duration is not None:
        av_delta = abs(video_duration - audio_duration)
    return {
        "path": str(path),
        "size_bytes": path.stat().st_size,
        "sha256": _file_sha256(path),
        "container": format_info.get("format_name"),
        "bit_rate": _float(format_info.get("bit_rate")),
        "duration_seconds": _round(duration, 3),
        "format_duration_seconds": _round(format_duration, 3),
        "video_duration_seconds": _round(video_duration, 3),
        "audio_duration_seconds": _round(audio_duration, 3),
        "av_duration_delta_seconds": _round(av_delta, 3),
        "video_stream_present": video is not None,
        "audio_stream_present": audio is not None,
        "width": int(video["width"]) if video and video.get("width") else None,
        "height": int(video["height"]) if video and video.get("height") else None,
        "fps": _round(fps, 3),
        "fps_nominal": _round(fps_nominal, 3),
        "fps_average": _round(fps_average, 3),
        "video_codec": video.get("codec_name") if video else None,
        "audio_codec": audio.get("codec_name") if audio else None,
        "pix_fmt": video.get("pix_fmt") if video else None,
        "sample_rate": int(audio["sample_rate"])
        if audio and audio.get("sample_rate")
        else None,
        "channels": int(audio["channels"])
        if audio and audio.get("channels")
        else None,
        "stream_count": len(streams),
        "streams": [
            {
                "index": item.get("index"),
                "codec_type": item.get("codec_type"),
                "codec_name": item.get("codec_name"),
            }
            for item in streams
        ],
    }


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def extract_frame(
    video: Path,
    timestamp: float,
    output: Path,
    *,
    ffmpeg: str = "ffmpeg",
    timeout: float = 120.0,
) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-ss",
        f"{max(0.0, timestamp):.3f}",
        "-i",
        str(video),
        "-frames:v",
        "1",
        "-y",
        str(output),
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise FrameExtractionError(f"FFmpeg could not run: {exc}") from exc
    if result.returncode != 0 or not output.is_file() or output.stat().st_size <= 0:
        tail = (result.stderr or "").strip().splitlines()
        raise FrameExtractionError(tail[-1] if tail else "frame extraction failed")


def _expectation_failures(
    probe: dict[str, Any],
    *,
    expected_width: int | None,
    expected_height: int | None,
    expected_fps: float | None,
) -> list[dict[str, Any]]:
    failures: list[dict[str, Any]] = []
    if expected_width is not None and probe.get("width") != expected_width:
        failures.append(
            {
                "code": "resolution_mismatch",
                "expected": f"{expected_width}x"
                f"{expected_height if expected_height is not None else '?'}",
                "actual": f"{probe.get('width')}x{probe.get('height')}",
            }
        )
    if expected_height is not None and probe.get("height") != expected_height:
        if not any(item["code"] == "resolution_mismatch" for item in failures):
            failures.append(
                {
                    "code": "resolution_mismatch",
                    "expected": f"{expected_width if expected_width is not None else '?'}x"
                    f"{expected_height}",
                    "actual": f"{probe.get('width')}x{probe.get('height')}",
                }
            )
    if expected_fps is not None:
        actual_fps = probe.get("fps")
        tolerance = max(0.05, abs(expected_fps) * 0.01)
        if actual_fps is None or abs(float(actual_fps) - expected_fps) > tolerance:
            failures.append(
                {
                    "code": "fps_mismatch",
                    "expected": round(expected_fps, 3),
                    "actual": actual_fps,
                    "tolerance": round(tolerance, 3),
                }
            )
    return failures


def _safe_slug(text: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-._")
    return (slug or "video")[:80]


def _display_name(path: Path) -> str:
    """Use the job directory when the input is the conventional final.mp4."""
    if path.name == "final.mp4" and path.parent.name == "final":
        return path.parent.parent.name
    return path.stem


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------


def _font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for candidate in candidates:
        path = Path(candidate)
        if path.is_file():
            try:
                return ImageFont.truetype(str(path), size=size)
            except OSError:
                break
    return ImageFont.load_default()


def build_contact_sheet(
    video_result: dict[str, Any],
    *,
    output_path: Path,
    cell_width: int = 480,
) -> None:
    frames = video_result.get("frames") or []
    if not frames:
        return
    probe = video_result["probe"]
    frame_height = int(probe.get("height") or 360)
    frame_width = int(probe.get("width") or 640)
    cell_height = max(1, int(round(cell_width * frame_height / frame_width)))
    band_height = max(64, int(round(cell_height * 0.28)))
    header_height = 74
    label_height = 20
    columns = len(frames)
    gap = 12
    margin = 18
    width = margin * 2 + columns * cell_width + (columns - 1) * gap
    height = (
        header_height
        + label_height
        + cell_height
        + label_height
        + band_height
        + margin
    )
    sheet = Image.new("RGB", (width, height), (248, 250, 252))
    draw = ImageDraw.Draw(sheet)
    title_font = _font(20, bold=True)
    body_font = _font(13)
    small_font = _font(12)
    draw.text(
        (margin, 14),
        f"Visual polish check — {video_result['name']}",
        fill=(15, 23, 42),
        font=title_font,
    )
    draw.text(
        (margin, 42),
        (
            f"{probe.get('width')}x{probe.get('height')} @ {probe.get('fps')} fps · "
            f"{probe.get('duration_seconds')} s · status: {video_result['status']}"
        ),
        fill=(71, 85, 105),
        font=body_font,
    )

    for index, frame in enumerate(frames):
        x = margin + index * (cell_width + gap)
        label = (
            f"{frame['fraction']:.0%} · {frame['timestamp_seconds']:.2f}s"
        )
        draw.text(
            (x, header_height),
            label,
            fill=(30, 41, 59),
            font=body_font,
        )
        frame_path = Path(frame["image_path"])
        if frame_path.is_file():
            with Image.open(frame_path) as source:
                resized = source.convert("RGB").resize(
                    (cell_width, cell_height), Image.Resampling.LANCZOS
                )
            sheet.paste(resized, (x, header_height + label_height))
        analysis = frame["analysis"]
        footer = analysis["dark_footer"].get("detected")
        strip = analysis["progress_strip"].get("detected")
        text = analysis["text_like"].get("detected")
        bad = footer or strip
        draw.rectangle(
            [
                (x, header_height + label_height),
                (x + cell_width - 1, header_height + label_height + cell_height - 1),
            ],
            outline=(190, 18, 60) if bad else (148, 163, 184),
            width=3 if bad else 1,
        )
        flags = []
        if footer:
            flags.append("DARK FOOTER")
        if strip:
            flags.append("PROGRESS STRIP")
        if text:
            flags.append("TEXT?")
        caption = " · ".join(flags) if flags else "clean"
        draw.text(
            (
                x,
                header_height + label_height + cell_height + 4,
            ),
            f"{caption} · bottom band crop",
            fill=(190, 18, 60) if bad else (22, 101, 52),
            font=small_font,
        )
        band_path = Path(frame["bottom_band_path"])
        if band_path.is_file():
            with Image.open(band_path) as source:
                band = source.convert("RGB")
                scale = cell_width / max(1, band.width)
                band = band.resize(
                    (cell_width, max(1, int(round(band.height * scale)))),
                    Image.Resampling.LANCZOS,
                )
            paste_height = min(band.height, band_height)
            sheet.paste(band, (x, header_height + label_height + cell_height + label_height))
            draw.rectangle(
                [
                    (x, header_height + label_height + cell_height + label_height),
                    (
                        x + cell_width - 1,
                        header_height
                        + label_height
                        + cell_height
                        + label_height
                        + paste_height
                        - 1,
                    ),
                ],
                outline=(148, 163, 184),
                width=1,
            )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output_path, format="PNG")


def _write_markdown(report: dict[str, Any], path: Path) -> None:
    lines = [
        "# Visual Polish Verification",
        "",
        f"- **Run ID:** `{report['run_id']}`",
        f"- **Label:** {report.get('label') or '—'}",
        f"- **Generated:** {report['generated_at']}",
        f"- **Band search fraction:** {report['band_fraction']:.0%} of frame height",
        "- **OCR:** not performed. Bottom-band crops are saved for human review.",
        "",
        "## Summary",
        "",
        "| Video | Status | Resolution | FPS | Duration | A/V delta | Dark footer | Progress strip | Text? |",
        "|---|---|---|---:|---:|---:|---|---|---|",
    ]
    for video in report["videos"]:
        probe = video["probe"]
        summary = video["summary"]
        lines.append(
            "| {name} | {status} | {width}x{height} | {fps} | {duration} s | "
            "{av} s | {footer} | {strip} | {text} |".format(
                name=video["name"],
                status=video["status"].upper(),
                width=probe.get("width"),
                height=probe.get("height"),
                fps=probe.get("fps"),
                duration=probe.get("duration_seconds"),
                av=probe.get("av_duration_delta_seconds"),
                footer=f"{summary['footer_detected_frames']}/{summary['frames_analyzed']}",
                strip=f"{summary['progress_strip_detected_frames']}/{summary['frames_analyzed']}",
                text=f"{summary['text_like_frames']}/{summary['frames_analyzed']}",
            )
        )

    lines.extend(["", "## Objective failures", ""])
    if not report["objective_failures"]:
        lines.append("None.")
    else:
        for item in report["objective_failures"]:
            lines.append(f"- `{item['code']}` — {item['video']}: {item['detail']}")

    lines.extend(["", "## Warnings (not gated)", ""])
    if not report["warnings"]:
        lines.append("None.")
    else:
        for item in report["warnings"]:
            lines.append(f"- `{item['code']}` — {item['video']}: {item['detail']}")

    for video in report["videos"]:
        probe = video["probe"]
        lines.extend(
            [
                "",
                f"## {video['name']}",
                "",
                f"- **Input:** `{video['input_path']}`",
                f"- **SHA-256:** `{probe.get('sha256')}`",
                f"- **Codecs:** {probe.get('video_codec')} / {probe.get('audio_codec')}"
                f" ({probe.get('pix_fmt')}), audio {probe.get('sample_rate')} Hz ×"
                f" {probe.get('channels')} ch",
                f"- **Expected:** {video.get('expectations', {}).get('description', 'not supplied')}",
                f"- **Contact sheet:** `{video.get('contact_sheet_path')}`",
                f"- **Status:** {video['status'].upper()}",
                "",
                "| Frame | Timestamp | Dark footer | Progress strip | Text-like | Band image |",
                "|---|---:|---|---|---|---|",
            ]
        )
        for frame in video["frames"]:
            analysis = frame["analysis"]
            lines.append(
                f"| {frame['fraction']:.0%} | {frame['timestamp_seconds']:.2f} s | "
                f"{analysis['dark_footer'].get('detected')} | "
                f"{analysis['progress_strip'].get('detected')} | "
                f"{analysis['text_like'].get('detected')} | "
                f"`{frame['bottom_band_path']}` |"
            )
        if video.get("errors"):
            lines.extend(["", "Errors:", ""])
            for error in video["errors"]:
                lines.append(f"- {error}")

    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            "A dark footer band is an objective visual defect for this polish",
            "contract. A saturated blue bar in the bottom band is also objective.",
            'The "Text?" column only flags high-contrast edge pixels; it is not',
            "proof that `Scene X of Y` was rendered and must not fail a build.",
        ]
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Per-video verification
# ---------------------------------------------------------------------------


def verify_video(
    path: Path,
    *,
    output_dir: Path,
    index: int,
    frame_fractions: tuple[float, ...],
    band_fraction: float,
    dark_luminance: float,
    ffmpeg: str,
    ffprobe: str,
    expected_width: int | None,
    expected_height: int | None,
    expected_fps: float | None,
    expectation_note: str,
    max_av_delta_seconds: float,
) -> dict[str, Any]:
    name = _display_name(path)
    video_dir = output_dir / f"video-{index:02d}-{_safe_slug(name)}"
    video_dir.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    objective: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    try:
        probe_raw = probe_media(path, ffprobe=ffprobe)
        probe = summarize_probe(probe_raw, path)
    except (ProbeError, OSError, ValueError) as exc:
        return {
            "name": name,
            "input_path": str(path),
            "status": "error",
            "probe": {},
            "expectations": {},
            "frames": [],
            "errors": [f"probe_error: {exc}"],
            "objective_failures": ["decode_error"],
            "warnings": [],
            "objective_failure_details": [
                {
                    "code": "decode_error",
                    "detail": f"FFprobe could not read the file: {exc}",
                }
            ],
            "warning_details": [],
            "summary": {
                "frames_analyzed": 0,
                "footer_detected_frames": 0,
                "progress_strip_detected_frames": 0,
                "text_like_frames": 0,
            },
            "video_dir": str(video_dir),
        }

    if not probe["video_stream_present"]:
        objective.append(
            {
                "code": "video_stream_missing",
                "detail": "No video stream was reported by FFprobe.",
            }
        )
    if not probe["audio_stream_present"]:
        objective.append(
            {
                "code": "audio_stream_missing",
                "detail": "No audio stream was reported by FFprobe.",
            }
        )

    expectation_failures = _expectation_failures(
        probe,
        expected_width=expected_width,
        expected_height=expected_height,
        expected_fps=expected_fps,
    )
    for failure in expectation_failures:
        objective.append(
            {
                "code": failure["code"],
                "detail": (
                    f"expected {failure['expected']}, actual {failure['actual']}"
                ),
            }
        )

    if probe.get("av_duration_delta_seconds") is not None:
        delta = float(probe["av_duration_delta_seconds"])
        if delta > max_av_delta_seconds:
            warnings.append(
                {
                    "code": "av_duration_delta",
                    "detail": (
                        f"A/V stream duration delta {delta:.3f}s exceeds "
                        f"{max_av_delta_seconds:.3f}s; check synchronization."
                    ),
                }
            )

    duration = probe.get("duration_seconds") or 0.0
    fps = probe.get("fps") or 12.0
    frames: list[dict[str, Any]] = []
    for fraction in frame_fractions:
        timestamp = min(
            max(0.0, duration * fraction),
            max(0.0, duration - (1.0 / max(fps, 1.0))),
        )
        stem = f"frame-{int(round(fraction * 100)):02d}pct"
        image_path = video_dir / "frames" / f"{stem}.png"
        band_path = video_dir / "frames" / f"{stem}-bottom-band.png"
        try:
            extract_frame(
                path,
                timestamp,
                image_path,
                ffmpeg=ffmpeg,
            )
            with Image.open(image_path) as image:
                image = image.convert("RGB")
                analysis = analyze_bottom_band(
                    image,
                    band_fraction=band_fraction,
                    dark_luminance=dark_luminance,
                )
                band_top = analysis["band_top_px"]
                band_crop = image.crop((0, band_top, image.width, image.height))
                band_crop.save(band_path, format="PNG")
        except (FrameExtractionError, OSError, ValueError) as exc:
            errors.append(f"frame_{int(round(fraction * 100))}pct: {exc}")
            objective.append(
                {
                    "code": "decode_error",
                    "detail": (
                        f"Could not extract frame at {timestamp:.3f}s: {exc}"
                    ),
                }
            )
            continue
        frames.append(
            {
                "fraction": fraction,
                "timestamp_seconds": round(timestamp, 3),
                "image_path": str(image_path),
                "bottom_band_path": str(band_path),
                "analysis": analysis,
            }
        )

    footer_frames = [
        frame
        for frame in frames
        if frame["analysis"]["dark_footer"].get("detected")
    ]
    strip_frames = [
        frame
        for frame in frames
        if frame["analysis"]["progress_strip"].get("detected")
    ]
    text_frames = [
        frame for frame in frames if frame["analysis"]["text_like"].get("detected")
    ]
    if footer_frames:
        heights = [
            frame["analysis"]["dark_footer"]["height_fraction_of_frame"]
            for frame in footer_frames
        ]
        objective.append(
            {
                "code": "opaque_dark_footer_band",
                "detail": (
                    f"Detected in {len(footer_frames)}/{len(frames)} sampled frames; "
                    f"band height {min(heights):.1%}-{max(heights):.1%} of frame."
                ),
            }
        )
    if strip_frames:
        widths = [
            frame["analysis"]["progress_strip"]["width_fraction"]
            for frame in strip_frames
        ]
        objective.append(
            {
                "code": "colored_progress_strip",
                "detail": (
                    f"Detected in {len(strip_frames)}/{len(frames)} sampled frames; "
                    f"width {min(widths):.1%}-{max(widths):.1%} of frame."
                ),
            }
        )
    if text_frames:
        warnings.append(
            {
                "code": "possible_footer_text",
                "detail": (
                    f"High-contrast text-like pixels in {len(text_frames)}/"
                    f"{len(frames)} bottom bands. OCR was not performed; review "
                    "the saved band images."
                ),
            }
        )

    if errors:
        status = "error"
    elif objective:
        status = "fail"
    else:
        status = "pass"

    expectations = {
        "expected_width": expected_width,
        "expected_height": expected_height,
        "expected_fps": expected_fps,
        "note": expectation_note,
        "description": (
            expectation_note
            if expectation_note
            else (
                f"{expected_width}x{expected_height} @ {expected_fps} fps"
                if expected_width is not None
                or expected_height is not None
                or expected_fps is not None
                else "not supplied; actual media values recorded only"
            )
        ),
    }
    result = {
        "name": name,
        "input_path": str(path),
        "status": status,
        "probe": probe,
        "expectations": expectations,
        "frames": frames,
        "errors": errors,
        "objective_failures": [item["code"] for item in objective],
        "warnings": [item["code"] for item in warnings],
        "objective_failure_details": objective,
        "warning_details": warnings,
        "summary": {
            "frames_requested": len(frame_fractions),
            "frames_analyzed": len(frames),
            "footer_detected_frames": len(footer_frames),
            "progress_strip_detected_frames": len(strip_frames),
            "text_like_frames": len(text_frames),
        },
        "video_dir": str(video_dir),
    }
    contact_sheet = video_dir / "contact_sheet.png"
    try:
        build_contact_sheet(result, output_path=contact_sheet)
        result["contact_sheet_path"] = str(contact_sheet)
    except OSError as exc:
        result["contact_sheet_path"] = None
        result["warnings"].append("contact_sheet_failed")
        result["warning_details"].append(
            {"code": "contact_sheet_failed", "detail": str(exc)}
        )
    return result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _prepare_output_dir(output_dir: Path) -> None:
    if output_dir.exists():
        if not output_dir.is_dir():
            raise ValueError(f"output path is not a directory: {output_dir}")
        if any(output_dir.iterdir()):
            raise ValueError(
                f"output directory already exists and is not empty: {output_dir}. "
                "Choose a new directory so existing artifacts are never overwritten."
            )
    output_dir.mkdir(parents=True, exist_ok=True)


def _parse_fractions(value: str) -> tuple[float, ...]:
    fractions: list[float] = []
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        fraction = float(part)
        if not 0.0 <= fraction <= 1.0:
            raise ValueError(f"frame fraction outside 0..1: {fraction}")
        fractions.append(fraction)
    if not fractions:
        raise ValueError("at least one frame fraction is required")
    return tuple(fractions)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Verify visual polish of rendered MP4 files."
    )
    parser.add_argument(
        "videos",
        nargs="+",
        help="One or more MP4 files to verify.",
    )
    parser.add_argument(
        "--output-dir",
        required=True,
        help="New directory for reports, frames and contact sheets.",
    )
    parser.add_argument(
        "--label",
        default="",
        help="Free-form label recorded in the report (for example baseline).",
    )
    parser.add_argument(
        "--frame-fractions",
        default=",".join(str(item) for item in DEFAULT_FRAME_FRACTIONS),
        help="Comma-separated frame positions in 0..1 (default: 0.10,0.35,0.60,0.85).",
    )
    parser.add_argument(
        "--band-fraction",
        type=float,
        default=DEFAULT_BAND_FRACTION,
        help="Bottom search-band height as a fraction of frame height (default: 0.18).",
    )
    parser.add_argument(
        "--dark-luminance",
        type=float,
        default=DEFAULT_DARK_LUMINANCE,
        help="Luminance below this value counts as dark (default: 120).",
    )
    parser.add_argument("--expected-width", type=int, default=None)
    parser.add_argument("--expected-height", type=int, default=None)
    parser.add_argument("--expected-fps", type=float, default=None)
    parser.add_argument(
        "--expectation-note",
        default="",
        help="Human-readable source of the resolution/fps expectation.",
    )
    parser.add_argument(
        "--max-av-delta-seconds",
        type=float,
        default=DEFAULT_AV_DELTA_SECONDS,
        help="Warn when audio/video stream durations differ by more than this.",
    )
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--ffprobe", default="ffprobe")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    videos = [Path(item).expanduser().resolve() for item in args.videos]
    missing = [str(path) for path in videos if not path.is_file()]
    if missing:
        print(
            json.dumps(
                {"status": "error", "error": "missing input files", "files": missing},
                indent=2,
            ),
            file=sys.stderr,
        )
        return 2

    try:
        fractions = _parse_fractions(args.frame_fractions)
        if not 0.0 < args.band_fraction <= 0.5:
            raise ValueError("--band-fraction must be in (0, 0.5]")
        output_dir = Path(args.output_dir).expanduser().resolve()
        _prepare_output_dir(output_dir)
    except (ValueError, OSError) as exc:
        print(
            json.dumps({"status": "error", "error": str(exc)}, indent=2),
            file=sys.stderr,
        )
        return 2

    started = time.time()
    results: list[dict[str, Any]] = []
    for index, video in enumerate(videos, start=1):
        results.append(
            verify_video(
                video,
                output_dir=output_dir,
                index=index,
                frame_fractions=fractions,
                band_fraction=args.band_fraction,
                dark_luminance=args.dark_luminance,
                ffmpeg=args.ffmpeg,
                ffprobe=args.ffprobe,
                expected_width=args.expected_width,
                expected_height=args.expected_height,
                expected_fps=args.expected_fps,
                expectation_note=args.expectation_note,
                max_av_delta_seconds=args.max_av_delta_seconds,
            )
        )

    objective_failures: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    for video in results:
        for item in video.get("objective_failure_details", []):
            objective_failures.append({"video": video["name"], **item})
        for item in video.get("warning_details", []):
            warnings.append({"video": video["name"], **item})

    report = {
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL_NAME,
        "tool_version": TOOL_VERSION,
        "run_id": (
            f"visual-polish-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}"
        ),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "label": args.label,
        "elapsed_seconds": round(time.time() - started, 3),
        "band_fraction": args.band_fraction,
        "dark_luminance": args.dark_luminance,
        "frame_fractions": list(fractions),
        "max_av_delta_seconds": args.max_av_delta_seconds,
        "videos": results,
        "objective_failures": objective_failures,
        "warnings": warnings,
        "totals": {
            "videos": len(results),
            "passed": sum(1 for item in results if item["status"] == "pass"),
            "failed": sum(1 for item in results if item["status"] == "fail"),
            "errors": sum(1 for item in results if item["status"] == "error"),
            "objective_failure_count": len(objective_failures),
            "warning_count": len(warnings),
        },
    }
    report_path = output_dir / "report.json"
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    _write_markdown(report, output_dir / "report.md")
    print(
        json.dumps(
            {
                "status": (
                    "pass"
                    if not objective_failures
                    else "fail"
                    if not report["totals"]["errors"]
                    else "error"
                ),
                "output_dir": str(output_dir),
                "report_json": str(report_path),
                "report_markdown": str(output_dir / "report.md"),
                "totals": report["totals"],
                "objective_failures": objective_failures,
                "warnings": warnings,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 1 if objective_failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
