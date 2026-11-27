#!/usr/bin/env python
"""Build Phase 6 bilingual SRT/VTT captions from absolute master timings.

The Phase 4/5 manifests already carry ``master_start_seconds`` and
``master_end_seconds`` per sentence.  Using those absolute values is required:
summing sentence durations drops every pause and would end the English track
about 43 s early.  This script does not synthesize audio or render video.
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

from ai_video_generator.video.captions import (  # noqa: E402
    build_caption_cues,
    to_srt,
    to_vtt,
    validate_cues,
)

LANGUAGES = {
    "en": (
        "english",
        ROOT / "artifacts/production_final_v6/phase5/english/english_phase5_manifest.json",
    ),
    "ar-EG": (
        "arabic",
        ROOT / "artifacts/production_final_v6/phase4/arabic/arabic_phase4_manifest.json",
    ),
}
OUTPUT = ROOT / "artifacts/production_final_v6/phase6/captions"


def _concepts(manifest: dict) -> list[dict]:
    return [
        {"beat_id": beat["beat_id"], "sentences": beat.get("sentences") or []}
        for beat in manifest.get("beats") or []
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args(argv)
    output: Path = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)

    summary: dict = {
        "schema_version": "6.0-bilingual-captions",
        "timing": "absolute master_start_seconds / master_end_seconds",
        "languages": {},
    }
    failures: list[str] = []
    for language, (name, manifest_path) in LANGUAGES.items():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        duration = float(manifest["master"]["duration_seconds"])
        cues = build_caption_cues(
            _concepts(manifest),
            language=language,
            max_chars_per_line=38 if language.startswith("ar") else 47,
        )
        errors = validate_cues(cues, duration=duration)
        failures.extend(f"{language}: {error}" for error in errors)
        srt_path = output / f"{name}.srt"
        vtt_path = output / f"{name}.vtt"
        srt_path.write_text(to_srt(cues), encoding="utf-8")
        vtt_path.write_text(to_vtt(cues), encoding="utf-8")
        summary["languages"][language] = {
            "manifest": str(manifest_path.relative_to(ROOT)),
            "master_seconds": round(duration, 3),
            "cues": len(cues),
            "first_start_seconds": cues[0].start if cues else None,
            "last_end_seconds": cues[-1].end if cues else None,
            "tail_seconds": round(duration - cues[-1].end, 3) if cues else None,
            "max_line_chars": max(
                (len(line) for cue in cues for line in cue.text.splitlines()),
                default=0,
            ),
            "max_lines": max(
                (len(cue.text.splitlines()) for cue in cues), default=0
            ),
            "validation": "PASS" if not errors else "FAIL",
            "errors": errors,
            "srt": str(srt_path.relative_to(ROOT)),
            "vtt": str(vtt_path.relative_to(ROOT)),
        }
    summary["status"] = "PASS" if not failures else "FAIL"
    summary["errors"] = failures
    (output / "captions_manifest.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
