#!/usr/bin/env python
"""Generate the fixed same-voice natural-Egyptian benchmark and review page."""

from __future__ import annotations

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
from ai_video_generator.integrations.narration_synthesizer import (
    AzureSpeechNarrator,
    EdgeTTSNarrator,
    SingleVoicePronunciationNarrator,
)
from ai_video_generator.services.audio_evaluation import write_evaluation_page
from ai_video_generator.services.natural_egyptian_benchmark import (
    NATURAL_EGYPTIAN_BENCHMARK_ID,
    NATURAL_EGYPTIAN_CANDIDATES,
    NATURAL_EGYPTIAN_DIFFICULT_PHRASE,
    NATURAL_EGYPTIAN_DIMENSIONS,
    NATURAL_EGYPTIAN_SCRIPT,
    NATURAL_EGYPTIAN_SCRIPT_ID,
    natural_egyptian_script_sha256,
    validate_natural_egyptian_report,
)
from run_audio_quality_benchmark import _run

STORAGE_KEY = "aivg-natural-egyptian-single-voice-v1"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _markdown(report: dict) -> str:
    lines = [
        "# Natural Egyptian Single-Voice Benchmark",
        "",
        f"**Benchmark:** `{report['benchmark_id']}`  ",
        f"**Script:** `{report['script_id']}` (`{report['script_sha256']}`)  ",
        "**Human listening status:** **PENDING** — no winner is selected.",
        "",
        "| Candidate | Strategy | Voice | Duration | Silence | Max pause | Status |",
        "|---|---|---|---:|---:|---:|---|",
    ]
    for item in report["candidates"]:
        if item.get("status") == "generated":
            lines.append(
                f"| {item['name']} | {item.get('strategy', '')} | "
                f"{item.get('voice', '')} | {item['duration_seconds']} s | "
                f"{item['silence_ratio']:.1%} | {item['max_pause_seconds']} s | "
                "generated |"
            )
        else:
            lines.append(
                f"| {item['name']} | {item.get('strategy', '')} | "
                f"{item.get('voice', '')} | — | — | — | {item.get('status')} |"
            )
    lines.extend(
        [
            "",
            "## Evaluation page",
            "",
            f"`{report['evaluation_page']}`",
            "",
            "```bash",
            f"cd {Path(report['evaluation_page']).parent}",
            "python -m http.server 8765",
            "# open http://127.0.0.1:8765/",
            "```",
            "",
            "The page includes the main script, a dedicated difficult-phrase player,",
            "the nine rating dimensions, an unacceptable flag, comments, and JSON export.",
            "It does not choose a winner.",
        ]
    )
    return "\n".join(lines) + "\n"


def main() -> int:
    output_dir = ROOT / "artifacts/audio_quality" / NATURAL_EGYPTIAN_BENCHMARK_ID
    if output_dir.exists() and any(output_dir.iterdir()):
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

    def edge(voice: str) -> EdgeTTSNarrator:
        return EdgeTTSNarrator(
            voice=voice,
            language="ar-EG",
            ffmpeg_path=ffmpeg,
            rate=whiteboard.edge_tts_rate_ar,
            pitch=whiteboard.edge_tts_pitch_ar,
            chunk_pause_ms=whiteboard.edge_tts_chunk_pause_ms,
        )

    salma = edge("ar-EG-SalmaNeural")
    shakir = edge("ar-EG-ShakirNeural")
    ava = edge("en-US-AvaMultilingualNeural")
    emma = edge("en-US-EmmaMultilingualNeural")
    narrators = {
        "edge-salma-single": SingleVoicePronunciationNarrator(
            salma, strategy="single"
        ),
        "edge-shakir-single": SingleVoicePronunciationNarrator(
            shakir, strategy="single"
        ),
        "edge-salma-phonetic": SingleVoicePronunciationNarrator(
            salma, strategy="phonetic"
        ),
        "edge-shakir-phonetic": SingleVoicePronunciationNarrator(
            shakir, strategy="phonetic"
        ),
        "edge-ava-multilingual": ava,
        "edge-emma-multilingual": emma,
        "azure-salma-phoneme": AzureSpeechNarrator(
            language="ar-EG",
            voice_ar="ar-EG-SalmaNeural",
            same_voice_strategy="phoneme",
        ),
        "azure-shakir-phoneme": AzureSpeechNarrator(
            language="ar-EG",
            voice_ar="ar-EG-ShakirNeural",
            same_voice_strategy="phoneme",
        ),
        "azure-salma-alias": AzureSpeechNarrator(
            language="ar-EG",
            voice_ar="ar-EG-SalmaNeural",
            same_voice_strategy="phonetic",
        ),
    }

    report: dict = {
        "benchmark_id": NATURAL_EGYPTIAN_BENCHMARK_ID,
        "profile": "natural-egyptian-single-voice",
        "script_id": NATURAL_EGYPTIAN_SCRIPT_ID,
        "script": NATURAL_EGYPTIAN_SCRIPT,
        "script_sha256": natural_egyptian_script_sha256(),
        "difficult_phrase": NATURAL_EGYPTIAN_DIFFICULT_PHRASE,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "human_review": "PENDING — no human listening has been performed.",
        "winner": None,
        "candidates": [],
    }
    for spec in NATURAL_EGYPTIAN_CANDIDATES:
        name = spec["name"]
        narrator = narrators[name]
        if name.startswith("azure") and not narrator.available():
            report["candidates"].append(
                {
                    **spec,
                    "status": "BLOCKED",
                    "reason": (
                        "Missing AZURE_SPEECH_KEY and/or AZURE_SPEECH_REGION; "
                        "same-voice Azure SSML cannot be generated."
                    ),
                    "script_sha256": natural_egyptian_script_sha256(),
                    "latency_seconds": None,
                }
            )
            continue
        result = _run(name, narrator, NATURAL_EGYPTIAN_SCRIPT, output_dir, "ar-EG")
        result.update(
            {
                **spec,
                "script_sha256": natural_egyptian_script_sha256(),
            }
        )
        if result.get("status") == "generated":
            wav = output_dir / f"{name}.wav"
            result["audio_file"] = wav.name
            result["file_size_bytes"] = wav.stat().st_size
            result["sha256"] = _sha256(wav)
            result["decode_ok"] = True
            difficult = _run(
                f"{name}-difficult",
                narrator,
                NATURAL_EGYPTIAN_DIFFICULT_PHRASE,
                output_dir,
                "ar-EG",
            )
            if difficult.get("status") == "generated":
                difficult_wav = output_dir / f"{name}-difficult.wav"
                result.update(
                    {
                        "difficult_script": NATURAL_EGYPTIAN_DIFFICULT_PHRASE,
                        "difficult_audio_file": difficult_wav.name,
                        "difficult_duration_seconds": difficult.get(
                            "duration_seconds"
                        ),
                        "difficult_sha256": _sha256(difficult_wav),
                        "difficult_decode_ok": True,
                        "difficult_latency_seconds": difficult.get(
                            "latency_seconds"
                        ),
                    }
                )
            else:
                result["difficult_error"] = difficult.get("error")
        report["candidates"].append(result)

    issues = validate_natural_egyptian_report(report)
    if issues:
        raise SystemExit("invalid natural-Egyptian report: " + "; ".join(issues))
    report["evaluation_page"] = str(output_dir / "index.html")
    (output_dir / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (output_dir / "report.md").write_text(_markdown(report), encoding="utf-8")
    write_evaluation_page(
        output_dir,
        report,
        script=NATURAL_EGYPTIAN_SCRIPT,
        script_id=NATURAL_EGYPTIAN_SCRIPT_ID,
        page_title="Natural Egyptian single-voice evaluation",
        dimensions=NATURAL_EGYPTIAN_DIMENSIONS,
        storage_key=STORAGE_KEY,
        notice=(
            "Human listening status: <strong>PENDING</strong>. "
            "Only same-voice candidates are included; Salma+Aria segmented "
            "is intentionally excluded. Ratings stay in this browser until "
            "JSON export. Serve this folder locally, for example "
            "<code>python -m http.server 8765</code>."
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
