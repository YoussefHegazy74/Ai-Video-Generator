#!/usr/bin/env python
"""Run the visual-polish verification benchmark.

This runner has two modes:

``--verify-existing`` (default)
    Verify the two known-good 5-minute long-form MP4s and write a clearly
    labelled PRE-POLISH BASELINE report. No media is regenerated.

``--generate-samples``
    Intentionally unsupported. Short sample generation would require the
    renderer, assembly and narration code that other agents are editing
    concurrently, could collide with their artifacts, and must not invoke paid
    TTS. The runner refuses instead of producing a misleading sample.

The benchmark never overwrites an existing output directory. Use ``--strict``
to propagate objective verifier failures as a nonzero benchmark exit code.

Example:

    python scripts/run_visual_polish_benchmark.py --verify-existing \
        --label baseline-pre-polish \
        --output-dir artifacts/visual_quality/video-visual-polish-v1/baseline-pre-polish-20261121
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
VERIFIER = ROOT / "scripts" / "verify_visual_polish.py"
SCHEMA_VERSION = "1.0"

DEFAULT_EN_VIDEO = (
    ROOT
    / "artifacts"
    / "jobs"
    / "longform-en-5min-v7-20261120"
    / "final"
    / "final.mp4"
)
DEFAULT_AR_VIDEO = (
    ROOT
    / "artifacts"
    / "jobs"
    / "longform-ar-5min-v5-20261120"
    / "final"
    / "final.mp4"
)


class BenchmarkError(RuntimeError):
    """Raised for configuration or input problems."""


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def infer_expectations(video_path: Path) -> dict[str, Any]:
    """Infer width/height/fps from neighbouring assembly manifests.

    Long-form final videos live at ``artifacts/jobs/<job>/final/final.mp4`` and
    record per-chapter assembly manifests. Regular jobs keep the manifest next
    to the final video. When no manifest is available the verifier records the
    actual media values without gating them.
    """
    candidates: list[tuple[Path, str]] = []
    final_dir = video_path.parent
    candidates.append((final_dir / "assembly_manifest.json", "final assembly manifest"))
    job_dir = final_dir.parent
    long_form_manifest = _load_json(job_dir / "long_form_manifest.json")
    if long_form_manifest:
        for chapter in long_form_manifest.get("chapters") or []:
            chapter_job = chapter.get("job_id")
            if not chapter_job:
                continue
            chapter_manifest = (
                ROOT
                / "artifacts"
                / "jobs"
                / str(chapter_job)
                / "final"
                / "assembly_manifest.json"
            )
            candidates.append(
                (
                    chapter_manifest,
                    f"chapter assembly manifest ({chapter.get('chapter_id') or chapter_job})",
                )
            )
            break

    for manifest_path, source in candidates:
        data = _load_json(manifest_path)
        if not data:
            continue
        width = data.get("width")
        height = data.get("height")
        fps = data.get("fps")
        if width and height and fps:
            return {
                "width": int(width),
                "height": int(height),
                "fps": float(fps),
                "source": source,
                "manifest_path": str(manifest_path),
            }
    return {
        "width": None,
        "height": None,
        "fps": None,
        "source": "not inferred",
        "manifest_path": None,
    }


def _font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for candidate in candidates:
        path = Path(candidate)
        if path.is_file():
            try:
                return ImageFont.truetype(str(path), size=size)
            except OSError:
                break
    return ImageFont.load_default()


def combine_contact_sheets(
    case_results: list[dict[str, Any]],
    output_path: Path,
    *,
    label: str,
) -> str | None:
    sheets = []
    for case in case_results:
        path = case.get("contact_sheet_path")
        if not path:
            continue
        sheet_path = Path(path)
        if not sheet_path.is_file():
            continue
        with Image.open(sheet_path) as image:
            sheets.append((case["name"], image.convert("RGB").copy()))
    if not sheets:
        return None
    width = max(image.width for _, image in sheets)
    gap = 18
    banner = 58
    height = banner + sum(image.height for _, image in sheets) + gap * (
        len(sheets) + 1
    )
    canvas = Image.new("RGB", (width + 2 * gap, height), (241, 245, 249))
    draw = ImageDraw.Draw(canvas)
    draw.text(
        (gap, 14),
        f"PRE-POLISH VISUAL QA BASELINE — {label}",
        fill=(15, 23, 42),
        font=_font(20, bold=True),
    )
    draw.text(
        (gap, 38),
        (
            "Manual review required for 'Scene X of Y' readability; "
            "OCR was not performed."
        ),
        fill=(71, 85, 105),
        font=_font(13),
    )
    y = banner
    for name, image in sheets:
        canvas.paste(image, (gap, y))
        y += image.height + gap
    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output_path, format="PNG")
    return str(output_path)


def _prepare_output_dir(output_dir: Path) -> None:
    if output_dir.exists():
        if not output_dir.is_dir():
            raise BenchmarkError(f"output path is not a directory: {output_dir}")
        if any(output_dir.iterdir()):
            raise BenchmarkError(
                f"output directory already exists and is not empty: {output_dir}. "
                "Choose a new directory so existing artifacts are never overwritten."
            )
    output_dir.mkdir(parents=True, exist_ok=True)


def _run_verifier(
    video: Path,
    *,
    output_dir: Path,
    python: str,
    expectations: dict[str, Any],
    label: str,
    band_fraction: float,
) -> dict[str, Any]:
    command = [
        python,
        str(VERIFIER),
        str(video),
        "--output-dir",
        str(output_dir),
        "--label",
        label,
        "--band-fraction",
        str(band_fraction),
        "--expectation-note",
        expectations["source"],
    ]
    if expectations.get("width") is not None:
        command.extend(["--expected-width", str(expectations["width"])])
    if expectations.get("height") is not None:
        command.extend(["--expected-height", str(expectations["height"])])
    if expectations.get("fps") is not None:
        command.extend(["--expected-fps", str(expectations["fps"])])
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    report_path = output_dir / "report.json"
    report = _load_json(report_path) if report_path.is_file() else None
    return {
        "command": command,
        "returncode": completed.returncode,
        "stdout": completed.stdout[-8000:],
        "stderr": completed.stderr[-8000:],
        "report_path": str(report_path),
        "report": report,
    }


def _write_markdown(report: dict[str, Any], path: Path) -> None:
    lines = [
        "# Visual Polish Benchmark",
        "",
        f"- **Benchmark ID:** `{report['benchmark_id']}`",
        f"- **Label:** {report['label']}",
        f"- **Mode:** `{report['mode']}`",
        f"- **Generated:** {report['generated_at']}",
        f"- **Combined contact sheet:** `{report.get('combined_contact_sheet')}`",
        "",
        "> **PRE-POLISH BASELINE.** These MP4s were produced before the current",
        "> renderer/assembly polish work. They are measured, not regenerated.",
        "",
        "## Cases",
        "",
        "| Case | Language | Status | Resolution | FPS | Duration | Objective defects |",
        "|---|---|---|---|---:|---:|---|",
    ]
    for case in report["cases"]:
        probe = (case.get("verifier_report") or {}).get("videos", [{}])[0].get(
            "probe", {}
        )
        defects = ", ".join(case.get("objective_failures") or []) or "none"
        lines.append(
            "| {name} | {language} | {status} | {width}x{height} | {fps} | "
            "{duration} s | {defects} |".format(
                name=case["name"],
                language=case["language"],
                status=case["status"].upper(),
                width=probe.get("width", "—"),
                height=probe.get("height", "—"),
                fps=probe.get("fps", "—"),
                duration=probe.get("duration_seconds", "—"),
                defects=defects,
            )
        )

    lines.extend(["", "## Case details", ""])
    for case in report["cases"]:
        lines.extend(
            [
                f"### {case['name']}",
                "",
                f"- **Input:** `{case['input_path']}`",
                f"- **SHA-256:** `{case['sha256']}`",
                f"- **Expected:** {case['expectations'].get('width')}x"
                f"{case['expectations'].get('height')} @ "
                f"{case['expectations'].get('fps')} fps "
                f"({case['expectations'].get('source')})",
                f"- **Verifier exit code:** {case.get('verifier_exit_code')}",
                f"- **Verifier report:** `{case.get('verifier_report_path')}`",
                f"- **Contact sheet:** `{case.get('contact_sheet_path')}`",
                f"- **Objective failures:** "
                f"{', '.join(case.get('objective_failures') or []) or 'none'}",
                f"- **Warnings:** "
                f"{', '.join(case.get('warnings') or []) or 'none'}",
                "",
            ]
        )
        if case.get("error"):
            lines.append(f"**Error:** {case['error']}")
            lines.append("")

    lines.extend(
        [
            "## Limitations",
            "",
        ]
    )
    for limitation in report.get("limitations") or []:
        lines.append(f"- {limitation}")
    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            "- Report text in the bottom band is not OCR-verified. Human review of",
            "  the contact sheet and bottom-band crops is required.",
            "- A/V duration delta is reported; it only warns, because stream",
            "  duration differences are not by themselves a polish defect.",
            "- No sample videos were generated: renderer, assembly and narration",
            "  were under concurrent edit, and no paid TTS was permitted.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Visual-polish baseline benchmark for long-form MP4s."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--verify-existing",
        action="store_true",
        help="Verify existing MP4s and write a baseline report (default).",
    )
    mode.add_argument(
        "--generate-samples",
        action="store_true",
        help="Refused: sample generation is unsafe while production code is edited.",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help=(
            "New output directory. Defaults to "
            "artifacts/visual_quality/video-visual-polish-v1/baseline-<timestamp>."
        ),
    )
    parser.add_argument("--label", default="baseline-pre-polish")
    parser.add_argument("--en-video", default=str(DEFAULT_EN_VIDEO))
    parser.add_argument("--ar-video", default=str(DEFAULT_AR_VIDEO))
    parser.add_argument(
        "--band-fraction",
        type=float,
        default=0.18,
        help="Bottom search-band fraction passed to the verifier (default: 0.18).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Return 1 when the verifier reports objective defects.",
    )
    parser.add_argument(
        "--python",
        default=sys.executable,
        help="Python interpreter used to run the verifier (default: current).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.generate_samples:
        message = (
            "Sample generation is intentionally refused. Renderer, assembly and "
            "narration are being edited concurrently, sample jobs would write "
            "outside the visual-QA artifact directory, and paid TTS must not be "
            "invoked. Use --verify-existing."
        )
        print(json.dumps({"status": "refused", "reason": message}, indent=2))
        return 2

    cases = [
        {
            "name": "longform-en-5min-v7",
            "language": "en",
            "video": Path(args.en_video).expanduser().resolve(),
        },
        {
            "name": "longform-ar-5min-v5",
            "language": "ar-EG",
            "video": Path(args.ar_video).expanduser().resolve(),
        },
    ]
    missing = [str(case["video"]) for case in cases if not case["video"].is_file()]
    if missing:
        print(
            json.dumps(
                {"status": "error", "error": "missing input videos", "files": missing},
                indent=2,
            ),
            file=sys.stderr,
        )
        return 2

    if args.output_dir:
        output_dir = Path(args.output_dir).expanduser().resolve()
    else:
        stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
        output_dir = (
            ROOT
            / "artifacts"
            / "visual_quality"
            / "video-visual-polish-v1"
            / f"{args.label}-{stamp}"
        )
    try:
        _prepare_output_dir(output_dir)
    except BenchmarkError as exc:
        print(
            json.dumps({"status": "error", "error": str(exc)}, indent=2),
            file=sys.stderr,
        )
        return 2

    started = time.time()
    results: list[dict[str, Any]] = []
    for case in cases:
        video = case["video"]
        case_dir = output_dir / "verifier" / case["name"]
        expectations = infer_expectations(video)
        run = _run_verifier(
            video,
            output_dir=case_dir,
            python=args.python,
            expectations=expectations,
            label=args.label,
            band_fraction=args.band_fraction,
        )
        report = run["report"]
        first_video = (report or {}).get("videos", [{}])[0]
        objective = (report or {}).get("objective_failures", [])
        warnings = (report or {}).get("warnings", [])
        verifier_error = None
        if report is None:
            verifier_error = (
                run["stderr"].strip()
                or run["stdout"].strip()
                or "verifier did not write report.json"
            )
        status = "error" if verifier_error else (
            "defects_detected" if objective else "clean"
        )
        results.append(
            {
                "name": case["name"],
                "language": case["language"],
                "input_path": str(video),
                "size_bytes": video.stat().st_size,
                "sha256": _file_sha256(video),
                "expectations": expectations,
                "verifier_exit_code": run["returncode"],
                "verifier_report_path": run["report_path"],
                "verifier_report": report,
                "verifier_command": run["command"],
                "verifier_stderr": run["stderr"],
                "status": status,
                "objective_failures": [
                    item.get("code") for item in objective if item.get("code")
                ],
                "warnings": [item.get("code") for item in warnings if item.get("code")],
                "contact_sheet_path": first_video.get("contact_sheet_path"),
                "error": verifier_error,
            }
        )

    combined_sheet = output_dir / "baseline_contact_sheet.png"
    combined_path = combine_contact_sheets(
        results,
        combined_sheet,
        label=args.label,
    )
    defect_counts: dict[str, int] = {}
    for case in results:
        for code in case["objective_failures"]:
            defect_counts[code] = defect_counts.get(code, 0) + 1

    report = {
        "schema_version": SCHEMA_VERSION,
        "tool": "run_visual_polish_benchmark",
        "tool_version": "1.0.0",
        "benchmark_id": (
            f"video-visual-polish-v1-{args.label}-"
            f"{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}"
        ),
        "label": args.label,
        "mode": "verify-existing",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "elapsed_seconds": round(time.time() - started, 3),
        "note": (
            "PRE-POLISH BASELINE. Existing MP4 artifacts were measured as-is; "
            "no video, audio or narration was regenerated."
        ),
        "output_dir": str(output_dir),
        "combined_contact_sheet": combined_path,
        "cases": results,
        "totals": {
            "cases": len(results),
            "with_defects": sum(
                1 for case in results if case["objective_failures"]
            ),
            "clean": sum(1 for case in results if not case["objective_failures"]),
            "errors": sum(1 for case in results if case["status"] == "error"),
            "defect_type_counts": defect_counts,
        },
        "human_review": {
            "scene_counter_text": (
                "PENDING — 'Scene X of Y' is not OCR-checked. Review the "
                "combined contact sheet and per-frame bottom-band images."
            ),
            "narration": "PENDING — out of scope for visual QA.",
        },
        "limitations": [
            "Bottom-band text is not OCR-verified.",
            "Automated pixel heuristics cannot prove visual quality.",
            "No sample videos were generated during concurrent production edits.",
            (
                "Historical long-form baselines are 640x360 @ 12 fps, below the "
                "current config target of 1280x720 @ 24 fps; resolution and fps "
                "were gated against each video's chapter assembly manifest."
            ),
            (
                "At 360p the assembly footer overlay measures about 15% of frame "
                "height because the overlay enforces a 54 px minimum bar height."
            ),
        ],
    }
    (output_dir / "benchmark.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    _write_markdown(report, output_dir / "benchmark.md")
    print(
        json.dumps(
            {
                "status": (
                    "error"
                    if report["totals"]["errors"]
                    else "defects_detected"
                    if report["totals"]["with_defects"]
                    else "clean"
                ),
                "output_dir": str(output_dir),
                "benchmark_json": str(output_dir / "benchmark.json"),
                "benchmark_markdown": str(output_dir / "benchmark.md"),
                "combined_contact_sheet": combined_path,
                "totals": report["totals"],
                "cases": [
                    {
                        "name": case["name"],
                        "status": case["status"],
                        "objective_failures": case["objective_failures"],
                        "verifier_exit_code": case["verifier_exit_code"],
                    }
                    for case in results
                ],
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    if report["totals"]["errors"]:
        return 2
    if args.strict and report["totals"]["with_defects"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
