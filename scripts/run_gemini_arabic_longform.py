#!/usr/bin/env python
"""Generate one long-form Egyptian Arabic lesson with the selected Gemini voice.

This runner uses the integrated ``GeminiTTSNarrator`` and the documented free
tier only. It estimates request/token usage before generation, makes one request
per sentence-aware chunk, never retries a quota failure, and writes the exact
script, chunk boundaries, WAV, and metadata for human review.

It never prints the API key or `.env` contents.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import wave
from datetime import datetime, timezone
from pathlib import Path

from ai_video_generator.core.exceptions import TtsUnavailableError
from ai_video_generator.core.settings import load_settings
from ai_video_generator.integrations.gemini_tts import GeminiTTSNarrator
from ai_video_generator.integrations.provider_factory import build_narrator
from ai_video_generator.integrations.speech_text import split_speech_chunks

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = """أهلاً بيكم في درس النهارده. هنفهم مع بعض إيه هو الـ Machine Learning، أو تعلّم الآلة، وإزاي الكمبيوتر بيقدر يتعلم من البيانات بدل ما إحنا نكتب له كل القواعد بإيدينا.

تخيل إن عندك برنامج عايز يفرق بين صور القطط وصور الكلاب. لو حاولت تكتب له قاعدة لكل شكل وكل لون وكل وضع، هتتعب جداً، ومش هتغطي كل الحالات. الحل إنك تديله أمثلة كتير: صور فيها قطط، وصور فيها كلاب، وكل صورة معاها الإجابة الصح. الأمثلة دي بنسميها Data، والـ Label هو الإجابة اللي معاها، يعني قطة أو كلب.

البرنامج بيبدأ يبص على الـ Features، وهي الحاجات اللي بتوصف الصورة، زي شكل الأذن، طول الشعر، شكل العين، وحجم الجسم. بعد كده بيحاول يلاقي علاقة بين الـ Features والـ Label. أول مرة هتكون توقعاته ضعيفة، لكن مع كل غلطة بيعدل شوية، لحد ما يبدأ يعرف الأنماط اللي بتفرق القط من الكلب.

الفكرة دي هي الـ Model. الـ Model مش قاعدة واحدة، لكنه مجموعة أرقام اسمها Weights، وبتتغير مع التدريب. لما بتدخل صورة جديدة، الـ Model بيحسب احتمال إنها قطة واحتمال إنها كلب، وبعدها بيختار الاحتمال الأعلى.

طيب إيه دور الـ Neural Network؟ الـ Neural Network دي شبكة عصبية، وبتتكون من Layers، يعني طبقات. كل طبقة بتاخد الأرقام من اللي قبلها، وتعمل عليها عمليات حسابية، وبعدها تسلم الناتج للطبقة اللي بعدها. الطبقة الأخيرة بتطلع لنا التوقع النهائي.

جوه كل طبقة فيه Weights و Bias، وفيه كمان Activation Function. الـ Activation Function دي دالة بتحدد إزاي الخلية هتتفاعل مع الإشارة اللي وصلتها. من غيرها، الشبكة كلها هتكون مجرد حسابات خطية بسيطة ومش هتقدر تتعلم أنماط معقدة.

بعد ما الـ Model يطلع توقع، بنقارنه بالإجابة الصح باستخدام الـ Loss Function. الـ Loss Function بتقيس الغلط: كل ما التوقع يبعد عن الصح، كل ما قيمة الـ Loss تكبر. وهدف التدريب إننا نقلل الرقم ده.

هنا بيجي دور الـ Gradient Descent. الـ Gradient Descent طريقة بتساعدنا نعدل الـ Weights في الاتجاه اللي بيقلل الـ Loss. تخيل إنك واقف على جبل وعايز تنزل لأقل نقطة، فبتاخد خطوات صغيرة في اتجاه الانحدار. الـ Learning Rate هو حجم الخطوة دي. لو كبيرة أوي، ممكن تتخطى أفضل نقطة. ولو صغيرة أوي، التدريب هياخد وقت طويل.

أثناء التدريب، بنقسم بيانات التدريب لدفعات صغيرة اسمها Batches. كل دورة كاملة على كل الـ Batches اسمها Epoch. ومع كل Epoch، الـ Model بيشوف الأمثلة أكتر من مرة ويعدل الـ Weights شوية كل مرة. عدد الـ Epochs الكبير أوي ممكن يخلي الـ Model يحفظ بيانات التدريب، وده يودينا لنفس مشكلة الـ Overfitting.

بعد التدريب، لازم نختبر الـ Model على بيانات جديدة ما شفهاش قبل كده. البيانات دي اسمها Test Set. لو جاوب صح على بيانات التدريب بس وغلط في الجديدة، يبقى عنده Overfitting، يعني حفظ الأمثلة من غير ما يفهم القاعدة الحقيقية. علشان كده بنحتفظ بجزء من البيانات للاختبار، وممكن نستخدم Validation Set علشان نختار أحسن إعدادات.

وعشان كده بنقسم البيانات لتلات أجزاء: Training Set للتعلم، Validation Set للتجربة واختيار الإعدادات، وTest Set للتقييم النهائي. التقسيم ده بيمنع التسريب، يعني ما نختبرش على نفس البيانات اللي اتدرب عليها.

كمان جودة الـ Data مهمة جداً. لو الأمثلة كلها قطط بيضاء وكلاب سوداء، الـ Model ممكن يتعلم لون الفراء بدل شكل الحيوان، وده اسمه Bias في البيانات. لازم الأمثلة تكون متنوعة وعادلة علشان الـ Model يتعلم القاعدة الصح.

خلاص، دي الفكرة الأساسية. الـ Machine Learning معناه إن الكمبيوتر يتعلم من الأمثلة والـ Data، يبني Model، ويعدل الـ Weights باستخدام الـ Loss والـ Gradient Descent، وبعدها نختبره على بيانات جديدة. وكل ما الأمثلة تكون متنوعة وأكتر، كل ما كان أقدر يتوقع صح في مواقف جديدة."""


def _sha(value: bytes | str) -> str:
    data = value.encode("utf-8") if isinstance(value, str) else value
    return hashlib.sha256(data).hexdigest()


def _estimate(narrator: GeminiTTSNarrator) -> dict:
    chunks = split_speech_chunks(SCRIPT, max_chars=narrator.chunk_chars)
    words = len([word for word in SCRIPT.split() if word.strip()])
    estimated_seconds = words / 2.3
    return {
        "characters": len(SCRIPT),
        "words": words,
        "chunks": len(chunks),
        "chunk_chars": [len(chunk) for chunk in chunks],
        "estimated_input_tokens": math.ceil(len(SCRIPT) / 4),
        "estimated_audio_seconds": round(estimated_seconds, 1),
        "estimated_audio_tokens": math.ceil(estimated_seconds * 25),
        "estimated_requests": len(chunks),
        "documented_free_tier": (
            "Gemini 3.8 Flash TTS input and output are documented as free of "
            "charge on the Free Tier. Active RPM/RPD is account-specific."
        ),
        "billing_upgrade": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        default="artifacts/audio_quality/gemini-egyptian-tts-integration-v1",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="replace an existing generated WAV in the same directory",
    )
    args = parser.parse_args(argv)

    output_dir = (ROOT / args.output_dir).resolve()
    wav_path = output_dir / "gemini-arabic-longform.wav"
    if wav_path.exists() and not args.force:
        raise SystemExit(f"refusing to overwrite existing audio: {wav_path}")
    output_dir.mkdir(parents=True, exist_ok=True)

    settings = load_settings(
        config_dir=ROOT / "config", project_root=ROOT, load_dotenv_file=True
    )
    narrator = build_narrator(settings, "ar-EG")
    if not isinstance(narrator, GeminiTTSNarrator):
        raise SystemExit(
            "Arabic narrator is not Gemini; refusing to generate with an "
            f"unexpected provider: {type(narrator).__name__}"
        )
    if not narrator.available():
        raise SystemExit(
            "GEMINI_API_KEY or google-genai is missing; no request was made."
        )

    estimate = _estimate(narrator)
    (output_dir / "script.txt").write_text(SCRIPT, encoding="utf-8")
    (output_dir / "chunks.json").write_text(
        json.dumps(
            {
                "chunk_chars": narrator.chunk_chars,
                "chunks": split_speech_chunks(
                    SCRIPT, max_chars=narrator.chunk_chars
                ),
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(json.dumps({"estimate": estimate}, indent=2, ensure_ascii=False))

    started = datetime.now(timezone.utc)
    try:
        narrator.synthesize(
            SCRIPT,
            wav_path,
            timeout_seconds=(
                settings.provider.whiteboard.gemini_tts_timeout_seconds
            ),
        )
    except TtsUnavailableError as exc:
        message = str(exc)
        status = (
            "BLOCKED_FREE_TIER_QUOTA"
            if "quota" in message.lower()
            else "AUDIO_GENERATION_FAILED"
        )
        failure = {
            "status": status,
            "timestamp_utc": started.isoformat(),
            "model": narrator.model,
            "voice": narrator.voice,
            "error": message,
            "details": exc.details,
            "estimate": estimate,
            "retries": 0,
        }
        (output_dir / "failure.json").write_text(
            json.dumps(failure, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(json.dumps(failure, indent=2, ensure_ascii=False))
        return 2

    with wave.open(str(wav_path), "rb") as handle:
        sample_rate = handle.getframerate()
        channels = handle.getnchannels()
        sample_width = handle.getsampwidth()
        duration = handle.getnframes() / sample_rate
    payload = wav_path.read_bytes()
    metadata = {
        "status": "AUDIO_GENERATED_HUMAN_LISTENING_REQUIRED",
        "provider": "gemini_developer_api",
        "model": narrator.model,
        "api_version": narrator.api_version,
        "voice": narrator.voice,
        "language": narrator.language,
        "style": narrator.style,
        "timestamp_utc": started.isoformat(),
        "script": SCRIPT,
        "script_sha256": _sha(SCRIPT),
        "audio_file": wav_path.name,
        "sha256": _sha(payload),
        "duration_seconds": round(duration, 3),
        "sample_rate": sample_rate,
        "channels": channels,
        "sample_width_bytes": sample_width,
        "file_size_bytes": len(payload),
        "chunk_chars": narrator.chunk_chars,
        "chunk_pause_ms": narrator.chunk_pause_ms,
        "max_chunks": narrator.max_chunks,
        "request_interval_seconds": narrator.request_interval_seconds,
        "request_count": narrator.last_request_count,
        "estimate": estimate,
        "free_tier": {
            "documented_input": "free of charge",
            "documented_output": "free of charge",
            "billing_upgrade": False,
            "paid_endpoint_used": False,
            "fallback_provider_used": False,
        },
        "human_review": "PENDING",
    }
    (output_dir / "metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    summary = {
        key: metadata[key]
        for key in (
            "status",
            "model",
            "voice",
            "duration_seconds",
            "sample_rate",
            "channels",
            "request_count",
            "sha256",
        )
    }
    summary["audio_path"] = str(wav_path)
    summary["play_command"] = f"ffplay -autoexit {wav_path}"
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
