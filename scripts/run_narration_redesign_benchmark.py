#!/usr/bin/env python
"""Generate the fixed structured-narration benchmark and review page.

The canonical script is identical for every candidate. Only the provider input
changes, and the exact spoken text plus its SHA-256 is recorded for review.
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
from ai_video_generator.integrations.egyptian_speech import (
    apply_egyptian_pronunciation,
)
from ai_video_generator.integrations.narration_synthesizer import (
    AzureSpeechNarrator,
    EdgeTTSNarrator,
)
from ai_video_generator.integrations.terminology import (
    ARABIC_TERMINOLOGY_VERSION,
    apply_arabic_terminology,
)
from ai_video_generator.services.audio_evaluation import write_evaluation_page
from ai_video_generator.services.narration_redesign_benchmark import (
    NARRATION_REDESIGN_BENCHMARK_ID,
    NARRATION_REDESIGN_CANDIDATES,
    NARRATION_REDESIGN_DIFFICULT_PHRASE,
    NARRATION_REDESIGN_DIMENSIONS,
    NARRATION_REDESIGN_SCRIPT,
    NARRATION_REDESIGN_SCRIPT_ID,
    narration_redesign_script_sha256,
    validate_narration_redesign_report,
)
from run_audio_quality_benchmark import _decode_wav, _metrics, _run

STORAGE_KEY = "aivg-natural-narration-redesign-v1"


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _speech_variant(canonical: str, strategy: str) -> tuple[str, dict]:
    if strategy == "canonical_same_voice":
        return canonical, {
            "source": "canonical",
            "replacements": [],
            "terminology_version": ARABIC_TERMINOLOGY_VERSION,
        }
    mapped, replacements = apply_arabic_terminology(canonical)
    payload = {
        "source": "arabic_terminology",
        "replacements": [
            {
                "term": item.term,
                "arabic": item.arabic,
                "start": item.start,
                "end": item.end,
            }
            for item in replacements
        ],
        "terminology_version": ARABIC_TERMINOLOGY_VERSION,
    }
    if strategy == "terminology_plus_egyptian_phonetic":
        mapped = apply_egyptian_pronunciation(mapped, strategy="phonetic")
        payload["source"] = "arabic_terminology_plus_egyptian_phonetic"
    elif strategy not in {"terminology_same_voice", "azure_same_voice_phoneme"}:
        raise ValueError(f"unsupported benchmark speech strategy: {strategy!r}")
    return mapped, payload


def _markdown(report: dict) -> str:
    lines = [
        "# Natural Narration Redesign Benchmark",
        "",
        f"**Benchmark:** `{report['benchmark_id']}`  ",
        f"**Canonical script SHA-256:** `{report['script_sha256']}`  ",
        f"**Terminology version:** `{report['terminology_version']}`  ",
        "**Human listening status:** **PENDING** — no winner is selected.",
        "",
        "Every candidate uses the same canonical script. The page shows the",
        "canonical visible text; `report.json` records the exact speech text and",
        "its hash for each candidate.",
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
            "## Evaluation page",
            "",
            f"`{report['evaluation_page']}`",
            "",
            "```bash",
            f"cd {Path(report['evaluation_page']).parent}",
            "python -m http.server 8766",
            "# open http://127.0.0.1:8766/",
            "```",
            "",
            "Human ratings remain PENDING. Automated metrics do not establish",
            "naturalness or pronunciation quality.",
        ]
    )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        default=f"artifacts/audio_quality/{NARRATION_REDESIGN_BENCHMARK_ID}",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="reuse existing valid WAVs in the benchmark directory",
    )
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
    # Use the configured pace through the same helper as production.
    from ai_video_generator.integrations.provider_factory import (
        _edge_rate_with_pace,
        _pace_policy,
    )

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
        "edge-salma-canonical": edge("ar-EG-SalmaNeural"),
        "edge-salma-terminology": edge("ar-EG-SalmaNeural"),
        "edge-shakir-terminology": edge("ar-EG-ShakirNeural"),
        "edge-salma-terminology-phonetic": edge("ar-EG-SalmaNeural"),
        "azure-salma-terminology-phoneme": AzureSpeechNarrator(
            language="ar-EG",
            voice_ar="ar-EG-SalmaNeural",
            same_voice_strategy="phoneme",
            glossary_version=whiteboard.pronunciation_glossary_version,
            pace_factor=pace.factor_for("ar-EG"),
        ),
    }

    report: dict = {
        "benchmark_id": NARRATION_REDESIGN_BENCHMARK_ID,
        "profile": "structured-narration-terminology",
        "script_id": NARRATION_REDESIGN_SCRIPT_ID,
        "script": NARRATION_REDESIGN_SCRIPT,
        "script_sha256": narration_redesign_script_sha256(),
        "visible_sha256": narration_redesign_script_sha256(),
        "difficult_phrase": NARRATION_REDESIGN_DIFFICULT_PHRASE,
        "terminology_version": ARABIC_TERMINOLOGY_VERSION,
        "narration_model_version": "structured_narration_v1",
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "human_review": "PENDING — no human listening has been performed.",
        "winner": None,
        "candidates": [],
    }
    for spec in NARRATION_REDESIGN_CANDIDATES:
        name = spec["name"]
        narrator = narrators[name]
        speech_text, speech_meta = _speech_variant(
            NARRATION_REDESIGN_SCRIPT, spec["strategy"]
        )
        difficult_speech, difficult_meta = _speech_variant(
            NARRATION_REDESIGN_DIFFICULT_PHRASE, spec["strategy"]
        )
        base = {
            **spec,
            "script_sha256": narration_redesign_script_sha256(),
            "visible_sha256": _sha256_text(NARRATION_REDESIGN_SCRIPT),
            "speech_text": speech_text,
            "speech_text_sha256": _sha256_text(speech_text),
            "speech_transform": speech_meta,
            "difficult_speech_text": difficult_speech,
            "difficult_speech_text_sha256": _sha256_text(difficult_speech),
        }
        if name.startswith("azure") and not narrator.available():
            report["candidates"].append(
                {
                    **base,
                    "status": "BLOCKED",
                    "reason": (
                        "Missing AZURE_SPEECH_KEY and/or AZURE_SPEECH_REGION; "
                        "same-voice Azure SSML cannot be generated."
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
                difficult_wav = output_dir / f"{name}-difficult.wav"
                result.update(
                    {
                        "difficult_script": NARRATION_REDESIGN_DIFFICULT_PHRASE,
                        "difficult_audio_file": difficult_wav.name,
                        "difficult_duration_seconds": difficult.get(
                            "duration_seconds"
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
        report["candidates"].append(result)

    issues = validate_narration_redesign_report(report)
    if issues:
        raise SystemExit("invalid narration redesign report: " + "; ".join(issues))
    report["evaluation_page"] = str(output_dir / "index.html")
    (output_dir / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (output_dir / "report.md").write_text(_markdown(report), encoding="utf-8")
    write_evaluation_page(
        output_dir,
        report,
        script=NARRATION_REDESIGN_SCRIPT,
        script_id=NARRATION_REDESIGN_SCRIPT_ID,
        page_title="Natural narration redesign evaluation",
        dimensions=NARRATION_REDESIGN_DIMENSIONS,
        storage_key=STORAGE_KEY,
        notice=(
            "Human listening status: <strong>PENDING</strong>. Every sample uses "
            "the same canonical script and one voice identity. The page shows "
            "visible text; the exact speech-only text is recorded in "
            "<code>report.json</code>. Ratings stay in this browser until JSON "
            "export. Serve locally with <code>python -m http.server 8766</code>."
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
