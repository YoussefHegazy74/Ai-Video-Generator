"""Tests for the fixed Egyptian pronunciation benchmark definition."""

from __future__ import annotations

from ai_video_generator.services.pronunciation_quality_benchmark import (
    PRONUNCIATION_CANDIDATES,
    PRONUNCIATION_DIFFICULT_SCRIPT,
    PRONUNCIATION_DIFFICULT_WORDS,
    PRONUNCIATION_SCRIPT,
    pronunciation_difficult_sha256,
    pronunciation_script_sha256,
    validate_pronunciation_report,
)


def test_pronunciation_script_is_fixed_and_covers_audit_words():
    assert (
        pronunciation_script_sha256()
        == "006c19d1a8ae096858912e95b10e3d8313b32ab9a3787e8379b17b33b57d1174"
    )
    for word in (
        "النهارده",
        "دلوقتي",
        "إزاي",
        "عشان",
        "بنستخدم",
        "هنشوف",
        "محتاجين",
        "الفكرة",
        "الطريقة",
        "تقريبًا",
        "بالتالي",
        "النتيجة",
    ):
        assert word in PRONUNCIATION_SCRIPT
        assert word in PRONUNCIATION_DIFFICULT_WORDS
        assert word in PRONUNCIATION_DIFFICULT_SCRIPT
    assert pronunciation_difficult_sha256() == (
        "baec312935ca19a5cc7cec26eadb42a866f9cf5c04701cb5eb9b7bce9b0d9c58"
    )


def test_pronunciation_candidates_include_baseline_and_safe_lexicon():
    strategies = [item["strategy"] for item in PRONUNCIATION_CANDIDATES]
    assert strategies[0] == "single"
    assert "lexicon" in strategies
    assert "lexicon_extended" in strategies
    assert "segmented" not in " ".join(strategies)
    names = [item["name"] for item in PRONUNCIATION_CANDIDATES]
    assert len(names) == len(set(names))
    assert any(name.startswith("azure") for name in names)


def test_pronunciation_report_validation_rejects_winner_and_missing_hash():
    report = {
        "script": PRONUNCIATION_SCRIPT,
        "script_sha256": pronunciation_script_sha256(),
        "winner": "edge-salma-lexicon-safe",
        "candidates": [
            {
                **item,
                "status": "BLOCKED",
                "reason": "test",
                "script_sha256": pronunciation_script_sha256(),
                "visible_sha256": pronunciation_script_sha256(),
                "speech_text_sha256": "a" * 64,
            }
            for item in PRONUNCIATION_CANDIDATES
        ],
    }
    issues = validate_pronunciation_report(report)
    assert any("winner" in issue for issue in issues)

    report["winner"] = None
    report["candidates"][0]["speech_text_sha256"] = ""
    report["candidates"][0]["status"] = "generated"
    report["candidates"][0]["audio_file"] = "x.wav"
    report["candidates"][0]["difficult_audio_file"] = "y.wav"
    issues = validate_pronunciation_report(report)
    assert any("missing speech hash" in issue for issue in issues)
