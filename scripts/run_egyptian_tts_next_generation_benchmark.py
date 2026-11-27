#!/usr/bin/env python
"""Assemble the next-generation Egyptian TTS comparison.

Audio generation is intentionally separate because KemeTone runs in a small
CPU environment while Edge/NAMAA use different runtimes. This script copies the
already-generated WAVs, measures them, and writes the human review page.
"""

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

from ai_video_generator.services.audio_evaluation import write_evaluation_page
from run_audio_quality_benchmark import _metrics

BENCHMARK_ID = "egyptian-tts-next-generation-v1"
CORE_SCRIPT = """\
النَّهَارْدَه هَنشْرَح فِكْرَة الكُسُور بِهُدُوء.
دِلْوَقْتِي إِحْنَا مِحْتَاجِين نِفْهَم إِنَّ الكَسْر جُزْء مِن كُلّ،
وَإِنَّ الكُلّ لَازِم يِتْقَسِم لِأَجْزَاء مُتَسَاوْيَة.
عَشَان كِدَه بِنِسْتَخْدِم البَسْط وَالمَقَام.
تَعَالَى نِجَرِّب مِثَال: عَنْدِنَا تِلَاتَة أَرْبَاع.
إِزَّاي نِتْأَكَّد؟ بِنِقَارِن الكَسْر بِالعَدَد العَشْرِي.
فِي الذَّكَاء الاِصْطِنَاعِي، الشَّبَكَة العَصَبِيَّة بِتِتْعَلَّم مِن البَيَانَات،
وَبِنِسْتَخْدِم الطَّرِيقَة عَشَان النَّتِيجَة تِبْقَى وَاضْحَة."""
MIXED_DIAGNOSTIC = (
    "النهارده هنشرح فكرة الكسور بهدوء. في الذكاء الاصطناعي، "
    "الـ Neural Network بتتعلم من البيانات، والـ API بترجع JSON. "
    "عندنا 3/4 = 0.75."
)
SOURCE = Path("/tmp/opencode/next-gen")
DIMENSIONS = (
    ("dialect", "Egyptian dialect authenticity"),
    ("pronunciation", "Word-level pronunciation accuracy"),
    ("consonants", "Consonant clarity (ج، ق، ث، ذ، ظ، ع، ح)"),
    ("connected", "Connected-speech clarity"),
    ("english", "English technical terms and acronyms"),
    ("naturalness", "Naturalness and warmth"),
    ("expression", "Emotional/teaching expression"),
    ("pace", "Speaking pace for teaching"),
    ("consistency", "Long-form consistency"),
    ("overall", "Overall teaching suitability"),
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _copy(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def _generated(
    name: str,
    label: str,
    provider: str,
    model: str,
    voice: str,
    licensing: str,
    source: Path,
    output_dir: Path,
    *,
    space: str = "",
    generation_seconds: float | None = None,
    notes: str = "",
) -> dict:
    target = output_dir / f"{name}.wav"
    _copy(source, target)
    metrics = _metrics(target, CORE_SCRIPT, 0.0)
    result = {
        "name": name,
        "label": label,
        "provider": provider,
        "model": model,
        "space": space,
        "voice": voice,
        "language": "ar-EG",
        "strategy": "core_same_script",
        "licensing": licensing,
        "notes": notes,
        "status": "generated",
        "audio_file": target.name,
        "duration_seconds": metrics["duration_seconds"],
        "sample_rate": metrics["sample_rate"],
        "channels": metrics["channels"],
        "rms_dbfs": metrics["rms_dbfs"],
        "peak_dbfs": metrics["peak_dbfs"],
        "clipping_ratio": metrics["clipping_ratio"],
        "silence_ratio": metrics["silence_ratio"],
        "max_pause_seconds": metrics["max_pause_seconds"],
        "sha256": _sha(target),
        "script_sha256": hashlib.sha256(CORE_SCRIPT.encode()).hexdigest(),
        "generation_seconds": generation_seconds,
    }
    if generation_seconds:
        result["rtf"] = round(generation_seconds / metrics["duration_seconds"], 3)
    return result


def _blocked(
    name: str,
    label: str,
    provider: str,
    model: str,
    voice: str,
    licensing: str,
    reason: str,
    *,
    space: str = "",
    notes: str = "",
) -> dict:
    return {
        "name": name,
        "label": label,
        "provider": provider,
        "model": model,
        "space": space,
        "voice": voice,
        "language": "ar-EG",
        "strategy": "not_evaluated",
        "licensing": licensing,
        "notes": notes,
        "status": "BLOCKED",
        "reason": reason,
        "script_sha256": hashlib.sha256(CORE_SCRIPT.encode()).hexdigest(),
    }


def _markdown(report: dict) -> str:
    lines = [
        "# Egyptian TTS Next-Generation Comparison",
        "",
        f"**Benchmark:** `{report['benchmark_id']}`  ",
        f"**Core script SHA-256:** `{report['script_sha256']}`  ",
        "**Human listening status:** **PENDING**.",
        "",
        "| Candidate | Provider / model | Voice | Duration | RTF | Status |",
        "|---|---|---|---:|---:|---|",
    ]
    for item in report["candidates"]:
        lines.append(
            f"| {item['label']} | {item['provider']} / {item['model']} | "
            f"{item.get('voice', '')} | {item.get('duration_seconds', '—')} | "
            f"{item.get('rtf', '—')} | {item['status']} |"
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
            "python -m http.server 8769",
            "# http://127.0.0.1:8769/",
            "```",
            "",
            "KemeTone uses the diacritized core script. The mixed-script sample",
            "is a diagnostic only; KemeTone does not support Latin/digits.",
        ]
    )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        default=f"artifacts/audio_quality/{BENCHMARK_ID}",
    )
    args = parser.parse_args(argv)
    output_dir = (ROOT / args.output_dir).resolve()
    if output_dir.exists() and any(output_dir.iterdir()):
        print(json.dumps({"status": "error", "error": "output directory exists", "path": str(output_dir)}))
        return 2
    output_dir.mkdir(parents=True, exist_ok=True)

    candidates = [
        _generated(
            "edge-salma-core",
            "Edge Salma — core script",
            "edge-tts",
            "Microsoft Edge ar-EG-SalmaNeural",
            "ar-EG-SalmaNeural",
            "Experimental; no documented commercial grant.",
            SOURCE / "edge_core.wav",
            output_dir,
            generation_seconds=13.6,
            notes="Current baseline; diacritized core script.",
        ),
        _generated(
            "namaa-core",
            "NAMAA — core script",
            "huggingface_space",
            "NAMAA-Space/NAMAA-Egyptian-TTS",
            "default_female",
            "MIT model; public Space used for evaluation.",
            SOURCE / "namaa_core.wav",
            output_dir,
            space="kareemahmedhelmy/NAMAA-Egyptian-Voice",
            generation_seconds=207.2,
            notes="CPU duplicate of the NAMAA Space; GPU Space quota errors.",
        ),
        _generated(
            "kemetone-core",
            "KemeTone — core script",
            "local_cpu",
            "Rabe3/kemetone",
            "kemetone_female",
            "Apache-2.0.",
            SOURCE / "kemetone_core.wav",
            output_dir,
            generation_seconds=13.54,
            notes=(
                "82M Kokoro/StyleTTS2 Egyptian fine-tune; diacritized input; "
                "CPU RTF measured locally."
            ),
        ),
        _blocked(
            "voicetut-ahmed",
            "VoiceTut — Ahmed",
            "huggingface_space",
            "mohammedaly22/VoiceTut-TTS",
            "Ahmed",
            "Apache-2.0.",
            "Full-script hosted Space returned error/data:null; local CPU RTF ~88-97, too slow for a complete run. Smoke sample only.",
        ),
        _blocked(
            "sm-tts-sherine",
            "SM-TTS-V1 — sherine",
            "official_api",
            "SM-AI-MODELS / SM-TTS-V1",
            "sherine",
            "Terms/pricing not published in accessible docs.",
            "No public API documentation, endpoint, or credentials were available. Do not assume provider claims equal verified audio.",
        ),
        _blocked(
            "hag-shalaby",
            "Hag Shalaby 0.2B",
            "local_f5_tts",
            "nomeda-lab/hag-shalaby-tts-0.2B-v0.1",
            "reference-conditioned",
            "Apache-2.0.",
            "No hosted endpoint found. Local F5-TTS evaluation requires another large checkpoint and reference audio; not run in this resource-limited pass.",
        ),
        _blocked(
            "egtts",
            "EGTTS V0.1",
            "local_xtts",
            "OmarSamir/EGTTS-V0.1",
            "reference-conditioned",
            "Coqui Public Model License; commercial terms need review.",
            "Hosted Space returned error/data:null. Local XTTS-v2 requires another large checkpoint and reference audio; not run.",
        ),
        _blocked(
            "qwen3-egyptian",
            "Egyptian Qwen3-TTS 1.7B",
            "local_qwen3_tts",
            "itshamdi404/Egy_Arabic_Qwen3-TTS-12Hz-1.7B-Base",
            "egyptian_speaker",
            "Apache-2.0.",
            "No hosted endpoint. 1.7B BF16 model would exceed the practical 4 GB GPU budget; not loaded.",
        ),
        _blocked(
            "chatterbox-egyptian",
            "Egyptian Chatterbox fine-tune",
            "huggingface_space",
            "AliAbdallah/egyptian-arabic-tts-chatterbox",
            "single speaker",
            "Apache-2.0.",
            "Public demo Space is BUILD_ERROR; no usable hosted endpoint.",
        ),
    ]
    report = {
        "benchmark_id": BENCHMARK_ID,
        "script": CORE_SCRIPT,
        "script_sha256": hashlib.sha256(CORE_SCRIPT.encode()).hexdigest(),
        "mixed_diagnostic_script": MIXED_DIAGNOSTIC,
        "mixed_diagnostic_sha256": hashlib.sha256(MIXED_DIAGNOSTIC.encode()).hexdigest(),
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "human_review": "PENDING — no human listening has been performed.",
        "winner": None,
        "candidates": candidates,
        "diagnostics": [],
    }

    diagnostics = output_dir / "diagnostics"
    diagnostics.mkdir(exist_ok=True)
    mixed = SOURCE / "kemetone_mixed.wav"
    if mixed.is_file():
        target = diagnostics / "kemetone-mixed-diagnostic.wav"
        _copy(mixed, target)
        report["diagnostics"].append(
            {
                "file": target.name,
                "sha256": _sha(target),
                "duration_seconds": _metrics(target, MIXED_DIAGNOSTIC, 0.0)["duration_seconds"],
                "note": "KemeTone mixed-script diagnostic; Latin/digits are outside its documented input support.",
            }
        )
    voicetut = (
        ROOT
        / "artifacts/audio_quality/egyptian-tts-model-eval-v1/diagnostics/voicetut_ahmed_short_smoke.wav"
    )
    if voicetut.is_file():
        target = diagnostics / "voicetut-ahmed-smoke.wav"
        _copy(voicetut, target)
        report["diagnostics"].append(
            {
                "file": target.name,
                "sha256": _sha(target),
                "note": "VoiceTut short smoke; not a full-script candidate.",
            }
        )

    report["evaluation_page"] = str(output_dir / "index.html")
    (output_dir / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (output_dir / "report.md").write_text(_markdown(report), encoding="utf-8")
    write_evaluation_page(
        output_dir,
        report,
        script=CORE_SCRIPT,
        script_id=BENCHMARK_ID,
        page_title="Egyptian TTS next-generation evaluation",
        dimensions=DIMENSIONS,
        storage_key="aivg-egyptian-tts-next-generation-v1",
        notice=(
            "Human listening status: <strong>PENDING</strong>. Only the three "
            "full core-script candidates are directly comparable. Blocked cards "
            "explain what could not be generated. Report exact incorrect words "
            "in the field on each card. Serve with "
            "<code>python -m http.server 8769</code>."
        ),
    )
    print(
        json.dumps(
            {
                "status": "ready_for_human_review",
                "output_dir": str(output_dir),
                "page": report["evaluation_page"],
                "candidates": [
                    (item["name"], item["status"], item.get("duration_seconds"))
                    for item in candidates
                ],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
