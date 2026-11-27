"""End-to-end test of pre-recorded narration plus story rendering."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import pytest

from ai_video_generator.integrations.audiovisual_generation_provider import (
    GenerationRequest,
)
from ai_video_generator.integrations.deterministic_whiteboard_provider import (
    DeterministicWhiteboardProvider,
)
from ai_video_generator.integrations.pre_recorded_narrator import (
    PreRecordedNarrator,
)
from ai_video_generator.integrations.visual_storytelling import (
    build_story_visual,
)
from ai_video_generator.video.generation_contract import SceneSpec, VisualSpec
from ai_video_generator.video.media_probe import FFmpegTools

from tests.helpers import _write_wav, require_ffmpeg


class _SceneAwareProvider(DeterministicWhiteboardProvider):
    def generate(self, request):  # type: ignore[no-untyped-def]
        self.narrator.current_scene_id = request.scene.scene_id
        return super().generate(request)


def test_pre_recorded_story_scene_renders_and_muxes(tmp_path: Path):
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("ffmpeg is not available")
    media = FFmpegTools(ffmpeg, ffprobe)
    require_ffmpeg(media)

    approved = tmp_path / "approved.wav"
    _write_wav(approved, duration_seconds=2.0)

    text = (
        "A spam filter reads the email and predicts spam. "
        "The classifier compares features with the learned pattern."
    )
    visual = build_story_visual(
        VisualSpec(instructions=["test"], text_elements=[], drawing_steps=[]),
        scene_id="scene-prerec",
        title="Spam classification",
        segments=[("seg-1", text, 2.0)],
        key_points=["Spam classification"],
        total_seconds=2.0,
        language="en",
    )
    scene = SceneSpec(
        scene_id="scene-prerec",
        scene_index=0,
        title="Spam classification",
        learning_objective="Explain spam classification.",
        narration=text,
        speech_narration=text,
        narration_segments=[
            {
                "segment_id": "seg-1",
                "text": text,
                "speech_text": text,
                "visual_text": text,
                "estimated_duration_seconds": 2.0,
            }
        ],
        visual=visual,
        target_duration_seconds=2.0,
    )
    narrator = PreRecordedNarrator({"scene-prerec": approved})
    provider = _SceneAwareProvider(
        media, narrator, width=320, height=180, fps=5
    )
    request = GenerationRequest(
        job_id="prerec-job",
        scene=scene,
        requested_duration_seconds=2.0,
        selected_duration_seconds=2.0,
        scene_count=1,
        output_dir=tmp_path / "out",
        timeout_seconds=120.0,
        idempotency_key="prerec-test",
    )

    clip = provider.generate(request)
    info = media.probe(clip.video_path)

    assert clip.video_path.is_file()
    assert info.duration_seconds == pytest.approx(2.25, abs=0.2)
    assert info.audio is not None
    manifest = narrator.reuse_manifest()
    assert manifest["synthesized"] is False
    assert manifest["scenes"][0]["scene_id"] == "scene-prerec"
    assert manifest["scenes"][0]["source_sha256"] == hashlib.sha256(
        approved.read_bytes()
    ).hexdigest()
