#!/usr/bin/env python
"""Cut the v2 pilot narration from the approved English and Arabic audio.

No TTS is called. Each of the three teaching beats is an actual approved
sentence. Sentence boundaries are estimated from transcript character
proportions and snapped to detected silences; this is sentence-level timing, not
word-level forced alignment.

All output is new and lives under
``artifacts/concept_visual_diversity_pilot_v2/audio_approved``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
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
    _read_wav_mono,
    _trim_pcm_silence,
    _write_pcm_wav,
)
from scripts.concept_pilot_v2_plan import CONCEPTS, SourceRef  # noqa: E402

OUTPUT = ROOT / "artifacts/concept_visual_diversity_pilot_v2"
SENTENCE_GAP_SECONDS = 0.28
HOLD_SECONDS = 3.0
TARGET_RMS_DBFS = -20.0
PEAK_CEILING_DBFS = -1.5
_SENTENCE_RE = re.compile(r"(?<=[.!?؟])\s+|\n+")

SOURCES = {
    "en": {
        "scene_set": ROOT
        / "artifacts/final_videos/machine-learning-english-professional-v3/scene_set.json",
        "audio_root": ROOT
        / "artifacts/visual_storytelling_upgrade/ml-english-30min-20261125-professional-v3-final/audio",
        "voice": "Kokoro af_heart",
        "provider": "kokoro",
    },
    "ar-EG": {
        "scene_set": ROOT
        / "artifacts/final_videos/machine-learning-arabic-professional-v3/scene_set.json",
        "audio_root": ROOT
        / "artifacts/visual_storytelling_upgrade/ml-arabic-30min-20261125-professional-v3-final/audio",
        "voice": "Gemini TTS ar-eg-training-8",
        "provider": "gemini_tts",
    },
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_RE.split(text) if part.strip()]


def _silences(audio: Path) -> list[tuple[float, float]]:
    result = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-nostats", "-i", str(audio),
            "-af", "silencedetect=noise=-35dB:d=0.10", "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    starts = [float(value) for value in re.findall(r"silence_start: ([0-9.]+)", result.stderr)]
    ends = [float(value) for value in re.findall(r"silence_end: ([0-9.]+)", result.stderr)]
    return list(zip(starts, ends))


def _snap(value: float, choices: list[float], tolerance: float) -> tuple[float, float] | None:
    if not choices:
        return None
    closest = min(choices, key=lambda item: abs(item - value))
    distance = abs(closest - value)
    if distance > tolerance:
        return None
    return closest, distance


def _find_sentence(payload: dict, ref: SourceRef, expected: str) -> tuple[dict, dict, str, int, int]:
    scene = next(item for item in payload["scenes"] if item["scene_id"] == ref.scene_id)
    segment = next(
        item for item in scene["narration_segments"] if item["segment_id"] == ref.segment_id
    )
    sentences = _sentences(segment["text"])
    for index, sentence in enumerate(sentences):
        if ref.marker.casefold() in sentence.casefold():
            if sentence != expected:
                raise RuntimeError(
                    f"plan/source mismatch for {ref.scene_id}/{ref.segment_id}: "
                    f"expected {expected!r}, source has {sentence!r}"
                )
            return scene, segment, sentence, index, len(sentences)
    raise RuntimeError(f"marker not found: {ref.marker!r}")


def _normalize(samples: np.ndarray) -> tuple[np.ndarray, float]:
    values = np.asarray(samples, dtype=np.float32).reshape(-1)
    rms = float(np.sqrt(np.mean(np.square(values, dtype=np.float64))))
    current = 20.0 * np.log10(max(rms, 1e-9))
    gain = 10.0 ** ((TARGET_RMS_DBFS - current) / 20.0)
    values = values * gain
    ceiling = 10.0 ** (PEAK_CEILING_DBFS / 20.0)
    peak = float(np.max(np.abs(values))) if values.size else 0.0
    if peak > ceiling:
        values = values * (ceiling / peak)
    values = np.clip(values, -1.0, 1.0)
    final_rms = float(np.sqrt(np.mean(np.square(values, dtype=np.float64))))
    return values, 20.0 * np.log10(max(final_rms, 1e-9))


def _extract_sentence(
    *,
    ref: SourceRef,
    expected: str,
    payload: dict,
    audio_root: Path,
    output: Path,
    ffmpeg: str,
) -> dict:
    scene, segment, sentence, index, count = _find_sentence(payload, ref, expected)
    source_audio = audio_root / f"{ref.scene_id}.wav"
    with wave.open(str(source_audio), "rb") as handle:
        scene_duration = handle.getnframes() / handle.getframerate()
    segments = scene["narration_segments"]
    estimates = [float(item.get("estimated_duration_seconds") or 0.0) for item in segments]
    total_est = max(1e-6, sum(estimates))
    segment_index = segments.index(segment)
    segment_start = scene_duration * sum(estimates[:segment_index]) / total_est
    segment_duration = scene_duration * estimates[segment_index] / total_est
    sentence_word_lengths = [
        max(1, len(part.split())) for part in _sentences(segment["text"])
    ]
    before_words = sum(sentence_word_lengths[:index])
    total_words = max(1, sum(sentence_word_lengths))
    expected_duration = segment_duration * sentence_word_lengths[index] / total_words
    estimate_start = segment_start + segment_duration * before_words / total_words
    estimate_end = estimate_start + expected_duration

    silences = _silences(source_audio)
    silence_starts = [start for start, _ in silences]
    silence_ends = [end for _, end in silences]
    snapped_start = _snap(estimate_start, silence_ends, 1.9)
    snapped_end = _snap(estimate_end, silence_starts, 2.1)
    start = snapped_start[0] if snapped_start else estimate_start
    end = snapped_end[0] if snapped_end else estimate_end
    # Move a little into the surrounding silence so soft phonemes are not cut.
    start = max(0.0, start - 0.06)
    end = min(scene_duration, end + 0.06)
    duration = end - start
    if duration < expected_duration * 0.62:
        # The snap landed on a pause inside the sentence. Fall back to the
        # nearest silence after the expected end, then to the model estimate.
        candidates = [
            value for value in silence_starts if start + expected_duration * 0.62 <= value <= start + expected_duration * 1.55
        ]
        if candidates:
            end = min(candidates) + 0.06
        else:
            end = min(scene_duration, estimate_end + 0.06)
    elif duration > expected_duration * 1.65:
        candidates = [
            value for value in silence_starts if start + expected_duration * 0.75 <= value <= start + expected_duration * 1.45
        ]
        if candidates:
            end = min(candidates) + 0.06
        else:
            end = min(scene_duration, estimate_end + 0.06)
    if end - start < 1.0:
        end = min(scene_duration, start + 1.0)
    if end - start > 25.0:
        end = start + 25.0

    raw = output / "raw" / ref.scene_id / f"{ref.segment_id}_{index}.wav"
    raw.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            ffmpeg, "-y", "-v", "error", "-ss", f"{start:.3f}",
            "-t", f"{end - start:.3f}", "-i", str(source_audio),
            "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(raw),
        ],
        check=True,
    )
    samples, rate = _read_wav_mono(raw)
    trimmed = _trim_pcm_silence(samples, rate, threshold_dbfs=-42.0, keep_ms=70)
    normalized, rms = _normalize(trimmed)
    final = output / "clips" / f"{ref.scene_id}_{ref.segment_id}_{index}.wav"
    final.parent.mkdir(parents=True, exist_ok=True)
    _write_pcm_wav(final, [normalized], rate)
    return {
        "sentence": sentence,
        "text_sha256": hashlib.sha256(sentence.encode("utf-8")).hexdigest(),
        "source_scene": ref.scene_id,
        "source_segment": ref.segment_id,
        "source_sentence_index": index,
        "source_sentence_count": count,
        "source_scene_start": round(start, 3),
        "source_scene_end": round(end, 3),
        "estimate_start": round(estimate_start, 3),
        "estimate_end": round(estimate_end, 3),
        "expected_duration_seconds": round(expected_duration, 3),
        "duration_ratio": round((end - start) / max(1e-9, expected_duration), 3),
        "start_snap_seconds": round(snapped_start[1], 3) if snapped_start else None,
        "end_snap_seconds": round(snapped_end[1], 3) if snapped_end else None,
        "boundary_method": "silence-snapped transcript estimate",
        "clip_path": str(final.relative_to(ROOT)),
        "clip_sha256": _sha256(final),
        "duration_seconds": round(normalized.size / float(rate), 4),
        "sample_rate": rate,
        "rms_dbfs": round(rms, 2),
        "peak": round(float(np.max(np.abs(normalized))), 4),
    }


def _concat(paths: list[Path], destination: Path, *, gaps: list[float], hold: float) -> dict:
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(OUTPUT / "audio_approved"))
    parser.add_argument("--language", choices=("en", "ar-EG", "both"), default="both")
    args = parser.parse_args(argv)
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit("ffmpeg is required")
    manifest_path = OUTPUT / "audio_approved_manifest.json"
    manifest = {
        "schema_version": "2.0",
        "narration_policy": "approved audio re-cut; no TTS audio used; no approved file modified",
        "sentence_gap_seconds": SENTENCE_GAP_SECONDS,
        "hold_seconds": HOLD_SECONDS,
        "target_rms_dbfs": TARGET_RMS_DBFS,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "languages": {},
    }
    languages = ("en", "ar-EG") if args.language == "both" else (args.language,)
    for language in languages:
        source = SOURCES[language]
        payload = json.loads(source["scene_set"].read_text(encoding="utf-8"))
        language_dir = output / language
        language_dir.mkdir(parents=True, exist_ok=True)
        concepts: list[dict] = []
        for concept in CONCEPTS:
            refs = concept.sources(language)
            expected = concept.sentences(language)
            records = [
                _extract_sentence(
                    ref=ref,
                    expected=text,
                    payload=payload,
                    audio_root=source["audio_root"],
                    output=language_dir,
                    ffmpeg=ffmpeg,
                )
                for ref, text in zip(refs, expected, strict=True)
            ]
            paths = [ROOT / record["clip_path"] for record in records]
            concept_audio = language_dir / f"{concept.concept_id}.wav"
            concatenated = _concat(
                paths,
                concept_audio,
                gaps=[SENTENCE_GAP_SECONDS] * (len(paths) - 1),
                hold=HOLD_SECONDS,
            )
            speech_seconds = sum(record["duration_seconds"] for record in records) + SENTENCE_GAP_SECONDS * (len(records) - 1)
            concepts.append(
                {
                    "concept_id": concept.concept_id,
                    "label": concept.label(language),
                    "sentences": records,
                    "audio": concatenated,
                    "speech_seconds": round(speech_seconds, 4),
                    "hold_seconds": HOLD_SECONDS,
                    "event_seconds": round(speech_seconds + HOLD_SECONDS, 4),
                }
            )
            print(
                json.dumps(
                    {
                        "language": language,
                        "concept": concept.concept_id,
                        "speech_seconds": round(speech_seconds, 2),
                        "event_seconds": round(speech_seconds + HOLD_SECONDS, 2),
                    },
                    ensure_ascii=False,
                ),
                flush=True,
            )
        used_scenes = sorted(
            {
                record["source_scene"]
                for concept in concepts
                for record in concept["sentences"]
            }
        )
        manifest["languages"][language] = {
            "language": language,
            "provider": source["provider"],
            "voice": source["voice"],
            "scene_set": str(source["scene_set"].relative_to(ROOT)),
            "scene_set_sha256": _sha256(source["scene_set"]),
            "audio_root": str(source["audio_root"].relative_to(ROOT)),
            "source_audio_sha256": {
                scene: _sha256(source["audio_root"] / f"{scene}.wav")
                for scene in used_scenes
            },
            "concepts": concepts,
        }
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    print(
        json.dumps(
            {
                "manifest": str(manifest_path),
                "languages": list(manifest["languages"]),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
