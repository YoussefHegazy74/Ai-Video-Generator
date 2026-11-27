"""Phase 5 English-only narrative, audio, and visual-plan tests."""

from __future__ import annotations

import json
import math
import wave
from pathlib import Path

import pytest

from ai_video_generator.video.english_narrative import (
    RAIL_SECTIONS,
    load_source_sentences,
    validate_plan,
)
from scripts.production_readiness_v6_english_plan import (
    NEW_AUDIO_DEPENDENCIES,
    SCENE_SET,
    load_plan,
)

ROOT = Path(__file__).resolve().parents[2]
PHASE5 = ROOT / "artifacts/production_final_v6/phase5/english"
MANIFEST = PHASE5 / "english_phase5_manifest.json"
VISUAL = PHASE5 / "english_phase5_visual_spec.json"
SCENE = PHASE5 / "english_phase5_scene_spec.json"
TIMELINE = PHASE5 / "english_phase5_visual_timeline.json"
MASTER = PHASE5 / "english_phase5_master.wav"


def test_english_plan_shape_and_sections() -> None:
    plan = load_plan()
    assert len(plan.beats) == 16
    assert plan.sentence_count == 89
    assert [beat.beat_id for beat in plan.beats[:3]] == [
        "opening",
        "dataset",
        "data_collection",
    ]
    assert plan.beats[-1].beat_id == "closing"
    counts = {
        section: sum(1 for beat in plan.beats if beat.section == section)
        for section in ("data", "model", "train", "evaluate", "deploy")
    }
    assert counts == {"data": 3, "model": 4, "train": 3, "evaluate": 3, "deploy": 1}
    assert validate_plan(plan) == []


def test_english_plan_uses_only_approved_source_sentences() -> None:
    plan = load_plan()
    source = load_source_sentences(SCENE_SET)
    seen: set[tuple[str, str, int]] = set()
    for beat in plan.beats:
        for sentence in beat.sentences:
            assert sentence.ref.key() in source
            assert source[sentence.ref.key()] == sentence.text
            assert sentence.ref.key() not in seen
            seen.add(sentence.ref.key())
    assert len(seen) == 89


def test_english_plan_has_explicit_new_audio_dependencies() -> None:
    ids = {item["id"] for item in NEW_AUDIO_DEPENDENCIES}
    assert {"EN-N1", "EN-N2", "EN-N3", "EN-N4", "EN-N5", "EN-N6"} <= ids
    assert any("Threshold" in item["purpose"] for item in NEW_AUDIO_DEPENDENCIES)
    assert not any(
        "NEW AUDIO" in sentence.text
        for beat in load_plan().beats
        for sentence in beat.sentences
    )


@pytest.mark.skipif(not MANIFEST.is_file(), reason="Phase 5 English audio not built")
def test_phase5_manifest_matches_plan_and_audio() -> None:
    plan = load_plan()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert manifest["language"] == "en"
    assert manifest["voice"] == "Kokoro af_heart"
    assert manifest["beat_count"] == 16
    assert manifest["sentence_count"] == 89
    assert len(manifest["beats"]) == 16
    assert manifest["cut_warnings"] == []
    assert manifest["master"]["path"].endswith("english_phase5_master.wav")
    assert MASTER.is_file()
    assert manifest["master"]["duration_seconds"] > 450
    assert manifest["new_audio_dependencies"]
    for beat, record in zip(plan.beats, manifest["beats"]):
        assert record["beat_id"] == beat.beat_id
        assert record["section"] == beat.section
        assert [item["sentence"] for item in record["sentences"]] == [
            sentence.text for sentence in beat.sentences
        ]
        assert record["audio"]["duration_seconds"] > 0
        assert record["speech_seconds"] == pytest.approx(record["event_seconds"])
        assert record["sentence_speech_seconds"] <= record["speech_seconds"] + 0.01
    total = sum(float(record["audio"]["duration_seconds"]) for record in manifest["beats"])
    assert total == pytest.approx(manifest["master"]["duration_seconds"], abs=0.02)
    sentences = [
        sentence
        for record in manifest["beats"]
        for sentence in record["sentences"]
    ]
    starts = [float(sentence["master_start_seconds"]) for sentence in sentences]
    ends = [float(sentence["master_end_seconds"]) for sentence in sentences]
    assert starts == sorted(starts)
    assert ends == sorted(ends)
    assert starts[0] >= 0.0
    assert ends[-1] <= float(manifest["master"]["duration_seconds"]) + 0.01


@pytest.mark.skipif(not MASTER.is_file(), reason="Phase 5 English master not built")
def test_phase5_master_has_no_long_digital_zero_and_is_not_clipped() -> None:
    with wave.open(str(MASTER), "rb") as handle:
        assert handle.getframerate() == 24000
        assert handle.getnchannels() == 1
        assert handle.getsampwidth() == 2
        frames = handle.readframes(handle.getnframes())
    import numpy as np

    samples = np.frombuffer(frames, dtype="<i2")
    assert samples.size > 0
    zero = samples == 0
    longest = 0
    run = 0
    for value in zero:
        if value:
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    assert longest / 24000 < 0.35
    peak = float(np.max(np.abs(samples.astype(np.float32)))) / 32768.0
    assert peak <= 0.95
    rms = math.sqrt(float(np.mean((samples.astype(np.float32) / 32768.0) ** 2)))
    assert -30.0 < 20.0 * math.log10(max(rms, 1e-9)) < -12.0


@pytest.mark.skipif(not VISUAL.is_file(), reason="Phase 5 English visual plan not built")
def test_phase5_visual_plan_has_rail_headlines_case_and_handoffs() -> None:
    visual = json.loads(VISUAL.read_text(encoding="utf-8"))
    scene = json.loads(SCENE.read_text(encoding="utf-8"))
    timeline = json.loads(TIMELINE.read_text(encoding="utf-8"))
    actions = visual["drawing_actions"]
    roles = [action.get("semantic_role") for action in actions]
    assert roles.count("section_rail") == 16
    assert roles.count("case_card") == 16
    assert roles.count("focus_statement") == 89
    assert roles.count("section_handoff") == 6
    assert roles.count("concept_tick") == 14 * 16
    assert roles.count("focus_kicker") >= 32
    assert roles.count("case_detail") >= 10
    assert not any(role == "beat_cover" for role in roles)
    assert timeline["rail_sections"] == list(RAIL_SECTIONS)
    assert len(timeline["beats"]) == 16
    assert len(scene["narration_segments"]) == 16
    assert scene["language"] == "en"
    assert scene["target_duration_seconds"] > 450


@pytest.mark.skipif(not VISUAL.is_file(), reason="Phase 5 English visual plan not built")
def test_phase5_visual_is_ltr_and_bounded() -> None:
    visual = json.loads(VISUAL.read_text(encoding="utf-8"))
    for action in visual["drawing_actions"]:
        for point in action.get("points", []):
            assert 0.0 <= point["x"] <= 1.0
            assert 0.0 <= point["y"] <= 1.0
        if action["action_type"] == "write_text" and action.get("semantic_role") != "section_rail":
            region = action["region"]
            assert region["x"] <= 0.49, action["action_id"]
            assert action["direction"] == "ltr"
            assert action["alignment"] == "left"
    panel_points = [
        point
        for action in visual["drawing_actions"]
        for point in action.get("points", [])
        if point["x"] >= 0.5
    ]
    assert panel_points
    assert min(point["x"] for point in panel_points) >= 0.499


@pytest.mark.skipif(not VISUAL.is_file(), reason="Phase 5 English visual plan not built")
def test_phase5_visual_headlines_handoffs_and_kickers_are_bounded() -> None:
    visual = json.loads(VISUAL.read_text(encoding="utf-8"))
    actions = visual["drawing_actions"]
    headlines = [a for a in actions if a.get("semantic_role") == "focus_statement"]
    handoffs = [a for a in actions if a.get("semantic_role") == "section_handoff"]
    assert len(headlines) == 89
    assert all(a["end_fraction"] > a["start_fraction"] for a in headlines)
    assert all(a["end_fraction"] > a["start_fraction"] for a in handoffs)
    kickers = [
        a["text"]
        for a in actions
        if a.get("semantic_role") == "focus_kicker"
        and a.get("text", "").split(" · ")[-1].endswith("/14")
    ]
    assert "15/14" not in kickers
    assert any(text.endswith("14/14") for text in kickers)
    detail_texts = [
        a.get("text", "")
        for a in actions
        if a.get("semantic_role") == "case_detail"
    ]
    for expected in (
        "Training / Validation / Test",
        "Cutoff",
        "Precision",
        "Recall",
        "Ranking",
        "Latency",
        "Tuning",
        "Weights",
    ):
        assert any(expected in text for text in detail_texts), expected


@pytest.mark.skipif(not SCENE.is_file(), reason="Phase 5 English scene plan not built")
def test_phase5_visual_qa_gates_pass() -> None:
    from ai_video_generator.video.generation_contract import SceneSpec
    from ai_video_generator.video.professional_quality import evaluate_professional_scenes
    from ai_video_generator.video.semantic_visual_audit import evaluate_semantic_visuals
    from ai_video_generator.video.visual_diversity import evaluate_visual_diversity
    from ai_video_generator.video.visual_pacing import evaluate_visual_pacing

    scene = SceneSpec(**json.loads(SCENE.read_text(encoding="utf-8")))
    professional = evaluate_professional_scenes([scene])
    pacing = evaluate_visual_pacing([scene])
    diversity = evaluate_visual_diversity([scene])
    semantic = evaluate_semantic_visuals([scene])
    assert professional.passed, professional.errors
    assert pacing.passed, pacing.errors
    assert diversity.passed, diversity.errors
    assert semantic.passed, semantic.errors
    assert not professional.errors
