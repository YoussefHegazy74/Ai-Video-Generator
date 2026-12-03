"""Final MP4 validation using a local FFmpeg binary."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

_DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_VIDEO_RE = re.compile(r"Video:\s*([^,\s]+).*?(\d{2,5})x(\d{2,5})")
_FPS_RE = re.compile(r"(\d+(?:\.\d+)?)\s*fps")
_AUDIO_RE = re.compile(r"Audio:\s*([^,\s]+)")


def validate_mp4(
    path: Path,
    *,
    ffmpeg_exe: str,
    expected_width: int,
    expected_height: int,
    expected_fps: int,
    minimum_duration_seconds: float = 30.0,
) -> dict[str, Any]:
    report: dict[str, Any] = {
        "path": str(path),
        "exists": path.is_file(),
        "size_bytes": path.stat().st_size if path.is_file() else 0,
        "valid": False,
    }
    if not path.is_file():
        report["error"] = "file does not exist"
        return report
    if not ffmpeg_exe:
        report["error"] = "ffmpeg binary is not available"
        return report

    result = subprocess.run(
        [ffmpeg_exe, "-hide_banner", "-i", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    output = (result.stderr or "") + (result.stdout or "")
    report["ffmpeg_probe"] = output[-4_000:]

    duration_match = _DURATION_RE.search(output)
    if duration_match:
        hours, minutes, seconds = duration_match.groups()
        report["duration_seconds"] = round(
            int(hours) * 3600 + int(minutes) * 60 + float(seconds), 3
        )
    video_match = _VIDEO_RE.search(output)
    if video_match:
        report["video_codec"] = video_match.group(1)
        report["width"] = int(video_match.group(2))
        report["height"] = int(video_match.group(3))
    fps_match = _FPS_RE.search(output)
    if fps_match:
        report["fps"] = float(fps_match.group(1))
    audio_match = _AUDIO_RE.search(output)
    if audio_match:
        report["audio_codec"] = audio_match.group(1)

    checks = {
        "has_duration": "duration_seconds" in report,
        "minimum_duration": report.get("duration_seconds", 0)
        >= minimum_duration_seconds,
        "has_video": "video_codec" in report,
        "has_audio": "audio_codec" in report,
        "width_matches": report.get("width") == expected_width,
        "height_matches": report.get("height") == expected_height,
        "fps_matches": report.get("fps") is not None
        and abs(float(report["fps"]) - expected_fps) < 0.5,
        "non_trivial_size": report["size_bytes"] > 1_000_000,
    }
    report["checks"] = checks
    report["valid"] = all(checks.values())
    return report


__all__ = ["validate_mp4"]
