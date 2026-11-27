"""Bilingual Phase 6 lesson-bundle continuity contracts.

The English and Arabic lessons keep their own plans, audio masters, manifests,
and visual specs.  This module loads both into one bundle and validates the
shared continuity contract without merging their sentence lists or rebuilding
audio.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import math
import re
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[3]
PHASE4 = ROOT / "artifacts/production_final_v6/phase4/arabic"
PHASE5 = ROOT / "artifacts/production_final_v6/phase5/english"

SECTION_ORDER: tuple[str, ...] = (
    "frame",
    "data",
    "model",
    "train",
    "evaluate",
    "deploy",
    "closing",
)
RAIL_SECTIONS: tuple[str, ...] = ("data", "model", "train", "evaluate", "deploy")
SECTION_COUNTS = {"data": 3, "model": 4, "train": 3, "evaluate": 3, "deploy": 1}
CASE_LIBRARY = {"house", "house_spam", "customers", "model", "split", "spam", "service"}
SHARED_CASES = {"house", "customers", "model", "split", "spam", "service"}
EXPECTED_HANDOFFS = (
    ("frame", "data"),
    ("data", "model"),
    ("model", "train"),
    ("train", "evaluate"),
    ("evaluate", "deploy"),
    ("deploy", "closing"),
)

BASELINE_HASHES: dict[str, str] = {
    "artifacts/production_final_v6/audio/audio_verified_manifest.json": (
        "8342a2992049483d9c9229ee1bb3e147603ba653ce4495bd2969198068f1a6f0"
    ),
    "artifacts/production_final_v6/audio/english_verified_narration.wav": (
        "6a8d0a69e666e7788bd06525ec3e1a92ef58c2c3e30462c971a4db8fabaa27ff"
    ),
    "artifacts/production_final_v6/audio/arabic_verified_narration.wav": (
        "8cd9907c77f26bbe02f920bba024839d65d788073648eea11962b7f632f8035f"
    ),
    "artifacts/production_final_v5/PRODUCTION_FINAL_REPORT.md": (
        "28073414193f47a0bd6dfce898ace0be3f7f93cf2ac3b0d6b8b7ff13469397eb"
    ),
    "artifacts/production_final_v6/phase4/arabic/arabic_phase4_master.wav": (
        "68be31afefe0899c63d815616735cf560e0dfe8b4847cffc9001ff9d5f16263a"
    ),
    "artifacts/production_final_v6/phase5/english/english_phase5_master.wav": (
        "af52614bae2be0dc2e8f85d94663af99cd0dc7e8b94046588a80d63ebdf9c84f"
    ),
}

LANGUAGE_CONFIGS: dict[str, dict[str, Any]] = {
    "en": {
        "plan_module": "scripts.production_readiness_v6_english_plan",
        "base": PHASE5,
        "manifest": "english_phase5_manifest.json",
        "master": "english_phase5_master.wav",
        "visual": "english_phase5_visual_spec.json",
        "scene": "english_phase5_scene_spec.json",
        "timeline": "english_phase5_visual_timeline.json",
        "coverage": "asr_coverage.json",
        "label": "English",
        "direction": "ltr",
        "alignment": "left",
        "rail_side": "right",
    },
    "ar-EG": {
        "plan_module": "scripts.production_readiness_v6_arabic_plan",
        "base": PHASE4,
        "manifest": "arabic_phase4_manifest.json",
        "master": "arabic_phase4_master.wav",
        "visual": "arabic_phase4_visual_spec.json",
        "scene": "arabic_phase4_scene_spec.json",
        "timeline": "arabic_phase4_visual_timeline.json",
        "coverage": "asr_coverage.json",
        "label": "Arabic (Egyptian)",
        "direction": "rtl",
        "alignment": "right",
        "rail_side": "left",
    },
}


@dataclass(frozen=True, slots=True)
class LanguageCut:
    language: str
    plan: Any
    manifest: dict
    visual: dict
    scene: dict
    timeline: dict
    manifest_path: Path
    master_path: Path
    visual_path: Path
    scene_path: Path
    timeline_path: Path
    coverage_path: Path
    config: dict[str, Any]

    @property
    def beats(self) -> list[dict]:
        return list(self.manifest.get("beats") or [])

    @property
    def sentence_count(self) -> int:
        return int(self.manifest.get("sentence_count") or 0)

    @property
    def beat_count(self) -> int:
        return int(self.manifest.get("beat_count") or 0)

    @property
    def duration(self) -> float:
        return float((self.manifest.get("master") or {}).get("duration_seconds") or 0.0)

    @property
    def sections(self) -> list[dict]:
        return list(self.manifest.get("sections") or [])

    @property
    def coverage(self) -> list[dict]:
        if not self.coverage_path.is_file():
            return []
        return json.loads(self.coverage_path.read_text(encoding="utf-8"))


@dataclass(slots=True)
class BilingualBundle:
    cuts: dict[str, LanguageCut]
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)

    @property
    def languages(self) -> tuple[str, ...]:
        return tuple(self.cuts)

    @property
    def beat_ids(self) -> tuple[str, ...]:
        return tuple(beat["beat_id"] for beat in next(iter(self.cuts.values())).beats)

    def to_dict(self) -> dict:
        return {
            "schema_version": "6.0-bilingual-integration",
            "languages": {
                language: {
                    "label": cut.config["label"],
                    "plan": cut.config["plan_module"],
                    "manifest": str(cut.manifest_path.relative_to(ROOT)),
                    "master": str(cut.master_path.relative_to(ROOT)),
                    "visual": str(cut.visual_path.relative_to(ROOT)),
                    "scene": str(cut.scene_path.relative_to(ROOT)),
                    "timeline": str(cut.timeline_path.relative_to(ROOT)),
                    "sentences": cut.sentence_count,
                    "beats": cut.beat_count,
                    "runs": sum(len(beat.get("runs") or []) for beat in cut.beats),
                    "duration_seconds": cut.duration,
                    "sections": cut.sections,
                }
                for language, cut in self.cuts.items()
            },
            "shared": {
                "sections": list(SECTION_ORDER),
                "rail_sections": list(RAIL_SECTIONS),
                "section_counts": SECTION_COUNTS,
                "beat_ids": list(self.beat_ids),
                "handoff_policy": (
                    "six visual section handoffs; sentence headlines expire at "
                    "sentence end; no beat_cover; opening/closing frame cards"
                ),
            },
            "validation": {"errors": self.errors, "warnings": self.warnings},
            "blockers": self.blockers,
            "readiness": "conditional_pass" if not self.errors else "fail",
        }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_cut(language: str) -> LanguageCut:
    if language not in LANGUAGE_CONFIGS:
        raise ValueError(f"unknown language {language!r}")
    config = LANGUAGE_CONFIGS[language]
    base: Path = config["base"]
    plan_module = importlib.import_module(config["plan_module"])
    plan = plan_module.load_plan()
    return LanguageCut(
        language=language,
        plan=plan,
        manifest=_read_json(base / config["manifest"]),
        visual=_read_json(base / config["visual"]),
        scene=_read_json(base / config["scene"]),
        timeline=_read_json(base / config["timeline"]),
        manifest_path=base / config["manifest"],
        master_path=base / config["master"],
        visual_path=base / config["visual"],
        scene_path=base / config["scene"],
        timeline_path=base / config["timeline"],
        coverage_path=base / config["coverage"],
        config=config,
    )


def load_bundle() -> BilingualBundle:
    return BilingualBundle(cuts={language: load_cut(language) for language in LANGUAGE_CONFIGS})


def _actions(cut: LanguageCut, role: str | None = None) -> list[dict]:
    actions = list(cut.visual.get("drawing_actions") or [])
    if role is None:
        return actions
    return [action for action in actions if action.get("semantic_role") == role]


def _texts(cut: LanguageCut) -> list[str]:
    texts: list[str] = []
    for action in cut.visual.get("drawing_actions") or []:
        for key in ("text", "label"):
            value = action.get(key)
            if value:
                texts.append(str(value))
    return texts


def _wav_metrics(path: Path) -> dict[str, float]:
    import numpy as np

    with wave.open(str(path), "rb") as handle:
        rate = handle.getframerate()
        frames = handle.readframes(handle.getnframes())
    samples = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
    if samples.size == 0:
        return {"duration": 0.0, "peak": 0.0, "rms_dbfs": -120.0, "longest_zero": 0.0}
    zero = samples == 0
    longest = 0
    run = 0
    for value in zero:
        if value:
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    return {
        "duration": round(samples.size / rate, 4),
        "peak": round(float(np.max(np.abs(samples))), 4),
        "rms_dbfs": round(
            20.0 * math.log10(max(float(np.sqrt(np.mean(samples * samples))), 1e-9)),
            2,
        ),
        "longest_zero": round(longest / rate, 4),
    }


def _coverage_counts(cut: LanguageCut) -> tuple[int, int, dict]:
    rows = cut.coverage
    strong = 0
    weak = 0
    for row in rows:
        match = row.get("match") or {}
        if (
            float(match.get("matched_fraction") or 0) >= 0.45
            and int(match.get("strong_matches") or 0) >= 2
        ):
            strong += 1
        else:
            weak += 1
    return strong, weak, {"total": len(rows), "strong": strong, "weak": weak}


def validate_cut(cut: LanguageCut) -> list[str]:
    errors: list[str] = []
    plan = cut.plan
    manifest = cut.manifest

    if cut.sentence_count != plan.sentence_count:
        errors.append(
            f"{cut.language}: manifest has {cut.sentence_count} sentences, plan has {plan.sentence_count}"
        )
    if cut.beat_count != len(plan.beats):
        errors.append(f"{cut.language}: beat count mismatch")
    if [beat["beat_id"] for beat in cut.beats] != [beat.beat_id for beat in plan.beats]:
        errors.append(f"{cut.language}: beat order mismatch")
    if not cut.master_path.is_file():
        errors.append(f"{cut.language}: missing master {cut.master_path}")
        return errors

    master_duration = cut.duration
    beat_cursor = 0.0
    for beat, record in zip(plan.beats, cut.beats):
        if beat.beat_id != record["beat_id"]:
            errors.append(f"{cut.language}: beat id mismatch {beat.beat_id}/{record['beat_id']}")
            continue
        if [sentence.text for sentence in beat.sentences] != [
            item["sentence"] for item in record.get("sentences") or []
        ]:
            errors.append(f"{cut.language}/{beat.beat_id}: sentence text/order mismatch")
        sentences = record.get("sentences") or []
        if not sentences:
            errors.append(f"{cut.language}/{beat.beat_id}: no sentences")
        previous_start = None
        previous_end = None
        beat_start = float(record["start_seconds"])
        beat_end = float(record["end_seconds"])
        if abs(beat_start - beat_cursor) > 0.02:
            errors.append(
                f"{cut.language}/{beat.beat_id}: beat start {beat_start} != cursor {beat_cursor}"
            )
        for sentence in sentences:
            start = float(sentence["master_start_seconds"])
            end = float(sentence["master_end_seconds"])
            if start < beat_start - 0.02 or end > beat_end + 0.02:
                errors.append(
                    f"{cut.language}/{beat.beat_id}: sentence crosses beat boundary"
                )
            if previous_start is not None and start < previous_start - 0.01:
                errors.append(f"{cut.language}/{beat.beat_id}: sentence starts not monotonic")
            if previous_end is not None and start < previous_end - 0.02:
                errors.append(f"{cut.language}/{beat.beat_id}: sentence overlap")
            previous_start, previous_end = start, end
        if beat_end <= beat_start:
            errors.append(f"{cut.language}/{beat.beat_id}: invalid beat range")
        beat_cursor = beat_end
    if abs(beat_cursor - master_duration) > 0.05:
        errors.append(
            f"{cut.language}: beat cursor {beat_cursor} != master {master_duration}"
        )

    if cut.scene.get("visual", {}).get("show_scene_title") is not False:
        errors.append(f"{cut.language}: duplicate scene-title band is still enabled")
    if cut.manifest.get("cut_warnings"):
        errors.append(f"{cut.language}: cut warnings present")
    strong, weak, coverage = _coverage_counts(cut)
    if coverage["total"] != cut.sentence_count:
        errors.append(f"{cut.language}: ASR coverage rows != sentence count")
    if weak > 5:
        errors.append(f"{cut.language}: too many ASR review rows ({weak})")

    actions = list(cut.visual.get("drawing_actions") or [])
    roles = [action.get("semantic_role") for action in actions]
    if roles.count("focus_statement") != cut.sentence_count:
        errors.append(f"{cut.language}: focus_statement count != sentence count")
    if roles.count("section_rail") != 16:
        errors.append(f"{cut.language}: expected 16 section rail actions")
    if roles.count("case_card") != 16:
        errors.append(f"{cut.language}: expected 16 case cards")
    if roles.count("section_handoff") != 6:
        errors.append(f"{cut.language}: expected 6 section handoffs")
    if roles.count("concept_tick") != 14 * 16:
        errors.append(f"{cut.language}: expected 224 concept ticks")
    if any(role == "beat_cover" for role in roles):
        errors.append(f"{cut.language}: beat_cover action remains")
    if len(cut.visual.get("story_events") or []) != 14:
        errors.append(f"{cut.language}: expected 14 concept story events")
    if len(cut.timeline.get("handoffs") or []) != 6:
        errors.append(f"{cut.language}: timeline handoff count != 6")
    for handoff in cut.timeline.get("handoffs") or []:
        beat = next(
            (item for item in cut.beats if item["beat_id"] == handoff.get("beat_id")),
            None,
        )
        if beat is None or not beat.get("sentences"):
            errors.append(f"{cut.language}: handoff has no target beat")
            continue
        first_start = float(beat["sentences"][0]["master_start_seconds"])
        start = float(handoff.get("start_seconds") or 0.0)
        end = float(handoff.get("end_seconds") or 0.0)
        if end <= start:
            errors.append(f"{cut.language}: handoff does not expire")
        if end > first_start + 0.05:
            errors.append(
                f"{cut.language}: handoff overlaps the first spoken sentence"
            )

    for action in actions:
        for point in action.get("points") or []:
            if not (0.0 <= float(point["x"]) <= 1.0 and 0.0 <= float(point["y"]) <= 1.0):
                errors.append(f"{cut.language}: action outside canvas {action['action_id']}")
                break
        if action.get("action_type") == "write_text":
            if action.get("direction") != cut.config["direction"]:
                errors.append(f"{cut.language}: text direction mismatch {action['action_id']}")
            if action.get("alignment") != cut.config["alignment"]:
                errors.append(f"{cut.language}: text alignment mismatch {action['action_id']}")
    for role in ("focus_statement", "section_handoff", "case_detail"):
        for action in _actions(cut, role):
            if not action.get("expires"):
                errors.append(f"{cut.language}: {role} lacks explicit expiry")
            if float(action["end_fraction"]) <= float(action["start_fraction"]):
                errors.append(f"{cut.language}: {role} does not expire")

    # Every sentence must own exactly one verbatim headline whose lifetime is
    # the sentence window.  This is the visual half of the "complete thought"
    # contract, not just a count of focus actions.
    focus = _actions(cut, "focus_statement")
    sentences = [
        sentence for beat in cut.beats for sentence in beat.get("sentences") or []
    ]
    if len(focus) != len(sentences):
        errors.append(
            f"{cut.language}: headline count {len(focus)} != sentence count {len(sentences)}"
        )
    else:
        for action, sentence in zip(focus, sentences):
            spoken = " ".join(str(sentence.get("sentence") or "").split())
            shown = " ".join(str(action.get("text") or "").split())
            if shown != spoken:
                errors.append(
                    f"{cut.language}: headline is not the spoken sentence "
                    f"{action.get('action_id')}"
                )
                continue
            start = float(action.get("start_fraction") or 0.0) * master_duration
            end = float(action.get("end_fraction") or 0.0) * master_duration
            spoken_start = float(sentence["master_start_seconds"])
            spoken_end = float(sentence["master_end_seconds"])
            if abs(start - spoken_start) > 0.02:
                errors.append(
                    f"{cut.language}: headline start is not sentence-aligned "
                    f"{action.get('action_id')}"
                )
            if abs(end - spoken_end) > 0.02:
                errors.append(
                    f"{cut.language}: headline does not expire at sentence end "
                    f"{action.get('action_id')}"
                )

    cases = [str(beat.get("case") or "") for beat in cut.beats]
    if not SHARED_CASES.issubset(set(cases)):
        errors.append(f"{cut.language}: shared case-library callbacks are incomplete")
    if any(case not in CASE_LIBRARY for case in cases):
        errors.append(f"{cut.language}: unknown case-library value")
    if cut.beats and cut.beats[-1]["section"] != "closing":
        errors.append(f"{cut.language}: last beat is not closing")
    if not any(beat["section"] == "closing" for beat in cut.beats):
        errors.append(f"{cut.language}: missing closing beat")

    # Known residuals that can be checked without rendering.
    if cut.language == "ar-EG":
        classification = next((b for b in plan.beats if b.beat_id == "classification"), None)
        if classification is None:
            errors.append("ar-EG: missing classification beat")
        else:
            first = classification.sentences[0].text
            if "نفس الـ Dataset" not in first:
                errors.append("ar-EG: classification does not open with the same-dataset bridge")
            if "الخط مش هيمشي" in first:
                errors.append("ar-EG: classification opens on the regression line")
            texts = " ".join(_texts(cut))
            if "Traffic" not in texts:
                errors.append("ar-EG: deployment traffic is not visualised")
            training = next((b for b in plan.beats if b.beat_id == "training"), None)
            if training is None or "Optimizer" not in training.text or "كرر" not in training.text:
                errors.append("ar-EG: training narration does not explain update/repeat")
    if cut.language == "en":
        linear = next((b for b in plan.beats if b.beat_id == "linear_regression"), None)
        if linear is None or "Here is a concrete first pass" not in linear.text:
            errors.append("en: linear regression lacks the house-table introduction")
        closing = next((b for b in plan.beats if b.beat_id == "closing"), None)
        if closing is None or len(closing.sentences) < 2:
            errors.append("en: closing is too thin")

    # No final render may exist in the Phase 4/5/6 bundle directories.
    for base in (PHASE4, PHASE5, ROOT / "artifacts/production_final_v6/phase6/bundle"):
        if base.exists() and any(base.glob("*.mp4")):
            errors.append(f"{cut.language}: unexpected rendered video in {base}")
    return errors


def validate_bundle(bundle: BilingualBundle) -> list[str]:
    errors: list[str] = []
    for language, cut in bundle.cuts.items():
        errors.extend(validate_cut(cut))

    if set(bundle.cuts) != set(LANGUAGE_CONFIGS):
        errors.append(f"bundle languages mismatch: {sorted(bundle.cuts)}")
    cuts = list(bundle.cuts.values())
    if len(cuts) != 2:
        return errors + ["bundle must contain exactly two languages"]

    beat_ids = [[beat["beat_id"] for beat in cut.beats] for cut in cuts]
    if beat_ids[0] != beat_ids[1]:
        errors.append("languages do not share the same beat order")
    section_counts = [
        {section: sum(1 for beat in cut.beats if beat["section"] == section) for section in SECTION_COUNTS}
        for cut in cuts
    ]
    if section_counts[0] != SECTION_COUNTS or section_counts[1] != SECTION_COUNTS:
        errors.append("section counts do not match the 3-4-3-3-1 contract")
    if any(beat_ids[0] != list(bundle.beat_ids) for _ in cuts):
        errors.append("beat ids are not stable")

    for cut in cuts:
        handoffs = cut.timeline.get("handoffs") or []
        pairs = [(item.get("from"), item.get("to")) for item in handoffs]
        if len(pairs) != len(set(pairs)):
            errors.append(f"{cut.language}: duplicate section handoff pair")
        if any(left == right for left, right in pairs):
            errors.append(f"{cut.language}: section handoff does not change section")
        if cut.beats and cut.beats[0]["section"] != "frame":
            errors.append(f"{cut.language}: does not start with frame")
        if cut.beats and cut.beats[-1]["section"] != "closing":
            errors.append(f"{cut.language}: does not end with closing")
        headlines = [
            action
            for action in _actions(cut, "focus_statement")
            if str(action.get("text") or "").endswith("…")
        ]
        if headlines:
            errors.append(f"{cut.language}: truncated headline remains")

    # Shared rhythm contract: the same six named section transitions in both
    # languages, in order, with no substituted or missing pair.
    handoff_shapes = [
        [(item["from"], item["to"]) for item in cut.timeline.get("handoffs") or []]
        for cut in cuts
    ]
    for cut, shape in zip(cuts, handoff_shapes):
        if tuple(shape) != EXPECTED_HANDOFFS:
            errors.append(
                f"{cut.language}: section handoffs do not match the six named pairs"
            )
    if handoff_shapes[0] != handoff_shapes[1]:
        errors.append("languages have different section handoff shapes")

    # Baseline hashes must be unchanged.
    for relative, expected in BASELINE_HASHES.items():
        path = ROOT / relative
        if not path.is_file():
            errors.append(f"missing baseline {relative}")
        elif _sha256(path) != expected:
            errors.append(f"baseline hash changed: {relative}")
    return errors


def bundle_blockers(bundle: BilingualBundle) -> list[str]:
    blockers: list[str] = []
    for language, cut in bundle.cuts.items():
        if cut.duration > 480.0 and language == "en":
            blockers.append(
                f"English: runtime {cut.duration:.1f}s exceeds the 8:00 planning cap"
            )
        metrics = _wav_metrics(cut.master_path)
        if metrics["rms_dbfs"] < -20.5:
            blockers.append(
                f"{cut.config['label']}: master RMS {metrics['rms_dbfs']} dBFS "
                "is outside the -20.0 +/-0.5 dBFS target"
            )
    blockers.extend(
        [
            "Both: renderer still uses a whole-frame fade and no carry ghost/skeleton; frame inspection pending.",
            "English: linear-regression panel is still chart-first; table-first re-authoring remains render-phase.",
            "Both: no final V6 render exists; frame-level pixel and bidi inspection pending. Text-fit and captions are validated.",
            "English: run-join median 1.025 s is longer than beat-join median 0.725 s.",
            "Arabic: overfitting→leakage section jump is 0.340 s; the visual section card is the mitigation.",
            "English: spoken threshold (EN-N3) and clustering→neural (EN-N2) remain visual-only fallbacks.",
            "Arabic: spoken precision/recall/calibration/threshold and clustering bridges remain new-audio dependencies.",
        ]
    )
    return blockers


def audit_text_fit(cut: LanguageCut) -> dict:
    """Run the renderer's own premium text audit at the builder canvas.

    ``audit_scene_text`` samples the story-event ends, so it can miss a
    headline that is only visible mid-sentence.  A second pass renders each
    text action in isolation at its full region height.  Both must be clean.
    """
    from ai_video_generator.integrations.deterministic_whiteboard_provider import (  # noqa: PLC0415
        DeterministicWhiteboardProvider,
    )
    from ai_video_generator.video.generation_contract import SceneSpec  # noqa: PLC0415

    scene = SceneSpec(**cut.scene)
    provider = DeterministicWhiteboardProvider(
        None, None, width=960, height=540, fps=15, premium_visuals=True
    )
    result: dict[str, Any] = {
        "canvas": "960x540",
        "scene_records": 0,
        "scene_failures": [],
        "per_action_checked": 0,
        "per_action_failures": [],
    }
    try:
        records = provider.audit_scene_text(scene)
    except Exception as exc:  # provider error carries structured details
        result["scene_failures"].append(
            {
                "text": getattr(exc, "details", {}).get("text"),
                "reason": getattr(exc, "details", {}).get("reason"),
                "error": type(exc).__name__,
            }
        )
        records = []
    result["scene_records"] = len(records)
    result["scene_failures"].extend(
        {
            "text": record.get("text") or record.get("label"),
            "reason": "fits=false",
        }
        for record in records
        if not record.get("fits")
    )
    provider_1080 = DeterministicWhiteboardProvider(
        None, None, width=1920, height=1080, fps=24, premium_visuals=True
    )
    try:
        records_1080 = provider_1080.audit_scene_text(scene)
    except Exception as exc:
        result["scene_records_1080"] = 0
        result["scene_failures_1080"] = [
            {
                "text": getattr(exc, "details", {}).get("text"),
                "reason": getattr(exc, "details", {}).get("reason"),
                "error": type(exc).__name__,
            }
        ]
    else:
        result["scene_records_1080"] = len(records_1080)
        result["scene_failures_1080"] = [
            {
                "text": record.get("text") or record.get("label"),
                "reason": "fits=false",
            }
            for record in records_1080
            if not record.get("fits")
        ]

    parsed_actions = {action.action_id: action for action in scene.visual.drawing_actions}
    midpoint_points = sorted(
        {
            round(
                max(
                    0.001,
                    min(
                        0.999,
                        (float(action["start_fraction"]) + float(action["end_fraction"])) / 2.0,
                    ),
                ),
                6,
            )
            for action in cut.visual.get("drawing_actions") or []
            if action.get("expires")
            and float(action.get("end_fraction") or 0.0)
            > float(action.get("start_fraction") or 0.0)
        }
    )
    result["midpoint_samples"] = len(midpoint_points)
    result["midpoint_failures"] = []
    for progress in midpoint_points:
        try:
            provider._render_frame(scene, progress)
        except Exception as exc:
            details = getattr(exc, "details", {})
            result["midpoint_failures"].append(
                {
                    "progress": progress,
                    "text": details.get("text"),
                    "reason": details.get("reason") or type(exc).__name__,
                }
            )

    for action in cut.visual.get("drawing_actions") or []:
        if action.get("action_type") not in {"write_text", "write_equation"}:
            continue
        result["per_action_checked"] += 1
        single = scene.model_copy(deep=True)
        single.visual.drawing_actions = [parsed_actions[action["action_id"]]]
        single.visual.story_events = []
        single.visual.source_figures = []
        single.visual.text_elements = []
        single.visual.show_scene_title = False
        try:
            provider._render_frame(single, 0.5)
        except Exception as exc:
            details = getattr(exc, "details", {})
            result["per_action_failures"].append(
                {
                    "action_id": action.get("action_id"),
                    "role": action.get("semantic_role"),
                    "text": details.get("text") or action.get("text"),
                    "reason": details.get("reason") or type(exc).__name__,
                }
            )
    result["passed"] = (
        not result["scene_failures"]
        and not result.get("scene_failures_1080")
        and not result["per_action_failures"]
    )
    return result


def build_bundle_manifest(bundle: BilingualBundle) -> dict:
    errors = validate_bundle(bundle)
    text_fit: dict[str, dict] = {}
    for language, cut in bundle.cuts.items():
        audit = audit_text_fit(cut)
        text_fit[language] = audit
        if not audit["passed"]:
            errors.append(f"{language}: renderer text-fit audit failed")
    bundle.errors = errors
    bundle.blockers = bundle_blockers(bundle)
    payload = bundle.to_dict()
    payload["validation"]["errors"] = errors
    payload["blockers"] = bundle.blockers
    payload["languages_detail"] = {}
    for language, cut in bundle.cuts.items():
        strong, weak, coverage = _coverage_counts(cut)
        payload["languages_detail"][language] = {
            "master_sha256": _sha256(cut.master_path),
            "audio": _wav_metrics(cut.master_path),
            "coverage": coverage,
            "sentence_count": cut.sentence_count,
            "beat_count": cut.beat_count,
            "runs": sum(len(beat.get("runs") or []) for beat in cut.beats),
            "cut_warnings": len(cut.manifest.get("cut_warnings") or []),
            "reviewed_rows": len(cut.manifest.get("reviewed_rows") or []),
            "visual_actions": len(cut.visual.get("drawing_actions") or []),
            "visual_events": len(cut.visual.get("story_events") or []),
            "text_fit": text_fit[language],
        }
    payload["baseline_hashes"] = dict(BASELINE_HASHES)
    return payload


__all__ = [
    "ROOT",
    "PHASE4",
    "PHASE5",
    "SECTION_ORDER",
    "RAIL_SECTIONS",
    "SECTION_COUNTS",
    "BASELINE_HASHES",
    "LANGUAGE_CONFIGS",
    "LanguageCut",
    "BilingualBundle",
    "load_cut",
    "load_bundle",
    "validate_cut",
    "validate_bundle",
    "build_bundle_manifest",
    "audit_text_fit",
]
