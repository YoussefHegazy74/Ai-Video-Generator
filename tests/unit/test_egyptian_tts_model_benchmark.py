"""Tests for dedicated Egyptian TTS model adapters and benchmark definition."""

from __future__ import annotations

import pytest

from ai_video_generator.core.exceptions import TtsUnavailableError
from ai_video_generator.integrations.hosted_egyptian_tts import (
    GradioSpaceClient,
    NamaaSpaceNarrator,
    VoiceTutSpaceNarrator,
    _chunk_text,
)
from ai_video_generator.services.egyptian_tts_model_benchmark import (
    EGYPTIAN_TTS_MODEL_CANDIDATES,
    EGYPTIAN_TTS_MODEL_DIFFICULT_SCRIPT,
    EGYPTIAN_TTS_MODEL_SCRIPT,
    egyptian_tts_model_script_sha256,
    validate_egyptian_tts_model_report,
)


def test_benchmark_script_and_candidate_order_are_fixed():
    assert egyptian_tts_model_script_sha256() == (
        "006c19d1a8ae096858912e95b10e3d8313b32ab9a3787e8379b17b33b57d1174"
    )
    names = [item["name"] for item in EGYPTIAN_TTS_MODEL_CANDIDATES]
    assert names == [
        "edge-salma-safe-lexicon",
        "namaa-space-default",
        "voicetut-space-ahmed",
        "voicetut-space-yasmin",
        "chatterbox-egyptian-finetune",
        "azure-salma",
    ]
    assert "النهارده" in EGYPTIAN_TTS_MODEL_SCRIPT
    assert "النهارده" in EGYPTIAN_TTS_MODEL_DIFFICULT_SCRIPT


def test_report_validation_rejects_winner_and_blocked_without_reason():
    report = {
        "script": EGYPTIAN_TTS_MODEL_SCRIPT,
        "script_sha256": egyptian_tts_model_script_sha256(),
        "winner": "namaa-space-default",
        "candidates": [
            {
                **item,
                "status": "BLOCKED_CONFIGURATION",
                "reason": "test",
                "script_sha256": egyptian_tts_model_script_sha256(),
            }
            for item in EGYPTIAN_TTS_MODEL_CANDIDATES
        ],
    }
    issues = validate_egyptian_tts_model_report(report)
    assert any("winner" in issue for issue in issues)

    report["winner"] = None
    report["candidates"][0]["reason"] = ""
    issues = validate_egyptian_tts_model_report(report)
    assert any("blocked without reason" in issue for issue in issues)


def test_chunking_respects_arabic_question_and_length():
    text = "النهارده هنشرح؟ " + "دلوقتي إحنا محتاجين نفهم الفكرة. " * 20
    chunks = _chunk_text(text, 280)
    assert chunks
    assert all(len(chunk) <= 280 for chunk in chunks)
    assert any("؟" in chunk for chunk in chunks)


def test_namaa_adapter_never_falls_back_to_edge(monkeypatch, tmp_path):
    narrator = NamaaSpaceNarrator(timeout_seconds=5)

    class FailingClient:
        def call(self, endpoint, data):
            raise TtsUnavailableError("hosted Space unavailable")

    narrator.client = FailingClient()
    with pytest.raises(TtsUnavailableError, match="hosted Space unavailable"):
        narrator.synthesize("نص", tmp_path / "out.wav", timeout_seconds=5)


def test_voicetut_cache_identity_contains_voice_and_model():
    narrator = VoiceTutSpaceNarrator(speaker="Yasmin", speed=1.05)
    identity = narrator.cache_identity
    assert identity["speaker"] == "Yasmin"
    assert identity["model"] == "mohammedaly22/VoiceTut-TTS"
    assert identity["speed"] == 1.05
    assert identity["version"] == "hosted_egyptian_tts_v1"
    assert narrator.available() is True


def test_factory_can_select_hosted_egyptian_narrators():
    from pathlib import Path

    from ai_video_generator.core.settings import load_settings
    from ai_video_generator.integrations.provider_factory import build_narrator

    settings = load_settings(config_dir=Path("config"), project_root=Path.cwd())
    for narrator_name, expected in (
        ("namaa_space", NamaaSpaceNarrator),
        ("voicetut_space", VoiceTutSpaceNarrator),
    ):
        configured = settings.model_copy(
            update={
                "provider": settings.provider.model_copy(
                    update={
                        "whiteboard": settings.provider.whiteboard.model_copy(
                            update={
                                "narrator": narrator_name,
                                "narrator_ar": narrator_name,
                            }
                        )
                    }
                )
            }
        )
        narrator = build_narrator(configured, "ar-EG")
        assert isinstance(narrator, expected)
        assert narrator.available() is True


def test_gradio_sse_parser_handles_complete_and_error():
    client = GradioSpaceClient("example/space")
    complete = 'event: complete\ndata: [{"url": "https://example.test/a.wav"}]'
    assert client._parse_sse(complete)[0]["url"].endswith("a.wav")

    with pytest.raises(TtsUnavailableError, match="error event"):
        client._parse_sse("event: error\ndata: null")
