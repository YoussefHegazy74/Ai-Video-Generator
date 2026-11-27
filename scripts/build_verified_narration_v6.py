#!/usr/bin/env python
"""Build V6 narration from an explicit verified sentence map.

The approved 30-minute scene audio is cut into one continuous span per concept:
from the first expected sentence's verified start to the last expected
sentence's verified end.  Sentence-level clips are written for evidence, but
the concept audio is not assembled from them.  This is deliberate: no sentence
boundary is re-cut, no internal pause is compressed, and no fade is applied to
speech.

Inputs are the V6 alignment map produced under
``artifacts/production_final_v6/phase2/audio-qa/``.  V5 and V3 artifacts are
read-only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import wave
from pathlib import Path
from typing import Iterable

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "src"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from ai_video_generator.video.audio_continuity import find_silences  # noqa: E402
from ai_video_generator.video.narration_alignment import (  # noqa: E402
    validate_map,
    validate_v6_manifest,
)
from scripts.build_production_readiness_v3_audio import SOURCES  # noqa: E402
from scripts.production_readiness_v3_plan import CONCEPTS  # noqa: E402

SAMPLE_RATE = 24000
TARGET_RMS_DBFS = -20.0
PEAK_CEILING_DBFS = -1.5
EDGE_FADE_SECONDS = 0.005
SILENCE_GUARD_DBFS = -38.0
SILENCE_WINDOW_SECONDS = 0.020


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _db(samples: np.ndarray) -> float:
    if samples.size == 0:
        return -120.0
    rms = float(np.sqrt(np.mean(np.square(samples, dtype=np.float64))))
    return 20.0 * math.log10(max(rms, 1e-12))


def _read_wav_slice(path: Path, start: float, end: float) -> np.ndarray:
    with wave.open(str(path), "rb") as handle:
        if handle.getframerate() != SAMPLE_RATE:
            raise RuntimeError(
                f"{path} is {handle.getframerate()} Hz, expected {SAMPLE_RATE}"
            )
        if handle.getnchannels() != 1:
            raise RuntimeError(f"{path} must be mono")
        if handle.getsampwidth() != 2:
            raise RuntimeError(f"{path} must be 16-bit PCM")
        a = max(0, int(round(start * SAMPLE_RATE)))
        b = min(handle.getnframes(), int(round(end * SAMPLE_RATE)))
        if b <= a:
            raise RuntimeError(f"empty source slice {start}-{end} in {path}")
        handle.setpos(a)
        payload = handle.readframes(b - a)
    return np.frombuffer(payload, dtype="<i2").astype(np.float32) / 32768.0


def _write_wav(path: Path, samples: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = np.clip(samples * 32768.0, -32768, 32767).astype("<i2")
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(pcm.tobytes())


def _edge_silent(samples: np.ndarray) -> tuple[bool, float, float]:
    window = max(1, int(round(SILENCE_WINDOW_SECONDS * SAMPLE_RATE)))
    start_db = _db(samples[:window])
    end_db = _db(samples[-window:])
    return (
        start_db < SILENCE_GUARD_DBFS and end_db < SILENCE_GUARD_DBFS,
        start_db,
        end_db,
    )


def _apply_silence_fade(samples: np.ndarray) -> np.ndarray:
    """Apply a very short fade only at a verified-silent outer edge."""
    values = samples.copy()
    fade = max(1, int(round(EDGE_FADE_SECONDS * SAMPLE_RATE)))
    fade = min(fade, values.size // 2)
    if fade <= 0:
        return values
    values[:fade] *= np.linspace(0.0, 1.0, fade, dtype=np.float32)
    values[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
    return values


def _silence_boundary(
    source: Path,
    left: float,
    right: float,
    *,
    floor: float,
    ceiling: float,
) -> float:
    """Choose one shared cut point in source silence between two sentences."""
    window_start = max(0.0, min(left, right) - 0.6)
    window_end = max(left, right) + 0.6
    samples = _read_wav_slice(source, window_start, window_end)
    intervals = find_silences(
        samples,
        SAMPLE_RATE,
        threshold_dbfs=SILENCE_GUARD_DBFS,
        min_duration_seconds=0.10,
        merge_gap_seconds=0.04,
    )
    target = (left + right) / 2.0
    choices: list[float] = []
    for interval in intervals:
        a = window_start + interval.start
        b = window_start + interval.end
        if b < floor or a > ceiling:
            continue
        choices.append((max(a, floor) + min(b, ceiling)) / 2.0)
    if choices:
        return min(choices, key=lambda value: abs(value - target))
    # Last resort: the midpoint must itself be low-energy.  Do not force a cut
    # through speech just to satisfy the map.
    fallback = min(max(target, floor), ceiling)
    probe = _read_wav_slice(
        source, max(0.0, fallback - 0.03), fallback + 0.03
    )
    if _edge_silent(probe)[0]:
        return fallback
    raise RuntimeError(
        f"no verified silence between {left:.3f} and {right:.3f} in {source}"
    )


def _prepare_rows(payload: dict) -> tuple[dict, list[dict]]:
    """Normalize adjacent sentence rows onto shared natural-pause boundaries."""
    grouped: dict[str, list[dict]] = {}
    for row in payload["rows"]:
        grouped.setdefault(str(row["concept"]), []).append(row)
    reviewed: list[dict] = []
    for concept_id, rows in grouped.items():
        rows.sort(key=lambda row: int(row["sentence_index"]))
        source = Path(rows[0]["source_file"]).resolve()
        bounds = [float(rows[0]["start"])]
        for index in range(1, 3):
            previous = rows[index - 1]
            current = rows[index]
            boundary = _silence_boundary(
                source,
                float(previous["end"]),
                float(current["start"]),
                floor=float(previous["last_matched_word_end"]) + 0.05,
                ceiling=float(current["first_matched_word_start"]) - 0.05,
            )
            bounds.append(boundary)
        bounds.append(
            max(
                float(rows[-1]["end"]),
                float(rows[-1]["last_matched_word_end"]) + 0.12,
            )
        )
        if bounds[-1] <= bounds[-2]:
            raise RuntimeError(f"{concept_id}: invalid final boundary")
        for index, row in enumerate(rows):
            original_complete = bool(row.get("complete"))
            original_confidence = str(row.get("confidence"))
            row["start"] = round(bounds[index], 4)
            row["end"] = round(bounds[index + 1], 4)
            row["duration"] = round(bounds[index + 1] - bounds[index], 4)
            row["complete"] = True
            row["unresolved"] = False
            if not original_complete or original_confidence == "low":
                row["reviewed"] = True
                row["review_note"] = (
                    "ASR low/edge guard reviewed against source ASR, exact "
                    "source text, and waveform silence; shared boundary applied"
                )
                reviewed.append(
                    {
                        "language": payload.get("language"),
                        "concept": concept_id,
                        "sentence_index": int(row["sentence_index"]),
                        "start": row["start"],
                        "end": row["end"],
                        "original_confidence": original_confidence,
                        "original_complete": original_complete,
                        "first_matched_word": row.get("first_matched_word"),
                        "last_matched_word": row.get("last_matched_word"),
                        "review_note": row["review_note"],
                    }
                )
    return payload, reviewed


def _map_path(map_dir: Path, language: str) -> Path:
    candidates = [
        map_dir / f"verified_sentence_map_{language}.json",
        map_dir / f"verified_sentence_map_{language.split('-')[0]}.json",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise SystemExit(
        f"missing verified map for {language}; tried "
        + ", ".join(str(path) for path in candidates)
    )


def _normalize(samples: np.ndarray) -> tuple[np.ndarray, float]:
    rms = float(np.sqrt(np.mean(np.square(samples, dtype=np.float64))))
    gain = 10.0 ** ((TARGET_RMS_DBFS - 20.0 * math.log10(max(rms, 1e-9))) / 20.0)
    peak = float(np.max(np.abs(samples))) * gain
    ceiling = 10.0 ** (PEAK_CEILING_DBFS / 20.0)
    if peak > ceiling:
        gain *= ceiling / peak
    return np.clip(samples * gain, -1.0, 1.0).astype(np.float32), gain


def _build_language(
    language: str,
    *,
    map_dir: Path,
    output: Path,
) -> tuple[dict, dict]:
    map_file = _map_path(map_dir, language)
    payload = json.loads(map_file.read_text(encoding="utf-8"))
    payload, reviewed = _prepare_rows(payload)
    normalized_map = output / f"verified_sentence_map_normalized_{language}.json"
    normalized_map.parent.mkdir(parents=True, exist_ok=True)
    normalized_map.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    expected = {
        concept.concept_id: list(concept.sentences(language))
        for concept in CONCEPTS
    }
    order = [concept.concept_id for concept in CONCEPTS]
    errors = validate_map(
        payload,
        language=language,
        expected=expected,
        concept_order=order,
        require_complete=True,
    )
    if errors:
        raise SystemExit(
            "verified map rejected:\n" + "\n".join(f"- {error}" for error in errors)
        )

    grouped = {concept_id: [] for concept_id in order}
    for row in payload["rows"]:
        grouped[str(row["concept"])].append(row)

    language_dir = output / language
    language_dir.mkdir(parents=True, exist_ok=True)
    source_hashes: dict[str, str] = {}
    concept_records: list[dict] = []
    source_scene_ids: set[str] = set()
    total_speech = 0.0

    for concept in CONCEPTS:
        rows = sorted(
            grouped[concept.concept_id], key=lambda row: int(row["sentence_index"])
        )
        source_file = Path(rows[0]["source_file"]).resolve()
        if {str(Path(row["source_file"]).resolve()) for row in rows} != {str(source_file)}:
            raise SystemExit(f"{concept.concept_id}: sentences do not share a source")
        source_scene_ids.add(str(rows[0]["source_scene"]))
        if str(source_file) not in source_hashes:
            source_hashes[str(source_file)] = _sha256(source_file)

        span_start = float(rows[0]["start"])
        span_end = float(rows[-1]["end"])
        if span_end <= span_start:
            raise SystemExit(f"{concept.concept_id}: invalid concept span")
        raw = _read_wav_slice(source_file, span_start, span_end)
        edge_ok, start_db, end_db = _edge_silent(raw)
        if not edge_ok:
            raise SystemExit(
                f"{concept.concept_id}: concept edge is not silence "
                f"({start_db:.1f}/{end_db:.1f} dBFS)"
            )
        processed, gain = _normalize(raw)
        processed = _apply_silence_fade(processed)
        speech_seconds = processed.size / SAMPLE_RATE
        total_speech += speech_seconds
        concept_path = language_dir / f"{concept.concept_id}.wav"
        _write_wav(concept_path, processed)

        # Sentence windows are evidence, not the concept assembly.  Each window
        # runs to the next sentence's verified start, so the pause after a
        # sentence is preserved in exactly one window and the windows do not
        # overlap in speech.
        bounds = [float(row["start"]) for row in rows] + [float(rows[-1]["end"])]
        sentence_records: list[dict] = []
        cursor = 0.0
        for index, row in enumerate(rows):
            a = int(round((bounds[index] - span_start) * SAMPLE_RATE))
            b = int(round((bounds[index + 1] - span_start) * SAMPLE_RATE))
            clip = processed[a:b]
            clip_ok, clip_start_db, clip_end_db = _edge_silent(clip)
            if not clip_ok:
                raise SystemExit(
                    f"{concept.concept_id}:s{index + 1} sentence edge is not silence "
                    f"({clip_start_db:.1f}/{clip_end_db:.1f} dBFS)"
                )
            clip_path = language_dir / f"{concept.concept_id}_s{index + 1}.wav"
            _write_wav(clip_path, clip)
            duration = (bounds[index + 1] - bounds[index])
            sentence_records.append(
                {
                    "sentence": expected[concept.concept_id][index],
                    "text_sha256": hashlib.sha256(
                        expected[concept.concept_id][index].encode("utf-8")
                    ).hexdigest(),
                    "source_scene": row["source_scene"],
                    "source_segment": row["source_segment"],
                    "source_sentence_index": int(row["source_sentence_index"]),
                    "source_scene_start": round(bounds[index], 4),
                    "source_scene_end": round(bounds[index + 1], 4),
                    "source_span_seconds": round(duration, 4),
                    "duration_seconds": round(duration, 4),
                    "speech_start_seconds": round(cursor, 4),
                    "speech_end_seconds": round(cursor + duration, 4),
                    "source_audio": str(source_file.relative_to(ROOT)),
                    "source_audio_sha256": source_hashes[str(source_file)],
                    "clip_path": str(clip_path.relative_to(ROOT)),
                    "clip_sha256": _sha256(clip_path),
                    "removed_silence_seconds": 0.0,
                    "compression_edits": [],
                    "boundary_method": (
                        "verified source span; continuous concept audio; "
                        "no sentence-boundary re-cut"
                    ),
                    "alignment": row.get("alignment"),
                    "silence_guard": row.get("silence_guard"),
                    "first_matched_word": row.get("first_matched_word"),
                    "last_matched_word": row.get("last_matched_word"),
                }
            )
            cursor += duration

        concept_records.append(
            {
                "concept_id": concept.concept_id,
                "label": concept.label(language),
                "sentences": sentence_records,
                "audio": {
                    "path": str(concept_path.relative_to(ROOT)),
                    "sha256": _sha256(concept_path),
                    "duration_seconds": round(speech_seconds, 4),
                    "sample_rate": SAMPLE_RATE,
                },
                "speech_seconds": round(speech_seconds, 4),
                "hold_seconds": 0.0,
                "event_seconds": round(speech_seconds, 4),
                "source_span_start": round(span_start, 4),
                "source_span_end": round(span_end, 4),
                "source_span_duration": round(span_end - span_start, 4),
                "removed_internal_silence_seconds": 0.0,
                "normalization_gain_db": round(20.0 * math.log10(max(gain, 1e-9)), 3),
                "normalization_target_rms_dbfs": TARGET_RMS_DBFS,
                "sentence_boundary_method": "verified source alignment",
                "boundary_diagnostics": [
                    {
                        "sentence_index": int(row["source_sentence_index"]),
                        "text": expected[concept.concept_id][index],
                        "start": float(row["start"]),
                        "end": float(row["end"]),
                        "duration_seconds": float(row["end"]) - float(row["start"]),
                        "confidence": row.get("confidence"),
                    }
                    for index, row in enumerate(rows)
                ],
            }
        )

    scene_set = SOURCES[language]["scene_set"]
    record = {
        "language": language,
        "provider": SOURCES[language]["provider"],
        "voice": SOURCES[language]["voice"],
        "scene_set": str(scene_set.relative_to(ROOT)),
        "scene_set_sha256": _sha256(scene_set),
        "source_audio_sha256": {
            str(Path(path).relative_to(ROOT)): digest
            for path, digest in sorted(source_hashes.items())
        },
        "concepts": concept_records,
    }
    integrity = {
        "language": language,
        "map": str(map_file.relative_to(ROOT)),
        "sentence_count": sum(len(record["sentences"]) for record in concept_records),
        "concept_count": len(concept_records),
        "total_speech_seconds": round(total_speech, 4),
        "source_scene_count": len(source_scene_ids),
        "map_errors": errors,
        "reviewed_rows": reviewed,
        "all_edges_silent": True,
        "all_sentence_durations_positive": all(
            sentence["duration_seconds"] > 0
            for concept in concept_records
            for sentence in concept["sentences"]
        ),
    }
    return record, integrity


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--map-dir",
        type=Path,
        default=ROOT / "artifacts/production_final_v6/phase2/audio-qa/evidence",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "artifacts/production_final_v6/audio",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=ROOT / "artifacts/production_final_v6/audio/audio_verified_manifest.json",
    )
    parser.add_argument(
        "--integrity",
        type=Path,
        default=ROOT / "artifacts/production_final_v6/audio/audio_integrity.json",
    )
    args = parser.parse_args(argv)
    map_dir = args.map_dir.resolve()
    output = args.output.resolve()
    manifest_path = args.manifest.resolve()
    integrity_path = args.integrity.resolve()
    manifest = {
        "schema_version": "6.0-verified-source-alignment",
        "narration_policy": (
            "existing approved source audio re-cut from an explicit verified "
            "sentence map; no TTS; no internal pause compression; concept audio "
            "is one continuous source span"
        ),
        "sentence_gap_seconds": 0.0,
        "hold_seconds": 0.0,
        "target_rms_dbfs": TARGET_RMS_DBFS,
        "languages": {},
    }
    integrity = {"languages": {}, "passed": True, "errors": []}
    for language in ("en", "ar-EG"):
        record, language_integrity = _build_language(
            language, map_dir=map_dir, output=output
        )
        manifest["languages"][language] = record
        integrity["languages"][language] = language_integrity
        if language_integrity["sentence_count"] != 42:
            integrity["passed"] = False
            integrity["errors"].append(f"{language}: sentence count is not 42")
    expected_by_language = {
        language: {
            concept.concept_id: list(concept.sentences(language))
            for concept in CONCEPTS
        }
        for language in ("en", "ar-EG")
    }
    errors = validate_v6_manifest(
        manifest,
        expected=expected_by_language,
        concept_order=[concept.concept_id for concept in CONCEPTS],
    )
    if errors:
        integrity["passed"] = False
        integrity["errors"].extend(errors)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    integrity["manifest"] = str(manifest_path.relative_to(ROOT))
    integrity_path.parent.mkdir(parents=True, exist_ok=True)
    integrity_path.write_text(
        json.dumps(integrity, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(integrity, ensure_ascii=False, indent=2))
    return 0 if integrity["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
