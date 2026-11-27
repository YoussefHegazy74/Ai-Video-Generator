"""Fixed human voice-evaluation benchmark and static page."""

from __future__ import annotations

import json

from ai_video_generator.services.audio_evaluation import (
    HUMAN_EVAL_CANDIDATES,
    HUMAN_EVAL_PROFILE,
    HUMAN_EVAL_SCRIPT,
    HUMAN_EVAL_SCRIPT_ID,
    RATING_DIMENSIONS,
    script_sha256,
    validate_human_eval_report,
    write_evaluation_page,
)


def _report():
    candidates = []
    for index, spec in enumerate(HUMAN_EVAL_CANDIDATES):
        if spec["name"] == "azure-salma-ssml":
            candidates.append(
                {
                    **spec,
                    "status": "BLOCKED",
                    "reason": "Missing AZURE_SPEECH_KEY / AZURE_SPEECH_REGION",
                    "script_sha256": script_sha256(),
                }
            )
            continue
        candidates.append(
            {
                **spec,
                "status": "generated",
                "audio_file": f"{spec['name']}.wav",
                "script_sha256": script_sha256(),
                "duration_seconds": 60 + index,
                "sample_rate": 24000,
                "channels": 1,
                "rms_dbfs": -20.0,
                "peak_dbfs": -1.5,
                "clipping_ratio": 0.0,
                "silence_ratio": 0.25,
                "max_pause_seconds": 0.8,
                "latency_seconds": 5.0,
            }
        )
    return {
        "benchmark_id": "human-eval-v1-test",
        "profile": HUMAN_EVAL_PROFILE,
        "script_id": HUMAN_EVAL_SCRIPT_ID,
        "script": HUMAN_EVAL_SCRIPT,
        "script_sha256": script_sha256(),
        "human_review": "PENDING",
        "winner": None,
        "candidates": candidates,
    }


def test_fixed_script_covers_requested_content():
    for token in ("CNN", "API", "LSTM", "ML", "fraction", "numerator", "denominator", "ratio", "3/4", "0.75"):
        assert token in HUMAN_EVAL_SCRIPT
    assert "خلينا" in HUMAN_EVAL_SCRIPT


def test_candidate_order_is_exact_and_azure_is_present():
    names = [item["name"] for item in HUMAN_EVAL_CANDIDATES]
    assert names == [
        "edge-salma",
        "edge-shakir",
        "edge-ava-multilingual",
        "edge-emma-multilingual",
        "salma-aria-segmented",
        "azure-salma-ssml",
    ]


def test_report_validation_rejects_a_changed_script():
    report = _report()
    assert validate_human_eval_report(report) == []
    report["script"] = report["script"] + " extra"
    assert any("script" in issue for issue in validate_human_eval_report(report))


def test_page_contains_playback_ratings_and_no_winner(tmp_path):
    report = _report()
    page = write_evaluation_page(tmp_path, report)
    html = page.read_text(encoding="utf-8")
    assert page.name == "index.html"
    assert "No winner is selected automatically" in html
    assert "Export ratings JSON" in html
    assert '<audio controls' in html
    assert "azure-salma-ssml" in html
    assert "BLOCKED" in html
    for key, _ in RATING_DIMENSIONS:
        assert f'name="{key}"' in html
    assert "Mark this candidate unacceptable" in html
    assert 'name="mispronounced_words"' in html
    assert "Words pronounced incorrectly" in html
    assert HUMAN_EVAL_SCRIPT_ID in html
    assert (tmp_path / "eval.js").is_file()


def test_page_renders_isolated_word_samples(tmp_path):
    report = _report()
    report["candidates"][0]["word_samples"] = [
        {
            "word": "النهارده",
            "speech_text": "إنَّهَارْدَة",
            "audio_file": "word.wav",
            "duration_seconds": 0.8,
        }
    ]
    html = write_evaluation_page(tmp_path, report).read_text(encoding="utf-8")
    assert "Isolated difficult words" in html
    assert "النهارده" in html
    assert "إنَّهَارْدَة" in html
    assert 'src="word.wav"' in html
    assert (tmp_path / "eval.css").is_file()
    payload = json.loads((tmp_path / "candidates.json").read_text(encoding="utf-8"))
    assert payload["script_sha256"] == script_sha256()
    assert len(payload["candidates"]) == len(HUMAN_EVAL_CANDIDATES)


def test_natural_egyptian_benchmark_script_and_candidates():
    from ai_video_generator.services.natural_egyptian_benchmark import (
        NATURAL_EGYPTIAN_CANDIDATES,
        NATURAL_EGYPTIAN_DIFFICULT_PHRASE,
        NATURAL_EGYPTIAN_SCRIPT,
        natural_egyptian_script_sha256,
        validate_natural_egyptian_report,
    )

    assert "خلينا نفهم" in NATURAL_EGYPTIAN_SCRIPT
    assert "Neural Network" in NATURAL_EGYPTIAN_SCRIPT
    assert "Machine Learning" in NATURAL_EGYPTIAN_SCRIPT
    assert "CNN" in NATURAL_EGYPTIAN_SCRIPT
    assert "1/2 + 1/4 = 3/4" in NATURAL_EGYPTIAN_SCRIPT
    assert "خلينا نفهم" in NATURAL_EGYPTIAN_DIFFICULT_PHRASE
    names = [item["name"] for item in NATURAL_EGYPTIAN_CANDIDATES]
    assert "salma-aria-segmented" not in names
    assert "edge-salma-phonetic" in names
    assert "azure-salma-phoneme" in names
    assert any(item["strategy"] == "same_voice_speech_only_phonetic" for item in NATURAL_EGYPTIAN_CANDIDATES)
    report = {
        "script": NATURAL_EGYPTIAN_SCRIPT,
        "script_sha256": natural_egyptian_script_sha256(),
        "winner": None,
        "candidates": [
            {
                **spec,
                "status": "generated",
                "audio_file": "x.wav",
                "difficult_audio_file": "y.wav",
                "script_sha256": natural_egyptian_script_sha256(),
            }
            for spec in NATURAL_EGYPTIAN_CANDIDATES
        ],
    }
    assert validate_natural_egyptian_report(report) == []


def test_natural_page_includes_difficult_phrase_and_custom_dimensions(tmp_path):
    from ai_video_generator.services.natural_egyptian_benchmark import (
        NATURAL_EGYPTIAN_DIFFICULT_PHRASE,
        NATURAL_EGYPTIAN_DIMENSIONS,
        NATURAL_EGYPTIAN_SCRIPT,
        NATURAL_EGYPTIAN_SCRIPT_ID,
        natural_egyptian_script_sha256,
    )

    report = {
        "script": NATURAL_EGYPTIAN_SCRIPT,
        "script_sha256": natural_egyptian_script_sha256(),
        "winner": None,
        "candidates": [
            {
                "name": "edge-salma-phonetic",
                "label": "Edge Salma phonetic",
                "provider": "edge-tts",
                "voice": "ar-EG-SalmaNeural",
                "language": "ar-EG",
                "strategy": "same_voice_speech_only_phonetic",
                "licensing": "Experimental",
                "status": "generated",
                "audio_file": "edge-salma-phonetic.wav",
                "difficult_audio_file": "edge-salma-phonetic-difficult.wav",
                "difficult_script": NATURAL_EGYPTIAN_DIFFICULT_PHRASE,
                "script_sha256": natural_egyptian_script_sha256(),
                "duration_seconds": 1,
                "sample_rate": 24000,
                "channels": 1,
                "rms_dbfs": -20,
                "peak_dbfs": -2,
                "clipping_ratio": 0,
                "silence_ratio": 0.2,
                "max_pause_seconds": 0.5,
                "latency_seconds": 1,
            }
        ],
    }
    page = write_evaluation_page(
        tmp_path,
        report,
        script=NATURAL_EGYPTIAN_SCRIPT,
        script_id=NATURAL_EGYPTIAN_SCRIPT_ID,
        page_title="Natural Egyptian single-voice evaluation",
        dimensions=NATURAL_EGYPTIAN_DIMENSIONS,
        storage_key="test-natural",
        notice="Human listening status: <strong>PENDING</strong>.",
    )
    html = page.read_text(encoding="utf-8")
    assert "Dedicated pronunciation sample" in html
    assert "خلينا نفهم" in html
    assert "edge-salma-phonetic-difficult.wav" in html
    assert 'name="vowels"' in html
    assert 'name="voice_consistency"' in html
    assert "No winner is selected automatically" in html
