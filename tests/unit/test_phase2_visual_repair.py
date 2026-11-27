"""Phase 2 regression tests for narration-linked visual repair."""

from __future__ import annotations

import importlib
import json
from pathlib import Path

import scripts.build_concept_visual_diversity_pilot_v2 as build
from ai_video_generator.integrations.visual_storytelling import (
    _Builder,
    _pro_classification,
    _pro_data_collection,
    _pro_leakage,
)
from ai_video_generator.video.professional_quality import (
    evaluate_professional_scenes,
)

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "artifacts/production_readiness_v3/audio_approved_manifest.json"


def _manifest() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def _manifest_sentences(language: str, concept_id: str) -> tuple[str, ...]:
    concepts = _manifest()["languages"][language]["concepts"]
    record = next(item for item in concepts if item["concept_id"] == concept_id)
    return tuple(sentence["sentence"] for sentence in record["sentences"])


def _actions(text: str, function, *, language: str = "en"):
    builder = _Builder("phase2-test", reveal_fraction=0.95)
    function(builder, "seg-1", 0.0, 1.0, text, (), language=language)
    return builder.actions


def _action(actions, fragment: str):
    matches = [action for action in actions if fragment in action.action_id]
    assert matches, f"missing action {fragment}"
    return matches[0]


def test_plan_sentences_match_approved_manifest():
    plan = importlib.import_module("scripts.production_readiness_v3_plan")
    manifest = _manifest()
    for language, attribute in (("en", "sentences_en"), ("ar-EG", "sentences_ar")):
        for concept in plan.CONCEPTS:
            assert _manifest_sentences(language, concept.concept_id) == tuple(
                getattr(concept, attribute)
            ), (language, concept.concept_id)


def test_english_classification_shows_examples_before_price_band():
    text = " ".join(_manifest_sentences("en", "classification"))
    actions = _actions(text, _pro_classification, language="en")
    assert "CAT" in (_action(actions, "cl-ex-animal").label or "")
    assert "DOG" in (_action(actions, "cl-ex-animal").label or "")
    assert _action(actions, "cl-ex-spam").label
    assert _action(actions, "cl-ex-risk").label
    first_price = min(
        action.start_fraction
        for action in actions
        if "cl-price-band0" in action.action_id
    )
    last_example = max(
        action.end_fraction
        for action in actions
        if "cl-ex-" in action.action_id
    )
    assert first_price > last_example


def test_arabic_classification_follows_approved_opener():
    text = " ".join(_manifest_sentences("ar-EG", "classification"))
    actions = _actions(text, _pro_classification, language="ar-EG")
    for fragment in (
        "cl-line",
        "cl-noise",
        "cl-new",
        "cl-boundary",
        "cl-b0",
        "cl-b1",
        "cl-shape0",
        "cl-shape1",
        "cl-shape2",
    ):
        assert _action(actions, fragment)
    assert not any("cl-ex" in action.action_id for action in actions)


def test_staged_price_actions_stay_inside_classification_event():
    plan = importlib.import_module("scripts.production_readiness_v3_plan")
    manifest = _manifest()
    timeline, _ = build._timeline("en", manifest, plan.CONCEPTS)
    _, builder, _ = build._build_visual(
        timeline, language="en", total_seconds=timeline[-1].end
    )
    classification = next(
        event for event in builder.events if event.concept_id == "classification"
    )
    neural = next(
        event for event in builder.events if event.concept_id == "neural_network"
    )
    price_actions = [
        action
        for action in builder.actions
        if "cl-price-band0" in action.action_id
    ]
    assert price_actions
    assert all(
        action.end_fraction <= classification.end_fraction + 1e-6
        for action in price_actions
    )
    neural_background = next(
        action
        for action in builder.actions
        if action.segment_id == neural.segment_id
        and action.action_id.endswith("-bg")
    )
    assert all(
        action.order < neural_background.order for action in price_actions
    )


def test_arabic_leakage_process_flows_right_to_left():
    text = " ".join(_manifest_sentences("ar-EG", "leakage"))
    actions = _actions(text, _pro_leakage, language="ar-EG")
    split = _action(actions, "lk-stage0")
    evaluate = _action(actions, "lk-stage3")
    arrow = _action(actions, "lk-stage-arrow0")
    assert split.points[0].x > evaluate.points[0].x
    assert arrow.points[0].x > arrow.points[1].x


def test_arabic_leakage_uses_arabic_summary_labels():
    text = " ".join(_manifest_sentences("ar-EG", "leakage"))
    actions = _actions(text, _pro_leakage, language="ar-EG")
    labels = " | ".join(action.label or "" for action in actions)
    assert "تقسيم" in labels
    assert "تجهيز" in labels
    assert "تدريب" in labels
    assert "تقييم" in labels


def test_focus_statements_are_verbatim_narration():
    plan = importlib.import_module("scripts.production_readiness_v3_plan")
    manifest = _manifest()
    for language in ("en", "ar-EG"):
        timeline, _ = build._timeline(language, manifest, plan.CONCEPTS)
        visual, _, _ = build._build_visual(
            timeline, language=language, total_seconds=timeline[-1].end
        )
        scene = build._scene(
            timeline=timeline,
            visual=visual,
            language=language,
            total_seconds=timeline[-1].end,
        )
        quality = evaluate_professional_scenes([scene])
        assert quality.passed, (language, quality.errors)
        assert quality.to_dict()["summary"]["derived_focus_ratio"] == 1.0


def test_arabic_data_collection_decisions_read_right_to_left():
    text = " ".join(_manifest_sentences("ar-EG", "data_collection"))
    actions = _actions(text, _pro_data_collection, language="ar-EG")
    first = _action(actions, "dc-decision0")
    last = _action(actions, "dc-decision2")
    assert first.points[0].x > last.points[-1].x


def test_english_price_band_uses_mid_beat_cover():
    plan = importlib.import_module("scripts.production_readiness_v3_plan")
    manifest = _manifest()
    timeline, _ = build._timeline("en", manifest, plan.CONCEPTS)
    _, builder, _ = build._build_visual(
        timeline, language="en", total_seconds=timeline[-1].end
    )
    cover = next(
        action
        for action in builder.actions
        if action.semantic_role == "beat_cover"
    )
    task = next(
        action
        for action in builder.actions
        if "cl-task-spam" in action.action_id
    )
    price = next(
        action
        for action in builder.actions
        if "cl-price-band0" in action.action_id
    )
    assert task.order < cover.order < price.order
