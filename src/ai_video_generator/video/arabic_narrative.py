"""Arabic-only Phase 4 narrative plan primitives.

The V6 production plan is a fixed 14 x 3 sentence structure.  Phase 4 needs a
different shape for Arabic: an opening frame, concepts with three to eight
approved-source sentences, and a closing frame.  This module keeps that shape
typed and validated without changing the V6 plan or its 42-row manifest.

Only approved-source sentences are represented here.  New narration is a
separate dependency and must never be smuggled into a plan as if it existed in
the source.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping, Sequence

SECTIONS: tuple[str, ...] = (
    "frame",
    "data",
    "model",
    "train",
    "evaluate",
    "deploy",
    "closing",
)

RAIL_SECTIONS: tuple[str, ...] = (
    "data",
    "model",
    "train",
    "evaluate",
    "deploy",
)

SECTION_LABELS_AR: Mapping[str, str] = {
    "frame": "الإطار",
    "data": "البيانات",
    "model": "الموديل",
    "train": "التدريب",
    "evaluate": "التقييم",
    "deploy": "النشر",
    "closing": "الخلاصة",
}

SENTENCE_RE = re.compile(r"(?<=[.!?؟])\s+|\n+")


@dataclass(frozen=True, slots=True)
class SentenceRef:
    """One sentence in the approved 30-minute source."""

    scene_id: str
    segment_id: str
    sentence_index: int

    def key(self) -> tuple[str, str, int]:
        return self.scene_id, self.segment_id, self.sentence_index


@dataclass(frozen=True, slots=True)
class ResolvedSentence:
    ref: SentenceRef
    text: str


@dataclass(frozen=True, slots=True)
class BeatSpec:
    """Declarative beat before source text is resolved."""

    beat_id: str
    section: str
    role: str
    label_ar: str
    title_ar: str
    focus_ar: str
    takeaway_ar: str
    composition: str
    # Each inner tuple is one contiguous source run.  Runs are concatenated in
    # order; sentences inside a run stay in one continuous source span.
    runs: tuple[tuple[SentenceRef, ...], ...]


@dataclass(frozen=True, slots=True)
class ResolvedBeat:
    spec: BeatSpec
    runs: tuple[tuple[ResolvedSentence, ...], ...]

    @property
    def beat_id(self) -> str:
        return self.spec.beat_id

    @property
    def section(self) -> str:
        return self.spec.section

    @property
    def sentences(self) -> tuple[ResolvedSentence, ...]:
        return tuple(sentence for run in self.runs for sentence in run)

    @property
    def text(self) -> str:
        return " ".join(sentence.text for sentence in self.sentences)


@dataclass(frozen=True, slots=True)
class ArabicLessonPlan:
    beats: tuple[ResolvedBeat, ...]
    case_by_beat: Mapping[str, str]

    @property
    def beat_by_id(self) -> dict[str, ResolvedBeat]:
        return {beat.beat_id: beat for beat in self.beats}

    @property
    def sentence_count(self) -> int:
        return sum(len(beat.sentences) for beat in self.beats)

    @property
    def total_words(self) -> int:
        return sum(len(sentence.text.split()) for beat in self.beats for sentence in beat.sentences)


def split_sentences(text: str) -> list[str]:
    return [part.strip() for part in SENTENCE_RE.split(text) if part.strip()]


def load_source_sentences(scene_set_path: Path | str) -> dict[SentenceRef, str]:
    """Resolve every sentence ref against the approved scene set."""
    import json

    payload = json.loads(Path(scene_set_path).read_text(encoding="utf-8"))
    scenes = {scene["scene_id"]: scene for scene in payload["scenes"]}
    resolved: dict[tuple[str, str, int], str] = {}
    for scene_id, scene in scenes.items():
        for segment in scene.get("narration_segments", []):
            segment_id = str(segment["segment_id"])
            for index, sentence in enumerate(split_sentences(segment["text"])):
                resolved[(scene_id, segment_id, index)] = sentence
    return resolved


def resolve_plan(
    specs: Sequence[BeatSpec],
    scene_set_path: Path | str,
    *,
    case_by_beat: Mapping[str, str],
) -> ArabicLessonPlan:
    source = load_source_sentences(scene_set_path)
    beats: list[ResolvedBeat] = []
    for spec in specs:
        runs: list[tuple[ResolvedSentence, ...]] = []
        for run in spec.runs:
            if not run:
                raise ValueError(f"{spec.beat_id}: empty source run")
            resolved_run: list[ResolvedSentence] = []
            for ref in run:
                try:
                    text = source[ref.key()]
                except KeyError as exc:
                    raise ValueError(
                        f"{spec.beat_id}: missing source {ref.scene_id}/"
                        f"{ref.segment_id}[{ref.sentence_index}]"
                    ) from exc
                resolved_run.append(ResolvedSentence(ref=ref, text=text))
            runs.append(tuple(resolved_run))
        beats.append(ResolvedBeat(spec=spec, runs=tuple(runs)))

    plan = ArabicLessonPlan(beats=tuple(beats), case_by_beat=dict(case_by_beat))
    errors = validate_plan(plan)
    if errors:
        raise ValueError("invalid Arabic Phase 4 plan:\n" + "\n".join(f"- {error}" for error in errors))
    return plan


def validate_plan(plan: ArabicLessonPlan) -> list[str]:
    errors: list[str] = []
    if not plan.beats:
        return ["plan has no beats"]

    seen_beat_ids: set[str] = set()
    seen_refs: set[tuple[str, str, int]] = set()
    section_positions: list[int] = []

    for beat in plan.beats:
        spec = beat.spec
        if not spec.beat_id:
            errors.append("beat with empty id")
        if spec.beat_id in seen_beat_ids:
            errors.append(f"duplicate beat id {spec.beat_id!r}")
        seen_beat_ids.add(spec.beat_id)
        if spec.section not in SECTIONS:
            errors.append(f"{spec.beat_id}: unknown section {spec.section!r}")
        else:
            section_positions.append(SECTIONS.index(spec.section))
        if not beat.runs:
            errors.append(f"{spec.beat_id}: no source runs")
        if not beat.sentences:
            errors.append(f"{spec.beat_id}: no sentences")
        for run in beat.runs:
            if not run:
                errors.append(f"{spec.beat_id}: empty run")
                continue
            refs = [sentence.ref for sentence in run]
            segments = {(ref.scene_id, ref.segment_id) for ref in refs}
            if len(segments) != 1:
                errors.append(f"{spec.beat_id}: run crosses source segments")
            indices = [ref.sentence_index for ref in refs]
            if indices != list(range(indices[0], indices[0] + len(indices))):
                errors.append(f"{spec.beat_id}: run indices are not consecutive: {indices}")
            for sentence in run:
                if not sentence.text.strip():
                    errors.append(f"{spec.beat_id}: empty sentence text")
                if sentence.ref.key() in seen_refs:
                    errors.append(f"{spec.beat_id}: duplicate source {sentence.ref.key()}")
                seen_refs.add(sentence.ref.key())
        if spec.beat_id not in plan.case_by_beat:
            errors.append(f"{spec.beat_id}: missing case-library entry")
        if not spec.focus_ar.strip():
            errors.append(f"{spec.beat_id}: empty focus")
        if not spec.takeaway_ar.strip():
            errors.append(f"{spec.beat_id}: empty takeaway")

    if section_positions != sorted(section_positions):
        errors.append("beat sections are not in narrative order")
    if plan.case_by_beat and set(plan.case_by_beat) != seen_beat_ids:
        errors.append("case-library keys do not match beat ids")
    return errors


__all__ = [
    "SECTIONS",
    "RAIL_SECTIONS",
    "SECTION_LABELS_AR",
    "SentenceRef",
    "ResolvedSentence",
    "BeatSpec",
    "ResolvedBeat",
    "ArabicLessonPlan",
    "split_sentences",
    "load_source_sentences",
    "resolve_plan",
    "validate_plan",
]
