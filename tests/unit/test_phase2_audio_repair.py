"""Phase 2 regression tests: verified sentence spans and continuity."""

from __future__ import annotations

import importlib
import json
import wave
from pathlib import Path

import numpy as np
import pytest

import scripts.build_concept_visual_diversity_pilot_v2 as build
from ai_video_generator.integrations.deterministic_whiteboard_provider import (
    frame_progress,
    story_fade_amount,
)
from ai_video_generator.video.captions import build_caption_cues, validate_cues
from ai_video_generator.video.narration_alignment import (
    validate_map,
    validate_v6_manifest,
)

ROOT = Path(__file__).resolve().parents[2]
V6 = ROOT / "artifacts/production_final_v6"
MAP_EN = V6 / "audio/verified_sentence_map_normalized_en.json"
MAP_AR = V6 / "audio/verified_sentence_map_normalized_ar-EG.json"
MANIFEST = V6 / "audio/audio_verified_manifest.json"
INTEGRITY = V6 / "audio/audio_integrity.json"


def _plan():
    return importlib.import_module("scripts.production_readiness_v3_plan")


def _expected(language: str) -> dict[str, list[str]]:
    return {
        concept.concept_id: list(concept.sentences(language))
        for concept in _plan().CONCEPTS
    }


def _order() -> list[str]:
    return [concept.concept_id for concept in _plan().CONCEPTS]


def _manifest() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def _map(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _db(samples: np.ndarray) -> float:
    rms = float(np.sqrt(np.mean(np.square(samples, dtype=np.float64))))
    return 20.0 * np.log10(max(rms, 1e-12))


def test_verified_maps_have_every_expected_sentence_complete():
    for language, path in (("en", MAP_EN), ("ar-EG", MAP_AR)):
        payload = _map(path)
        errors = validate_map(
            payload,
            language=language,
            expected=_expected(language),
            concept_order=_order(),
            require_complete=True,
        )
        assert not errors, (language, errors)
        assert len(payload["rows"]) == 42
        assert len({row["expected_text"] for row in payload["rows"]}) == 42


def test_maps_have_monotonic_non_overlapping_shared_ranges():
    for language, path in (("en", MAP_EN), ("ar-EG", MAP_AR)):
        payload = _map(path)
        grouped: dict[str, list[dict]] = {}
        for row in payload["rows"]:
            grouped.setdefault(row["concept"], []).append(row)
        for concept, rows in grouped.items():
            rows.sort(key=lambda row: row["sentence_index"])
            assert [row["sentence_index"] for row in rows] == [1, 2, 3]
            for left, right in zip(rows, rows[1:]):
                assert float(left["end"]) <= float(right["start"]) + 1e-6, (
                    language,
                    concept,
                )
                assert left["source_file"] == right["source_file"]


def test_source_windows_have_silent_edges():
    payload = _map(MAP_AR)
    payload_en = _map(MAP_EN)
    for language, payload in (("en", payload_en), ("ar-EG", payload)):
        for row in payload["rows"]:
            source = Path(row["source_file"])
            with wave.open(str(source), "rb") as handle:
                rate = handle.getframerate()
                start = int(round(float(row["start"]) * rate))
                end = int(round(float(row["end"]) * rate))
                assert end > start
                handle.setpos(start)
                first = np.frombuffer(
                    handle.readframes(int(0.02 * rate)), dtype="<i2"
                ).astype(np.float32) / 32768.0
                handle.setpos(max(start, end - int(0.02 * rate)))
                last = np.frombuffer(
                    handle.readframes(int(0.02 * rate)), dtype="<i2"
                ).astype(np.float32) / 32768.0
            assert _db(first) < -38.0, (language, row["concept"])
            assert _db(last) < -38.0, (language, row["concept"])


def test_v6_manifest_is_complete_and_sums_match():
    manifest = _manifest()
    errors = validate_v6_manifest(
        manifest,
        expected={language: _expected(language) for language in ("en", "ar-EG")},
        concept_order=_order(),
    )
    assert not errors, errors
    for language in ("en", "ar-EG"):
        concepts = manifest["languages"][language]["concepts"]
        assert len(concepts) == 14
        assert sum(len(concept["sentences"]) for concept in concepts) == 42
        for concept in concepts:
            total = sum(
                float(sentence["duration_seconds"])
                for sentence in concept["sentences"]
            )
            assert abs(total - float(concept["speech_seconds"])) < 0.02
            assert float(concept["speech_seconds"]) > 5.0


def test_v6_concept_audio_is_a_continuous_source_span():
    manifest = _manifest()
    for language in ("en", "ar-EG"):
        for concept in manifest["languages"][language]["concepts"]:
            audio = Path(concept["audio"]["path"])
            source = Path(concept["sentences"][0]["source_audio"])
            start = float(concept["source_span_start"])
            end = float(concept["source_span_end"])
            with wave.open(str(audio), "rb") as handle:
                rate = handle.getframerate()
                audio_samples = np.frombuffer(
                    handle.readframes(handle.getnframes()), dtype="<i2"
                ).astype(np.float32)
            with wave.open(str(source), "rb") as handle:
                rate2 = handle.getframerate()
                assert rate == rate2
                handle.setpos(int(round(start * rate)))
                source_samples = np.frombuffer(
                    handle.readframes(int(round((end - start) * rate))),
                    dtype="<i2",
                ).astype(np.float32)
            assert audio_samples.size == source_samples.size
            # Gain and the 5 ms silence-edge fade only; no internal cut.
            correlation = float(
                np.corrcoef(audio_samples, source_samples)[0, 1]
            )
            assert correlation > 0.999, (language, concept["concept_id"], correlation)


def test_v6_edges_and_integrity_are_clean():
    integrity = json.loads(INTEGRITY.read_text(encoding="utf-8"))
    assert integrity["passed"] is True
    assert integrity["errors"] == []
    for language in ("en", "ar-EG"):
        assert integrity["languages"][language]["sentence_count"] == 42
        assert integrity["languages"][language]["all_edges_silent"] is True
        assert integrity["languages"][language]["all_sentence_durations_positive"] is True


def test_timeline_and_captions_use_verified_durations():
    manifest = _manifest()
    plan = _plan()
    for language in ("en", "ar-EG"):
        timeline, _ = build._timeline(language, manifest, plan.CONCEPTS)
        assert len(timeline) == 14
        for concept in timeline:
            assert concept.speech_end > concept.start
            assert concept.end >= concept.speech_end
            assert abs(
                sum(
                    concept.sentence_ends[index]
                    - concept.sentence_starts[index]
                    for index in range(3)
                )
                - (concept.speech_end - concept.start)
            ) < 0.02
        cues = build_caption_cues(
            manifest["languages"][language]["concepts"], language=language
        )
        errors = validate_cues(cues, duration=timeline[-1].end)
        assert not errors, (language, errors)


def test_visual_clock_matches_audio_timeline():
    total = 270.434
    for seconds in (0.0, 19.896, 99.983, 252.367, 269.384):
        frame = int(round(seconds * 30))
        progress = frame_progress(frame, 30, total)
        assert abs(progress * total - seconds) <= 1.0 / 30.0
    assert frame_progress(10_000, 30, total) == 1.0


def test_story_fade_is_pre_rolled_before_the_boundary():
    # A boundary at 10 s must finish fading before the first word at 10 s.
    assert story_fade_amount(9.0, 100.0, [10.0]) == 0.0
    assert 0.4 < story_fade_amount(9.9, 100.0, [10.0]) < 0.6
    assert story_fade_amount(10.0, 100.0, [10.0]) == 0.0
    assert story_fade_amount(10.1, 100.0, [10.0]) == 0.0
    # The final fade still closes the lesson.
    assert story_fade_amount(99.9, 100.0, []) > 0.0


def test_v6_concat_uses_verified_spans_and_timeline(tmp_path):
    manifest = _manifest()
    plan = _plan()
    for language in ("en", "ar-EG"):
        timeline, _ = build._timeline(language, manifest, plan.CONCEPTS)
        destination = tmp_path / f"{language}_v6.wav"
        duration = build._concat_concepts(timeline, destination)
        assert abs(duration - timeline[-1].end) < 0.02
        assert destination.stat().st_size > 100_000


def test_wrong_plan_text_is_rejected():
    manifest = _manifest()
    plan = _plan()
    # The V6 manifest is tied to the production plan.  Mutating one sentence
    # must fail the guard instead of silently timing captions against the
    # wrong text.
    mutated = json.loads(json.dumps(manifest))
    mutated["languages"]["en"]["concepts"][0]["sentences"][0]["sentence"] = "wrong"
    with pytest.raises(RuntimeError, match="does not match the active plan"):
        build._timeline("en", mutated, plan.CONCEPTS)


def test_map_validator_rejects_missing_and_overlap():
    payload = _map(MAP_EN)
    broken = json.loads(json.dumps(payload))
    broken["rows"][0]["expected_text"] = "wrong"
    broken["rows"][1]["start"] = broken["rows"][0]["start"]
    errors = validate_map(
        broken,
        language="en",
        expected=_expected("en"),
        concept_order=_order(),
    )
    assert any("expected text mismatch" in error for error in errors)
    assert any("overlaps previous" in error for error in errors)
