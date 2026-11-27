"""Fixed comparison of dedicated Egyptian TTS models with the Edge baseline.

The canonical script is the same one used by the pronunciation-quality
benchmark. A candidate is only comparable when it has a real full-script WAV;
short smoke samples are kept as diagnostics, not as benchmark candidates.
"""

from __future__ import annotations

from ai_video_generator.services.pronunciation_quality_benchmark import (
    PRONUNCIATION_DIFFICULT_SCRIPT,
    PRONUNCIATION_SCRIPT,
    pronunciation_difficult_sha256,
    pronunciation_script_sha256,
)

EGYPTIAN_TTS_MODEL_BENCHMARK_ID = "egyptian-tts-model-eval-v1"
EGYPTIAN_TTS_MODEL_SCRIPT_ID = "egyptian-tts-model-eval-v1"

EGYPTIAN_TTS_MODEL_SCRIPT = PRONUNCIATION_SCRIPT
EGYPTIAN_TTS_MODEL_DIFFICULT_SCRIPT = PRONUNCIATION_DIFFICULT_SCRIPT

EGYPTIAN_TTS_MODEL_DIMENSIONS: tuple[tuple[str, str], ...] = (
    ("dialect", "Egyptian dialect authenticity"),
    ("pronunciation", "Pronunciation accuracy (النهارده، دلوقتي، ج، ق)"),
    ("naturalness", "Natural conversational delivery"),
    ("expressiveness", "Expressive but professional teaching tone"),
    ("rhythm", "Rhythm, pauses, and sentence endings"),
    ("clarity", "Clarity and articulation"),
    ("consistency", "Voice consistency across the full script"),
    ("long_form", "Suitability for long lessons"),
    ("overall", "Overall teaching suitability"),
)

EGYPTIAN_TTS_MODEL_CANDIDATES: tuple[dict[str, str], ...] = (
    {
        "name": "edge-salma-safe-lexicon",
        "label": "Edge Salma — safe Egyptian lexicon baseline",
        "provider": "edge-tts",
        "model": "edge-tts ar-EG-SalmaNeural",
        "space": "",
        "voice": "ar-EG-SalmaNeural",
        "language": "ar-EG",
        "licensing": "Experimental; no documented commercial grant for Edge.",
        "notes": "Current production baseline; same fixed script.",
    },
    {
        "name": "namaa-space-default",
        "label": "NAMAA Egyptian TTS — default female",
        "provider": "huggingface_space",
        "model": "NAMAA-Space/NAMAA-Egyptian-TTS",
        "space": "kareemahmedhelmy/NAMAA-Egyptian-Voice",
        "voice": "default_female",
        "language": "ar-EG",
        "licensing": "MIT model; public Space used for evaluation.",
        "notes": "Chatterbox multilingual fine-tune; CPU duplicate used after GPU quota errors.",
    },
    {
        "name": "voicetut-space-ahmed",
        "label": "VoiceTut — Ahmed (male)",
        "provider": "huggingface_space",
        "model": "mohammedaly22/VoiceTut-TTS",
        "space": "mohammedaly22/VoiceTut-TTS",
        "voice": "Ahmed",
        "language": "arz",
        "licensing": "Apache-2.0 model; public Space used for evaluation.",
        "notes": "OmniVoice Egyptian fine-tune; 19 built-in voices.",
    },
    {
        "name": "voicetut-space-yasmin",
        "label": "VoiceTut — Yasmin (female)",
        "provider": "huggingface_space",
        "model": "mohammedaly22/VoiceTut-TTS",
        "space": "mohammedaly22/VoiceTut-TTS",
        "voice": "Yasmin",
        "language": "arz",
        "licensing": "Apache-2.0 model; public Space used for evaluation.",
        "notes": "OmniVoice Egyptian fine-tune; 19 built-in voices.",
    },
    {
        "name": "chatterbox-egyptian-finetune",
        "label": "Egyptian Chatterbox fine-tune",
        "provider": "huggingface_space",
        "model": "AliAbdallah/egyptian-arabic-tts-chatterbox",
        "space": "AliAbdallah/egyptian-arabic-tts-demo",
        "voice": "single speaker",
        "language": "ar-EG",
        "licensing": "Apache-2.0 model.",
        "notes": "Public demo is BUILD_ERROR; no usable hosted endpoint.",
    },
    {
        "name": "azure-salma",
        "label": "Azure Salma — licensed path",
        "provider": "azure_speech",
        "model": "azure ar-EG-SalmaNeural",
        "space": "",
        "voice": "ar-EG-SalmaNeural",
        "language": "ar-EG",
        "licensing": "Licensed Azure AI Speech; $15/1M chars, 0.5M free/month.",
        "notes": "Credentials missing; not generated.",
    },
)


def egyptian_tts_model_script_sha256() -> str:
    return pronunciation_script_sha256()


def egyptian_tts_model_difficult_sha256() -> str:
    return pronunciation_difficult_sha256()


def validate_egyptian_tts_model_report(report: dict) -> list[str]:
    issues: list[str] = []
    if report.get("script") != EGYPTIAN_TTS_MODEL_SCRIPT:
        issues.append("script does not match the fixed benchmark text")
    if report.get("script_sha256") != egyptian_tts_model_script_sha256():
        issues.append("script hash mismatch")
    expected = [item["name"] for item in EGYPTIAN_TTS_MODEL_CANDIDATES]
    actual = [item.get("name") for item in report.get("candidates") or []]
    if actual != expected:
        issues.append(f"candidate order mismatch: {actual!r}")
    for item in report.get("candidates") or []:
        status = item.get("status")
        if status == "generated":
            if not item.get("audio_file"):
                issues.append(f"{item.get('name')}: missing audio_file")
            if not item.get("difficult_audio_file"):
                issues.append(f"{item.get('name')}: missing difficult audio")
            if item.get("script_sha256") != egyptian_tts_model_script_sha256():
                issues.append(f"{item.get('name')}: script hash mismatch")
            if not item.get("speech_text_sha256"):
                issues.append(f"{item.get('name')}: missing speech hash")
        elif status != "generated" and not item.get("reason"):
            issues.append(f"{item.get('name')}: blocked without reason")
    if report.get("winner") is not None:
        issues.append("winner must be null before human review")
    return issues


__all__ = [
    "EGYPTIAN_TTS_MODEL_BENCHMARK_ID",
    "EGYPTIAN_TTS_MODEL_CANDIDATES",
    "EGYPTIAN_TTS_MODEL_DIFFICULT_SCRIPT",
    "EGYPTIAN_TTS_MODEL_DIMENSIONS",
    "EGYPTIAN_TTS_MODEL_SCRIPT",
    "EGYPTIAN_TTS_MODEL_SCRIPT_ID",
    "egyptian_tts_model_difficult_sha256",
    "egyptian_tts_model_script_sha256",
    "validate_egyptian_tts_model_report",
]
