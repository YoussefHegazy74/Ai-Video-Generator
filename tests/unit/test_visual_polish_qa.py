"""Unit tests for the visual-polish QA tooling.

The tests use synthetic images and short synthetic MP4s so they exercise the
heuristics and CLI without depending on renderer, assembly or narration code.
Assertions use ranges and flags rather than exact pixel values.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "verify_visual_polish.py"


def _load_module():
    spec = importlib.util.spec_from_file_location(
        "verify_visual_polish_under_test", SCRIPT
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


verify = _load_module()


def _clean_frame(width: int = 640, height: int = 360) -> Image.Image:
    image = Image.new("RGB", (width, height), (248, 250, 252))
    draw = ImageDraw.Draw(image)
    draw.text((40, 30), "Equivalent Fractions", fill=(15, 23, 42))
    draw.rectangle([(40, 70), (300, 130)], fill=(220, 230, 250))
    draw.text((40, 150), "1/2 = 2/4", fill=(15, 23, 42))
    return image


def _footer_frame(*, text: bool = True, strip: bool = False) -> Image.Image:
    image = _clean_frame()
    width, height = image.size
    draw = ImageDraw.Draw(image)
    top = int(round(height * 0.85))
    draw.rectangle([(0, top), (width, height)], fill=(78, 85, 99))
    if text:
        draw.text((20, top + 8), "Chapter 1: Fractions · Scene 3 of 3", fill=(230, 235, 245))
    if strip:
        draw.rectangle([(20, height - 19), (int(width * 0.75), height - 16)], fill=(25, 60, 140))
    return image


def _strip_frame() -> Image.Image:
    image = _clean_frame()
    width, height = image.size
    draw = ImageDraw.Draw(image)
    draw.rectangle(
        [(20, height - 19), (int(width * 0.62), height - 16)],
        fill=(37, 99, 235),
    )
    return image


def _text_only_frame() -> Image.Image:
    """Light bottom band with text but no footer or progress strip."""
    image = _clean_frame()
    width, height = image.size
    draw = ImageDraw.Draw(image)
    draw.text(
        (20, height - 30),
        "Chapter 1 · Scene 3 of 3",
        fill=(30, 41, 59),
        font=verify._font(16),
    )
    return image


# ---------------------------------------------------------------------------
# Heuristic tests
# ---------------------------------------------------------------------------


def test_clean_frame_has_no_footer_or_progress_strip():
    analysis = verify.analyze_bottom_band(_clean_frame())
    assert analysis["dark_footer"]["detected"] is False
    assert analysis["progress_strip"]["detected"] is False
    assert analysis["text_like"]["detected"] is False
    assert analysis["band_height_px"] > 0


def test_dark_footer_is_detected_with_expected_geometry():
    analysis = verify.analyze_bottom_band(_footer_frame(text=False))
    footer = analysis["dark_footer"]
    assert footer["detected"] is True
    assert 0.08 <= footer["height_fraction_of_frame"] <= 0.20
    assert footer["width_coverage"] >= 0.95
    assert footer["dark_pixel_ratio"] >= 0.80
    assert footer["touches_bottom"] is True
    assert analysis["progress_strip"]["detected"] is False


def test_progress_strip_is_detected_without_footer():
    analysis = verify.analyze_bottom_band(_strip_frame())
    strip = analysis["progress_strip"]
    assert strip["detected"] is True
    assert 0.45 <= strip["width_fraction"] <= 0.80
    assert strip["height_px"] <= 8
    assert strip["row_fill_ratio"] >= 0.90
    assert analysis["dark_footer"]["detected"] is False


def test_footer_and_strip_are_detected_together():
    analysis = verify.analyze_bottom_band(_footer_frame(strip=True))
    assert analysis["dark_footer"]["detected"] is True
    assert analysis["progress_strip"]["detected"] is True
    # The embedded bar is dark blue after compositing; the detector must still
    # find it through hue/saturation rather than absolute brightness.
    assert analysis["progress_strip"]["width_fraction"] >= 0.45


def test_text_like_flag_reacts_to_footer_text():
    without_text = verify.analyze_bottom_band(_footer_frame(text=False))
    with_text = verify.analyze_bottom_band(_footer_frame(text=True))
    assert with_text["text_like"]["edge_ratio"] > without_text["text_like"]["edge_ratio"]
    assert with_text["text_like"]["detected"] is True
    # Clean frames must not be flagged merely because the band is inspected.
    assert verify.analyze_bottom_band(_clean_frame())["text_like"]["detected"] is False


def test_text_only_frame_is_flagged_but_is_not_an_objective_defect():
    analysis = verify.analyze_bottom_band(_text_only_frame())
    assert analysis["text_like"]["detected"] is True
    assert analysis["dark_footer"]["detected"] is False
    assert analysis["progress_strip"]["detected"] is False


def test_light_blue_content_is_not_a_progress_strip():
    image = _clean_frame()
    draw = ImageDraw.Draw(image)
    width, height = image.size
    draw.rectangle([(20, height - 25), (width - 20, height - 10)], fill=(200, 220, 250))
    analysis = verify.analyze_bottom_band(image)
    assert analysis["progress_strip"]["detected"] is False


# ---------------------------------------------------------------------------
# CLI / report schema tests
# ---------------------------------------------------------------------------


def _make_video(tmp_path: Path, image: Image.Image, *, audio_only: bool = False) -> Path:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("ffmpeg is required for media CLI tests")
    output = tmp_path / ("audio-only.m4a" if audio_only else "sample.mp4")
    if audio_only:
        command = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=2",
            "-c:a",
            "aac",
            str(output),
        ]
    else:
        image_path = tmp_path / "frame.png"
        image.save(image_path)
        command = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-loop",
            "1",
            "-i",
            str(image_path),
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=2",
            "-t",
            "2",
            "-r",
            "12",
            "-pix_fmt",
            "yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-c:a",
            "aac",
            "-shortest",
            str(output),
        ]
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    assert completed.returncode == 0, completed.stderr[-1000:]
    return output


@pytest.fixture(scope="module")
def clean_video(tmp_path_factory) -> Path:
    directory = tmp_path_factory.mktemp("visual-polish-media")
    return _make_video(directory, _clean_frame())


@pytest.fixture(scope="module")
def text_only_video(tmp_path_factory) -> Path:
    directory = tmp_path_factory.mktemp("visual-polish-text-media")
    return _make_video(directory, _text_only_frame())


def test_cli_writes_report_schema_without_failing_clean_media(
    clean_video: Path, tmp_path: Path
):
    output = tmp_path / "report-dir"
    exit_code = verify.main(
        [str(clean_video), "--output-dir", str(output), "--label", "unit-test"]
    )
    assert exit_code == 0
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert report["schema_version"] == "1.0"
    assert report["tool"] == "verify_visual_polish"
    assert report["label"] == "unit-test"
    assert report["totals"]["videos"] == 1
    assert report["totals"]["passed"] == 1
    video = report["videos"][0]
    assert video["status"] == "pass"
    assert video["probe"]["width"] == 640
    assert video["probe"]["height"] == 360
    assert 11.5 <= float(video["probe"]["fps"]) <= 12.5
    assert video["probe"]["video_stream_present"] is True
    assert video["probe"]["audio_stream_present"] is True
    assert len(video["frames"]) == 4
    assert [frame["fraction"] for frame in video["frames"]] == [0.10, 0.35, 0.60, 0.85]
    for frame in video["frames"]:
        assert Path(frame["image_path"]).is_file()
        assert Path(frame["bottom_band_path"]).is_file()
        assert "dark_footer" in frame["analysis"]
        assert "progress_strip" in frame["analysis"]
        assert "text_like" in frame["analysis"]
    assert Path(video["contact_sheet_path"]).is_file()
    assert (output / "report.md").is_file()
    assert not report["objective_failures"]


def test_cli_does_not_fail_for_text_heuristic_only(
    text_only_video: Path, tmp_path: Path
):
    output = tmp_path / "text-only-dir"
    exit_code = verify.main([str(text_only_video), "--output-dir", str(output)])
    assert exit_code == 0
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert not report["objective_failures"]
    warning_codes = {item["code"] for item in report["warnings"]}
    assert "possible_footer_text" in warning_codes


def test_cli_flags_wrong_resolution_and_fps(clean_video: Path, tmp_path: Path):
    output = tmp_path / "mismatch-dir"
    exit_code = verify.main(
        [
            str(clean_video),
            "--output-dir",
            str(output),
            "--expected-width",
            "1280",
            "--expected-height",
            "720",
            "--expected-fps",
            "24",
        ]
    )
    assert exit_code == 1
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    codes = {item["code"] for item in report["objective_failures"]}
    assert "resolution_mismatch" in codes
    assert "fps_mismatch" in codes


def test_cli_rejects_missing_input_file(tmp_path: Path):
    output = tmp_path / "should-not-exist"
    exit_code = verify.main(
        [
            str(tmp_path / "missing.mp4"),
            "--output-dir",
            str(output),
        ]
    )
    assert exit_code == 2
    assert not output.exists()


def test_cli_rejects_existing_non_empty_output_dir(
    clean_video: Path, tmp_path: Path
):
    output = tmp_path / "existing"
    output.mkdir()
    (output / "keep.txt").write_text("do not overwrite", encoding="utf-8")
    exit_code = verify.main([str(clean_video), "--output-dir", str(output)])
    assert exit_code == 2
    assert (output / "keep.txt").read_text(encoding="utf-8") == "do not overwrite"


def test_cli_reports_missing_video_stream(tmp_path: Path):
    audio_only = _make_video(tmp_path, _clean_frame(), audio_only=True)
    output = tmp_path / "audio-only-report"
    exit_code = verify.main([str(audio_only), "--output-dir", str(output)])
    assert exit_code == 1
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    codes = {item["code"] for item in report["objective_failures"]}
    assert "video_stream_missing" in codes
