#!/usr/bin/env python
"""Build the Phase 6 bilingual integration bundle (no render).

Loads the English and Arabic plans, audio masters, manifests, and visual specs,
validates the shared continuity contract, runs both languages' visual QA gates,
and writes one bilingual bundle.  It does not rebuild audio, call TTS, or render.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "src"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from ai_video_generator.video.bilingual_continuity import (  # noqa: E402
    PHASE4,
    PHASE5,
    build_bundle_manifest,
    load_bundle,
    validate_bundle,
)
from ai_video_generator.video.generation_contract import SceneSpec  # noqa: E402
from ai_video_generator.video.professional_quality import (  # noqa: E402
    evaluate_professional_scenes,
)
from ai_video_generator.video.semantic_visual_audit import (  # noqa: E402
    evaluate_semantic_visuals,
)
from ai_video_generator.video.visual_diversity import evaluate_visual_diversity  # noqa: E402
from ai_video_generator.video.visual_pacing import evaluate_visual_pacing  # noqa: E402


def _qa(cut) -> dict:
    scene = SceneSpec(**cut.scene)
    professional = evaluate_professional_scenes([scene])
    pacing = evaluate_visual_pacing([scene])
    diversity = evaluate_visual_diversity([scene])
    semantic = evaluate_semantic_visuals([scene])
    return {
        "professional": {
            "passed": professional.passed,
            "warnings": list(professional.warnings),
            "errors": list(professional.errors),
            "summary": professional.to_dict().get("summary", {}),
        },
        "pacing": {
            "passed": pacing.passed,
            "warnings": list(pacing.warnings),
            "errors": list(pacing.errors),
            "summary": pacing.to_dict().get("summary", {}),
        },
        "diversity": {
            "passed": diversity.passed,
            "warnings": list(diversity.warnings),
            "errors": list(diversity.errors),
        },
        "semantic": {
            "passed": semantic.passed,
            "warnings": list(semantic.warnings),
            "errors": list(semantic.errors),
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "artifacts/production_final_v6/phase6/bundle",
    )
    args = parser.parse_args(argv)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)

    bundle = load_bundle()
    payload = build_bundle_manifest(bundle)
    captions_path = (
        ROOT
        / "artifacts/production_final_v6/phase6/captions/captions_manifest.json"
    )
    payload["captions"] = (
        json.loads(captions_path.read_text(encoding="utf-8"))
        if captions_path.is_file()
        else {}
    )
    if payload["captions"] and payload["captions"].get("status") != "PASS":
        payload["validation"]["errors"].append("caption validation failed")
    payload["qa"] = {language: _qa(cut) for language, cut in bundle.cuts.items()}
    payload["source_roots"] = {
        "arabic": str(PHASE4.relative_to(ROOT)),
        "english": str(PHASE5.relative_to(ROOT)),
    }

    json_path = output / "bilingual_bundle.json"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# Phase 6 Bilingual Integration Bundle",
        "",
        "- Schema: `6.0-bilingual-integration`",
        "- Readiness: **conditional_pass** (no render)",
        "",
        "## Languages",
        "",
        "| Language | Sentences | Beats | Runs | Duration | RMS | ASR strong |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for language, detail in payload["languages_detail"].items():
        lines.append(
            f"| {language} | {detail['sentence_count']} | {detail['beat_count']} | "
            f"{detail['runs']} | {detail['audio']['duration']:.3f}s | "
            f"{detail['audio']['rms_dbfs']} dBFS | "
            f"{detail['coverage']['strong']}/{detail['coverage']['total']} |"
        )
    lines.extend(
        [
            "",
            "## Shared section contract",
            "",
            "| Section | Beats |",
            "| --- | --- |",
        ]
    )
    for section_record in payload["languages"]["en"]["sections"]:
        lines.append(
            f"| {section_record['section']} | "
            f"{', '.join(section_record['beats'])} |"
        )
    lines.extend(
        [
            "",
            "## Visual QA",
            "",
            "| Language | Professional | Pacing | Diversity | Semantic |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    for language, qa in payload["qa"].items():
        lines.append(
            f"| {language} | {qa['professional']['passed']} | "
            f"{qa['pacing']['passed']} | {qa['diversity']['passed']} | "
            f"{qa['semantic']['passed']} |"
        )
    lines.extend(["", "## Renderer text fit", ""])
    lines.append("| Language | Scene records | Midpoint samples | Per-action checks | Result |")
    lines.append("| --- | ---: | ---: | ---: | --- |")
    for language, detail in payload["languages_detail"].items():
        audit = detail["text_fit"]
        lines.append(
            f"| {language} | {audit['scene_records']} | "
            f"{audit.get('midpoint_samples', 0)} | "
            f"{audit['per_action_checked']} | "
            f"{'pass' if audit['passed'] else 'fail'} |"
        )
    if payload.get("captions"):
        lines.extend(
            [
                "",
                "## Captions",
                "",
                "| Language | Cues | Last end | Tail | Result |",
                "| --- | ---: | ---: | ---: | --- |",
            ]
        )
        for language, caption in payload["captions"]["languages"].items():
            lines.append(
                f"| {language} | {caption['cues']} | "
                f"{caption['last_end_seconds']}s | {caption['tail_seconds']}s | "
                f"{caption['validation']} |"
            )
    lines.extend(["", "## Validation", ""])
    if payload["validation"]["errors"]:
        lines.extend(f"- ERROR: {item}" for item in payload["validation"]["errors"])
    else:
        lines.append("- Core bilingual continuity contract: **passed**.")
    lines.extend(["", "## Blockers", ""])
    lines.extend(f"- {item}" for item in payload["blockers"])
    lines.append("")
    (output / "bilingual_bundle.md").write_text("\n".join(lines), encoding="utf-8")

    print(
        json.dumps(
            {
                "languages": list(payload["languages"]),
                "errors": payload["validation"]["errors"],
                "blockers": len(payload["blockers"]),
                "json": str(json_path.relative_to(ROOT)),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if not payload["validation"]["errors"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
