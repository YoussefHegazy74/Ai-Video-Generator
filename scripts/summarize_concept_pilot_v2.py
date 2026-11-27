#!/usr/bin/env python
"""Summarize the v2 pilot metrics for the human-review report."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts/concept_visual_diversity_pilot_v2"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    v2 = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
    audio = json.loads(
        (OUT / "audio_approved_manifest.json").read_text(encoding="utf-8")
    )
    v1_path = ROOT / "artifacts/concept_visual_diversity_pilot/manifest.json"
    v1 = json.loads(v1_path.read_text(encoding="utf-8")) if v1_path.is_file() else {}
    summary: dict = {"languages": {}, "preserved": {}}
    for language in ("en", "ar-EG"):
        pilot = v2["pilots"][language]
        pacing = json.loads(
            (OUT / language / "pacing_report.json").read_text(encoding="utf-8")
        )
        diversity = json.loads(
            (OUT / language / "visual_diversity.json").read_text(encoding="utf-8")
        )
        quality = json.loads(
            (OUT / language / "professional_quality.json").read_text(encoding="utf-8")
        )
        coverage_path = OUT / language / "coverage.json"
        coverage = (
            json.loads(coverage_path.read_text(encoding="utf-8"))
            if coverage_path.is_file()
            else None
        )
        v1_events = v1.get("pilots", {}).get(language, {}).get("events", [])
        v1_avg = (
            sum(event["end_seconds"] - event["start_seconds"] for event in v1_events)
            / len(v1_events)
            if v1_events
            else None
        )
        v1_words = (
            sum(len(event["sentence"].split()) for event in v1_events)
            / len(v1_events)
            if v1_events
            else None
        )
        speech = sum(
            concept["speech_seconds"]
            for concept in audio["languages"][language]["concepts"]
        )
        beats = sum(
            len(concept["sentences"])
            for concept in audio["languages"][language]["concepts"]
        )
        words = sum(
            len(event["narration"].split()) for event in pilot["events"]
        )
        summary["languages"][language] = {
            "duration_seconds": pilot["duration_seconds"],
            "video_path": pilot.get("video_path"),
            "video_sha256": pilot.get("video_sha256"),
            "video_probe": pilot.get("video_probe"),
            "concepts": pilot["concept_count"],
            "beats": beats,
            "words": words,
            "average_words_per_concept": round(words / max(1, pilot["concept_count"]), 1),
            "speech_seconds": round(speech, 2),
            "average_beat_seconds": round(speech / max(1, beats), 2),
            "v1_average_event_seconds": round(v1_avg, 2) if v1_avg else None,
            "v1_average_words_per_concept": round(v1_words, 1) if v1_words else None,
            "pacing": pacing["summary"],
            "pacing_passed": pacing["passed"],
            "diversity": diversity["summary"],
            "diversity_passed": diversity["passed"],
            "quality": quality["summary"],
            "quality_passed": quality["passed"],
            "coverage": coverage,
        }
    for name, path in {
        "english_professional_v3": ROOT
        / "artifacts/final_videos/machine-learning-english-professional-v3/final.mp4",
        "arabic_professional_v3": ROOT
        / "artifacts/final_videos/machine-learning-arabic-professional-v3/final.mp4",
        "v1_english_pilot": ROOT
        / "artifacts/concept_visual_diversity_pilot/en/pilot.mp4",
        "v1_arabic_pilot": ROOT
        / "artifacts/concept_visual_diversity_pilot/ar-EG/pilot.mp4",
    }.items():
        summary["preserved"][name] = {
            "path": str(path.relative_to(ROOT)),
            "sha256": _sha256(path) if path.is_file() else None,
        }
    (OUT / "metrics_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
