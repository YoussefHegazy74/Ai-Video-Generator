#!/usr/bin/env python
"""Generate fixed full-script samples for dedicated Egyptian TTS models."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
SCRIPTS = ROOT / "scripts"
for extra in (SRC, SCRIPTS):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from ai_video_generator.integrations.egyptian_speech import (
    apply_egyptian_pronunciation,
)
from ai_video_generator.integrations.hosted_egyptian_tts import (
    NamaaSpaceNarrator,
    VoiceTutSpaceNarrator,
)
from ai_video_generator.services.audio_evaluation import write_evaluation_page
from ai_video_generator.services.egyptian_tts_model_benchmark import (
    EGYPTIAN_TTS_MODEL_BENCHMARK_ID,
    EGYPTIAN_TTS_MODEL_CANDIDATES,
    EGYPTIAN_TTS_MODEL_DIFFICULT_SCRIPT,
    EGYPTIAN_TTS_MODEL_DIMENSIONS,
    EGYPTIAN_TTS_MODEL_SCRIPT,
    EGYPTIAN_TTS_MODEL_SCRIPT_ID,
    egyptian_tts_model_difficult_sha256,
    egyptian_tts_model_script_sha256,
    validate_egyptian_tts_model_report,
)
from run_audio_quality_benchmark import _metrics

STORAGE_KEY = "aivg-egyptian-tts-model-eval-v1"
EDGE_BASELINE_DIR = ROOT / "artifacts/audio_quality/egyptian-pronunciation-v2"
NAMA_WORK_DIR = Path("/tmp/opencode/egyptian-tts-eval/full")


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _copy(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def _generated_result(
    name: str,
    path: Path,
    speech_text: str,
    spec: dict,
    *,
    source: str,
) -> dict:
    metrics = _metrics(path, speech_text, 0.0)
    metrics.update(
        {
            "name": name,
            "status": "generated",
            "audio_file": path.name,
            "file_size_bytes": path.stat().st_size,
            "sha256": _sha256_file(path),
            "script_sha256": egyptian_tts_model_script_sha256(),
            "speech_text": speech_text,
            "speech_text_sha256": _sha256_text(speech_text),
            "decode_ok": True,
            "source": source,
            "provider": spec["provider"],
            "model": spec["model"],
            "space": spec["space"],
            "voice": spec["voice"],
            "label": spec["label"],
            "language": spec["language"],
            "licensing": spec["licensing"],
            "notes": spec["notes"],
            "latency_seconds": None,
        }
    )
    return metrics


def _edge_baseline(output_dir: Path, spec: dict) -> dict:
    name = spec["name"]
    main = output_dir / f"{name}.wav"
    difficult = output_dir / f"{name}-difficult.wav"
    _copy(EDGE_BASELINE_DIR / "edge-salma-lexicon-safe.wav", main)
    _copy(EDGE_BASELINE_DIR / "edge-salma-lexicon-safe-difficult.wav", difficult)
    speech = apply_egyptian_pronunciation(EGYPTIAN_TTS_MODEL_SCRIPT, "lexicon")
    result = _generated_result(
        name, main, speech, spec, source="copied_from_egyptian_pronunciation_v2"
    )
    result["difficult_audio_file"] = difficult.name
    result["difficult_script"] = EGYPTIAN_TTS_MODEL_DIFFICULT_SCRIPT
    result["difficult_sha256"] = _sha256_file(difficult)
    result["difficult_speech_text"] = apply_egyptian_pronunciation(
        EGYPTIAN_TTS_MODEL_DIFFICULT_SCRIPT, "lexicon"
    )
    result["word_samples"] = []
    for index in range(8):
        source = EDGE_BASELINE_DIR / f"edge-salma-lexicon-safe-word-{index:02d}.wav"
        if not source.is_file():
            continue
        target = output_dir / f"{name}-word-{index:02d}.wav"
        _copy(source, target)
        result["word_samples"].append(
            {
                "word": json.loads(
                    (EDGE_BASELINE_DIR / "report.json").read_text(encoding="utf-8")
                )["candidates"][1]["word_samples"][index]["word"],
                "speech_text": json.loads(
                    (EDGE_BASELINE_DIR / "report.json").read_text(encoding="utf-8")
                )["candidates"][1]["word_samples"][index]["speech_text"],
                "audio_file": target.name,
                "sha256": _sha256_file(target),
            }
        )
    return result


def _hosted_candidate(
    output_dir: Path,
    spec: dict,
    *,
    generate_hosted: bool,
) -> dict:
    name = spec["name"]
    main = output_dir / f"{name}.wav"
    difficult = output_dir / f"{name}-difficult.wav"
    if (
        name == "namaa-space-default"
        and (NAMA_WORK_DIR / "namaa_main.wav").is_file()
        and (NAMA_WORK_DIR / "namaa_difficult.wav").is_file()
    ):
        _copy(NAMA_WORK_DIR / "namaa_main.wav", main)
        _copy(NAMA_WORK_DIR / "namaa_difficult.wav", difficult)
    if main.is_file() and difficult.is_file() and main.stat().st_size > 44:
        result = _generated_result(
            name, main, EGYPTIAN_TTS_MODEL_SCRIPT, spec, source="reused_existing_audio"
        )
        difficult_metrics = _metrics(
            difficult, EGYPTIAN_TTS_MODEL_DIFFICULT_SCRIPT, 0.0
        )
        result["difficult_audio_file"] = difficult.name
        result["difficult_script"] = EGYPTIAN_TTS_MODEL_DIFFICULT_SCRIPT
        result["difficult_sha256"] = _sha256_file(difficult)
        result["difficult_duration_seconds"] = difficult_metrics["duration_seconds"]
        result["difficult_silence_ratio"] = difficult_metrics["silence_ratio"]
        result["difficult_max_pause_seconds"] = difficult_metrics[
            "max_pause_seconds"
        ]
        return result
    if not generate_hosted:
        return {
            **spec,
            "status": "BLOCKED_RUNTIME",
            "reason": (
                "Full-script hosted generation was skipped in this run. "
                "Use --generate-hosted to retry."
            ),
            "script_sha256": egyptian_tts_model_script_sha256(),
        }
    try:
        if name == "namaa-space-default":
            narrator = NamaaSpaceNarrator(
                space_id="kareemahmedhelmy/NAMAA-Egyptian-Voice",
                timeout_seconds=1800,
            )
        elif name == "voicetut-space-ahmed":
            narrator = VoiceTutSpaceNarrator(
                speaker="Ahmed", timeout_seconds=900
            )
        elif name == "voicetut-space-yasmin":
            narrator = VoiceTutSpaceNarrator(
                speaker="Yasmin", timeout_seconds=900
            )
        else:
            raise ValueError(f"unknown hosted candidate: {name}")
        started = time.monotonic()
        narrator.synthesize(
            EGYPTIAN_TTS_MODEL_SCRIPT, main, timeout_seconds=1800
        )
        narrator.synthesize(
            EGYPTIAN_TTS_MODEL_DIFFICULT_SCRIPT,
            difficult,
            timeout_seconds=1800,
        )
        result = _generated_result(
            name, main, EGYPTIAN_TTS_MODEL_SCRIPT, spec, source="hosted_generated"
        )
        result["latency_seconds"] = round(time.monotonic() - started, 3)
        result["difficult_audio_file"] = difficult.name
        result["difficult_script"] = EGYPTIAN_TTS_MODEL_DIFFICULT_SCRIPT
        result["difficult_sha256"] = _sha256_file(difficult)
        result["cache_identity"] = narrator.cache_identity
        return result
    except Exception as exc:
        return {
            **spec,
            "status": "BLOCKED_RUNTIME",
            "reason": f"{type(exc).__name__}: {exc}"[:1000],
            "script_sha256": egyptian_tts_model_script_sha256(),
        }


def _markdown(report: dict) -> str:
    lines = [
        "# Dedicated Egyptian TTS Model Comparison",
        "",
        f"**Benchmark:** `{report['benchmark_id']}`  ",
        f"**Script SHA-256:** `{report['script_sha256']}`  ",
        "**Human listening status:** **PENDING** — no winner is selected.",
        "",
        "| Candidate | Provider / model | Voice | Duration | Status |",
        "|---|---|---|---:|---|",
    ]
    for item in report["candidates"]:
        lines.append(
            f"| {item['label']} | {item['provider']} / {item['model']} | "
            f"{item.get('voice', '')} | "
            f"{item.get('duration_seconds', '—')} | {item.get('status')} |"
        )
    lines.extend(
        [
            "",
            "## Evaluation page",
            "",
            f"`{report.get('evaluation_page', '')}`",
            "",
            "```bash",
            f"cd {Path(report.get('evaluation_page', '')).parent}",
            "python -m http.server 8768",
            "# http://127.0.0.1:8768/",
            "```",
            "",
            "Only full-script candidates are compared. Short smoke samples are",
            "kept in `diagnostics/` and are not treated as benchmark evidence.",
        ]
    )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        default=f"artifacts/audio_quality/{EGYPTIAN_TTS_MODEL_BENCHMARK_ID}",
    )
    parser.add_argument("--generate-hosted", action="store_true")
    args = parser.parse_args(argv)
    output_dir = (ROOT / args.output_dir).resolve()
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
    diagnostics = output_dir / "diagnostics"
    diagnostics.mkdir(exist_ok=True)

    report: dict = {
        "benchmark_id": EGYPTIAN_TTS_MODEL_BENCHMARK_ID,
        "script_id": EGYPTIAN_TTS_MODEL_SCRIPT_ID,
        "script": EGYPTIAN_TTS_MODEL_SCRIPT,
        "script_sha256": egyptian_tts_model_script_sha256(),
        "difficult_script_sha256": egyptian_tts_model_difficult_sha256(),
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "human_review": "PENDING — no human listening has been performed.",
        "winner": None,
        "candidates": [],
        "diagnostics": [],
    }

    # Preserve the short successful smoke samples from the first hosted probes.
    smoke_sources = {
        "namaa_short_smoke.wav": Path("/tmp/opencode/egyptian-tts-eval/namaa_test.wav"),
        "voicetut_ahmed_short_smoke.wav": Path(
            "/tmp/opencode/egyptian-tts-eval/voicetut_ahmed_test.wav"
        ),
        "namaa_cpu_chunk.wav": Path("/tmp/opencode/egyptian-tts-eval/namaa_cpu_chunk.wav"),
        "voicetut_ahmed_local_cpu.wav": Path(
            "/tmp/opencode/egyptian-tts-eval/voicetut_Ahmed_local.wav"
        ),
        "voicetut_yasmin_local_cpu.wav": Path(
            "/tmp/opencode/egyptian-tts-eval/voicetut_Yasmin_local.wav"
        ),
    }
    smoke_script = (
        "النهارده هنشرح فكرة الكسور بهدوء. "
        "دلوقتي إحنا محتاجين نفهم."
    )
    smoke_candidates = []
    for filename, source in smoke_sources.items():
        if source.is_file():
            target = diagnostics / filename
            _copy(source, target)
            report["diagnostics"].append(
                {
                    "file": target.name,
                    "sha256": _sha256_file(target),
                    "note": "Short smoke sample; not a full-script benchmark candidate.",
                }
            )
            if filename.startswith("namaa"):
                smoke_candidates.append(
                    {
                        "name": filename.replace(".wav", ""),
                        "label": "NAMAA smoke sample",
                        "provider": "huggingface_space",
                        "voice": "default_female",
                        "language": "ar-EG",
                        "strategy": "smoke_not_full_benchmark",
                        "licensing": "MIT model; public Space.",
                        "status": "generated",
                        "audio_file": target.name,
                        "script_sha256": _sha256_text(smoke_script),
                        "duration_seconds": _metrics(target, smoke_script, 0.0)["duration_seconds"],
                    }
                )
            elif filename.startswith("voicetut"):
                smoke_candidates.append(
                    {
                        "name": filename.replace(".wav", ""),
                        "label": "VoiceTut Ahmed smoke sample",
                        "provider": "huggingface_space",
                        "voice": "Ahmed",
                        "language": "arz",
                        "strategy": "smoke_not_full_benchmark",
                        "licensing": "Apache-2.0 model; public Space.",
                        "status": "generated",
                        "audio_file": target.name,
                        "script_sha256": _sha256_text(smoke_script),
                        "duration_seconds": _metrics(target, smoke_script, 0.0)["duration_seconds"],
                    }
                )

    for spec in EGYPTIAN_TTS_MODEL_CANDIDATES:
        name = spec["name"]
        if name == "edge-salma-safe-lexicon":
            report["candidates"].append(_edge_baseline(output_dir, spec))
            continue
        if name == "chatterbox-egyptian-finetune":
            report["candidates"].append(
                {
                    **spec,
                    "status": "BLOCKED_HOSTED",
                    "reason": (
                        "The public demo Space is BUILD_ERROR. Local inference "
                        "would require PyTorch + Chatterbox and a GPU; no usable "
                        "hosted endpoint was available."
                    ),
                    "script_sha256": egyptian_tts_model_script_sha256(),
                }
            )
            continue
        if name == "azure-salma":
            report["candidates"].append(
                {
                    **spec,
                    "status": "BLOCKED_CONFIGURATION",
                    "reason": (
                        "Missing AZURE_SPEECH_KEY and/or AZURE_SPEECH_REGION."
                    ),
                    "script_sha256": egyptian_tts_model_script_sha256(),
                }
            )
            continue
        report["candidates"].append(
            _hosted_candidate(
                output_dir, spec, generate_hosted=args.generate_hosted
            )
        )

    issues = validate_egyptian_tts_model_report(report)
    if issues:
        raise SystemExit("invalid Egyptian TTS model report: " + "; ".join(issues))
    report["evaluation_page"] = str(output_dir / "index.html")
    (output_dir / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (output_dir / "report.md").write_text(_markdown(report), encoding="utf-8")
    if smoke_candidates:
        write_evaluation_page(
            diagnostics,
            {
                "benchmark_id": "egyptian-tts-smoke-v1",
                "script_id": "egyptian-tts-smoke-v1",
                "script": smoke_script,
                "script_sha256": _sha256_text(smoke_script),
                "candidates": smoke_candidates,
            },
            script=smoke_script,
            script_id="egyptian-tts-smoke-v1",
            page_title="Egyptian TTS smoke samples (not a full benchmark)",
            dimensions=EGYPTIAN_TTS_MODEL_DIMENSIONS,
            storage_key="aivg-egyptian-tts-smoke-v1",
            notice=(
                "These are short smoke samples only. They are NOT the fixed "
                "full-script benchmark and must not be used to select a model."
            ),
        )
        report["smoke_evaluation_page"] = str(diagnostics / "index.html")
    report["evaluation_page"] = str(output_dir / "index.html")
    (output_dir / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    write_evaluation_page(
        output_dir,
        report,
        script=EGYPTIAN_TTS_MODEL_SCRIPT,
        script_id=EGYPTIAN_TTS_MODEL_SCRIPT_ID,
        page_title="Dedicated Egyptian TTS model evaluation",
        dimensions=EGYPTIAN_TTS_MODEL_DIMENSIONS,
        storage_key=STORAGE_KEY,
        notice=(
            "Human listening status: <strong>PENDING</strong>. Only full-script "
            "candidates are compared; short smoke samples are in "
            "<code>diagnostics/</code> and are not evidence. Use the incorrect-word "
            "field for exact errors. Serve with <code>python -m http.server 8768</code>."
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
