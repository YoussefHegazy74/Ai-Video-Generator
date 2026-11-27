"""Phase 6 bilingual continuity and integration tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ai_video_generator.video.bilingual_continuity import (
    BASELINE_HASHES,
    EXPECTED_HANDOFFS,
    PHASE4,
    PHASE5,
    SECTION_COUNTS,
    audit_text_fit,
    build_bundle_manifest,
    load_bundle,
    validate_bundle,
)
from ai_video_generator.video.captions import build_caption_cues, validate_cues
from ai_video_generator.video.generation_contract import SceneSpec
from ai_video_generator.video.professional_quality import evaluate_professional_scenes
from ai_video_generator.video.semantic_visual_audit import evaluate_semantic_visuals
from ai_video_generator.video.visual_diversity import evaluate_visual_diversity
from ai_video_generator.video.visual_pacing import evaluate_visual_pacing

ROOT = Path(__file__).resolve().parents[2]
BUNDLE = ROOT / "artifacts/production_final_v6/phase6/bundle/bilingual_bundle.json"


def test_bundle_loads_both_languages_and_passes_contract() -> None:
    bundle = load_bundle()
    assert set(bundle.languages) == {"en", "ar-EG"}
    assert validate_bundle(bundle) == []
    assert len(bundle.beat_ids) == 16
    assert bundle.beat_ids[0] == "opening"
    assert bundle.beat_ids[-1] == "closing"


def test_bundle_keeps_language_specific_sentence_counts() -> None:
    bundle = load_bundle()
    assert bundle.cuts["en"].sentence_count == 89
    assert bundle.cuts["ar-EG"].sentence_count == 95
    assert bundle.cuts["en"].duration == pytest.approx(495.675, abs=0.05)
    assert bundle.cuts["ar-EG"].duration == pytest.approx(445.235, abs=0.05)


def test_both_languages_share_sections_and_beat_order() -> None:
    bundle = load_bundle()
    cuts = list(bundle.cuts.values())
    beat_ids = [[beat["beat_id"] for beat in cut.beats] for cut in cuts]
    assert beat_ids[0] == beat_ids[1]
    for cut in cuts:
        counts = {
            section: sum(1 for beat in cut.beats if beat["section"] == section)
            for section in SECTION_COUNTS
        }
        assert counts == SECTION_COUNTS
        assert cut.beats[0]["section"] == "frame"
        assert cut.beats[-1]["section"] == "closing"


def test_sentence_boundaries_stay_inside_beats_and_are_monotonic() -> None:
    bundle = load_bundle()
    for cut in bundle.cuts.values():
        previous_end = -1.0
        for beat in cut.beats:
            beat_start = float(beat["start_seconds"])
            beat_end = float(beat["end_seconds"])
            assert beat_end > beat_start
            for sentence in beat["sentences"]:
                start = float(sentence["master_start_seconds"])
                end = float(sentence["master_end_seconds"])
                assert start >= beat_start - 0.02
                assert end <= beat_end + 0.02
                assert start >= previous_end - 0.02
                assert end > start
                previous_end = end
        assert previous_end <= cut.duration + 0.05


def test_caption_times_are_absolute_and_end_at_the_master() -> None:
    bundle = load_bundle()
    for cut in bundle.cuts.values():
        sentences = [
            sentence
            for beat in cut.beats
            for sentence in beat["sentences"]
        ]
        starts = [float(sentence["master_start_seconds"]) for sentence in sentences]
        ends = [float(sentence["master_end_seconds"]) for sentence in sentences]
        assert starts == sorted(starts)
        assert ends == sorted(ends)
        assert ends[-1] <= cut.duration + 0.05


def test_visual_contract_and_headlines_for_both_languages() -> None:
    bundle = load_bundle()
    for cut in bundle.cuts.values():
        actions = cut.visual["drawing_actions"]
        roles = [action.get("semantic_role") for action in actions]
        assert roles.count("focus_statement") == cut.sentence_count
        assert roles.count("section_rail") == 16
        assert roles.count("case_card") == 16
        assert roles.count("section_handoff") == 6
        assert roles.count("concept_tick") == 14 * 16
        assert not any(role == "beat_cover" for role in roles)
        assert len(cut.visual["story_events"]) == 14
        for action in actions:
            if action.get("semantic_role") in {"focus_statement", "section_handoff"}:
                assert float(action["end_fraction"]) > float(action["start_fraction"])
            if action.get("action_type") == "write_text":
                assert action["direction"] == cut.config["direction"]
                assert action["alignment"] == cut.config["alignment"]
        assert not any(
            str(action.get("text") or "").endswith("…")
            for action in actions
            if action.get("semantic_role") == "focus_statement"
        )
        assert cut.scene["visual"]["show_scene_title"] is False


def test_section_handoffs_are_unique_and_shared() -> None:
    bundle = load_bundle()
    shapes = []
    for cut in bundle.cuts.values():
        pairs = [(item["from"], item["to"]) for item in cut.timeline["handoffs"]]
        assert len(pairs) == 6
        assert tuple(pairs) == EXPECTED_HANDOFFS
        shapes.append(pairs)
    assert shapes[0] == shapes[1]


def test_handoffs_end_before_the_first_spoken_sentence() -> None:
    bundle = load_bundle()
    for cut in bundle.cuts.values():
        beats = {beat["beat_id"]: beat for beat in cut.beats}
        for handoff in cut.timeline["handoffs"]:
            beat = beats[handoff["beat_id"]]
            first_start = beat["sentences"][0]["master_start_seconds"]
            assert handoff["end_seconds"] > handoff["start_seconds"]
            assert handoff["end_seconds"] <= first_start + 0.05


def test_headlines_are_verbatim_and_sentence_aligned() -> None:
    bundle = load_bundle()
    for cut in bundle.cuts.values():
        focus = [
            action
            for action in cut.visual["drawing_actions"]
            if action.get("semantic_role") == "focus_statement"
        ]
        sentences = [
            sentence for beat in cut.beats for sentence in beat["sentences"]
        ]
        assert len(focus) == len(sentences)
        for action, sentence in zip(focus, sentences):
            assert " ".join(action["text"].split()) == " ".join(
                sentence["sentence"].split()
            )
            start = action["start_fraction"] * cut.duration
            end = action["end_fraction"] * cut.duration
            spoken_start = sentence["master_start_seconds"]
            spoken_end = sentence["master_end_seconds"]
            assert abs(start - spoken_start) <= 0.02
            assert abs(end - spoken_end) <= 0.02


def test_renderer_premium_text_audit_passes() -> None:
    bundle = load_bundle()
    for cut in bundle.cuts.values():
        audit = audit_text_fit(cut)
        assert audit["passed"], audit
        assert audit["scene_records"] >= 70
        assert audit["per_action_checked"] >= 180
        assert not audit["scene_failures"]
        assert not audit["scene_failures_1080"]
        assert not audit["midpoint_failures"]
        assert not audit["per_action_failures"]


def test_captions_use_absolute_master_times() -> None:
    bundle = load_bundle()
    for cut in bundle.cuts.values():
        concepts = [
            {"sentences": beat["sentences"]} for beat in cut.beats
        ]
        cues = build_caption_cues(concepts, language=cut.language)
        assert not validate_cues(cues, duration=cut.duration)
        sentences = [
            sentence for beat in cut.beats for sentence in beat["sentences"]
        ]
        assert abs(cues[0].start - sentences[0]["master_start_seconds"]) <= 0.05
        assert abs(cues[-1].end - sentences[-1]["master_end_seconds"]) <= 0.05
        assert cues[-1].end <= cut.duration


def test_known_residuals_are_closed() -> None:
    bundle = load_bundle()
    arabic = bundle.cuts["ar-EG"]
    classification = next(beat for beat in arabic.plan.beats if beat.beat_id == "classification")
    assert "نفس الـ Dataset" in classification.sentences[0].text
    assert "الخط مش هيمشي" not in classification.sentences[0].text
    training = next(beat for beat in arabic.plan.beats if beat.beat_id == "training")
    assert "Optimizer" in training.text
    assert "كرر" in training.text
    visual_text = " ".join(
        str(action.get("label") or "") + " " + str(action.get("text") or "")
        for action in arabic.visual["drawing_actions"]
    )
    assert "Traffic" in visual_text
    english = bundle.cuts["en"]
    linear = next(beat for beat in english.plan.beats if beat.beat_id == "linear_regression")
    assert "Here is a concrete first pass" in linear.text
    closing = next(beat for beat in english.plan.beats if beat.beat_id == "closing")
    assert len(closing.sentences) >= 2


def test_both_language_visual_qa_gates_pass() -> None:
    bundle = load_bundle()
    for cut in bundle.cuts.values():
        scene = SceneSpec(**cut.scene)
        assert evaluate_professional_scenes([scene]).passed
        assert evaluate_visual_pacing([scene]).passed
        assert evaluate_visual_diversity([scene]).passed
        assert evaluate_semantic_visuals([scene]).passed


def test_bundle_json_is_current_and_valid() -> None:
    assert BUNDLE.is_file()
    payload = json.loads(BUNDLE.read_text(encoding="utf-8"))
    assert payload["schema_version"] == "6.0-bilingual-integration"
    assert payload["validation"]["errors"] == []
    assert payload["readiness"] == "conditional_pass"
    assert set(payload["languages"]) == {"en", "ar-EG"}
    assert payload["shared"]["beat_ids"] == list(load_bundle().beat_ids)
    assert payload["blockers"]
    assert payload["captions"]["status"] == "PASS"
    assert all(
        detail["text_fit"]["passed"]
        for detail in payload["languages_detail"].values()
    )


def test_baseline_hashes_are_preserved() -> None:
    import hashlib

    for relative, expected in BASELINE_HASHES.items():
        path = ROOT / relative
        assert path.is_file(), relative
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert digest == expected, relative


def test_no_final_render_artifacts() -> None:
    for base in (PHASE4, PHASE5, ROOT / "artifacts/production_final_v6/phase6/bundle"):
        assert not list(base.glob("*.mp4"))


def test_bundle_manifest_exposes_details_and_blockers() -> None:
    bundle = load_bundle()
    payload = build_bundle_manifest(bundle)
    assert payload["validation"]["errors"] == []
    assert payload["languages_detail"]["en"]["coverage"]["strong"] == 89
    assert payload["languages_detail"]["ar-EG"]["coverage"]["strong"] >= 90
    assert payload["languages_detail"]["en"]["cut_warnings"] == 0
    assert payload["languages_detail"]["ar-EG"]["cut_warnings"] == 0
    assert payload["languages_detail"]["en"]["text_fit"]["passed"]
    assert payload["languages_detail"]["ar-EG"]["text_fit"]["passed"]
    assert payload["languages_detail"]["en"]["master_sha256"]
    assert payload["languages_detail"]["ar-EG"]["master_sha256"]
    assert payload["baseline_hashes"]
    assert any("render" in blocker.lower() for blocker in payload["blockers"])


def test_arabic_dataset_boundary_is_room_tone_not_duplicated_speech() -> None:
    import wave

    import numpy as np

    bundle = load_bundle()
    cut = bundle.cuts["ar-EG"]
    dataset = next(beat for beat in cut.beats if beat["beat_id"] == "dataset")
    start = float(dataset["start_seconds"])
    first = float(dataset["sentences"][0]["master_start_seconds"])
    assert 0.1 <= first - start <= 0.4
    with wave.open(str(cut.master_path), "rb") as handle:
        rate = handle.getframerate()
        frames = handle.readframes(handle.getnframes())
    samples = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
    lead = samples[int(start * rate) : int(first * rate)]
    assert lead.size > 0
    assert float(np.sqrt(np.mean(lead * lead))) < 0.01


def test_captions_do_not_strand_arabic_prefix_or_english_phrase() -> None:
    bundle = load_bundle()
    en_cues = build_caption_cues(
        [{"sentences": beat["sentences"]} for beat in bundle.cuts["en"].beats],
        language="en",
        max_chars_per_line=47,
    )
    ar_cues = build_caption_cues(
        [{"sentences": beat["sentences"]} for beat in bundle.cuts["ar-EG"].beats],
        language="ar-EG",
        max_chars_per_line=38,
    )
    assert en_cues[0].text.rstrip().endswith(",")
    assert all(not cue.text.rstrip().endswith("الـ") for cue in ar_cues)
