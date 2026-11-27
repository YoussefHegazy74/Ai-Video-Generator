#!/usr/bin/env python
"""Isolated Gemini 3.8 Flash TTS Egyptian Arabic evaluation.

Reads GEMINI_API_KEY (or GEMINI_API_KEY from a local .env), makes at most three
short requests, writes WAV + metadata, and builds a human-evaluation page.

This script does not modify the production narrator or any provider config.
It never prints the API key.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import time
import wave
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCRIPT_TEXT = (
    "خلينا نفهم مع بعض يعني إيه Machine Learning. تخيل إن عندك برنامج عايزه "
    "يتعلم يفرق بين صور القطط وصور الكلاب. بدل ما تكتب له كل القواعد بنفسك، "
    "إنت بتديله أمثلة كتير، وهو بيبدأ يلاحظ الأنماط والعلاقات الموجودة في "
    "البيانات. ومع الوقت، يقدر يستخدم اللي اتعلمه علشان يتوقع إذا كانت الصورة "
    "فيها قطة ولا كلب. ودي ببساطة الفكرة الأساسية من تعلم الآلة."
)

SAMPLES = (
    {
        "name": "voice-training-8",
        "label": "Gemini 3.8 Flash TTS — training-8 (male instructional)",
        "voice": "ar-eg-training-8",
        "style": "warm, clear, educational, moderate pace, natural Egyptian Arabic",
    },
    {
        "name": "voice-tutor-11",
        "label": "Gemini 3.8 Flash TTS — tutor-11 (female)",
        "voice": "ar-eg-tutor-11",
        "style": "warm, patient Egyptian female tutor, clear, moderate pace, natural conversational delivery",
    },
    {
        "name": "voice-training-8-arabic-term",
        "label": "Gemini 3.8 Flash TTS — training-8 with Arabic-term style",
        "voice": "ar-eg-training-8",
        "style": (
            "warm Egyptian teacher, speak entirely in Egyptian Arabic, say the "
            "English phrase Machine Learning as the Arabic term تعلم الآلة, "
            "moderate pace"
        ),
    },
)

DIMENSIONS = (
    ("dialect", "Egyptian dialect authenticity"),
    ("pronunciation", "Word-level pronunciation"),
    ("consonants", "Consonant clarity"),
    ("naturalness", "Naturalness and warmth"),
    ("expression", "Expressive teaching delivery"),
    ("pace", "Speaking pace"),
    ("english", "English technical-term handling"),
    ("overall", "Overall teaching suitability"),
)


def _read_key() -> str:
    import os

    key = os.environ.get("GEMINI_API_KEY")
    if key:
        return key
    env_path = ROOT / ".env"
    if env_path.is_file():
        match = re.search(
            r"^GEMINI_API_KEY=(.*)$",
            env_path.read_text(encoding="utf-8", errors="replace"),
            re.M,
        )
        if match:
            return match.group(1).strip().strip('"').strip("'")
    raise SystemExit(
        "GEMINI_API_KEY is not set and was not found in .env; no request was made."
    )


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        default="artifacts/audio_quality/gemini-egyptian-tts-v1",
    )
    parser.add_argument("--requests", type=int, default=1, choices=[1, 2, 3])
    args = parser.parse_args(argv)
    output_dir = (ROOT / args.output_dir).resolve()
    if output_dir.exists() and any(output_dir.iterdir()):
        raise SystemExit(
            f"output directory already exists; refusing to overwrite: {output_dir}"
        )
    output_dir.mkdir(parents=True, exist_ok=True)
    key = _read_key()

    from google import genai
    from ai_video_generator.services.audio_evaluation import write_evaluation_page

    client = genai.Client(api_key=key, http_options={"api_version": "v1beta"})
    candidates = []
    for spec in SAMPLES[: args.requests]:
        started = time.time()
        try:
            interaction = client.interactions.create(
                model="gemini-3.8-flash-tts",
                input=[
                    {
                        "type": "user_input",
                        "content": [
                            {
                                "type": "text",
                                "text": SCRIPT_TEXT,
                                "annotations": [
                                    {"type": "speech_metadata", "style": spec["style"]}
                                ],
                            }
                        ],
                    }
                ],
                response_format={"type": "audio"},
                generation_config={
                    "speech_config": [{"voice": spec["voice"]}]
                },
            )
            audio = base64.b64decode(interaction.output_audio.data)
        except Exception as exc:
            candidates.append(
                {
                    **spec,
                    "status": "FAILED",
                    "error": f"{type(exc).__name__}: {exc}"[:1000],
                }
            )
            continue
        target = output_dir / f"{spec['name']}.wav"
        target.write_bytes(audio)
        with wave.open(str(target), "rb") as handle:
            sample_rate = handle.getframerate()
            channels = handle.getnchannels()
            duration = handle.getnframes() / sample_rate
            sample_width = handle.getsampwidth()
        metadata = {
            "model": "gemini-3.8-flash-tts",
            "api_version": "v1beta",
            "voice": spec["voice"],
            "style": spec["style"],
            "text": SCRIPT_TEXT,
            "text_sha256": _sha(SCRIPT_TEXT),
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "generation_seconds": round(time.time() - started, 3),
            "audio_file": target.name,
            "sha256": hashlib.sha256(audio).hexdigest(),
            "duration_seconds": round(duration, 3),
            "sample_rate": sample_rate,
            "channels": channels,
            "sample_width_bytes": sample_width,
            "file_size_bytes": len(audio),
            "status": "AUDIO_GENERATED_HUMAN_LISTENING_REQUIRED",
        }
        (output_dir / f"{spec['name']}.metadata.json").write_text(
            json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        candidates.append(
            {
                **spec,
                "provider": "gemini_developer_api",
                "model": "gemini-3.8-flash-tts",
                "language": "ar-EG",
                "licensing": "Gemini API terms; TTS free tier documented.",
                **metadata,
            }
        )

    report = {
        "benchmark_id": "gemini-egyptian-tts-v1",
        "script": SCRIPT_TEXT,
        "script_sha256": _sha(SCRIPT_TEXT),
        "model": "gemini-3.8-flash-tts",
        "api_version": "v1beta",
        "human_review": "PENDING",
        "winner": None,
        "candidates": candidates,
    }
    (output_dir / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    write_evaluation_page(
        output_dir,
        report,
        script=SCRIPT_TEXT,
        script_id="gemini-egyptian-tts-v1",
        page_title="Gemini 3.8 Flash TTS — Egyptian Arabic evaluation",
        dimensions=DIMENSIONS,
        storage_key="aivg-gemini-egyptian-tts-v1",
        notice=(
            "Human listening is <strong>PENDING</strong>. These are free-tier "
            "Gemini 3.8 Flash TTS samples using the exact supplied script. The "
            "embedded English term was still spoken in English; do not approve "
            "for Arabic-only narration without fixing the script."
        ),
    )
    print(
        json.dumps(
            {
                "status": "AUDIO_GENERATED_HUMAN_LISTENING_REQUIRED",
                "output_dir": str(output_dir),
                "page": str(output_dir / "index.html"),
                "generated": [
                    c.get("name") for c in candidates if c.get("status") == "generated"
                ],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
