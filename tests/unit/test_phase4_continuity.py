"""Phase 4 continuity regression tests."""

from __future__ import annotations

import importlib
import json
import wave
from pathlib import Path

import numpy as np

import scripts.build_concept_visual_diversity_pilot_v2 as build
from ai_video_generator.video.captions import build_caption_cues, validate_cues
from ai_video_generator.video.lesson_continuity import (
    FINAL_HOLD_SECONDS,
    TRANSITION_PAUSE_SECONDS,
    continuity_concepts,
    continuity_hold_seconds,
    continuity_total_seconds,
)

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "artifacts/production_readiness_v3/audio_approved_manifest.json"


def _manifest() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def test_continuity_holds_replace_legacy_three_second_holds():
    manifest = _manifest()
    for language in ("en", "ar-EG"):
        concepts = manifest["languages"][language]["concepts"]
        adjusted = continuity_concepts(concepts)
        assert len(adjusted) == len(concepts)
        for index, concept in enumerate(adjusted):
            expected = continuity_hold_seconds(index, len(adjusted))
            assert concept["hold_seconds"] == expected
            assert concept["event_seconds"] == round(
                float(concept["speech_seconds"]) + expected, 4
            )
        assert adjusted[-1]["hold_seconds"] == FINAL_HOLD_SECONDS
        assert all(
            concept["hold_seconds"] == TRANSITION_PAUSE_SECONDS
            for concept in adjusted[:-1]
        )
        old_total = sum(float(concept["event_seconds"]) for concept in concepts)
        new_total = continuity_total_seconds(adjusted)
        assert old_total - new_total > 20.0


def test_builder_timeline_uses_continuity_holds():
    plan = importlib.import_module("scripts.production_readiness_v3_plan")
    manifest = _manifest()
    for language in ("en", "ar-EG"):
        timeline, _ = build._timeline(language, manifest, plan.CONCEPTS)
        for index, concept in enumerate(timeline):
            hold = concept.end - concept.speech_end
            expected = continuity_hold_seconds(index, len(timeline))
            assert abs(hold - expected) < 1e-6
        expected_total = continuity_total_seconds(
            continuity_concepts(manifest["languages"][language]["concepts"])
        )
        assert abs(timeline[-1].end - expected_total) < 1e-3


def test_concat_trims_legacy_holds_and_matches_timeline(tmp_path):
    plan = importlib.import_module("scripts.production_readiness_v3_plan")
    manifest = _manifest()
    for language in ("en", "ar-EG"):
        timeline, _ = build._timeline(language, manifest, plan.CONCEPTS)
        destination = tmp_path / f"{language}.wav"
        duration = build._concat_concepts(timeline, destination)
        assert abs(duration - timeline[-1].end) < 0.02
        with wave.open(str(destination), "rb") as handle:
            rate = handle.getframerate()
            channels = handle.getnchannels()
            width = handle.getsampwidth()
            frames = handle.readframes(handle.getnframes())
        samples = np.frombuffer(frames, dtype=np.int16).reshape(-1, channels)
        # Final tail is the short V5 hold, not a legacy 3-second zero block.
        tail = samples[-int(0.5 * rate) :]
        assert float(np.sqrt(np.mean(tail.astype(np.float64) ** 2))) < 5.0
        assert samples.shape[0] / rate >= timeline[-1].end - 0.02


def test_continuity_captions_validate_and_end_with_speech():
    manifest = _manifest()
    for language in ("en", "ar-EG"):
        record = manifest["languages"][language]
        concepts = continuity_concepts(record["concepts"])
        cues = build_caption_cues(concepts, language=language)
        errors = validate_cues(cues, duration=continuity_total_seconds(concepts))
        assert not errors, errors
        last_speech_end = sum(
            float(concept["speech_seconds"]) for concept in concepts
        ) + TRANSITION_PAUSE_SECONDS * (len(concepts) - 1)
        assert cues[-1].end <= last_speech_end + 0.1


def test_no_unspoken_takeaway_actions():
    plan = importlib.import_module("scripts.production_readiness_v3_plan")
    manifest = _manifest()
    for language in ("en", "ar-EG"):
        timeline, _ = build._timeline(language, manifest, plan.CONCEPTS)
        _, builder, _ = build._build_visual(
            timeline, language=language, total_seconds=timeline[-1].end
        )
        for action in builder.actions:
            text = (action.label or "") + " " + (action.text or "")
            assert "TAKEAWAY" not in text
            assert "الخلاصة" not in text
