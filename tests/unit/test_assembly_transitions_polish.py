"""Regression tests for assembly overlay removal and narration-safe fades.

Responsibility: prove that assembled videos no longer carry the legacy dark
footer/progress overlay by default, that ``fade_white`` uses the whiteboard
background without trimming or overlapping clips, and that H.264 output
dimensions/frame rate remain exact.
Workflow: command-level assertions with a recording FFmpeg wrapper plus a small
number of real FFmpeg renders for duration, audio, dimensions, and frame rate.
Inputs: temporary clips and generated overlays.
Outputs: no artifacts outside ``tmp_path``.
Interacts with: ``video.assembly``, ``core.constants``, and ``config`` defaults.
"""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from PIL import Image, ImageDraw

from ai_video_generator.core.constants import TransitionStyle
from ai_video_generator.video.assembly import (
    BACKGROUND_COLOR,
    AssemblyEntry,
    AssemblyOptions,
    FFmpegAssembler,
    _effective_fade,
    _fade_filters,
)

from tests.helpers import create_test_clip

REPO_ROOT = Path(__file__).resolve().parents[2]


class RecordingTools:
    """Minimal FFmpeg wrapper that records commands instead of executing them."""

    def __init__(self, duration_seconds: float = 1.2) -> None:
        self.ffmpeg_path = "ffmpeg"
        self.ffprobe_path = "ffprobe"
        self.duration_seconds = duration_seconds
        self.commands: list[list[str]] = []

    def probe(self, _path: Path) -> SimpleNamespace:
        return SimpleNamespace(duration_seconds=self.duration_seconds)

    def run(self, args, **_kwargs) -> SimpleNamespace:
        self.commands.append([str(item) for item in args])
        return SimpleNamespace(returncode=0, stderr="")


def _scene_entry(tmp_path: Path, *, title: str = "Equivalent fractions") -> AssemblyEntry:
    source = tmp_path / "source-scene.mp4"
    source.write_bytes(b"stand-in-source")
    return AssemblyEntry(
        kind="scene",
        scene_id="scene-1",
        scene_index=0,
        title=title,
        section_title="Chapter One",
        source_path=source,
        duration_seconds=1.2,
    )


def _filter_complex(command: list[str]) -> str:
    return command[command.index("-filter_complex") + 1]


def _input_count(command: list[str]) -> int:
    return sum(1 for token in command if token == "-i")


def _normalize_command(
    tmp_path: Path, options: AssemblyOptions
) -> tuple[list[str], str]:
    tools = RecordingTools()
    assembler = FFmpegAssembler(tools, options)
    assembler._normalize_scene(
        _scene_entry(tmp_path), tmp_path / "normalized-scene.mp4", 2
    )
    command = tools.commands[-1]
    return command, _filter_complex(command)


def _base_options(**overrides) -> AssemblyOptions:
    values = {
        "include_intro": False,
        "include_outro": False,
        "width": 320,
        "height": 180,
        "fps": 10,
        "preset": "ultrafast",
        "crf": 28,
    }
    values.update(overrides)
    return AssemblyOptions(**values)


def test_overlay_ui_defaults_off_and_shipped_config_matches() -> None:
    options = AssemblyOptions()

    assert options.show_scene_titles is False
    assert options.show_progress is False
    assert options.transition is TransitionStyle.FADE_WHITE
    assert options.width == 1280
    assert options.height == 720
    assert options.fps == 24

    config = yaml.safe_load(
        (REPO_ROOT / "config" / "video_generation.yaml").read_text(
            encoding="utf-8"
        )
    )
    assembly = config["assembly"]
    assert assembly["show_scene_titles"] is False
    assert assembly["show_progress"] is False
    assert assembly["transition"] == TransitionStyle.FADE_WHITE.value
    assert assembly["width"] % 2 == 0
    assert assembly["height"] % 2 == 0


def test_default_render_has_no_overlay_input_or_filter(tmp_path: Path) -> None:
    command, filter_complex = _normalize_command(tmp_path, _base_options())

    assert _input_count(command) == 1
    assert "overlay" not in filter_complex
    assert "overlay" not in " ".join(command)
    assert "[1:v]" not in filter_complex
    assert "-overlay.png" not in " ".join(command)


def test_show_progress_alone_is_a_no_op(tmp_path: Path) -> None:
    command, filter_complex = _normalize_command(
        tmp_path, _base_options(show_progress=True)
    )

    assert _input_count(command) == 1
    assert "overlay" not in filter_complex


def test_legacy_title_overlay_never_draws_scene_counter_or_chapter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    options = _base_options(show_scene_titles=True, show_progress=True)
    command, filter_complex = _normalize_command(tmp_path, options)

    assert _input_count(command) == 2
    assert "[1:v]format=rgba[overlay]" in filter_complex
    assert "overlay=0:0" in filter_complex

    drawn: list[str] = []
    original_text = ImageDraw.ImageDraw.text

    def capture_text(self, xy, text, *args, **kwargs):
        drawn.append(str(text))
        return original_text(self, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", capture_text)
    assembler = FFmpegAssembler(RecordingTools(), options)
    overlay_path = tmp_path / "legacy-overlay.png"
    assembler._create_scene_overlay(_scene_entry(tmp_path), overlay_path, 2)

    assert drawn, "legacy title overlay should draw the scene title"
    assert drawn == ["Equivalent fractions"]
    assert "Chapter One" not in " ".join(drawn)
    assert all(
        re.search(r"Scene\s+\d+\s+of\s+\d+", text) is None for text in drawn
    )

    with Image.open(overlay_path) as image:
        alpha = image.convert("RGBA").getchannel("A")
        width, height = alpha.size
        bottom_band = alpha.crop((0, height - max(24, height // 8), width, height))
        assert bottom_band.getbbox() is None, "no dark bottom footer should remain"
        assert all(
            alpha.getpixel((x, height - 1)) == 0 for x in (0, width // 2, width - 1)
        )
        content_box = alpha.getbbox()
        assert content_box is not None
        assert content_box[2] < width, "legacy title chip must not span the frame"


def test_legacy_title_overlay_render_keeps_duration_and_audio(
    media_tools, tmp_path: Path
) -> None:
    source = create_test_clip(
        tmp_path / "overlay-source.mp4",
        media_tools,
        duration=1.0,
        width=320,
        height=180,
        fps=10,
    )
    source_info = media_tools.probe(source)
    options = _base_options(
        show_scene_titles=True,
        show_progress=True,
        transition=TransitionStyle.FADE_WHITE,
        transition_duration_seconds=0.3,
    )
    assembler = FFmpegAssembler(media_tools, options)
    entry = AssemblyEntry(
        kind="scene",
        scene_id="overlay-scene",
        scene_index=0,
        title="Legacy title",
        section_title="Removed chapter",
        source_path=source,
        duration_seconds=source_info.duration_seconds,
    )
    normalized = tmp_path / "normalized-overlay.mp4"

    assembler._normalize_scene(entry, normalized, 1)
    info = media_tools.probe(normalized)

    assert info.video is not None
    assert info.audio is not None
    assert info.duration_seconds == pytest.approx(
        source_info.duration_seconds, abs=0.12
    )
    assert info.audio_video_duration_delta_seconds is not None
    assert info.audio_video_duration_delta_seconds <= 0.15


def test_fade_white_uses_background_colour_and_stays_inside_clip() -> None:
    options = _base_options(
        transition=TransitionStyle.FADE_WHITE,
        transition_duration_seconds=0.3,
    )
    duration = 1.2
    filters = _fade_filters(options, duration)

    assert filters == [
        f"fade=t=in:st=0:d=0.300:color={BACKGROUND_COLOR}",
        f"fade=t=out:st=0.900:d=0.300:color={BACKGROUND_COLOR}",
    ]
    assert BACKGROUND_COLOR == "#F8FAFC"
    assert all("black" not in item for item in filters)

    fade = _effective_fade(options, duration)
    assert fade == pytest.approx(0.3)
    assert fade <= duration / 2
    fade_out_start = duration - fade
    assert fade_out_start + fade == pytest.approx(duration)


def test_fade_black_and_cut_remain_supported() -> None:
    black = _base_options(
        transition=TransitionStyle.FADE_BLACK,
        transition_duration_seconds=0.3,
    )
    cut = _base_options(transition=TransitionStyle.CUT)

    assert _fade_filters(black, 1.2) == [
        "fade=t=in:st=0:d=0.300:color=black",
        "fade=t=out:st=0.900:d=0.300:color=black",
    ]
    assert _fade_filters(cut, 1.2) == []


def test_fade_white_command_does_not_trim_or_overlap_clips(tmp_path: Path) -> None:
    command, filter_complex = _normalize_command(
        tmp_path,
        _base_options(
            transition=TransitionStyle.FADE_WHITE,
            transition_duration_seconds=0.3,
        ),
    )

    assert f"fade=t=in:st=0:d=0.300:color={BACKGROUND_COLOR}" in filter_complex
    assert (
        f"fade=t=out:st=0.900:d=0.300:color={BACKGROUND_COLOR}" in filter_complex
    )
    assert "xfade" not in filter_complex
    assert "acrossfade" not in filter_complex
    assert command[command.index("-t") + 1] == "1.200"
    assert "apad=whole_dur=1.200" in filter_complex
    assert "atrim=0:1.200" in filter_complex


def test_fade_style_does_not_change_audio_or_duration_command(
    tmp_path: Path,
) -> None:
    commands: dict[TransitionStyle, str] = {}
    for transition in (
        TransitionStyle.CUT,
        TransitionStyle.FADE_BLACK,
        TransitionStyle.FADE_WHITE,
    ):
        command, filter_complex = _normalize_command(
            tmp_path,
            _base_options(
                transition=transition,
                transition_duration_seconds=0.3,
            ),
        )
        assert command[command.index("-t") + 1] == "1.200"
        commands[transition] = filter_complex.split("[0:a]", 1)[1]

    assert commands[TransitionStyle.CUT] == commands[TransitionStyle.FADE_BLACK]
    assert commands[TransitionStyle.CUT] == commands[TransitionStyle.FADE_WHITE]


def test_odd_output_dimensions_are_rejected() -> None:
    with pytest.raises(ValueError, match="even"):
        AssemblyOptions(width=1281)
    with pytest.raises(ValueError, match="even"):
        AssemblyOptions(height=721)

    valid = AssemblyOptions(width=1280, height=720)
    assert (valid.width, valid.height) == (1280, 720)


def test_fade_transitions_require_positive_duration() -> None:
    with pytest.raises(ValueError, match="positive transition duration"):
        AssemblyOptions(
            transition=TransitionStyle.FADE_WHITE,
            transition_duration_seconds=0,
        )
    with pytest.raises(ValueError, match="positive transition duration"):
        AssemblyOptions(
            transition=TransitionStyle.FADE_BLACK,
            transition_duration_seconds=0,
        )


def test_fade_white_render_preserves_duration_and_audio(
    media_tools, tmp_path: Path
) -> None:
    source = create_test_clip(
        tmp_path / "source.mp4",
        media_tools,
        duration=1.0,
        width=320,
        height=180,
        fps=10,
    )
    source_info = media_tools.probe(source)
    options = _base_options(
        transition=TransitionStyle.FADE_WHITE,
        transition_duration_seconds=0.3,
    )
    assembler = FFmpegAssembler(media_tools, options)
    entry = AssemblyEntry(
        kind="scene",
        scene_id="fade-scene",
        scene_index=0,
        title="Fade scene",
        source_path=source,
        duration_seconds=source_info.duration_seconds,
    )

    normalized = tmp_path / "normalized.mp4"
    assembler._normalize_scene(entry, normalized, 1)
    info = media_tools.probe(normalized)

    assert info.video is not None
    assert info.audio is not None
    assert info.duration_seconds == pytest.approx(
        source_info.duration_seconds, abs=0.12
    )
    assert info.audio_video_duration_delta_seconds is not None
    assert info.audio_video_duration_delta_seconds <= 0.15


def test_defaults_render_native_1280x720_at_24fps(
    media_tools, tmp_path: Path
) -> None:
    source = create_test_clip(
        tmp_path / "source-720p.mp4",
        media_tools,
        duration=0.6,
        width=1280,
        height=720,
        fps=24,
    )
    source_info = media_tools.probe(source)
    assert source_info.video is not None
    assert source_info.video.width == 1280
    assert source_info.video.height == 720
    assert source_info.video.fps == pytest.approx(24.0, abs=0.1)

    options = AssemblyOptions(
        include_intro=False,
        include_outro=False,
        preset="ultrafast",
        crf=28,
    )  # defaults: 1280x720, 24 fps, fade_white
    assembler = FFmpegAssembler(media_tools, options)
    entry = AssemblyEntry(
        kind="scene",
        scene_id="native-720p",
        scene_index=0,
        title="Native 720p",
        source_path=source,
        duration_seconds=source_info.duration_seconds,
    )
    normalized = tmp_path / "normalized-720p.mp4"

    assembler._normalize_scene(entry, normalized, 1)
    info = media_tools.probe(normalized)

    assert info.video is not None
    assert info.video.width == 1280
    assert info.video.height == 720
    assert info.video.fps == pytest.approx(24.0, abs=0.1)
    assert info.video.nb_frames is not None
    assert info.video.nb_frames >= int(options.fps * source_info.duration_seconds) - 1
