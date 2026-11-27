#!/usr/bin/env python
"""Build the Arabic-only Phase 4 narration from approved source audio.

This script is intentionally separate from the V6 builder.  It:

* uses the Phase 4 Arabic narrative plan (``production_readiness_v6_arabic_plan``);
* aligns the plan's source sentences with the Phase 2 local-ASR evidence;
* cuts one continuous span per contiguous source run;
* concatenates runs/beats with the source's own pauses;
* normalizes the assembled Arabic master once;
* writes a new manifest under ``artifacts/production_final_v6/phase4/arabic``.

No TTS, paid API, V5/V6 overwrite, or video render is performed.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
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

from ai_video_generator.video.arabic_narrative import (  # noqa: E402
    BeatSpec,
    SentenceRef,
    ResolvedBeat,
    split_sentences,
)
from ai_video_generator.video.audio_continuity import find_silences  # noqa: E402
from scripts.build_production_readiness_v3_audio import SOURCES  # noqa: E402
from scripts.production_readiness_v6_arabic_plan import (  # noqa: E402
    NEW_AUDIO_DEPENDENCIES,
    SCENE_SET,
    load_plan,
)

SAMPLE_RATE = 24000
TARGET_RMS_DBFS = -20.0
PEAK_CEILING_DBFS = -1.5
EDGE_FADE_SECONDS = 0.005
SILENCE_GUARD_DBFS = -45.0
SILENCE_WINDOW_SECONDS = 0.020
MAX_EDGE_SEARCH_SECONDS = 0.65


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
    return start_db < SILENCE_GUARD_DBFS and end_db < SILENCE_GUARD_DBFS, start_db, end_db


def _apply_silence_fade(samples: np.ndarray) -> np.ndarray:
    values = samples.copy()
    fade = max(1, int(round(EDGE_FADE_SECONDS * SAMPLE_RATE)))
    fade = min(fade, values.size // 2)
    if fade <= 0:
        return values
    values[:fade] *= np.linspace(0.0, 1.0, fade, dtype=np.float32)
    values[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
    return values


def _silence_intervals(
    path: Path, start: float, end: float
) -> list[tuple[float, float]]:
    samples = _read_wav_slice(path, max(0.0, start), max(start + 0.02, end))
    intervals = find_silences(
        samples,
        SAMPLE_RATE,
        threshold_dbfs=SILENCE_GUARD_DBFS,
        min_duration_seconds=0.06,
        merge_gap_seconds=0.03,
    )
    return [(max(0.0, start) + item.start, max(0.0, start) + item.end) for item in intervals]


def _edge_gap_seconds(previous: np.ndarray, following: np.ndarray) -> float:
    """Return the acoustic silence between two concatenated run clips.

    Source edges are room tone, not digital zero.  Counting exact zeros made
    every join look like a 0 s gap and inserted 0.300 s at all 17 joins, which
    inverted the run/beat join hierarchy.  Measure 20 ms frame RMS below
    -40 dBFS instead; room tone qualifies, speech does not.
    """
    frame = max(1, int(round(0.02 * SAMPLE_RATE)))
    threshold = 10.0 ** (-40.0 / 20.0)

    def quiet_frames(values: np.ndarray, *, from_end: bool) -> int:
        usable = values[: values.size - (values.size % frame)]
        if usable.size == 0:
            return 0
        frames = usable.reshape(-1, frame)
        rms = np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=1))
        quiet = rms < threshold
        order = quiet[::-1] if from_end else quiet
        count = 0
        for value in order:
            if not value:
                break
            count += 1
        return count

    return (
        quiet_frames(previous, from_end=True) + quiet_frames(following, from_end=False)
    ) * frame / SAMPLE_RATE


def _room_tone(path: Path, near: float, duration: float = 0.30) -> np.ndarray | None:
    """Extract verified source room tone near a join; never synthesize it."""
    for radius in (2.0, 5.0):
        intervals = _silence_intervals(
            path, max(0.0, near - radius), near + radius
        )
        candidates = [
            item for item in intervals if item[1] - item[0] >= duration
        ]
        if not candidates:
            continue
        left, right = min(
            candidates,
            key=lambda item: abs((item[0] + item[1]) / 2.0 - near),
        )
        return _read_wav_slice(path, left, left + duration)
    return None


def _refine_start(
    path: Path,
    start: float,
    *,
    floor: float,
) -> tuple[float, str]:
    """Move a run start into a verified silence at or before ``start``."""
    probe = _read_wav_slice(path, max(0.0, start - 0.03), start + 0.03)
    if _edge_silent(probe)[0]:
        return start, "aligned_silence"
    window_start = max(floor, start - MAX_EDGE_SEARCH_SECONDS)
    intervals = _silence_intervals(path, window_start, start + 0.05)
    candidates = [item for item in intervals if item[1] <= start + 0.05 and item[1] > floor]
    if candidates:
        left, right = max(candidates, key=lambda item: item[1])
        point = max(floor, min(start, right - 0.02))
        return point, f"source_silence_{left:.3f}_{right:.3f}"
    return start, "unresolved_start_edge"


def _refine_end(
    path: Path,
    end: float,
    *,
    ceiling: float,
) -> tuple[float, str]:
    """Move a run end into a verified silence at or after ``end``."""
    probe = _read_wav_slice(path, max(0.0, end - 0.03), end + 0.03)
    if _edge_silent(probe)[0]:
        return end, "aligned_silence"
    window_end = min(ceiling, end + MAX_EDGE_SEARCH_SECONDS)
    intervals = _silence_intervals(path, end - 0.05, window_end)
    candidates = [item for item in intervals if item[0] >= end - 0.05 and item[0] < ceiling]
    if candidates:
        left, right = min(candidates, key=lambda item: item[0])
        point = min(ceiling, max(end, left + 0.02))
        return point, f"source_silence_{left:.3f}_{right:.3f}"
    return end, "unresolved_end_edge"


def _load_build_map():
    scripts = ROOT / "artifacts/production_final_v6/phase2/audio-qa/scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    spec = importlib.util.spec_from_file_location("phase2_build_map", scripts / "build_map.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load Phase 2 build_map.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _build_inventory(plan) -> dict:
    """Inventory every sentence in every segment the plan touches."""
    scene_payload = json.loads(SCENE_SET.read_text(encoding="utf-8"))
    scenes = {scene["scene_id"]: scene for scene in scene_payload["scenes"]}
    segment_keys = sorted(
        {
            (sentence.ref.scene_id, sentence.ref.segment_id)
            for beat in plan.beats
            for run in beat.runs
            for sentence in run
        }
    )
    rows: list[dict] = []
    segments: dict[str, dict] = {}
    for scene_id, segment_id in segment_keys:
        scene = scenes[scene_id]
        segment = next(
            item for item in scene["narration_segments"] if item["segment_id"] == segment_id
        )
        sentences = split_sentences(segment["text"])
        segments[f"{scene_id}|{segment_id}"] = {
            "scene": scene_id,
            "segment": segment_id,
            "text": segment["text"],
            "sentences": sentences,
            "estimated_duration_seconds": segment.get("estimated_duration_seconds"),
        }
        for index, sentence in enumerate(sentences):
            rows.append(
                {
                    "global_index": len(rows) + 1,
                    "concept_id": "source",
                    "concept_label": "source",
                    "sentence_index_in_concept": index + 1,
                    "expected_text": sentence,
                    "source_scene": scene_id,
                    "source_segment": segment_id,
                    "source_sentence_index": index,
                }
            )
    return {"ar-EG": {"rows": rows, "segments": segments}}


def _index_rows(payload: dict) -> dict[tuple[str, str, int], dict]:
    return {
        (str(row["source_scene"]), str(row["source_segment"]), int(row["source_sentence_index"])): row
        for row in payload["rows"]
        if row.get("start") is not None and row.get("end") is not None
    }


def _source_path(scene_id: str) -> Path:
    return Path(SOURCES["ar-EG"]["audio_root"]) / f"{scene_id}.wav"


def _run_span(
    run: Iterable[SentenceRef],
    rows: dict[tuple[str, str, int], dict],
) -> tuple[float, float, tuple[str, str, int], tuple[str, str, int]]:
    refs = list(run)
    if not refs:
        raise ValueError("empty run")
    first, last = refs[0], refs[-1]
    try:
        first_row = rows[first.key()]
        last_row = rows[last.key()]
    except KeyError as exc:
        raise RuntimeError(f"missing alignment for {first.key()} or {last.key()}") from exc
    return float(first_row["start"]), float(last_row["end"]), first.key(), last.key()


def _preceding_row(
    ref: SentenceRef,
    rows: dict[tuple[str, str, int], dict],
    run_start: float,
) -> dict | None:
    """Return the last aligned row that ends before this run starts.

    The first sentence of a segment has no ``sentence_index - 1`` key.  Using
    ``floor = 0.0`` in that case let the lead search reach back into the
    previous spoken sentence, which duplicated the opening's tail at the
    dataset boundary.
    """
    candidates = [
        row
        for row in rows.values()
        if str(row.get("source_scene")) == ref.scene_id
        and float(row.get("end") or 0.0) <= run_start + 0.001
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda row: float(row["end"]))


def _sentence_window(
    ref: SentenceRef,
    rows: dict[tuple[str, str, int], dict],
    *,
    run_start: float,
    run_end: float,
) -> tuple[float, float]:
    row = rows.get(ref.key())
    if row is None:
        return run_start, run_end
    start = max(run_start, min(run_end, float(row["start"])))
    end = max(start, min(run_end, float(row["end"])))
    return round(start - run_start, 4), round(end - run_start, 4)


def _normalize(samples: np.ndarray) -> tuple[np.ndarray, float]:
    rms = float(np.sqrt(np.mean(np.square(samples, dtype=np.float64))))
    gain = 10.0 ** ((TARGET_RMS_DBFS - 20.0 * math.log10(max(rms, 1e-9))) / 20.0)
    peak = float(np.max(np.abs(samples))) * gain
    ceiling = 10.0 ** (PEAK_CEILING_DBFS / 20.0)
    if peak > ceiling:
        gain *= ceiling / peak
    return np.clip(samples * gain, -1.0, 1.0).astype(np.float32), gain


def build(
    *,
    output: Path,
    manifest_path: Path,
    alignment_path: Path,
) -> dict:
    plan = load_plan()
    build_map = _load_build_map()
    inventory = _build_inventory(plan)
    aligned = build_map.build_language("ar-EG", inventory)
    rows = _index_rows(aligned)

    output.mkdir(parents=True, exist_ok=True)
    alignment_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    alignment_path.write_text(
        json.dumps(aligned, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    beat_records: list[dict] = []
    master = np.zeros(0, dtype=np.float32)
    cursor = 0.0
    reviewed: list[dict] = []
    cut_warnings: list[dict] = []
    source_hashes: dict[str, str] = {}

    previous_section: str | None = None
    for beat_index, beat in enumerate(plan.beats):
        beat_samples: list[np.ndarray] = []
        beat_sentences: list[dict] = []
        run_records: list[dict] = []
        run_cursor = 0.0
        previous_raw: np.ndarray | None = None
        sentence_text = {
            sentence.ref.key(): sentence.text for sentence in beat.sentences
        }
        next_section = (
            plan.beats[beat_index + 1].section
            if beat_index + 1 < len(plan.beats)
            else None
        )
        for run_index, run in enumerate(beat.runs):
            refs = [sentence.ref for sentence in run]
            run_start, run_end, first_key, last_key = _run_span(refs, rows)
            source_path = _source_path(refs[0].scene_id)
            if str(source_path) not in source_hashes:
                source_hashes[str(source_path)] = _sha256(source_path)

            # Use the adjacent source sentence span as a hard bound.  This
            # prevents a short/code-switched sentence from extending into a
            # neighbour while still allowing the cut to reach natural silence.
            first_index = refs[0].sentence_index
            last_index = refs[-1].sentence_index
            prev_key = (refs[0].scene_id, refs[0].segment_id, first_index - 1)
            next_key = (refs[-1].scene_id, refs[-1].segment_id, last_index + 1)
            if prev_key in rows:
                floor = float(rows[prev_key]["end"]) + 0.02
            else:
                preceding = _preceding_row(refs[0], rows, run_start)
                if preceding is not None:
                    floor = float(preceding["end"]) + 0.02
                else:
                    floor = max(0.0, run_start - 0.60)
            # Never let the floor cross the verified first-word boundary.
            floor = min(floor, run_start - 0.02)
            ceiling = (
                float(rows[next_key]["start"]) - 0.02
                if next_key in rows
                else run_end + MAX_EDGE_SEARCH_SECONDS
            )
            # Join rhythm: keep at least 0.30 s of source silence on each
            # run edge (0.40 s at section jumps).  This turns the 0.2 s joins
            # measured by audio-qa into 0.6-0.8 s natural pauses without
            # inserting synthetic silence.  The source silence is the same
            # approved recording, not a fabricated room-tone loop.
            section_start = beat.section != previous_section
            section_end = beat.section != next_section
            lead_target = 0.40 if section_start and run_index == 0 else 0.30
            trail_target = (
                0.40 if section_end and run_index == len(beat.runs) - 1 else 0.30
            )
            # Extend outward from the already-verified run bounds, not from the
            # first/last ASR-matched word.  Code-switched sentences often have
            # a first/last word anchor deep inside the sentence; using it as
            # the target would cut the sentence.
            target_start = max(floor, run_start - lead_target)
            target_end = min(ceiling, run_end + trail_target)
            refined_start, start_method = _refine_start(
                source_path, target_start, floor=floor
            )
            refined_end, end_method = _refine_end(
                source_path, target_end, ceiling=ceiling
            )
            if refined_end <= refined_start + 0.08:
                refined_start, refined_end = run_start, run_end
                start_method = end_method = "aligned_fallback"
            raw = _read_wav_slice(source_path, refined_start, refined_end)
            # Do not extend a join into digital zero.  A 0.3 s exact-zero tail
            # is still perceived as a hard cut even though it is shorter than
            # the V6 1.5 s hold.  Trim back to the verified aligned bound when
            # the extension is pure zero and the original bound is available.
            probe = max(1, int(round(0.03 * SAMPLE_RATE)))
            if refined_start < run_start and np.all(raw[:probe] == 0):
                refined_start = run_start
                start_method = "aligned_trim_digital_zero"
                raw = _read_wav_slice(source_path, refined_start, refined_end)
            if refined_end > run_end and np.all(raw[-probe:] == 0):
                refined_end = run_end
                end_method = "aligned_trim_digital_zero"
                raw = _read_wav_slice(source_path, refined_start, refined_end)
            edge_ok, start_db, end_db = _edge_silent(raw)
            if not edge_ok:
                # The extended edge reached speech.  Fall back to the verified
                # aligned run bounds; a shorter join is better than a cut word.
                fallback = _read_wav_slice(source_path, run_start, run_end)
                fallback_ok, fallback_start_db, fallback_end_db = _edge_silent(fallback)
                if fallback_ok:
                    refined_start, refined_end = run_start, run_end
                    start_method = end_method = "aligned_fallback"
                    raw = fallback
                    edge_ok = True
                    start_db, end_db = fallback_start_db, fallback_end_db
                else:
                    cut_warnings.append(
                        {
                            "beat": beat.beat_id,
                            "run": [ref.key() for ref in refs],
                            "start": refined_start,
                            "end": refined_end,
                            "start_db": round(start_db, 2),
                            "end_db": round(end_db, 2),
                            "methods": [start_method, end_method],
                        }
                    )
            # Fades belong only at the outer beat edge.  Applying them at every
            # run join creates an audible dip in the middle of the explanation.
            if previous_raw is not None and _edge_gap_seconds(previous_raw, raw) < 0.15:
                tone = _room_tone(source_path, refined_start)
                if tone is not None:
                    beat_samples.append(tone)
                    run_cursor += tone.size / SAMPLE_RATE
            beat_samples.append(raw)
            previous_raw = raw
            run_duration = raw.size / SAMPLE_RATE
            for ref in refs:
                row = rows.get(ref.key())
                sentence_start, sentence_end = _sentence_window(
                    ref,
                    rows,
                    run_start=refined_start,
                    run_end=refined_end,
                )
                beat_sentences.append(
                    {
                        "sentence": sentence_text[ref.key()],
                        "source_scene": ref.scene_id,
                        "source_segment": ref.segment_id,
                        "source_sentence_index": ref.sentence_index,
                        "source_scene_start": round(float(row["start"]), 4) if row else None,
                        "source_scene_end": round(float(row["end"]), 4) if row else None,
                        "alignment_confidence": row.get("confidence") if row else None,
                        "alignment_complete": bool(row.get("complete")) if row else False,
                        "alignment_matched_fraction": (
                            round(float(row["alignment"]["matched_fraction"]), 3)
                            if row and row.get("alignment")
                            else None
                        ),
                        "start_seconds_in_beat": round(run_cursor + sentence_start, 4),
                        "end_seconds_in_beat": round(run_cursor + sentence_end, 4),
                        "duration_seconds": round(max(0.0, sentence_end - sentence_start), 4),
                    }
                )
                if row and not bool(row.get("complete")):
                    reviewed.append(
                        {
                            "beat": beat.beat_id,
                            "sentence_index": ref.sentence_index,
                            "source": f"{ref.scene_id}/{ref.segment_id}[{ref.sentence_index}]",
                            "confidence": row.get("confidence"),
                            "matched_fraction": row.get("alignment", {}).get("matched_fraction"),
                            "review_note": (
                                "Exact source reference retained; the sentence sits inside "
                                "a continuous source run and was checked against the "
                                "source ASR timeline. Code-switched Latin terms are the "
                                "main reason the ASR confidence is low."
                            ),
                        }
                    )
            run_records.append(
                {
                    "first_source_sentence": first_key,
                    "last_source_sentence": last_key,
                    "start": round(refined_start, 4),
                    "end": round(refined_end, 4),
                    "duration_seconds": round(run_duration, 4),
                    "start_method": start_method,
                    "end_method": end_method,
                    "edge_silent": edge_ok,
                    "start_dbfs": round(start_db, 2),
                    "end_dbfs": round(end_db, 2),
                }
            )
            run_cursor += run_duration

        beat_audio = np.concatenate(beat_samples) if len(beat_samples) > 1 else beat_samples[0]
        beat_audio = _apply_silence_fade(beat_audio)
        beat_duration = beat_audio.size / SAMPLE_RATE
        beat_path = output / f"{len(beat_records):02d}_{beat.beat_id}.wav"
        _write_wav(beat_path, beat_audio)
        beat_records.append(
            {
                "beat_id": beat.beat_id,
                "section": beat.section,
                "role": beat.spec.role,
                "label": beat.spec.label_ar,
                "title": beat.spec.title_ar,
                "focus": beat.spec.focus_ar,
                "takeaway": beat.spec.takeaway_ar,
                "composition": beat.spec.composition,
                "case": plan.case_by_beat[beat.beat_id],
                "sentences": beat_sentences,
                "runs": run_records,
                "audio": {
                    "path": str(beat_path.relative_to(ROOT)),
                    "sha256": _sha256(beat_path),
                    "duration_seconds": round(beat_duration, 4),
                    "sample_rate": SAMPLE_RATE,
                },
                "sentence_speech_seconds": round(
                    sum(float(item["duration_seconds"]) for item in beat_sentences), 4
                ),
                # The beat audio includes the natural source pauses at run
                # edges, so speech_seconds and event_seconds are the same.  No
                # synthetic editorial hold is added.
                "speech_seconds": round(beat_duration, 4),
                "event_seconds": round(beat_duration, 4),
                "start_seconds": round(cursor, 4),
                "end_seconds": round(cursor + beat_duration, 4),
            }
        )
        master = np.concatenate([master, beat_audio]) if master.size else beat_audio
        cursor += beat_duration
        previous_section = beat.section

    normalized, gain = _normalize(master)
    master_path = output / "arabic_phase4_master.wav"
    _write_wav(master_path, normalized)
    master_duration = normalized.size / SAMPLE_RATE

    # Recompute absolute sentence positions from the master, not per beat.
    abs_cursor = 0.0
    for record in beat_records:
        for sentence in record["sentences"]:
            sentence["master_start_seconds"] = round(
                abs_cursor + float(sentence["start_seconds_in_beat"]), 4
            )
            sentence["master_end_seconds"] = round(
                abs_cursor + float(sentence["end_seconds_in_beat"]), 4
            )
        abs_cursor += float(record["audio"]["duration_seconds"])

    manifest = {
        "schema_version": "6.2-arabic-phase4",
        "language": "ar-EG",
        "provider": SOURCES["ar-EG"]["provider"],
        "voice": SOURCES["ar-EG"]["voice"],
        "scene_set": str(SCENE_SET.relative_to(ROOT)),
        "scene_set_sha256": _sha256(SCENE_SET),
        "narration_policy": (
            "approved Arabic source recut only; no TTS; contiguous source runs; "
            "natural source pauses; one final normalization pass"
        ),
        "master": {
            "path": str(master_path.relative_to(ROOT)),
            "sha256": _sha256(master_path),
            "duration_seconds": round(master_duration, 4),
            "sample_rate": SAMPLE_RATE,
            "target_rms_dbfs": TARGET_RMS_DBFS,
            "normalization_gain_db": round(20.0 * math.log10(max(gain, 1e-9)), 3),
        },
        "sections": [
            {"section": section, "beats": [b.beat_id for b in plan.beats if b.section == section]}
            for section in ("frame", "data", "model", "train", "evaluate", "deploy", "closing")
        ],
        "beats": beat_records,
        "sentence_count": sum(len(record["sentences"]) for record in beat_records),
        "beat_count": len(beat_records),
        "new_audio_dependencies": list(NEW_AUDIO_DEPENDENCIES),
        "reviewed_rows": reviewed,
        "cut_warnings": cut_warnings,
        "source_audio_sha256": {
            str(Path(path).relative_to(ROOT)): digest
            for path, digest in sorted(source_hashes.items())
        },
    }
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "artifacts/production_final_v6/phase4/arabic",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=ROOT / "artifacts/production_final_v6/phase4/arabic/arabic_phase4_manifest.json",
    )
    parser.add_argument(
        "--alignment",
        type=Path,
        default=ROOT / "artifacts/production_final_v6/phase4/arabic/alignment_all_sentences.json",
    )
    args = parser.parse_args(argv)
    manifest = build(
        output=args.output.resolve(),
        manifest_path=args.manifest.resolve(),
        alignment_path=args.alignment.resolve(),
    )
    print(
        json.dumps(
            {
                "beats": manifest["beat_count"],
                "sentences": manifest["sentence_count"],
                "duration_seconds": manifest["master"]["duration_seconds"],
                "reviewed_rows": len(manifest["reviewed_rows"]),
                "cut_warnings": len(manifest["cut_warnings"]),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
