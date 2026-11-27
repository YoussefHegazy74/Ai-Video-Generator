#!/usr/bin/env python
"""SUPERSEDED: new-TTS experiment for v2; not used by the final pilot.

The final v2 pilot re-cuts approved narration with
``generate_concept_pilot_v2_audio_approved.py``. This module is retained for
audit only.

Generate the approved-voice narration for the v2 concept-diversity pilot.

English uses the preserved Kokoro ``af_heart`` configuration. Egyptian Arabic
uses the preserved Gemini ``ar-eg-training-8`` configuration. Each teaching
concept is synthesized sentence by sentence so the visual timeline has exact
sentence boundaries without pretending to have word-level alignment.

Existing production, premium, professional-v3, and v1 pilot audio are never
touched. All output is written under
``artifacts/concept_visual_diversity_pilot_v2/``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import wave
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "src"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from ai_video_generator.core.settings import load_settings  # noqa: E402
from ai_video_generator.integrations.gemini_tts import GeminiTTSNarrator  # noqa: E402
from ai_video_generator.integrations.narration_synthesizer import (  # noqa: E402
    KokoroNarrator,
    _read_wav_mono,
    _trim_pcm_silence,
    _write_pcm_wav,
)
from ai_video_generator.integrations.provider_factory import build_narrator  # noqa: E402
from scripts.concept_pilot_v2_plan import CONCEPTS  # noqa: E402

OUTPUT = ROOT / "artifacts/concept_visual_diversity_pilot_v2"
SENTENCE_GAP_SECONDS = 0.28
HOLD_SECONDS = 2.5
TARGET_RMS_DBFS = -20.0
PEAK_CEILING_DBFS = -1.5


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _rms_dbfs(samples: np.ndarray) -> float:
    rms = float(np.sqrt(np.mean(np.square(samples, dtype=np.float64))))
    return 20.0 * np.log10(max(rms, 1e-9))


def _normalize(samples: np.ndarray) -> tuple[np.ndarray, float]:
    values = np.asarray(samples, dtype=np.float32).reshape(-1)
    current = _rms_dbfs(values)
    gain = 10.0 ** ((TARGET_RMS_DBFS - current) / 20.0)
    values = values * gain
    ceiling = 10.0 ** (PEAK_CEILING_DBFS / 20.0)
    peak = float(np.max(np.abs(values))) if values.size else 0.0
    if peak > ceiling:
        values = values * (ceiling / peak)
    return np.clip(values, -1.0, 1.0), _rms_dbfs(values)


def _write_sentence(
    raw: Path,
    destination: Path,
    *,
    trim_threshold_dbfs: float = -42.0,
) -> dict:
    samples, rate = _read_wav_mono(raw)
    trimmed = _trim_pcm_silence(
        samples, rate, threshold_dbfs=trim_threshold_dbfs, keep_ms=70
    )
    normalized, rms = _normalize(trimmed)
    _write_pcm_wav(destination, [normalized], rate)
    duration = normalized.size / float(rate)
    peak = float(np.max(np.abs(normalized))) if normalized.size else 0.0
    return {
        "path": str(destination.relative_to(ROOT)),
        "sha256": _sha256(destination),
        "duration_seconds": round(duration, 4),
        "sample_rate": rate,
        "rms_dbfs": round(rms, 2),
        "peak": round(peak, 4),
    }


def _concat_wavs(
    paths: list[Path],
    destination: Path,
    *,
    gaps: list[float],
    hold_seconds: float,
) -> dict:
    with wave.open(str(paths[0]), "rb") as handle:
        params = handle.getparams()
    frame_rate = params.framerate
    channels = params.nchannels
    width = params.sampwidth
    if channels != 1 or width != 2:
        raise RuntimeError("sentence clips must be mono 16-bit PCM")

    with wave.open(str(destination), "wb") as out:
        out.setparams(params)
        for index, path in enumerate(paths):
            with wave.open(str(path), "rb") as handle:
                out.writeframes(handle.readframes(handle.getnframes()))
            gap = gaps[index] if index < len(gaps) else 0.0
            if gap > 0:
                out.writeframes(b"\x00\x00" * int(frame_rate * gap))
        if hold_seconds > 0:
            out.writeframes(b"\x00\x00" * int(frame_rate * hold_seconds))

    with wave.open(str(destination), "rb") as handle:
        duration = handle.getnframes() / handle.getframerate()
    return {
        "path": str(destination.relative_to(ROOT)),
        "sha256": _sha256(destination),
        "duration_seconds": round(duration, 4),
        "sample_rate": frame_rate,
    }


def _content_identity(language: str, narrator_identity: dict) -> str:
    payload = {
        "language": language,
        "narrator": narrator_identity,
        "concepts": [
            {
                "concept_id": concept.concept_id,
                "sentences": list(concept.sentences(language)),
            }
            for concept in CONCEPTS
        ],
        "sentence_gap_seconds": SENTENCE_GAP_SECONDS,
        "hold_seconds": HOLD_SECONDS,
        "target_rms_dbfs": TARGET_RMS_DBFS,
        "peak_ceiling_dbfs": PEAK_CEILING_DBFS,
    }
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()


def _build_language(
    language: str,
    narrator,
    *,
    output: Path,
    force: bool,
) -> dict:
    identity = dict(getattr(narrator, "cache_identity", {}) or {})
    content_hash = _content_identity(language, identity)
    audio_root = output / "audio" / language
    raw_root = output / "audio" / "raw" / language
    audio_root.mkdir(parents=True, exist_ok=True)
    raw_root.mkdir(parents=True, exist_ok=True)

    clips: list[dict] = []
    concepts: list[dict] = []
    for concept in CONCEPTS:
        sentence_records = []
        sentence_paths: list[Path] = []
        for index, sentence in enumerate(concept.sentences(language), start=1):
            raw = raw_root / f"{concept.concept_id}_s{index}.wav"
            final = audio_root / f"{concept.concept_id}_s{index}.wav"
            text_hash = hashlib.sha256(sentence.encode("utf-8")).hexdigest()
            metadata_path = audio_root / f"{concept.concept_id}_s{index}.json"
            reuse = (
                not force
                and final.is_file()
                and metadata_path.is_file()
                and json.loads(metadata_path.read_text(encoding="utf-8")).get(
                    "text_sha256"
                )
                == text_hash
            )
            if not reuse:
                if raw.exists():
                    raw.unlink()
                narrator.synthesize(sentence, raw, timeout_seconds=600.0)
                record = _write_sentence(raw, final)
                record["text"] = sentence
                record["text_sha256"] = text_hash
                metadata_path.write_text(
                    json.dumps(record, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
            else:
                record = json.loads(metadata_path.read_text(encoding="utf-8"))
            sentence_records.append(record)
            sentence_paths.append(ROOT / record["path"])

        concept_audio = audio_root / f"{concept.concept_id}.wav"
        concatenated = _concat_wavs(
            sentence_paths,
            concept_audio,
            gaps=[SENTENCE_GAP_SECONDS] * (len(sentence_paths) - 1),
            hold_seconds=HOLD_SECONDS,
        )
        speech_seconds = sum(
            float(record["duration_seconds"]) for record in sentence_records
        ) + SENTENCE_GAP_SECONDS * (len(sentence_records) - 1)
        concepts.append(
            {
                "concept_id": concept.concept_id,
                "label": concept.label(language),
                "sentences": sentence_records,
                "audio": concatenated,
                "speech_seconds": round(speech_seconds, 4),
                "hold_seconds": HOLD_SECONDS,
                "event_seconds": round(speech_seconds + HOLD_SECONDS, 4),
            }
        )
        clips.extend(sentence_records)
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

    return {
        "language": language,
        "provider": getattr(narrator, "name", type(narrator).__name__),
        "cache_identity": identity,
        "content_sha256": content_hash,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "sentence_gap_seconds": SENTENCE_GAP_SECONDS,
        "hold_seconds": HOLD_SECONDS,
        "target_rms_dbfs": TARGET_RMS_DBFS,
        "concepts": concepts,
        "sentence_clip_count": len(clips),
    }


def _load_existing_manifest(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(OUTPUT))
    parser.add_argument("--force", action="store_true")
    parser.add_argument(
        "--language",
        choices=("en", "ar-EG", "both"),
        default="both",
    )
    args = parser.parse_args(argv)
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    manifest_path = output / "audio_manifest.json"
    manifest = _load_existing_manifest(manifest_path)
    manifest.setdefault("schema_version", "2.0")
    manifest.setdefault("languages", {})

    settings = load_settings(
        config_dir=ROOT / "config", project_root=ROOT, load_dotenv_file=True
    )
    languages = ("en", "ar-EG") if args.language == "both" else (args.language,)
    for language in languages:
        if language == "en":
            whiteboard = settings.provider.whiteboard
            narrator = KokoroNarrator(
                whiteboard.kokoro_model_path,
                whiteboard.kokoro_voices_path,
                voice=whiteboard.kokoro_voice,
                speed=whiteboard.kokoro_speed,
            )
            if not narrator.available():
                raise SystemExit("Kokoro model/voice files are unavailable")
            if narrator.voice != "af_heart":
                raise SystemExit(
                    f"English voice changed unexpectedly: {narrator.voice!r}"
                )
        else:
            narrator = build_narrator(settings, language)
            if not isinstance(narrator, GeminiTTSNarrator):
                raise SystemExit(
                    "Arabic narrator is not Gemini TTS; refusing to generate with "
                    f"unexpected provider {type(narrator).__name__}"
                )
            if narrator.voice != "ar-eg-training-8":
                raise SystemExit(
                    f"Arabic voice changed unexpectedly: {narrator.voice!r}"
                )
        manifest["languages"][language] = _build_language(
            language,
            narrator,
            output=output,
            force=args.force,
        )
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    total = sum(
        concept["event_seconds"]
        for language in manifest["languages"].values()
        for concept in language["concepts"]
    )
    print(
        json.dumps(
            {
                "manifest": str(manifest_path),
                "languages": list(manifest["languages"]),
                "summed_event_seconds": round(total, 2),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
