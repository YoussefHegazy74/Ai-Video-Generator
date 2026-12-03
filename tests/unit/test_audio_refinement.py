"""Focused tests for the audio-only Arabic v4 refinement pipeline."""

from __future__ import annotations

import json
import subprocess
import wave
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from ai_video_generator.core.settings import Settings
from ai_video_generator.localization.audio_replacement import (
    ARABIC_VOICE,
    ENGLISH_VOICE,
    AudioRefinementError,
    NarrationSentence,
    SentenceSynthesis,
    SpeechProfile,
    SpeechSpan,
    SpeechSynthesizer,
    assemble_sentences,
    atomic_replace_with_backup,
    build_sentences,
    fit_sentence_audio,
    measure_onset_drift,
    mux_candidate,
    normalize_span_tts,
    update_lesson_metadata,
    validate_candidate,
)


def _manifest_and_render() -> tuple[list[dict], dict]:
    manifest = [
        {
            "scene_id": "scene-001",
            "segments": [
                {
                    "segment_id": "seg-01",
                    "duration_seconds": 4.0,
                    "text": "مرحبا بالـ Deep Learning، ثم نكمل.",
                    "sentence_boundaries": [
                        {
                            "start_seconds": 0.0,
                            "duration_seconds": 2.0,
                            "text": "مرحبا بالـ Deep Learning، ثم نكمل.",
                        },
                        {
                            "start_seconds": 2.0,
                            "duration_seconds": 2.0,
                            "text": "ونضيف مثالًا واقعيًا.",
                        },
                    ],
                }
            ],
        }
    ]
    render = {
        "titleDurationInFrames": 30,
        "fps": 30,
        "durationSeconds": 5.0,
        "scenes": [
            {
                "sceneId": "scene-001",
                "durationInFrames": 120,
                "audioSegments": [
                    {
                        "segmentId": "seg-01",
                        "startFrame": 0,
                        "durationInFrames": 120,
                        "durationSeconds": 4.0,
                    }
                ],
            }
        ],
    }
    return manifest, render


def _write_sine(path: Path, seconds: float, frequency: float = 440.0) -> None:
    rate = 24_000
    samples = np.arange(int(seconds * rate), dtype=np.float32) / rate
    audio = (0.2 * np.sin(2 * np.pi * frequency * samples)).astype(np.float32)
    pcm = (audio * 32767).astype("<i2").tobytes()
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(pcm)


def _sentence(
    *,
    text: str = "اختبار",
    start: float = 0.5,
    duration: float = 1.0,
    sentence_index: int = 0,
) -> NarrationSentence:
    span = SpeechSpan(
        original_text=text,
        tts_text=text,
        language="ar",
        voice=ARABIC_VOICE,
        rate_percent=0.0,
    )
    return NarrationSentence(
        scene_id="scene-001",
        segment_id="seg-01",
        sentence_index=sentence_index,
        text=text,
        spans=(span,),
        start_seconds=start,
        duration_seconds=duration,
        segment_start_seconds=0.0,
        segment_duration_seconds=4.0,
        boundary_index=sentence_index,
    )


def test_profile_uses_matched_egyptian_and_british_voices() -> None:
    profile = SpeechProfile()
    assert profile.arabic_voice == ARABIC_VOICE == "ar-EG-ShakirNeural"
    assert profile.english_voice == ENGLISH_VOICE == "en-GB-RyanNeural"
    assert profile.english_pitch_hz == -8.0
    assert profile.arabic_pitch_hz == 0.0


def test_normalize_tts_expands_acronyms_and_formulas_without_touching_script() -> None:
    assert normalize_span_tts("CNN", "en") == "C N N"
    assert normalize_span_tts("Recall@k", "en") == "Recall at k"
    assert normalize_span_tts("max(0, x):", "en") == "max of zero and x:"
    assert (
        normalize_span_tts(
            "attention = softmax(Q K-transpose / sqrt(d_k)) V.",
            "en",
        )
        == "Attention equals softmax of Q K transpose divided by square root "
        "of d k, times V."
    )
    assert normalize_span_tts("، ثم نكمل.", "ar") == "، ثم نكمل."


def test_build_sentences_preserves_order_boundaries_voices_and_pauses() -> None:
    manifest, render = _manifest_and_render()
    sentences = build_sentences(manifest, render, SpeechProfile())
    assert [item.sentence_index for item in sentences] == [0, 1]
    assert [item.start_seconds for item in sentences] == [1.0, 3.0]
    assert [item.duration_seconds for item in sentences] == [2.0, 2.0]
    first = sentences[0]
    english = [span for span in first.spans if span.language == "en"]
    assert english and english[0].voice == ENGLISH_VOICE
    assert english[0].rate_percent == 5.0
    assert english[0].pause_after_ms == 50
    assert any(
        span.language == "ar" and span.voice == ARABIC_VOICE
        for span in first.spans
    )


def test_legacy_arabic_cache_path_is_reconstructed(tmp_path: Path) -> None:
    import hashlib

    sentence = _sentence(text="الـ Deep Learning", duration=2.0)
    profile = SpeechProfile()
    synthesizer = SpeechSynthesizer(
        profile,
        ffmpeg_exe=Settings.load().ffmpeg_exe,
        cache_dir=tmp_path / "new-cache",
        legacy_arabic_cache_dir=tmp_path / "legacy-cache",
    )
    arabic = next(span for span in sentence.spans if span.language == "ar")
    key = hashlib.sha256(
        "|".join(
            (
                "mixed-tts-v2",
                arabic.voice,
                "+0%",
                "+0%",
                arabic.original_text.strip(),
            )
        ).encode("utf-8")
    ).hexdigest()[:32]
    legacy = tmp_path / "legacy-cache" / f"{key}.mp3"
    legacy.parent.mkdir(parents=True)
    legacy.write_bytes(b"x" * 2_000)
    assert synthesizer.legacy_arabic_path(arabic) == legacy


def test_build_sentences_rejects_a_boundary_outside_its_segment() -> None:
    manifest, render = _manifest_and_render()
    manifest[0]["segments"][0]["sentence_boundaries"][1][
        "duration_seconds"
    ] = 4.0
    with pytest.raises(AudioRefinementError, match="exceeds its segment"):
        build_sentences(manifest, render, SpeechProfile())


def test_assemble_sentences_places_audio_at_exact_offsets(tmp_path: Path) -> None:
    first = _sentence(start=0.5, duration=1.0, sentence_index=0)
    second = _sentence(start=2.0, duration=1.0, sentence_index=1)
    first_path = tmp_path / "first.wav"
    second_path = tmp_path / "second.wav"
    _write_sine(first_path, 1.0, 440.0)
    _write_sine(second_path, 1.0, 880.0)
    synthesis = [
        SentenceSynthesis(
            sentence=first,
            path=first_path,
            natural_seconds=1.0,
            fitted_seconds=1.0,
            atempo=1.0,
            arabic_rate=0.0,
            english_rate=5.0,
            attempt=1,
        ),
        SentenceSynthesis(
            sentence=second,
            path=second_path,
            natural_seconds=1.0,
            fitted_seconds=1.0,
            atempo=1.0,
            arabic_rate=0.0,
            english_rate=5.0,
            attempt=1,
        ),
    ]
    output = tmp_path / "assembled.wav"
    report = assemble_sentences(
        [first, second],
        synthesis,
        total_seconds=3.0,
        output_path=output,
        sample_rate=24_000,
    )
    assert report["sentences_placed"] == 2
    with wave.open(str(output), "rb") as handle:
        data = np.frombuffer(
            handle.readframes(handle.getnframes()), dtype="<i2"
        ).astype(np.float32) / 32768.0
    assert len(data) == 72_000
    assert float(np.sqrt(np.mean(data[12_000:36_000] ** 2))) > 0.05
    assert float(np.sqrt(np.mean(data[36_000:48_000] ** 2))) < 0.01
    assert float(np.sqrt(np.mean(data[48_000:72_000] ** 2))) > 0.05


class _FakeSynthesizer:
    def __init__(self, audio: np.ndarray, ffmpeg_exe: str) -> None:
        self.profile = SpeechProfile()
        self._audio = audio
        self._ffmpeg = ffmpeg_exe

    def synthesize_sentence(
        self, sentence: NarrationSentence, *, rate_adjustment: float = 0.0
    ) -> np.ndarray:
        return self._audio


def test_fit_sentence_audio_pads_short_audio_to_exact_window(tmp_path: Path) -> None:
    sentence = _sentence(duration=2.0)
    fake = _FakeSynthesizer(
        np.full(1_000, 0.1, dtype=np.float32), Settings.load().ffmpeg_exe
    )
    output = tmp_path / "fitted.wav"
    record = fit_sentence_audio(
        fake,
        sentence,
        output_path=output,
        temp_dir=tmp_path / "temp",
    )
    assert record.fitted_seconds == pytest.approx(2.0, abs=0.001)
    with wave.open(str(output), "rb") as handle:
        assert handle.getnframes() == 48_000


def test_fit_sentence_audio_rejects_excessive_speedup(tmp_path: Path) -> None:
    sentence = _sentence(duration=1.0)
    fake = _FakeSynthesizer(
        np.full(24_000 * 3, 0.1, dtype=np.float32),
        Settings.load().ffmpeg_exe,
    )
    with pytest.raises(AudioRefinementError, match="needs"):
        fit_sentence_audio(
            fake,
            sentence,
            output_path=tmp_path / "too-long.wav",
            temp_dir=tmp_path / "temp",
        )


def test_atomic_replacement_keeps_original_on_validation_failure(
    tmp_path: Path,
) -> None:
    target = tmp_path / "source.mp4"
    candidate = tmp_path / "candidate.mp4"
    backup = tmp_path / "backup" / "source.mp4"
    target.write_bytes(b"original")
    candidate.write_bytes(b"candidate")
    with pytest.raises(AudioRefinementError, match="did not pass"):
        atomic_replace_with_backup(
            candidate=candidate,
            target=target,
            backup=backup,
            validation={"passed": False},
        )
    assert target.read_bytes() == b"original"


def test_atomic_replacement_keeps_a_verified_backup(tmp_path: Path) -> None:
    target = tmp_path / "source.mp4"
    candidate = tmp_path / "candidate.mp4"
    backup = tmp_path / "backup" / "source.mp4"
    target.write_bytes(b"original")
    candidate.write_bytes(b"candidate")
    atomic_replace_with_backup(
        candidate=candidate,
        target=target,
        backup=backup,
        validation={"passed": True},
    )
    assert target.read_bytes() == b"candidate"
    assert backup.read_bytes() == b"original"


def _pad_to_validation_size(path: Path) -> None:
    if path.stat().st_size < 1_100_000:
        with path.open("ab") as handle:
            handle.write(b"\0" * (1_100_000 - path.stat().st_size))


def _synthetic_video(path: Path, ffmpeg_exe: str) -> None:
    subprocess.run(
        [
            ffmpeg_exe,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:r=10:d=2",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=2",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(path),
        ],
        check=True,
        timeout=120,
    )


def test_mux_and_validation_preserve_the_video_stream(tmp_path: Path) -> None:
    ffmpeg = Settings.load().ffmpeg_exe
    original = tmp_path / "original.mp4"
    _synthetic_video(original, ffmpeg)
    _pad_to_validation_size(original)
    audio = tmp_path / "new.wav"
    _write_sine(audio, 2.0, 880.0)
    candidate = tmp_path / "candidate.mp4"
    mux_candidate(
        video_path=original,
        audio_path=audio,
        output_path=candidate,
        ffmpeg_exe=ffmpeg,
    )
    _pad_to_validation_size(candidate)
    report = validate_candidate(
        original=original,
        candidate=candidate,
        ffmpeg_exe=ffmpeg,
        temp_dir=tmp_path / "streams",
        expected_width=320,
        expected_height=240,
        expected_fps=10,
        minimum_duration_seconds=1.0,
    )
    assert report["passed"] is True
    assert report["checks"]["video_stream_identical"] is True
    assert report["original_frames"] == report["candidate_frames"]


def _burst_wav(path: Path, offsets: list[float], duration: float = 4.0) -> None:
    rate = 16_000
    track = np.zeros(int(duration * rate), dtype=np.float32)
    for offset in offsets:
        start = int(offset * rate)
        length = int(0.25 * rate)
        t = np.arange(length, dtype=np.float32) / rate
        track[start : start + length] += 0.25 * np.sin(2 * np.pi * 440 * t)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes((track * 32767).astype("<i2").tobytes())


def test_onset_drift_detects_audio_placed_at_the_same_offsets(
    tmp_path: Path,
) -> None:
    original = tmp_path / "original.wav"
    replacement = tmp_path / "replacement.wav"
    _burst_wav(original, [1.0, 3.0])
    _burst_wav(replacement, [1.0, 3.0])
    report = measure_onset_drift(
        original_media=original,
        replacement_media=replacement,
        segment_starts=[("seg-1", 1.0), ("seg-2", 3.0)],
        ffmpeg_exe=Settings.load().ffmpeg_exe,
    )
    assert report["checked"] == 2
    assert report["passed"] is True
    assert report["maximum_abs_drift_seconds"] <= 0.02


def test_learning_metadata_is_updated_without_changing_identity(
    tmp_path: Path,
) -> None:
    video = tmp_path / "generated" / "lesson.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"new-video")
    lesson = video.parent / video.stem
    lesson.mkdir()
    (lesson / "run_metadata.json").write_text(
        json.dumps(
            {
                "status": "success",
                "video": {"sha256": "old", "size_bytes": 1},
                "validation": {"valid": True},
            }
        ),
        encoding="utf-8",
    )
    phase = tmp_path / "phase"
    phase.mkdir()
    replacement = update_lesson_metadata(
        video_path=video,
        phase_dir=phase,
        validation={
            "candidate": {
                "duration_seconds": 1228.54,
                "width": 1920,
                "height": 1080,
                "fps": 30.0,
                "video_codec": "h264",
                "audio_codec": "aac",
            }
        },
        original_sha256="old",
        replacement_sha256="new",
        backup_path=phase / "backup.mp4",
        profile=SpeechProfile(),
        synthesis_counts={
            "reused_arabic_spans": 5,
            "new_arabic_spans": 1,
            "new_english_spans": 2,
        },
    )
    assert replacement["replacement_sha256"] == "new"
    metadata = json.loads(
        (lesson / "run_metadata.json").read_text(encoding="utf-8")
    )
    assert metadata["video"]["sha256"] == "new"
    assert metadata["video"]["size_bytes"] == len(b"new-video")
    assert metadata["audio_replacement"]["reused_arabic_spans"] == 5
    assert metadata["audio_replacement"]["new_arabic_spans"] == 1
    assert metadata["audio_replacement"]["new_english_spans"] == 2
    sidecar = json.loads(
        (lesson / "audio_replacement_manifest.json").read_text(
            encoding="utf-8"
        )
    )
    assert sidecar["video"]["sha256"] == "new"
    assert (phase / "run_metadata.pre-phase11.json").is_file()


def test_validation_detects_a_changed_video_stream(tmp_path: Path) -> None:
    ffmpeg = Settings.load().ffmpeg_exe
    original = tmp_path / "original.mp4"
    _synthetic_video(original, ffmpeg)
    _pad_to_validation_size(original)
    changed = tmp_path / "changed.mp4"
    subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(original),
            "-c:v",
            "libx264",
            "-crf",
            "30",
            "-c:a",
            "copy",
            str(changed),
        ],
        check=True,
        timeout=120,
    )
    _pad_to_validation_size(changed)
    report = validate_candidate(
        original=original,
        candidate=changed,
        ffmpeg_exe=ffmpeg,
        temp_dir=tmp_path / "streams",
        expected_width=320,
        expected_height=240,
        expected_fps=10,
        minimum_duration_seconds=1.0,
    )
    assert report["checks"]["video_stream_identical"] is False
    assert report["passed"] is False
