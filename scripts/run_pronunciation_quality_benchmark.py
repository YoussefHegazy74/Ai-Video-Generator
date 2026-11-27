#!/usr/bin/env python
"""Generate the fixed Egyptian pronunciation benchmark and review page."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
SCRIPTS = ROOT / "scripts"
for extra in (SRC, SCRIPTS):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from ai_video_generator.core.settings import load_settings
from ai_video_generator.integrations.egyptian_lexicon import (
    EGYPTIAN_LEXICON_VERSION,
    LexiconMode,
    apply_egyptian_lexicon,
    lexicon_entries,
)
from ai_video_generator.integrations.egyptian_speech import (
    EGYPTIAN_SPEECH_VERSION,
    apply_egyptian_pronunciation,
)
from ai_video_generator.integrations.narration_synthesizer import (
    AzureSpeechNarrator,
    EdgeTTSNarrator,
)
from ai_video_generator.integrations.provider_factory import (
    _edge_rate_with_pace,
    _pace_policy,
)
from ai_video_generator.services.audio_evaluation import write_evaluation_page
from ai_video_generator.services.pronunciation_quality_benchmark import (
    MSA_LETTER_RISKS,
    PRONUNCIATION_AUDIT_VERSION,
    PRONUNCIATION_BENCHMARK_ID,
    PRONUNCIATION_CANDIDATES,
    PRONUNCIATION_DIFFICULT_SCRIPT,
    PRONUNCIATION_DIFFICULT_WORDS,
    PRONUNCIATION_DIMENSIONS,
    PRONUNCIATION_SCRIPT,
    PRONUNCIATION_SCRIPT_ID,
    pronunciation_difficult_sha256,
    pronunciation_script_sha256,
    validate_pronunciation_report,
)
from run_audio_quality_benchmark import _decode_wav, _metrics, _run

STORAGE_KEY = "aivg-egyptian-pronunciation-v2"


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _lexicon_meta(text: str, strategy: str) -> dict:
    if strategy == "single":
        return {
            "source": "baseline",
            "version": EGYPTIAN_LEXICON_VERSION,
            "replacements": [],
        }
    mode = (
        LexiconMode.EXTENDED
        if strategy == "lexicon_extended"
        else LexiconMode.SAFE
    )
    result = apply_egyptian_lexicon(text, mode=mode)
    return {
        "source": strategy,
        "version": result.version,
        "replacements": [
            {
                "canonical": item.canonical,
                "spoken": item.spoken,
                "status": item.status.value,
                "confidence": item.confidence,
                "start": item.start,
                "end": item.end,
            }
            for item in result.replacements
        ],
    }


def _speech_variant(canonical: str, strategy: str) -> tuple[str, dict]:
    if strategy == "single":
        return apply_egyptian_pronunciation(canonical, "single"), _lexicon_meta(
            canonical, "single"
        )
    if strategy in {"lexicon", "lexicon_extended"}:
        return (
            apply_egyptian_pronunciation(canonical, strategy),
            _lexicon_meta(canonical, strategy),
        )
    if strategy == "lexicon_diacritized":
        spoken = apply_egyptian_pronunciation(canonical, "lexicon")
        spoken = spoken.replace("إنَّهَارْدَة", "النَّهَارْدَة")
        meta = _lexicon_meta(canonical, "lexicon")
        for item in meta["replacements"]:
            if item["canonical"] == "النهارده":
                item["spoken"] = "النَّهَارْدَة"
        meta["source"] = "lexicon_diacritized"
        return spoken, meta
    if strategy == "lexicon_tamarbuta":
        spoken = apply_egyptian_pronunciation(canonical, "lexicon")
        spoken = spoken.replace("إنَّهَارْدَة", "النهاردة")
        meta = _lexicon_meta(canonical, "lexicon")
        for item in meta["replacements"]:
            if item["canonical"] == "النهارده":
                item["spoken"] = "النهاردة"
        meta["source"] = "lexicon_tamarbuta"
        return spoken, meta
    if strategy == "azure_same_voice_lexicon":
        return (
            apply_egyptian_pronunciation(canonical, "lexicon"),
            _lexicon_meta(canonical, "lexicon"),
        )
    raise ValueError(f"unsupported benchmark strategy: {strategy!r}")


def _markdown(report: dict) -> str:
    lines = [
        "# Egyptian Pronunciation Quality Benchmark",
        "",
        f"**Benchmark:** `{report['benchmark_id']}`  ",
        f"**Script SHA-256:** `{report['script_sha256']}`  ",
        f"**Lexicon:** `{report['lexicon_version']}`  ",
        f"**Speech layer:** `{report['speech_version']}`  ",
        "**Human listening status:** **PENDING** — no winner is selected.",
        "",
        "Every candidate reads the same canonical script. The page shows the",
        "canonical visible text; `report.json` records the exact speech text.",
        "",
        "| Candidate | Strategy | Voice | Duration | Silence | Max pause | Status |",
        "|---|---|---|---:|---:|---:|---|",
    ]
    for item in report["candidates"]:
        if item.get("status") == "generated":
            lines.append(
                f"| {item['label']} | {item.get('strategy', '')} | "
                f"{item.get('voice', '')} | {item['duration_seconds']} s | "
                f"{item['silence_ratio']:.1%} | {item['max_pause_seconds']} s | "
                "generated |"
            )
        else:
            lines.append(
                f"| {item['label']} | {item.get('strategy', '')} | "
                f"{item.get('voice', '')} | — | — | — | {item.get('status')} |"
            )
    lines.extend(
        [
            "",
            "## Difficult words",
            "",
            "`" + "، ".join(PRONUNCIATION_DIFFICULT_WORDS) + "`",
            "",
            "## Evaluation page",
            "",
            f"`{report['evaluation_page']}`",
            "",
            "```bash",
            f"cd {Path(report['evaluation_page']).parent}",
            "python -m http.server 8767",
            "# open http://127.0.0.1:8767/",
            "```",
            "",
            "Use the **Words pronounced incorrectly** field to report exact words.",
            "Human ratings remain PENDING. Automated metrics do not prove",
            "pronunciation correctness.",
        ]
    )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        default=f"artifacts/audio_quality/{PRONUNCIATION_BENCHMARK_ID}",
    )
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args(argv)
    output_dir = (ROOT / args.output_dir).resolve()
    if output_dir.exists() and any(output_dir.iterdir()) and not args.resume:
        print(
            json.dumps(
                {
                    "status": "error",
                    "error": "benchmark directory exists; refusing to overwrite",
                    "output_dir": str(output_dir),
                }
            )
        )
        return 2
    output_dir.mkdir(parents=True, exist_ok=True)

    settings = load_settings()
    whiteboard = settings.provider.whiteboard
    ffmpeg = settings.media.ffmpeg_path
    pace = _pace_policy(settings)

    def edge(voice: str) -> EdgeTTSNarrator:
        return EdgeTTSNarrator(
            voice=voice,
            language="ar-EG",
            ffmpeg_path=ffmpeg,
            rate=_edge_rate_with_pace(
                whiteboard.edge_tts_rate_ar, pace.factor_for("ar-EG")
            ),
            pitch=whiteboard.edge_tts_pitch_ar,
            chunk_pause_ms=whiteboard.edge_tts_chunk_pause_ms,
        )

    narrators = {
        "edge-salma-baseline": edge("ar-EG-SalmaNeural"),
        "edge-salma-lexicon-safe": edge("ar-EG-SalmaNeural"),
        "edge-salma-lexicon-extended": edge("ar-EG-SalmaNeural"),
        "edge-salma-lexicon-diacritized": edge("ar-EG-SalmaNeural"),
        "edge-salma-lexicon-tamarbuta": edge("ar-EG-SalmaNeural"),
        "edge-shakir-lexicon-safe": edge("ar-EG-ShakirNeural"),
        "azure-salma-lexicon": AzureSpeechNarrator(
            language="ar-EG",
            voice_ar="ar-EG-SalmaNeural",
            same_voice_strategy="phonetic",
            glossary_version=whiteboard.pronunciation_glossary_version,
            pace_factor=pace.factor_for("ar-EG"),
        ),
    }

    report: dict = {
        "benchmark_id": PRONUNCIATION_BENCHMARK_ID,
        "profile": "egyptian-pronunciation-quality",
        "script_id": PRONUNCIATION_SCRIPT_ID,
        "script": PRONUNCIATION_SCRIPT,
        "script_sha256": pronunciation_script_sha256(),
        "visible_sha256": pronunciation_script_sha256(),
        "difficult_script": PRONUNCIATION_DIFFICULT_SCRIPT,
        "difficult_script_sha256": pronunciation_difficult_sha256(),
        "difficult_words": list(PRONUNCIATION_DIFFICULT_WORDS),
        "lexicon_version": EGYPTIAN_LEXICON_VERSION,
        "speech_version": EGYPTIAN_SPEECH_VERSION,
        "audit_version": PRONUNCIATION_AUDIT_VERSION,
        "msa_letter_risks": list(MSA_LETTER_RISKS),
        "lexicon_entries": [
            {
                "canonical": item.canonical,
                "egyptian_spoken": item.egyptian_spoken,
                "diacritized": item.diacritized,
                "edge_form": item.edge_form,
                "ipa": item.ipa,
                "status": item.status.value,
                "confidence": item.confidence,
                "auto_apply": item.auto_apply,
                "context": item.context,
                "part_of_speech": item.part_of_speech,
                "example": item.example,
                "notes": item.notes,
                "reference": item.reference,
            }
            for item in lexicon_entries()
        ],
        "audit": {
            "version": PRONUNCIATION_AUDIT_VERSION,
            "confirmed_human": [
                item.canonical
                for item in lexicon_entries()
                if item.status.value == "confirmed_human"
            ],
            "reference_verified": [
                item.canonical
                for item in lexicon_entries()
                if item.status.value == "reference_verified"
            ],
            "suspected": [
                item.canonical
                for item in lexicon_entries()
                if item.status.value == "suspected"
            ],
        },
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "human_review": "PENDING — no human listening has been performed.",
        "winner": None,
        "candidates": [],
    }

    for spec in PRONUNCIATION_CANDIDATES:
        name = spec["name"]
        narrator = narrators[name]
        speech_text, speech_meta = _speech_variant(
            PRONUNCIATION_SCRIPT, spec["strategy"]
        )
        difficult_speech, difficult_meta = _speech_variant(
            PRONUNCIATION_DIFFICULT_SCRIPT, spec["strategy"]
        )
        base = {
            **spec,
            "script_sha256": pronunciation_script_sha256(),
            "visible_sha256": _sha256_text(PRONUNCIATION_SCRIPT),
            "speech_text": speech_text,
            "speech_text_sha256": _sha256_text(speech_text),
            "speech_transform": speech_meta,
            "difficult_speech_text": difficult_speech,
            "difficult_speech_text_sha256": _sha256_text(difficult_speech),
            "difficult_transform": difficult_meta,
        }
        if name.startswith("azure") and not narrator.available():
            report["candidates"].append(
                {
                    **base,
                    "status": "BLOCKED",
                    "reason": (
                        "Missing AZURE_SPEECH_KEY and/or AZURE_SPEECH_REGION; "
                        "same-voice Azure synthesis cannot be generated."
                    ),
                    "latency_seconds": None,
                }
            )
            continue
        wav = output_dir / f"{name}.wav"
        if args.resume and wav.is_file() and wav.stat().st_size > 44:
            result = _metrics(wav, speech_text, 0.0)
            result.update(
                {
                    "status": "generated",
                    "provider": spec["provider"],
                    "voice": spec["voice"],
                    "reused_existing_audio": True,
                    "latency_seconds": None,
                }
            )
        else:
            result = _run(name, narrator, speech_text, output_dir, "ar-EG")
        result.update(base)
        if result.get("status") == "generated":
            result["audio_file"] = wav.name
            result["file_size_bytes"] = wav.stat().st_size
            result["sha256"] = _sha256_file(wav)
            result["decode_ok"] = True
            difficult_wav = output_dir / f"{name}-difficult.wav"
            if (
                args.resume
                and difficult_wav.is_file()
                and difficult_wav.stat().st_size > 44
            ):
                difficult = _metrics(difficult_wav, difficult_speech, 0.0)
                difficult.update(
                    {
                        "status": "generated",
                        "provider": spec["provider"],
                        "voice": spec["voice"],
                        "reused_existing_audio": True,
                        "latency_seconds": None,
                    }
                )
            else:
                difficult = _run(
                    f"{name}-difficult",
                    narrator,
                    difficult_speech,
                    output_dir,
                    "ar-EG",
                )
            if difficult.get("status") == "generated":
                result.update(
                    {
                        "difficult_script": PRONUNCIATION_DIFFICULT_SCRIPT,
                        "difficult_audio_file": difficult_wav.name,
                        "difficult_duration_seconds": difficult.get(
                            "duration_seconds"
                        ),
                        "difficult_silence_ratio": difficult.get("silence_ratio"),
                        "difficult_max_pause_seconds": difficult.get(
                            "max_pause_seconds"
                        ),
                        "difficult_sha256": _sha256_file(difficult_wav),
                        "difficult_decode_ok": True,
                        "difficult_latency_seconds": difficult.get(
                            "latency_seconds"
                        ),
                    }
                )
            else:
                result["difficult_error"] = difficult.get("error")

            word_samples = []
            for index, word in enumerate(PRONUNCIATION_DIFFICULT_WORDS[:8]):
                word_speech, _ = _speech_variant(word, spec["strategy"])
                word_wav = output_dir / f"{name}-word-{index:02d}.wav"
                if (
                    args.resume
                    and word_wav.is_file()
                    and word_wav.stat().st_size > 44
                ):
                    word_result = _metrics(word_wav, word_speech, 0.0)
                    word_result["status"] = "generated"
                else:
                    word_result = _run(
                        f"{name}-word-{index:02d}",
                        narrator,
                        word_speech,
                        output_dir,
                        "ar-EG",
                    )
                if word_result.get("status") == "generated":
                    word_samples.append(
                        {
                            "word": word,
                            "speech_text": word_speech,
                            "audio_file": word_wav.name,
                            "duration_seconds": word_result.get(
                                "duration_seconds"
                            ),
                            "sha256": _sha256_file(word_wav),
                        }
                    )
            result["word_samples"] = word_samples
        report["candidates"].append(result)

    issues = validate_pronunciation_report(report)
    if issues:
        raise SystemExit("invalid pronunciation report: " + "; ".join(issues))
    report["evaluation_page"] = str(output_dir / "index.html")
    (output_dir / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (output_dir / "report.md").write_text(_markdown(report), encoding="utf-8")
    write_evaluation_page(
        output_dir,
        report,
        script=PRONUNCIATION_SCRIPT,
        script_id=PRONUNCIATION_SCRIPT_ID,
        page_title="Egyptian pronunciation quality evaluation",
        dimensions=PRONUNCIATION_DIMENSIONS,
        storage_key=STORAGE_KEY,
        notice=(
            "Human listening status: <strong>PENDING</strong>. Every sample uses "
            "the same canonical script and one voice identity. Listen to the "
            "dedicated difficult-words sample and report exact incorrect words. "
            "Ratings stay in this browser until JSON export. Serve with "
            "<code>python -m http.server 8767</code>."
        ),
    )
    print(
        json.dumps(
            {
                "status": "ready_for_human_review",
                "output_dir": str(output_dir),
                "page": str(output_dir / "index.html"),
                "candidates": [
                    (item["name"], item["status"], item.get("duration_seconds"))
                    for item in report["candidates"]
                ],
                "human_review": report["human_review"],
                "winner": report["winner"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
