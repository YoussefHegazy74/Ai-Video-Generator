"""Tests for the fixed structured-narration benchmark definition."""

from __future__ import annotations

import pytest

from ai_video_generator.services.narration_redesign_benchmark import (
    NARRATION_REDESIGN_CANDIDATES,
    NARRATION_REDESIGN_DIFFICULT_PHRASE,
    NARRATION_REDESIGN_SCRIPT,
    NARRATION_REDESIGN_SCRIPT_ID,
    narration_redesign_script_sha256,
    validate_narration_redesign_report,
)


def test_benchmark_script_is_fixed_and_includes_mandatory_forms():
    assert (
        narration_redesign_script_sha256()
        == "5411a8b60d597834665646befa9aee0dd6cbd694711bf3fc1fee98a26b970c68"
    )
    for phrase in (
        "خلينا نفهم",
        "خلينا نبدأ",
        "هنشوف",
        "بنستخدم",
        "بيحصل",
        "إزاي",
        "عشان",
        "مش",
    ):
        assert phrase in NARRATION_REDESIGN_DIFFICULT_PHRASE
    assert "Neural Network" in NARRATION_REDESIGN_SCRIPT
    assert "Gradient Descent" in NARRATION_REDESIGN_SCRIPT
    assert NARRATION_REDESIGN_SCRIPT_ID == "natural-narration-redesign-v1"


def test_benchmark_has_one_canonical_and_same_voice_candidates():
    strategies = [item["strategy"] for item in NARRATION_REDESIGN_CANDIDATES]
    assert strategies[0] == "canonical_same_voice"
    assert "segmented" not in " ".join(strategies)
    names = [item["name"] for item in NARRATION_REDESIGN_CANDIDATES]
    assert len(names) == len(set(names))
    assert any(name.startswith("azure") for name in names)


def test_benchmark_validation_rejects_winner_and_changed_visible_text():
    report = {
        "script": NARRATION_REDESIGN_SCRIPT,
        "script_sha256": narration_redesign_script_sha256(),
        "winner": "edge-salma-terminology",
        "candidates": [
            {
                **item,
                "status": "BLOCKED",
                "reason": "test",
                "script_sha256": narration_redesign_script_sha256(),
                "visible_sha256": narration_redesign_script_sha256(),
                "speech_text_sha256": "a" * 64,
            }
            for item in NARRATION_REDESIGN_CANDIDATES
        ],
    }
    issues = validate_narration_redesign_report(report)
    assert any("winner" in issue for issue in issues)

    report["winner"] = None
    report["candidates"][0]["visible_sha256"] = "b" * 64
    report["candidates"][0]["status"] = "generated"
    report["candidates"][0]["audio_file"] = "x.wav"
    report["candidates"][0]["difficult_audio_file"] = "y.wav"
    issues = validate_narration_redesign_report(report)
    assert any("visible text changed" in issue for issue in issues)


def test_benchmark_validation_accepts_a_complete_report():
    report = {
        "script": NARRATION_REDESIGN_SCRIPT,
        "script_sha256": narration_redesign_script_sha256(),
        "winner": None,
        "candidates": [
            {
                **item,
                "status": "BLOCKED",
                "reason": "test",
                "script_sha256": narration_redesign_script_sha256(),
                "visible_sha256": narration_redesign_script_sha256(),
                "speech_text_sha256": "a" * 64,
            }
            for item in NARRATION_REDESIGN_CANDIDATES
        ],
    }
    assert validate_narration_redesign_report(report) == []
