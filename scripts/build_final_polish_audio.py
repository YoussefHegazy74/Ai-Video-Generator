#!/usr/bin/env python
"""Build final-polish narration by shortening only long internal pauses.

The V2 pilot's sentence clips contain the approved words and natural pauses.
Some TTS/prosody pauses inside a sentence are 0.5-0.85 s long, which reads as a
narration dropout while the visual continues. This script caps only internal
pauses longer than 0.45 s at 0.32 s. Sentence gaps and completed-diagram holds
are untouched. Removed time is added to the concept hold so the approved total
event duration and pacing are preserved.

Outputs are new and live under ``artifacts/final_polish``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "src"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from ai_video_generator.integrations.narration_synthesizer import (  # noqa: E402
    _write_pcm_wav,
)
from ai_video_generator.video.audio_continuity import (  # noqa: E402
    compress_internal_silences,
    decode_audio,
)

SOURCE = ROOT / "artifacts/concept_visual_diversity_pilot_v2"
OUTPUT = ROOT / "artifacts/final_polish"
SENTENCE_GAP_SECONDS = 0.28
BASE_HOLD_SECONDS = 3.0
MAX_INTERNAL_SILENCE_SECONDS = 0.32
MIN_COMPRESS_SECONDS = 0.42
THRESHOLD_DBFS = -42.0


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _concat(paths: list[Path], destination: Path, *, gaps: list[float], hold: float) -> dict:
    import wave

    with wave.open(str(paths[0]), "rb") as handle:
        params = handle.getparams()
    with wave.open(str(destination), "wb") as out:
        out.setparams(params)
        for index, path in enumerate(paths):
            with wave.open(str(path), "rb") as handle:
                out.writeframes(handle.readframes(handle.getnframes()))
            if index < len(gaps):
                out.writeframes(b"\x00\x00" * int(params.framerate * gaps[index]))
        if hold > 0:
            out.writeframes(b"\x00\x00" * int(params.framerate * hold))
    with wave.open(str(destination), "rb") as handle:
        duration = handle.getnframes() / handle.getframerate()
    return {
        "path": str(destination.relative_to(ROOT)),
        "sha256": _sha256(destination),
        "duration_seconds": round(duration, 4),
        "sample_rate": params.framerate,
    }


def _build_language(language: str, source_manifest: dict, output: Path) -> dict:
    source = source_manifest["languages"][language]
    language_dir = output / "audio_approved" / language
    language_dir.mkdir(parents=True, exist_ok=True)
    concepts = []
    diagnostics = []
    for concept in source["concepts"]:
        polished_sentences = []
        paths = []
        removed_total = 0.0
        for index, sentence in enumerate(concept["sentences"], start=1):
            source_path = ROOT / sentence["clip_path"]
            samples = decode_audio(source_path)
            result = compress_internal_silences(
                samples,
                24000,
                max_silence_seconds=MAX_INTERNAL_SILENCE_SECONDS,
                threshold_dbfs=THRESHOLD_DBFS,
                min_silence_seconds=MIN_COMPRESS_SECONDS,
            )
            destination = language_dir / f"{concept['concept_id']}_s{index}.wav"
            _write_pcm_wav(destination, [result.samples], 24000)
            removed_total += result.removed_seconds
            polished_sentences.append(
                {
                    **sentence,
                    "source_clip_path": sentence["clip_path"],
                    "source_clip_sha256": sentence["clip_sha256"],
                    "source_duration_seconds": sentence["duration_seconds"],
                    "clip_path": str(destination.relative_to(ROOT)),
                    "clip_sha256": _sha256(destination),
                    "duration_seconds": round(result.final_duration, 4),
                    "removed_silence_seconds": round(result.removed_seconds, 4),
                    "compression_edits": [
                        {
                            "start": edit.start,
                            "end": edit.end,
                            "original_duration": edit.original_duration,
                            "kept_duration": edit.kept_duration,
                            "removed_duration": edit.removed_duration,
                        }
                        for edit in result.edits
                    ],
                }
            )
            paths.append(destination)
            for edit in result.edits:
                diagnostics.append(
                    {
                        "language": language,
                        "concept_id": concept["concept_id"],
                        "sentence_index": index,
                        "source_clip": sentence["clip_path"],
                        "source_pause_start": edit.start,
                        "source_pause_end": edit.end,
                        "original_duration": edit.original_duration,
                        "kept_duration": edit.kept_duration,
                        "removed_duration": edit.removed_duration,
                    }
                )
        hold_seconds = BASE_HOLD_SECONDS + removed_total
        concept_audio = language_dir / f"{concept['concept_id']}.wav"
        concatenated = _concat(
            paths,
            concept_audio,
            gaps=[SENTENCE_GAP_SECONDS] * (len(paths) - 1),
            hold=hold_seconds,
        )
        speech_seconds = sum(
            float(sentence["duration_seconds"]) for sentence in polished_sentences
        ) + SENTENCE_GAP_SECONDS * (len(polished_sentences) - 1)
        concepts.append(
            {
                **concept,
                "sentences": polished_sentences,
                "audio": concatenated,
                "speech_seconds": round(speech_seconds, 4),
                "hold_seconds": round(hold_seconds, 4),
                "event_seconds": round(speech_seconds + hold_seconds, 4),
                "source_event_seconds": concept["event_seconds"],
                "removed_internal_silence_seconds": round(removed_total, 4),
            }
        )
    return {
        "language": language,
        "provider": source["provider"],
        "voice": source["voice"],
        "scene_set": source["scene_set"],
        "scene_set_sha256": source["scene_set_sha256"],
        "audio_root": source["audio_root"],
        "source_audio_sha256": source["source_audio_sha256"],
        "concepts": concepts,
    }, diagnostics


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=str(SOURCE))
    parser.add_argument("--output", default=str(OUTPUT))
    args = parser.parse_args(argv)
    source_dir = Path(args.source).resolve()
    output = Path(args.output).resolve()
    source_manifest_path = source_dir / "audio_approved_manifest.json"
    source_manifest = json.loads(source_manifest_path.read_text(encoding="utf-8"))
    output.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema_version": "2.1-final-polish",
        "narration_policy": (
            "approved V2 narration re-cut; only long internal pauses capped; "
            "sentence gaps and concept holds preserved; no TTS audio used"
        ),
        "source_manifest": str(source_manifest_path.relative_to(ROOT)),
        "source_manifest_sha256": _sha256(source_manifest_path),
        "sentence_gap_seconds": SENTENCE_GAP_SECONDS,
        "hold_seconds": BASE_HOLD_SECONDS,
        "target_rms_dbfs": source_manifest.get("target_rms_dbfs", -20.0),
        "internal_pause_max_seconds": MAX_INTERNAL_SILENCE_SECONDS,
        "internal_pause_min_compress_seconds": MIN_COMPRESS_SECONDS,
        "internal_pause_threshold_dbfs": THRESHOLD_DBFS,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "languages": {},
    }
    all_diagnostics = []
    for language in ("en", "ar-EG"):
        language_manifest, diagnostics = _build_language(
            language, source_manifest, output
        )
        manifest["languages"][language] = language_manifest
        all_diagnostics.extend(diagnostics)
        print(
            json.dumps(
                {
                    "language": language,
                    "concepts": len(language_manifest["concepts"]),
                    "compressed_internal_pauses": len(diagnostics),
                    "removed_seconds": round(
                        sum(item["removed_duration"] for item in diagnostics), 3
                    ),
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
    manifest_path = output / "audio_approved_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    diagnostics_path = output / "audio_pause_diagnostics.json"
    diagnostics_path.write_text(
        json.dumps(all_diagnostics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "manifest": str(manifest_path),
                "diagnostics": str(diagnostics_path),
                "pauses_capped": len(all_diagnostics),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
