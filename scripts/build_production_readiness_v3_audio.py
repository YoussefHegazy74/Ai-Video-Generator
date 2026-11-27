#!/usr/bin/env python
"""Build production-readiness V3 audio from contiguous approved passages.

The V2/final-polish pilots cut each sentence independently. That allowed source
ranges to overlap by up to ~1.9 s, repeating sentence tails. V3 cuts **one
continuous passage per concept** and uses a monotonic sentence-boundary model
only for visual timing. No audio is re-cut at sentence boundaries inside a
concept.

Outputs are new under ``artifacts/production_readiness_v3``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import wave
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
    find_silences,
)
from scripts.production_readiness_v3_plan import CONCEPTS  # noqa: E402

OUTPUT = ROOT / "artifacts/production_readiness_v3"
SENTENCE_GAP_SECONDS = 0.0
BASE_HOLD_SECONDS = 3.0
MAX_INTERNAL_SILENCE_SECONDS = 0.32
MIN_COMPRESS_SECONDS = 0.42
THRESHOLD_DBFS = -42.0
MAX_WORDS_PER_SECOND = 4.0
BOUNDARY_THRESHOLD_DBFS = -40.0
BOUNDARY_MIN_SILENCE_SECONDS = 0.15

SOURCES = {
    "en": {
        "scene_set": ROOT
        / "artifacts/final_videos/machine-learning-english-professional-v3/scene_set.json",
        "audio_root": ROOT
        / "artifacts/visual_storytelling_upgrade/ml-english-30min-20261125-professional-v3-final/audio",
        "provider": "kokoro",
        "voice": "Kokoro af_heart",
    },
    "ar-EG": {
        "scene_set": ROOT
        / "artifacts/final_videos/machine-learning-arabic-professional-v3/scene_set.json",
        "audio_root": ROOT
        / "artifacts/visual_storytelling_upgrade/ml-arabic-30min-20261125-professional-v3-final/audio",
        "provider": "gemini_tts",
        "voice": "Gemini TTS ar-eg-training-8",
    },
}

_SENTENCE_RE = re.compile(r"(?<=[.!?؟])\s+|\n+")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_RE.split(text) if part.strip()]


def _scene_silences(audio: Path) -> list[tuple[float, float]]:
    result = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-i",
            str(audio),
            "-af",
            f"silencedetect=noise={BOUNDARY_THRESHOLD_DBFS}dB:d={BOUNDARY_MIN_SILENCE_SECONDS}",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", result.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", result.stderr)]
    return list(zip(starts, ends))


def _segment_bounds(
    segments: list[dict],
    index: int,
    scene_duration: float,
    silences: list[tuple[float, float]],
) -> tuple[float, float]:
    estimates = [float(item.get("estimated_duration_seconds") or 0.0) for item in segments]
    total = max(1e-6, sum(estimates))
    expected_start = scene_duration * sum(estimates[:index]) / total
    expected_end = scene_duration * sum(estimates[: index + 1]) / total
    starts = [0.0] + [end for _, end in silences]
    ends = [start for start, _ in silences] + [scene_duration]
    left_candidates = [value for value in starts if value <= expected_start + 0.15]
    right_candidates = [value for value in ends if value >= expected_end - 0.15]
    start = max(left_candidates) if left_candidates else 0.0
    end = min(right_candidates) if right_candidates else scene_duration
    if end <= start:
        start, end = expected_start, expected_end
    return max(0.0, start), min(scene_duration, end)


def _candidate_boundaries(
    start: float,
    end: float,
    silences: list[tuple[float, float]],
) -> tuple[list[float], list[float]]:
    candidates = {round(start, 4), round(end, 4)}
    silence_by_time: dict[float, float] = {}
    for left, right in silences:
        center = round((left + right) / 2.0, 4)
        if start + 0.20 < center < end - 0.20:
            candidates.add(center)
            silence_by_time[center] = right - left
    ordered = sorted(candidates)
    return ordered, [silence_by_time.get(value, 0.0) for value in ordered]


def _split_segment(
    text: str,
    start: float,
    end: float,
    silences: list[tuple[float, float]],
) -> tuple[list[tuple[float, float]], list[dict]]:
    sentences = _sentences(text)
    words = [max(1, len(sentence.split())) for sentence in sentences]
    candidates, silence_durations = _candidate_boundaries(start, end, silences)
    n = len(sentences)
    total_words = max(1, sum(words))
    global_wps = max(0.5, total_words / max(0.5, end - start))

    def solve(max_wps: float) -> tuple[list[int] | None, dict]:
        inf = -1e18
        dp = [[inf] * len(candidates) for _ in range(n + 1)]
        prev = [[-1] * len(candidates) for _ in range(n + 1)]
        dp[0][0] = 0.0
        for sentence_index in range(1, n + 1):
            for j in range(1, len(candidates)):
                best = inf
                best_i = -1
                for i in range(j):
                    if dp[sentence_index - 1][i] <= inf / 2:
                        continue
                    duration = candidates[j] - candidates[i]
                    if duration < max(0.45, words[sentence_index - 1] / max_wps):
                        continue
                    wps = words[sentence_index - 1] / duration
                    rate_penalty = abs(math.log(max(wps, 0.1) / global_wps))
                    expected = start + (end - start) * (
                        sum(words[:sentence_index]) / total_words
                    )
                    position_penalty = abs(candidates[j] - expected) / max(
                        1e-6, end - start
                    )
                    silence_bonus = (
                        silence_durations[j] if j < len(candidates) - 1 else 0.0
                    )
                    score = (
                        dp[sentence_index - 1][i]
                        + silence_bonus * 2.5
                        - rate_penalty * 2.0
                        - position_penalty * 0.35
                    )
                    if score > best:
                        best = score
                        best_i = i
                dp[sentence_index][j] = best
                prev[sentence_index][j] = best_i
        if dp[n][len(candidates) - 1] <= inf / 2:
            return None, {}
        path = [len(candidates) - 1]
        j = len(candidates) - 1
        for sentence_index in range(n, 0, -1):
            j = prev[sentence_index][j]
            path.append(j)
        path.reverse()
        return path, {
            "score": round(dp[n][len(candidates) - 1], 4),
            "max_wps": max_wps,
        }

    path, meta = solve(MAX_WORDS_PER_SECOND)
    if path is None:
        path, meta = solve(5.0)
    if path is None:
        raise RuntimeError(
            f"could not split segment into {n} sentences between {start:.2f}-{end:.2f}s"
        )
    ranges = [
        (round(candidates[path[i]], 4), round(candidates[path[i + 1]], 4))
        for i in range(n)
    ]
    diagnostics = []
    for index, (left, right) in enumerate(ranges):
        diagnostics.append(
            {
                "sentence_index": index,
                "text": sentences[index],
                "words": words[index],
                "start": left,
                "end": right,
                "duration_seconds": round(right - left, 4),
                "words_per_second": round(words[index] / max(1e-6, right - left), 3),
                "silence_at_end_seconds": round(
                    next(
                        (
                            b - a
                            for a, b in silences
                            if a - 0.05 <= right <= b + 0.05
                        ),
                        0.0,
                    ),
                    3,
                ),
            }
        )
    return ranges, diagnostics


def _read_scene(scene_set_path: Path, scene_id: str) -> dict:
    payload = json.loads(scene_set_path.read_text(encoding="utf-8"))
    return next(scene for scene in payload["scenes"] if scene["scene_id"] == scene_id)


def _concept_span(
    language: str,
    concept,
    *,
    scene_cache: dict,
    silence_cache: dict,
    source_cache: dict,
) -> tuple[dict, list[dict]]:
    refs = concept.sources(language)
    scene_id = refs[0].scene_id
    segment_id = refs[0].segment_id
    if any(ref.scene_id != scene_id or ref.segment_id != segment_id for ref in refs):
        raise RuntimeError(f"{concept.concept_id}: V3 sources must share one segment")
    key = (language, scene_id, segment_id)
    if key not in scene_cache:
        scene = _read_scene(SOURCES[language]["scene_set"], scene_id)
        audio = SOURCES[language]["audio_root"] / f"{scene_id}.wav"
        with wave.open(str(audio), "rb") as handle:
            scene_duration = handle.getnframes() / handle.getframerate()
        silences = _scene_silences(audio)
        segments = scene["narration_segments"]
        segment_index = next(
            index
            for index, segment in enumerate(segments)
            if segment["segment_id"] == segment_id
        )
        start, end = _segment_bounds(
            segments, segment_index, scene_duration, silences
        )
        ranges, diagnostics = _split_segment(
            segments[segment_index]["text"], start, end, silences
        )
        scene_cache[key] = {
            "scene": scene,
            "segment": segments[segment_index],
            "scene_duration": scene_duration,
            "scene_audio": audio,
            "ranges": ranges,
            "diagnostics": diagnostics,
            "segment_start": start,
            "segment_end": end,
        }
    record = scene_cache[key]
    segment = record["segment"]
    sentences = _sentences(segment["text"])
    indices = []
    for ref, expected in zip(refs, concept.sentences(language), strict=True):
        matches = [
            index
            for index, sentence in enumerate(sentences)
            if ref.marker.casefold() in sentence.casefold()
        ]
        if len(matches) != 1:
            raise RuntimeError(
                f"{concept.concept_id}: marker {ref.marker!r} matched {matches}"
            )
        index = matches[0]
        if sentences[index] != expected:
            raise RuntimeError(
                f"{concept.concept_id}: plan/source mismatch at sentence {index}"
            )
        indices.append(index)
    if indices != list(range(indices[0], indices[0] + 3)):
        raise RuntimeError(
            f"{concept.concept_id}: V3 sentences are not consecutive: {indices}"
        )
    start = record["ranges"][indices[0]][0]
    end = record["ranges"][indices[2]][1]
    return {
        "scene_id": scene_id,
        "segment_id": segment_id,
        "scene": record["scene"],
        "segment": segment,
        "scene_audio": record["scene_audio"],
        "sentence_indices": indices,
        "sentence_ranges": [record["ranges"][index] for index in indices],
        "span_start": start,
        "span_end": end,
        "span_duration": round(end - start, 4),
        "boundary_diagnostics": record["diagnostics"],
        "segment_start": record["segment_start"],
        "segment_end": record["segment_end"],
    }, record["diagnostics"]


def _cut_span(
    source_audio: Path,
    start: float,
    end: float,
    destination: Path,
    ffmpeg: str,
) -> None:
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-ss",
            f"{start:.3f}",
            "-t",
            f"{end - start:.3f}",
            "-i",
            str(source_audio),
            "-ac",
            "1",
            "-ar",
            "24000",
            "-c:a",
            "pcm_s16le",
            str(destination),
        ],
        check=True,
    )


def _build_concept(
    language: str,
    concept,
    *,
    output: Path,
    ffmpeg: str,
    scene_cache: dict,
    silence_cache: dict,
    source_cache: dict,
) -> tuple[dict, dict]:
    span, diagnostics = _concept_span(
        language,
        concept,
        scene_cache=scene_cache,
        silence_cache=silence_cache,
        source_cache=source_cache,
    )
    language_dir = output / "audio" / language
    language_dir.mkdir(parents=True, exist_ok=True)
    raw = language_dir / f"{concept.concept_id}_span.wav"
    _cut_span(
        span["scene_audio"],
        span["span_start"],
        span["span_end"],
        raw,
        ffmpeg,
    )
    samples = decode_audio(raw)
    range_starts = [0.0]
    for left, right in span["sentence_ranges"][1:]:
        range_starts.append(round(left - span["span_start"], 4))
    range_starts.append(round(span["span_end"] - span["span_start"], 4))
    sentence_records = []
    processed_chunks: list[np.ndarray] = []
    sentence_cursor = 0.0
    for index in range(3):
        left = int(round(range_starts[index] * 24000))
        right = int(round(range_starts[index + 1] * 24000))
        chunk = samples[left:right]
        result = compress_internal_silences(
            chunk,
            24000,
            max_silence_seconds=MAX_INTERNAL_SILENCE_SECONDS,
            threshold_dbfs=THRESHOLD_DBFS,
            min_silence_seconds=MIN_COMPRESS_SECONDS,
            edge_guard_seconds=0.08,
        )
        processed_chunks.append(result.samples)
        source_left, source_right = span["sentence_ranges"][index]
        sentence_records.append(
            {
                "sentence": concept.sentences(language)[index],
                "text_sha256": hashlib.sha256(
                    concept.sentences(language)[index].encode("utf-8")
                ).hexdigest(),
                "source_scene": span["scene_id"],
                "source_segment": span["segment_id"],
                "source_sentence_index": span["sentence_indices"][index],
                "source_scene_start": round(source_left, 3),
                "source_scene_end": round(source_right, 3),
                "source_span_seconds": round(source_right - source_left, 4),
                "source_audio": str(span["scene_audio"].relative_to(ROOT)),
                "source_audio_sha256": _sha256(span["scene_audio"]),
                "duration_seconds": round(result.final_duration, 4),
                "speech_start_seconds": round(sentence_cursor, 4),
                "speech_end_seconds": round(sentence_cursor + result.final_duration, 4),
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
                "boundary_method": "continuous source span; sentence boundary used only for visual timing",
            }
        )
        sentence_cursor += result.final_duration
    removed_total = sum(
        record["removed_silence_seconds"] for record in sentence_records
    )
    hold_seconds = BASE_HOLD_SECONDS + removed_total
    processed = np.concatenate(processed_chunks)
    current_rms = float(np.sqrt(np.mean(np.square(processed, dtype=np.float64))))
    gain = 10.0 ** ((-20.0 - 20.0 * np.log10(max(current_rms, 1e-9))) / 20.0)
    peak = float(np.max(np.abs(processed))) * gain
    ceiling = 10.0 ** (-1.5 / 20.0)
    if peak > ceiling:
        gain *= ceiling / peak
    processed = np.clip(processed * gain, -1.0, 1.0).astype(np.float32)
    for chunk_index, chunk in enumerate(processed_chunks):
        processed_chunks[chunk_index] = np.clip(
            chunk * gain, -1.0, 1.0
        ).astype(np.float32)
        sentence_path = (
            language_dir
            / f"{concept.concept_id}_s{chunk_index + 1}.wav"
        )
        _write_pcm_wav(sentence_path, [processed_chunks[chunk_index]], 24000)
        sentence_records[chunk_index]["clip_path"] = str(
            sentence_path.relative_to(ROOT)
        )
        sentence_records[chunk_index]["clip_sha256"] = _sha256(sentence_path)
    hold_samples = np.zeros(int(round(hold_seconds * 24000)), dtype=np.float32)
    concept_audio = language_dir / f"{concept.concept_id}.wav"
    _write_pcm_wav(concept_audio, [processed, hold_samples], 24000)
    speech_seconds = processed.size / 24000.0
    event_seconds = speech_seconds + hold_seconds
    concept_record = {
        "concept_id": concept.concept_id,
        "label": concept.label(language),
        "sentences": sentence_records,
        "audio": {
            "path": str(concept_audio.relative_to(ROOT)),
            "sha256": _sha256(concept_audio),
            "duration_seconds": round(event_seconds, 4),
            "sample_rate": 24000,
        },
        "speech_seconds": round(speech_seconds, 4),
        "hold_seconds": round(hold_seconds, 4),
        "event_seconds": round(event_seconds, 4),
        "source_span_start": round(span["span_start"], 4),
        "source_span_end": round(span["span_end"], 4),
        "source_span_duration": round(span["span_duration"], 4),
        "removed_internal_silence_seconds": round(removed_total, 4),
        "normalization_gain_db": round(20.0 * np.log10(max(gain, 1e-9)), 3),
        "normalization_target_rms_dbfs": -20.0,
        "sentence_boundary_method": "monotonic silence/word-rate DP",
        "boundary_diagnostics": span["boundary_diagnostics"],
    }
    return concept_record, {
        "concept_id": concept.concept_id,
        "source_scene": span["scene_id"],
        "source_segment": span["segment_id"],
        "source_span_start": round(span["span_start"], 4),
        "source_span_end": round(span["span_end"], 4),
        "sentence_indices": span["sentence_indices"],
        "sentence_ranges": [
            [round(left, 4), round(right, 4)]
            for left, right in span["sentence_ranges"]
        ],
        "removed_internal_silence_seconds": round(removed_total, 4),
        "event_seconds": round(event_seconds, 4),
    }


def _overlap_check(concepts: list[dict]) -> list[dict]:
    overlaps = []
    by_key: dict[tuple[str, str], list[dict]] = {}
    for concept in concepts:
        for sentence in concept["sentences"]:
            by_key.setdefault(
                (sentence["source_scene"], sentence["source_segment"]), []
            ).append(
                {
                    "concept_id": concept["concept_id"],
                    "start": sentence["source_scene_start"],
                    "end": sentence["source_scene_end"],
                    "sentence_index": sentence["source_sentence_index"],
                }
            )
    for key, items in by_key.items():
        items.sort(key=lambda row: row["start"])
        for left, right in zip(items, items[1:]):
            if right["start"] < left["end"] - 0.05:
                overlaps.append(
                    {
                        "source": list(key),
                        "first": left,
                        "second": right,
                        "overlap_seconds": round(left["end"] - right["start"], 4),
                    }
                )
    return overlaps


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(OUTPUT))
    args = parser.parse_args(argv)
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit("ffmpeg is required")
    manifest = {
        "schema_version": "3.0-production-readiness",
        "narration_policy": (
            "approved contiguous passages re-cut; no TTS audio used; "
            "sentence boundaries for visual timing only; long internal pauses "
            "capped conservatively"
        ),
        "sentence_gap_seconds": SENTENCE_GAP_SECONDS,
        "hold_seconds": BASE_HOLD_SECONDS,
        "target_rms_dbfs": -20.0,
        "internal_pause_max_seconds": MAX_INTERNAL_SILENCE_SECONDS,
        "internal_pause_min_compress_seconds": MIN_COMPRESS_SECONDS,
        "internal_pause_threshold_dbfs": THRESHOLD_DBFS,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "languages": {},
    }
    all_boundaries = {}
    all_integrity = {}
    for language in ("en", "ar-EG"):
        source = SOURCES[language]
        scene_cache: dict = {}
        silence_cache: dict = {}
        source_cache: dict = {}
        concepts = []
        integrity = []
        boundary_diag = {}
        for concept in CONCEPTS:
            record, diagnostic = _build_concept(
                language,
                concept,
                output=output,
                ffmpeg=ffmpeg,
                scene_cache=scene_cache,
                silence_cache=silence_cache,
                source_cache=source_cache,
            )
            concepts.append(record)
            integrity.append(diagnostic)
            boundary_diag[concept.concept_id] = diagnostic["sentence_ranges"]
            print(
                json.dumps(
                    {
                        "language": language,
                        "concept": concept.concept_id,
                        "span": [
                            record["source_span_start"],
                            record["source_span_end"],
                        ],
                        "event_seconds": record["event_seconds"],
                        "removed_pause_seconds": record[
                            "removed_internal_silence_seconds"
                        ],
                    },
                    ensure_ascii=False,
                ),
                flush=True,
            )
        overlaps = _overlap_check(concepts)
        duplicate_text = []
        seen_text = {}
        for concept in concepts:
            for sentence in concept["sentences"]:
                key = sentence["text_sha256"]
                if key in seen_text:
                    duplicate_text.append(
                        {
                            "text": sentence["sentence"],
                            "first": seen_text[key],
                            "second": concept["concept_id"],
                        }
                    )
                else:
                    seen_text[key] = concept["concept_id"]
        source_hashes = {
            scene_id: _sha256(source["audio_root"] / f"{scene_id}.wav")
            for scene_id in sorted(
                {
                    sentence["source_scene"]
                    for concept in concepts
                    for sentence in concept["sentences"]
                }
            )
        }
        manifest["languages"][language] = {
            "language": language,
            "provider": source["provider"],
            "voice": source["voice"],
            "scene_set": str(source["scene_set"].relative_to(ROOT)),
            "scene_set_sha256": _sha256(source["scene_set"]),
            "audio_root": str(source["audio_root"].relative_to(ROOT)),
            "source_audio_sha256": source_hashes,
            "concepts": concepts,
        }
        all_boundaries[language] = boundary_diag
        all_integrity[language] = {
            "overlaps": overlaps,
            "duplicate_text": duplicate_text,
            "source_hashes": source_hashes,
            "concepts": integrity,
        }
    manifest_path = output / "audio_approved_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (output / "sentence_boundary_map.json").write_text(
        json.dumps(all_boundaries, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (output / "audio_integrity.json").write_text(
        json.dumps(all_integrity, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    failures = []
    for language, record in all_integrity.items():
        if record["overlaps"]:
            failures.append(f"{language}: {len(record['overlaps'])} source overlaps")
        if record["duplicate_text"]:
            failures.append(
                f"{language}: {len(record['duplicate_text'])} duplicate sentences"
            )
    print(
        json.dumps(
            {
                "manifest": str(manifest_path),
                "integrity": str(output / "audio_integrity.json"),
                "failures": failures,
            },
            indent=2,
        )
    )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
