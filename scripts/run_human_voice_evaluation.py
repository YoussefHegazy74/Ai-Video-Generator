#!/usr/bin/env python
"""Generate the fixed human voice-evaluation benchmark and local review page.

Every candidate receives exactly the same Arabic script. Azure is shown as
BLOCKED when credentials are absent; no result is fabricated.
"""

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
from ai_video_generator.integrations.narration_synthesizer import (
    AzureSpeechNarrator,
    EdgeTTSNarrator,
    PronunciationAwareNarrator,
)
from ai_video_generator.services.audio_evaluation import (
    HUMAN_EVAL_CANDIDATES,
    HUMAN_EVAL_PROFILE,
    HUMAN_EVAL_SCRIPT,
    HUMAN_EVAL_SCRIPT_ID,
    script_sha256,
    validate_human_eval_report,
    write_evaluation_page,
)
from run_audio_quality_benchmark import _run

BENCHMARK_ID = "human-eval-v1-20261121"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _markdown(report: dict) -> str:
    lines = [
        "# Human Voice Evaluation Benchmark",
        "",
        f"**Benchmark:** `{report['benchmark_id']}`  ",
        f"**Script:** `{report['script_id']}` (`{report['script_sha256']}`)  ",
        "**Human listening status:** **PENDING** — this report is not a voice decision.",
        "",
        "All candidates use the exact same script. Azure is BLOCKED when credentials are absent.",
        "",
        "| Candidate | Status | Voice | Duration | Silence | Max pause | RMS | Peak |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for item in report["candidates"]:
        if item.get("status") == "generated":
            lines.append(
                f"| {item['name']} | generated | {item.get('voice', '')} | "
                f"{item['duration_seconds']} s | {item['silence_ratio']:.1%} | "
                f"{item['max_pause_seconds']} s | {item['rms_dbfs']} dB | "
                f"{item['peak_dbfs']} dB |"
            )
        else:
            lines.append(
                f"| {item['name']} | {item.get('status')} | {item.get('voice', '')} | "
                "— | — | — | — | — |"
            )
    lines.extend(
        [
            "",
            "## Evaluation page",
            "",
            f"Open `{report['evaluation_page']}` through a local HTTP server, for example:",
            "",
            "```bash",
            f"cd {Path(report['evaluation_page']).parent}",
            "python -m http.server 8765",
            "# then open http://127.0.0.1:8765/",
            "```",
            "",
            "The page contains playback, the fixed script, per-dimension ratings, an",
            "unacceptable checkbox, comments, and a JSON export. It does not select a",
            "winner automatically.",
        ]
    )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-id", default=BENCHMARK_ID)
    args = parser.parse_args(argv)
    benchmark_id = args.output_id
    output_dir = ROOT / "artifacts/audio_quality" / benchmark_id
    if output_dir.exists() and any(output_dir.iterdir()):
        print(
            json.dumps(
                {
                    "status": "error",
                    "error": "refusing to overwrite an existing benchmark directory",
                    "output_dir": str(output_dir),
                }
            )
        )
        return 2
    output_dir.mkdir(parents=True, exist_ok=True)
    settings = load_settings()
    whiteboard = settings.provider.whiteboard
    ffmpeg = settings.media.ffmpeg_path

    salma = EdgeTTSNarrator(
        voice="ar-EG-SalmaNeural",
        language="ar-EG",
        ffmpeg_path=ffmpeg,
        rate=whiteboard.edge_tts_rate_ar,
        pitch=whiteboard.edge_tts_pitch_ar,
        chunk_pause_ms=whiteboard.edge_tts_chunk_pause_ms,
    )
    shakir = EdgeTTSNarrator(
        voice="ar-EG-ShakirNeural",
        language="ar-EG",
        ffmpeg_path=ffmpeg,
        rate=whiteboard.edge_tts_rate_ar,
        pitch=whiteboard.edge_tts_pitch_ar,
        chunk_pause_ms=whiteboard.edge_tts_chunk_pause_ms,
    )
    aria = EdgeTTSNarrator(
        voice="en-US-AriaNeural",
        language="en",
        ffmpeg_path=ffmpeg,
        rate=whiteboard.edge_tts_rate_en,
        pitch=whiteboard.edge_tts_pitch_en,
        chunk_pause_ms=whiteboard.edge_tts_chunk_pause_ms,
    )
    ava = EdgeTTSNarrator(
        voice="en-US-AvaMultilingualNeural",
        language="ar-EG",
        ffmpeg_path=ffmpeg,
        chunk_pause_ms=whiteboard.edge_tts_chunk_pause_ms,
    )
    emma = EdgeTTSNarrator(
        voice="en-US-EmmaMultilingualNeural",
        language="ar-EG",
        ffmpeg_path=ffmpeg,
        chunk_pause_ms=whiteboard.edge_tts_chunk_pause_ms,
    )
    segmented = PronunciationAwareNarrator(
        salma,
        aria,
        language="ar-EG",
        ffmpeg_path=ffmpeg,
        pause_ms=whiteboard.pronunciation_pause_ms,
        target_rms_dbfs=whiteboard.pronunciation_target_rms_dbfs,
        glossary_version=whiteboard.pronunciation_glossary_version,
        max_workers=whiteboard.pronunciation_workers,
    )
    azure = AzureSpeechNarrator(
        language="ar-EG",
        voice_ar=whiteboard.azure_tts_voice_ar,
        voice_en=whiteboard.azure_tts_voice_en,
        multilingual_voice=whiteboard.azure_tts_multilingual_voice or None,
    )

    narrators = {
        "edge-salma": salma,
        "edge-shakir": shakir,
        "edge-ava-multilingual": ava,
        "edge-emma-multilingual": emma,
        "salma-aria-segmented": segmented,
        "azure-salma-ssml": azure,
    }
    report: dict = {
        "benchmark_id": benchmark_id,
        "profile": HUMAN_EVAL_PROFILE,
        "script_id": HUMAN_EVAL_SCRIPT_ID,
        "script": HUMAN_EVAL_SCRIPT,
        "script_sha256": script_sha256(),
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "human_review": "PENDING — no human listening has been performed.",
        "winner": None,
        "candidates": [],
    }
    for spec in HUMAN_EVAL_CANDIDATES:
        name = spec["name"]
        narrator = narrators[name]
        if name == "azure-salma-ssml" and not narrator.available():
            report["candidates"].append(
                {
                    **spec,
                    "status": "BLOCKED",
                    "reason": (
                        "Missing AZURE_SPEECH_KEY and/or AZURE_SPEECH_REGION. "
                        "The licensed Azure sample cannot be generated."
                    ),
                    "script_sha256": script_sha256(),
                    "latency_seconds": None,
                }
            )
            continue
        result = _run(name, narrator, HUMAN_EVAL_SCRIPT, output_dir, "ar-EG")
        result.update(
            {
                "name": name,
                "voice": spec["voice"],
                "language": spec["language"],
                "strategy": spec["strategy"],
                "licensing": spec["licensing"],
                "script_sha256": script_sha256(),
            }
        )
        if result.get("status") == "generated":
            wav = output_dir / f"{name}.wav"
            result["audio_file"] = wav.name
            result["file_size_bytes"] = wav.stat().st_size
            result["sha256"] = _sha256(wav)
            result["decode_ok"] = True
        report["candidates"].append(result)

    issues = validate_human_eval_report(report)
    if issues:
        raise SystemExit("invalid human-eval report: " + "; ".join(issues))
    report["evaluation_page"] = str(output_dir / "index.html")
    (output_dir / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (output_dir / "report.md").write_text(_markdown(report), encoding="utf-8")
    write_evaluation_page(output_dir, report)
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
