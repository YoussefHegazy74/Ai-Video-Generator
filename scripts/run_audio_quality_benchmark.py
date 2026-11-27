#!/usr/bin/env python
"""Generate and measure comparable narration samples.

This script performs real TTS calls. It never invents a pronunciation result:
without human listening or ASR, the pronunciation table is marked UNVERIFIED.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_video_generator.core.settings import load_settings
from ai_video_generator.integrations.narration_synthesizer import (
    AzureSpeechNarrator,
    EdgeTTSNarrator,
    KokoroNarrator,
    PronunciationAwareNarrator,
)
from ai_video_generator.integrations.pronunciation import (
    TECHNICAL_GLOSSARY,
    glossary_entries_in,
)
from ai_video_generator.integrations.speech_text import normalize_for_speech

BENCHMARK_TEXT = """
خلينا نفهم الـ Neural Network الأول. الفكرة ببساطة إن الشبكة فيها طبقات،
وكل طبقة فيها وحدات بتمرر المعلومات. لما البيانات تدخل، بتحصل عمليات زي
الـ Convolution و الـ Activation Function. بعد كده بنحسب الـ Loss Function،
وبنستخدم الـ Gradient Descent و الـ Backpropagation عشان نحدّث الـ Weights.
الـ Learning Rate بتحدد حجم الخطوة. لو الـ Learning Rate كبيرة أوي، التدريب
ممكن يتقلب، ولو صغيرة أوي هياخد وقت طويل. في الـ Training بنقسم البيانات
لـ Batches، وكل Epoch بتمر على البيانات مرة. لازم نتابع الـ Overfitting
والـ Underfitting. عندنا كمان الـ Tensor و الـ Matrix و الـ Vector، والـ
Embedding، والـ Transformer والـ Attention Mechanism. السؤال دلوقتي:
إزاي نعرف إن الـ Model بيتعلم صح؟ بنقارن الـ Loss على بيانات مشفناهاش قبل
كده. مثلاً 1/2 + 1/4 = 3/4، وده بيساوي 0.75. بكده الفكرة تبقى واضحة.
""".strip()

TERM_TEXT = " ".join(entry.term for entry in TECHNICAL_GLOSSARY.values())

ENGLISH_REFERENCE_TEXT = """
Let's understand a neural network step by step. The network has layers, and
each layer contains units that pass information forward. During training, the
model computes a loss function, then uses gradient descent and
backpropagation to update the weights. The learning rate controls the step
size. If it is too large, training can become unstable; if it is too small,
training takes a long time. We split the data into batches, and each epoch
passes over the data once. We also watch for overfitting and underfitting.
The tensor, matrix, and vector are the basic data structures, while embeddings
and attention mechanisms power modern transformers. A simple check:
one half plus one quarter equals three quarters, which is 0.75.
""".strip()


def _decode_wav(source: Path, target: Path) -> None:
    result = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(source),
            "-ac",
            "1",
            "-ar",
            "24000",
            "-c:a",
            "pcm_s16le",
            str(target),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip()[-500:])


def _metrics(path: Path, text: str, latency: float) -> dict:
    with wave.open(str(path), "rb") as handle:
        rate = handle.getframerate()
        channels = handle.getnchannels()
        width = handle.getsampwidth()
        frames = handle.readframes(handle.getnframes())
    audio = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
    duration = len(audio) / rate
    rms = float(np.sqrt(np.mean(audio**2))) if len(audio) else 0.0
    peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
    clipped = float(np.mean(np.abs(audio) >= 0.999)) if len(audio) else 0.0
    frame_size = max(1, int(rate * 0.02))
    usable = audio[: len(audio) - (len(audio) % frame_size)]
    frames_rms = (
        np.sqrt(np.mean(usable.reshape(-1, frame_size) ** 2, axis=1))
        if usable.size
        else np.array([0.0])
    )
    silent = frames_rms < 10 ** (-40 / 20.0)
    silence_ratio = float(np.mean(silent))
    max_pause = 0.0
    run = 0
    for flag in silent:
        run = run + 1 if flag else 0
        max_pause = max(max_pause, run * 0.02)
    words = max(1, len(text.split()))
    voiced_seconds = max(0.1, duration * (1.0 - silence_ratio))
    return {
        "duration_seconds": round(duration, 3),
        "sample_rate": rate,
        "channels": channels,
        "sample_width_bytes": width,
        "rms_dbfs": round(20 * math.log10(max(rms, 1e-9)), 2),
        "peak_dbfs": round(20 * math.log10(max(peak, 1e-9)), 2),
        "clipping_ratio": round(clipped, 6),
        "silence_ratio": round(silence_ratio, 4),
        "max_pause_seconds": round(max_pause, 3),
        "words": words,
        "words_per_voiced_second": round(words / voiced_seconds, 2),
        "latency_seconds": round(latency, 3),
    }


def _run(name: str, narrator, text: str, output_dir: Path, language: str) -> dict:
    raw = output_dir / f"{name}.raw.wav"
    wav = output_dir / f"{name}.wav"
    started = time.monotonic()
    error = None
    try:
        narrator.synthesize(
            normalize_for_speech(text, language=language), raw, timeout_seconds=600
        )
        _decode_wav(raw, wav)
        result = _metrics(wav, text, time.monotonic() - started)
        result.update(
            {
                "status": "generated",
                "provider": getattr(narrator, "name", type(narrator).__name__),
                "voice": getattr(narrator, "voice", ""),
                "cache_identity": dict(
                    getattr(narrator, "cache_identity", {}) or {}
                ),
            }
        )
        return result
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        return {
            "status": "failed",
            "provider": getattr(narrator, "name", type(narrator).__name__),
            "voice": getattr(narrator, "voice", ""),
            "latency_seconds": round(time.monotonic() - started, 3),
            "error": error[:1000],
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        default="artifacts/audio_quality/benchmark-v1-20261120",
    )
    args = parser.parse_args(argv)
    output_dir = (ROOT / args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    settings = load_settings()
    whiteboard = settings.provider.whiteboard
    ffmpeg = settings.media.ffmpeg_path

    salma = EdgeTTSNarrator(
        voice=whiteboard.edge_tts_voice_ar,
        language="ar-EG",
        ffmpeg_path=ffmpeg,
        rate=whiteboard.edge_tts_rate_ar,
        pitch=whiteboard.edge_tts_pitch_ar,
    )
    aria = EdgeTTSNarrator(
        voice=whiteboard.edge_tts_voice_en,
        language="en",
        ffmpeg_path=ffmpeg,
        rate=whiteboard.edge_tts_rate_en,
        pitch=whiteboard.edge_tts_pitch_en,
    )
    segmented = PronunciationAwareNarrator(
        salma,
        aria,
        language="ar-EG",
        ffmpeg_path=ffmpeg,
        pause_ms=whiteboard.pronunciation_pause_ms,
        target_rms_dbfs=whiteboard.pronunciation_target_rms_dbfs,
        glossary_version=whiteboard.pronunciation_glossary_version,
    )
    ava = EdgeTTSNarrator(
        voice="en-US-AvaMultilingualNeural",
        language="ar-EG",
        ffmpeg_path=ffmpeg,
    )
    emma = EdgeTTSNarrator(
        voice="en-US-EmmaMultilingualNeural",
        language="ar-EG",
        ffmpeg_path=ffmpeg,
    )
    kokoro = KokoroNarrator(
        settings.project_root / whiteboard.kokoro_model_path,
        settings.project_root / whiteboard.kokoro_voices_path,
        voice=whiteboard.kokoro_voice,
        speed=whiteboard.kokoro_speed,
    )
    azure_ar = AzureSpeechNarrator(
        language="ar-EG",
        voice_ar=whiteboard.azure_tts_voice_ar,
        voice_en=whiteboard.azure_tts_voice_en,
        multilingual_voice=whiteboard.azure_tts_multilingual_voice or None,
    )

    candidates = [
        ("edge-salma-single", salma, "ar-EG"),
        ("edge-salma-aria-segmented", segmented, "ar-EG"),
        ("edge-ava-multilingual", ava, "ar-EG"),
        ("edge-emma-multilingual", emma, "ar-EG"),
        ("kokoro-en-reference", kokoro, "en"),
        ("azure-salma-ssml", azure_ar, "ar-EG"),
    ]
    report: dict = {
        "benchmark_id": "benchmark-v1-20261120",
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "text": BENCHMARK_TEXT,
        "english_reference_text": ENGLISH_REFERENCE_TEXT,
        "term_text": TERM_TEXT,
        "candidates": [],
        "pronunciation_review": [],
        "human_review": "PENDING — no human listening has been performed.",
        "asr_review": "NOT AVAILABLE — no local ASR model was used.",
    }
    for name, narrator, language in candidates:
        if name.startswith("azure") and hasattr(narrator, "available") and not narrator.available():
            report["candidates"].append(
                {
                    "name": name,
                    "status": "BLOCKED",
                    "provider": getattr(narrator, "name", "azure_speech"),
                    "reason": "Missing AZURE_SPEECH_KEY / AZURE_SPEECH_REGION",
                    "latency_seconds": None,
                }
            )
            continue
        text = ENGLISH_REFERENCE_TEXT if language == "en" else BENCHMARK_TEXT
        result = _run(name, narrator, text, output_dir, language)
        result["name"] = name
        result["language"] = language
        report["candidates"].append(result)
        if result["status"] == "generated":
            term_result = _run(
                f"{name}-terms", narrator, TERM_TEXT, output_dir, language
            )
            (output_dir / f"{name}-terms.json").write_text(
                json.dumps(term_result, indent=2, ensure_ascii=False), encoding="utf-8"
            )
    for entry in TECHNICAL_GLOSSARY.values():
        report["pronunciation_review"].append(
            {
                "term": entry.term,
                "expected_ipa": entry.ipa or "",
                "spoken_form": entry.spoken_form,
                "status": "UNVERIFIED — human listening required",
            }
        )
    (output_dir / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    lines = [
        "# Audio Quality Benchmark",
        "",
        "**Human listening review: PENDING.** Automated metrics do not prove pronunciation.",
        "",
        "| Candidate | Status | Duration | Rate | RMS | Peak | Silence | Max pause | Latency |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for item in report["candidates"]:
        if item["status"] == "generated":
            lines.append(
                f"| {item['name']} | generated | {item['duration_seconds']} s | "
                f"{item['words_per_voiced_second']} w/s | {item['rms_dbfs']} dB | "
                f"{item['peak_dbfs']} dB | {item['silence_ratio']:.1%} | "
                f"{item['max_pause_seconds']} s | {item['latency_seconds']} s |"
            )
        else:
            lines.append(
                f"| {item['name']} | BLOCKED/FAILED | — | — | — | — | — | — | "
                f"{item.get('latency_seconds', '—')} s |"
            )
    lines.extend(
        [
            "",
            "## Pronunciation review",
            "",
            "| Term | Expected IPA | Spoken form | Result |",
            "|---|---|---|---|",
        ]
    )
    for item in report["pronunciation_review"]:
        lines.append(
            f"| {item['term']} | {item['expected_ipa']} | {item['spoken_form']} | "
            "UNVERIFIED (human listening required) |"
        )
    (output_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"output_dir": str(output_dir), "report": report}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
