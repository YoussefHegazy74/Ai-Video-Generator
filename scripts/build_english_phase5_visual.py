#!/usr/bin/env python
"""Build the English Phase 5 visual continuity plan (no render).

The output is a validated ``VisualSpec`` plus a ``SceneSpec`` and a compact
timeline.  It implements the English-only presentation changes that do not need
new narration:

* right-column RTL reading path, panel on the left;
* five-station section rail with 14 concept ticks;
* current-sentence headline;
* active case card (house / customers / model / split / spam / service);
* section handoff chips during the first part of a new section;
* the existing concept composition moved into the left panel.

No video is rendered.  The renderer still needs a Phase 4 inspection pass.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "src"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from ai_video_generator.integrations.visual_storytelling import (  # noqa: E402
    _Builder,
    _panel_fill,
    _professional_composition,
    _terms,
    _text_action,
)
from ai_video_generator.video.english_narrative import (  # noqa: E402
    RAIL_SECTIONS,
    SECTION_LABELS_EN,
)
from ai_video_generator.video.concept_registry import concept_by_id  # noqa: E402
from ai_video_generator.video.generation_contract import (  # noqa: E402
    DrawingRegion,
    SceneSpec,
    VisualSpec,
)
from scripts.production_readiness_v6_english_plan import load_plan  # noqa: E402

WIDTH = 960
HEIGHT = 540
FPS = 15

_TITLE_R = DrawingRegion(
    region_id="en-title", kind="title", x=0.045, y=0.030, width=0.43, height=0.070
)
_KICKER_R = DrawingRegion(
    region_id="en-kicker", kind="content", x=0.045, y=0.150, width=0.43, height=0.075
)
_HEADLINE_R = DrawingRegion(
    region_id="en-headline", kind="content", x=0.045, y=0.235, width=0.43, height=0.235
)
_CASE_R = DrawingRegion(
    region_id="en-case", kind="content", x=0.045, y=0.665, width=0.22, height=0.125
)
_RAIL = DrawingRegion(
    region_id="en-rail", kind="content", x=0.045, y=0.885, width=0.91, height=0.070
)
_HANDOFF = DrawingRegion(
    region_id="en-handoff", kind="content", x=0.045, y=0.885, width=0.91, height=0.070
)
_DETAIL_CHIP = DrawingRegion(
    region_id="en-detail-chip", kind="content", x=0.045, y=0.480, width=0.43, height=0.140
)

_TICK_START_X = 0.060
_TICK_END_X = 0.940
_TICK_Y = 0.963
_TICK_W = 0.010
_TICK_H = 0.012

CASE_LABELS = {
    "house": "House table",
    "house_spam": "House / Spam",
    "customers": "Customers",
    "model": "Model",
    "split": "Clean split",
    "spam": "Spam",
    "service": "Service",
}

HEADLINE_OVERRIDES: dict[str, str] = {}

DETAIL_CHIPS_BY_BEAT: dict[str, tuple[tuple[str, str], ...]] = {
    "data_collection": (
        ("Split into training", "Training / Validation / Test"),
    ),
    "data_preprocessing": (
        ("Data quality and bias", "Back to inspection: quality before split"),
        ("Data quality and bias", "Data quality / bias"),
        ("Labels can be wrong", "Label error"),
        ("Features can be missing", "Missing feature / site difference"),
        ("summer photographs", "Season shift: summer to winter"),
    ),
    "clustering": (
        ("Clustering groups samples", "Similar = close in feature space"),
    ),
    "linear_regression": (
        ("The table has one row", "House table: one row per house"),
        ("The features are", "Features: size, age, distance, rooms"),
        ("The label is the sale price", "Label: sale price"),
        ("We split the rows", "Split: train / test"),
        ("We fit a simple", "Fit: line on training rows"),
        ("The mean absolute error", "MAE: average error in price currency"),
    ),
    "classification": (
        ("A classification model might learn a boundary", "Spam boundary: the label changes the task"),
    ),
    "training": (
        ("Take one mini-batch", "Mini-batch = a small group of examples"),
        ("The optimiser updates", "Update = step opposite the gradient"),
    ),
    "calibration": (
        ("Calibration asks", "Calibration = probability vs observed frequency"),
        ("A model can rank", "Ranking = order by score"),
    ),
    "precision_recall": (
        ("The model predicts spam", "Cutoff = decision threshold"),
        ("Precision is", "Precision = TP / (TP + FP)"),
        ("Recall is", "Recall = TP / (TP + FN)"),
    ),
    "closing": (
        ("A larger model", "Larger model ≠ automatically better · test score ≠ trustworthy"),
        ("The goal is not", "Monitor → detect drift → retrain"),
        ("The goal is not", "Rail: DATA · MODEL · TRAIN · EVALUATE · DEPLOY"),
    ),
    "deployment": (
        ("Deployment adds", "Latency · Traffic · Privacy · Monitoring"),
        ("transaction mix", "Drift: holiday / payment method / inputs"),
        ("retraining trigger", "Retraining: validation + shadow testing"),
        ("retraining trigger", "Shadow test = run beside old model"),
        ("Rollback", "Rollback"),
    ),
    "neural_network": (
        ("The weights and biases", "Weights = importance · Bias = offset"),
        ("The optimiser updates", "Optimizer = update rule"),
    ),
    "leakage": (
        ("Reusing the test set", "Tuning = choosing settings"),
    ),
}

RELATIONSHIPS_BY_BEAT: dict[str, tuple[str, ...]] = {
    "opening": ("model learns a relationship from examples", "evaluation uses unseen data"),
    "dataset": ("rows are samples", "columns are features", "label is the target"),
    "data_collection": ("workflow starts with a problem", "split before preprocessing"),
    "data_preprocessing": ("missing values need treatment", "document data sources"),
    "linear_regression": ("fit a line to training rows", "measure error on test rows"),
    "classification": ("same dataset can serve two tasks", "boundary separates classes"),
    "clustering": ("no labels", "groups form by similarity"),
    "neural_network": ("layers transform inputs", "weights are parameters"),
    "training": ("loss measures error", "optimizer updates weights", "repeat batches"),
    "gradient_descent": ("gradient points downhill", "learning rate sets step size"),
    "overfitting": ("validation loss exposes overfitting", "generalization is the goal"),
    "leakage": ("test data must stay unseen", "fit preprocessing on training only"),
    "precision_recall": ("precision and recall answer different error questions", "metric choice follows error cost"),
    "calibration": ("predicted probability should match observed frequency", "ranking is not calibration"),
    "deployment": ("deployment adds latency and monitoring", "drift requires retraining"),
    "closing": ("evaluate on unseen data", "monitor quality and bias"),
}

COMPOSITION_KIND = {
    "emphasis": "emphasis",
    "dataset": "dataset",
    "data_collection": "data_collection",
    "preprocessing": "preprocessing",
    "regression": "regression",
    "classification": "classification",
    "clustering": "clustering",
    "network": "network",
    "training_loop": "training_loop",
    "gradient_descent": "gradient_descent",
    "loss_curve": "loss_curve",
    "leakage": "leakage",
    "precision_recall": "precision_recall",
    "calibration": "calibration",
    "deployment": "deployment",
    "house": "house",
    "generalization": "generalization",
    "summary": "summary",
    "workflow": "workflow",
}


def _rail_text(beat_index: int, section: str, total: int) -> str:
    parts = []
    for station in RAIL_SECTIONS:
        label = SECTION_LABELS_EN[station]
        if section == station:
            parts.append(f"▸ {label}")
        elif section == "closing" or (
            RAIL_SECTIONS.index(section) > RAIL_SECTIONS.index(station)
            if section in RAIL_SECTIONS
            else False
        ):
            parts.append(f"✓ {label}")
        else:
            parts.append(label)
    return "  ·  ".join(parts)


def _headline(text: str, limit: int = 120) -> str:
    # Keep the complete sentence.  Truncating the dominant line with an
    # ellipsis makes a complete spoken claim look unfinished on the board.
    return " ".join(text.split())


def _map_time(value: float, anchors: list[tuple[float, float]]) -> float:
    value = max(0.0, min(1.0, value))
    for (left_x, left_y), (right_x, right_y) in zip(anchors, anchors[1:]):
        if left_x <= value <= right_x:
            span = max(1e-9, right_x - left_x)
            return left_y + (value - left_x) / span * (right_y - left_y)
    return anchors[-1][1]


# Manual semantic anchors for paraphrased composition labels that do not share
# a literal token with the spoken sentence.  The longest matching fragment wins.
ANCHOR_OVERRIDES: dict[str, tuple[tuple[str, int], ...]] = {
    "dataset": (("Sample", 1), ("Feature", 2), ("Label", 3)),
    "data_preprocessing": (
        ("quality", 0), ("bias", 0), ("missing", 2), ("summer", 3), ("Clear scope", 4),
    ),
    "linear_regression": (
        ("Here is", 1), ("table", 2), ("price", 3), ("Label", 3),
        ("split", 4), ("fit", 5), ("MAE", 6),
    ),
    "classification": (
        ("price", 2), ("band", 2), ("boundary", 3), ("new", 3),
        ("class", 3), ("line", 3),
    ),
    "neural_network": (
        ("Weights", 1), ("Bias", 1), ("Forward", 2), ("Backprop", 3),
        ("Optimizer", 4), ("cycle", 5),
    ),
    "training": (
        ("Training is the process", 0), ("small training loop", 1),
        ("loss", 2), ("random", 3), ("batch", 4), ("gradient", 5),
        ("Backward", 5), ("update", 6), ("repeat", 7),
    ),
    "gradient_descent": (
        ("loss", 0), ("gradient", 1), ("learning rate", 2),
        ("too large", 3), ("too small", 4),
    ),
    "overfitting": (
        ("Overfitting", 0), ("Underfitting", 1), ("capacity", 3),
        ("Generalization", 4), ("central goal", 5),
    ),
    "leakage": (
        ("test set", 1), ("Reusing", 2), ("Leakage", 3),
        ("pipeline", 5), ("scores", 6),
    ),
    "precision_recall": (
        ("spam", 2), ("Precision", 7), ("Recall", 8), ("Accuracy", 9),
        ("Cutoff", 2),
    ),
    "calibration": (("Calibration", 0), ("rank", 1)),
    "deployment": (
        ("latency", 1), ("traffic", 1), ("logging", 2), ("drift", 3),
        ("decay", 4), ("retrain", 5), ("Rollback", 6),
    ),
    "closing": (("larger", 0), ("goal", 1)),
}

_STOPWORDS = {
    "ال", "في", "من", "على", "عن", "إلى", "الى", "مع", "أن", "ان", "إن",
    "اللي", "التي", "الذي", "هو", "هي", "ده", "دي", "دا", "و", "أو", "او",
    "the", "and", "for", "with", "from", "that", "this", "into", "your",
}


def _content_tokens(text: str) -> set[str]:
    tokens = re.findall(r"[\w\u0600-\u06ff]+", text.casefold())
    return {token for token in tokens if len(token) > 2 and token not in _STOPWORDS}


def _action_area(action) -> float:
    points = action.points or []
    if len(points) < 2:
        return 0.0
    xs = [point.x for point in points]
    ys = [point.y for point in points]
    return max(0.0, (max(xs) - min(xs)) * (max(ys) - min(ys)))


def _semantic_sentence_index(
    action, sentences: list[dict], beat_id: str
) -> int | None:
    """Match a small label/annotation to the sentence that names it."""
    if _action_area(action) > 0.12:
        return None
    label = " ".join(part for part in (action.label, action.text) if part)
    overrides = ANCHOR_OVERRIDES.get(beat_id, ())
    for fragment, index in sorted(overrides, key=lambda item: -len(item[0])):
        if fragment.casefold() in label.casefold():
            return index
    tokens = _content_tokens(label)
    if not tokens:
        return None
    best_index: int | None = None
    best_score = 0
    for index, sentence in enumerate(sentences):
        score = len(tokens & _content_tokens(str(sentence["sentence"])))
        if score > best_score:
            best_index = index
            best_score = score
    return best_index if best_score >= 1 else None


def _schedule_composition_actions(
    builder: _Builder,
    start_index: int,
    *,
    record: dict,
    total_seconds: float,
) -> None:
    """Map beat-relative composition progress onto the spoken sentence windows.

    ``_professional_composition`` builds the diagram across the whole beat.  A
    split chip drawn at raw progress 0.45 would appear in the middle of the beat
    even if the split is spoken at sentence 5.  This remaps each action's raw
    start/end through the beat's sentence boundaries.
    """
    sentences = record.get("sentences") or []
    if not sentences:
        return
    beat_start = float(record["start_seconds"])
    beat_end = float(record["end_seconds"])
    beat_span = max(1e-6, beat_end - beat_start)
    anchors: list[tuple[float, float]] = []
    count = len(sentences)
    for index, sentence in enumerate(sentences):
        anchors.append(
            (index / count, float(sentence["master_start_seconds"]))
        )
        anchors.append(
            ((index + 1) / count, float(sentence["master_end_seconds"]))
        )
    # Reserve a readable completed-diagram hold.  The old builder did this
    # through _CONTENT_COMPLETE_FRACTION; the Phase 4 scheduler must do it
    # explicitly because composition actions can otherwise run to the last
    # sentence boundary.
    hold_reserve = min(6.0, max(2.05, beat_span * 0.08 + 0.05))
    latest_end = max(beat_start + 0.55, beat_end - hold_reserve)
    windows = [
        (float(sentence["master_start_seconds"]), float(sentence["master_end_seconds"]))
        for sentence in sentences
    ]
    pending: list[tuple[object, float, float]] = []
    semantic_groups: dict[int, list[tuple[object, float, float]]] = {}
    for action in builder.actions[start_index:]:
        raw_start = (action.start_fraction * total_seconds - beat_start) / beat_span
        raw_end = (action.end_fraction * total_seconds - beat_start) / beat_span
        semantic_index = _semantic_sentence_index(
            action, sentences, str(record.get("beat_id", ""))
        )
        if semantic_index is not None and not (0 <= semantic_index < len(windows)):
            semantic_index = None
        if semantic_index is None:
            pending.append((action, raw_start, raw_end))
        else:
            semantic_groups.setdefault(semantic_index, []).append(
                (action, raw_start, raw_end)
            )

    # Unmatched geometry follows the beat's proportional sentence mapping.
    for action, raw_start, raw_end in pending:
        mapped_start = _map_time(raw_start, anchors)
        mapped_end = _map_time(raw_end, anchors)
        if mapped_start > latest_end - 0.05:
            mapped_start = max(beat_start, latest_end - 0.55)
            mapped_end = latest_end
        mapped_end = min(mapped_end, latest_end)
        if mapped_end < mapped_start + 0.55:
            mapped_end = min(latest_end, mapped_start + 0.55)
        if mapped_end <= mapped_start:
            mapped_start = max(beat_start, mapped_end - 0.05)
        action.start_fraction = round(mapped_start / total_seconds, 6)
        action.end_fraction = round(mapped_end / total_seconds, 6)

    # Matched labels/annotations are placed inside the sentence that names
    # them.  Multiple labels for one sentence are distributed across its
    # window in their original composition order.
    for semantic_index, items in semantic_groups.items():
        sentence_start, sentence_end = windows[semantic_index]
        sentence_span = max(0.1, sentence_end - sentence_start)
        items.sort(key=lambda item: item[1])
        item_count = len(items)
        for slot, (action, _raw_start, _raw_end) in enumerate(items):
            fraction = 0.10 + 0.75 * (slot / max(1, item_count))
            mapped_start = sentence_start + sentence_span * fraction
            mapped_end = min(
                sentence_end,
                mapped_start + max(0.55, sentence_span * 0.55 / max(1, item_count)),
            )
            mapped_end = min(mapped_end, latest_end)
            if mapped_start > latest_end - 0.55:
                mapped_start = max(sentence_start, latest_end - 0.55)
                mapped_end = min(sentence_end, latest_end)
            if mapped_end <= mapped_start:
                mapped_start = max(beat_start, mapped_end - 0.05)
                mapped_end = min(latest_end, mapped_start + 0.05)
            action.start_fraction = round(mapped_start / total_seconds, 6)
            action.end_fraction = round(mapped_end / total_seconds, 6)


def build_visual(manifest: dict, output: Path) -> tuple[VisualSpec, SceneSpec, dict]:
    plan = load_plan()
    total_seconds = float(manifest["master"]["duration_seconds"])
    builder = _Builder("english-phase5", reveal_fraction=0.85)
    timeline: list[dict] = []
    handoffs: list[dict] = []
    previous_section: str | None = None
    concept_ids = [
        beat.beat_id for beat in plan.beats if beat.section in RAIL_SECTIONS
    ]

    for index, (beat, record) in enumerate(zip(plan.beats, manifest["beats"]), start=1):
        if beat.beat_id != record["beat_id"]:
            raise RuntimeError(
                f"plan/manifest beat mismatch at {index}: {beat.beat_id} != {record['beat_id']}"
            )
        start = float(record["start_seconds"]) / total_seconds
        end = float(record["end_seconds"]) / total_seconds
        segment_id = f"en-{index:02d}"
        beat_start = float(record["start_seconds"])
        beat_end = float(record["end_seconds"])
        beat_span = max(1e-6, beat_end - beat_start)
        definition = concept_by_id(beat.beat_id)
        event_concept_id = "dataset" if beat.beat_id == "data_preprocessing" else beat.beat_id
        composition_kind = COMPOSITION_KIND.get(beat.spec.composition, "emphasis")

        # Panel background and concept composition live on the left for English.
        before_panel = len(builder.actions)
        _panel_fill(
            builder,
            event_id=f"en-{index}-bg",
            segment_id=segment_id,
            start=start,
            end=end,
            instant=True,
            fill="#FFFFFF",
            border="#DCE3EE",
        )

        # Right-column RTL title/kicker/case/rail.  These are navigation or
        # labels already grounded in the beat, not new teaching steps.
        _text_action(
            builder,
            event_id=f"en-{index}-title",
            segment_id=segment_id,
            text=beat.spec.title_en,
            start=start,
            end=end,
            language="en",
            region=_TITLE_R,
            semantic_role="focus_kicker",
            instant=True,
        )
        concept_position = (
            concept_ids.index(beat.beat_id) + 1
            if beat.beat_id in concept_ids
            else None
        )
        kicker_text = (
            f"{SECTION_LABELS_EN[beat.section]} · {concept_position}/14"
            if concept_position is not None
            else SECTION_LABELS_EN[beat.section]
        )
        _text_action(
            builder,
            event_id=f"en-{index}-kicker",
            segment_id=segment_id,
            text=kicker_text,
            start=start,
            end=end,
            language="en",
            region=_KICKER_R,
            semantic_role="focus_kicker",
            instant=True,
        )
        _text_action(
            builder,
            event_id=f"en-{index}-case",
            segment_id=segment_id,
            text=CASE_LABELS.get(record["case"], record["case"]),
            start=start,
            end=end,
            language="en",
            region=_CASE_R,
            semantic_role="case_card",
            instant=True,
        )
        _text_action(
            builder,
            event_id=f"en-{index}-rail",
            segment_id=segment_id,
            text=_rail_text(index, beat.section, len(plan.beats)),
            start=start,
            end=end,
            language="en",
            region=_RAIL,
            semantic_role="section_rail",
            instant=True,
        )

        # 14 concept ticks.  They are re-emitted for every beat so the
        # renderer's beat-boundary culling cannot remove the progress rail.
        if beat.beat_id in concept_ids:
            current_tick = concept_ids.index(beat.beat_id) + 1
        elif beat.section == "closing":
            current_tick = len(concept_ids)
        else:
            current_tick = 0
        spacing = (_TICK_END_X - _TICK_START_X) / max(1, len(concept_ids) - 1)
        for tick_index in range(1, len(concept_ids) + 1):
            # English rail reads right-to-left: tick 1 is the rightmost.
            tick_x = _TICK_START_X + spacing * (tick_index - 1)
            if tick_index == current_tick:
                fill = "#1D4ED8"
            elif tick_index < current_tick:
                fill = "#16A34A"
            else:
                fill = "#CBD5E1"
            builder.add_event(
                segment_id=segment_id,
                start=start,
                end=end,
                objective=f"Concept progress tick {tick_index}",
                visual_type="concept",
                key_terms=(),
                excerpt="",
                instant=True,
                actions=[
                    (
                        f"tick-{tick_index}",
                        {
                            "kind": "draw_rectangle",
                            "points": [
                                (tick_x, _TICK_Y),
                                (tick_x + _TICK_W, _TICK_Y + _TICK_H),
                            ],
                            "fill": fill,
                            "color": "#FFFFFF",
                            "stroke_width": 0.5,
                            "t0": 0.0,
                            "t1": 0.0,
                            "semantic_role": "concept_tick",
                        },
                    )
                ],
            )

        if previous_section is not None and previous_section != beat.section:
            handoff_text = (
                f"{SECTION_LABELS_EN[previous_section]} ✓ → "
                f"{SECTION_LABELS_EN[beat.section]}"
            )
            first_sentence_start = float(record["sentences"][0]["master_start_seconds"])
            handoff_end_seconds = min(beat_start + 0.05, first_sentence_start)
            handoff_start_seconds = max(beat_start - 1.4, handoff_end_seconds - 1.4)
            handoff_start = handoff_start_seconds / total_seconds
            handoff_end = handoff_end_seconds / total_seconds
            handoff_ids = _text_action(
                builder,
                event_id=f"en-{index}-handoff",
                segment_id=segment_id,
                text=handoff_text,
                start=handoff_start,
                end=handoff_end,
                language="en",
                region=_HANDOFF,
                semantic_role="section_handoff",
                instant=True,
                expires=True,
            )
            for handoff_action in builder.actions[-len(handoff_ids):]:
                handoff_action.end_fraction = round(handoff_end, 6)
            # The rail yields to the handoff chip, then returns with the new
            # station marked.  Both live in the same bottom band, so the
            # transition never collides with the spoken headline.
            previous_rail = [
                action
                for action in builder.actions
                if action.semantic_role == "section_rail"
                and action.segment_id != segment_id
            ][-1]
            current_rail = [
                action
                for action in builder.actions
                if action.semantic_role == "section_rail"
                and action.segment_id == segment_id
            ][-1]
            previous_rail.end_fraction = round(handoff_start, 6)
            previous_rail.expires = True
            current_rail.start_fraction = round(handoff_end + 1e-6, 6)
            current_rail.end_fraction = current_rail.start_fraction
            handoffs.append(
                {
                    "from": previous_section,
                    "to": beat.section,
                    "beat_id": beat.beat_id,
                    "start_seconds": round(handoff_start_seconds, 3),
                    "end_seconds": round(handoff_end_seconds, 3),
                }
            )
        previous_section = beat.section

        # Current-sentence headline: each line is a verbatim prefix of the
        # sentence, so the professional-quality focus gate remains valid.  The
        # action must expire at the sentence end; instant=True would pin every
        # headline to its start fraction and stack 4-8 lines in one region.
        builder.reveal_fraction = 0.98
        for sentence in record["sentences"]:
            s_start = float(sentence["master_start_seconds"]) / total_seconds
            s_end = float(sentence["master_end_seconds"]) / total_seconds
            headline_ids = _text_action(
                builder,
                event_id=f"en-{index}-headline-{sentence['source_sentence_index']}",
                segment_id=segment_id,
                text=HEADLINE_OVERRIDES.get(
                    str(sentence["sentence"]),
                    _headline(str(sentence["sentence"])),
                ),
                start=s_start,
                end=s_end,
                language="en",
                region=_HEADLINE_R,
                semantic_role="focus_statement",
                instant=True,
                expires=True,
            )
            for headline_action in builder.actions[-len(headline_ids):]:
                headline_action.end_fraction = round(s_end, 6)
        builder.reveal_fraction = 0.90 if beat.section == "closing" else 0.85

        # Sentence-anchored detail chips that the concept composition does not
        # draw by itself.  Each chip is timed to the sentence that names it.
        detach_reveal = builder.reveal_fraction
        builder.reveal_fraction = 0.98
        for chip_index, (fragment, chip_text) in enumerate(
            DETAIL_CHIPS_BY_BEAT.get(beat.beat_id, ())
        ):
            sentence = next(
                (s for s in record["sentences"] if fragment in s["sentence"]),
                None,
            )
            if sentence is None:
                continue
            _text_action(
                builder,
                event_id=f"en-{index}-detail-{chip_index}",
                segment_id=segment_id,
                text=chip_text,
                start=float(sentence["master_start_seconds"]) / total_seconds,
                end=float(sentence["master_end_seconds"]) / total_seconds,
                language="en",
                region=_DETAIL_CHIP,
                semantic_role="case_detail",
                instant=False,
                t0=0.0,
                t1=1.0,
                expires=True,
            )
        builder.reveal_fraction = detach_reveal

        before = len(builder.actions)
        builder.reveal_fraction = 0.90 if beat.section == "closing" else 0.85
        _professional_composition(
            builder,
            composition_kind,
            segment_id,
            start,
            end,
            beat.text,
            _terms(beat.text),
            language="en",
        )
        # Remove the legacy full-panel wipe from the English classification
        # composition.  It was the V5 blank-panel defect and is not a design
        # transition.
        builder.actions = [
            action for action in builder.actions
            if action.semantic_role != "beat_cover"
        ]
        _schedule_composition_actions(
            builder, before, record=record, total_seconds=total_seconds
        )
        if beat.beat_id == "classification":
            boundary = next(
                (s for s in record["sentences"] if "boundary that separates" in s["sentence"]),
                None,
            )
            if boundary is not None:
                b_start = float(boundary["master_start_seconds"]) / total_seconds
                b_end = float(boundary["master_end_seconds"]) / total_seconds
                builder.add_event(
                    segment_id=segment_id,
                    start=b_start,
                    end=b_end,
                    objective="Classification boundary",
                    visual_type="concept",
                    key_terms=(),
                    excerpt="",
                    instant=False,
                    actions=[
                        (
                            "boundary-line",
                            {
                                "kind": "draw_line",
                                "points": [(0.56, 0.55), (0.92, 0.55)],
                                "color": "#DC2626",
                                "stroke_width": 2.4,
                                "t0": 0.0,
                                "t1": 0.35,
                            },
                        ),
                        (
                            "boundary-spam",
                            {
                                "kind": "draw_rectangle",
                                "points": [(0.60, 0.40), (0.66, 0.46)],
                                "fill": "#FEE2E2",
                                "color": "#DC2626",
                                "stroke_width": 1.2,
                                "label": "Spam",
                                "label_position": "inside",
                                "t0": 0.10,
                                "t1": 0.40,
                            },
                        ),
                        (
                            "boundary-ordinary",
                            {
                                "kind": "draw_rectangle",
                                "points": [(0.80, 0.64), (0.88, 0.70)],
                                "fill": "#DBEAFE",
                                "color": "#2563EB",
                                "stroke_width": 1.2,
                                "label": "Ordinary",
                                "label_position": "inside",
                                "t0": 0.20,
                                "t1": 0.50,
                            },
                        ),
                    ],
                )
        for action in builder.actions[before:]:
            action.easing = "ease_out"

        # Record one compact beat event.  Persistent overlays (rail, kickers,
        # case card, ticks, handoffs) stay out of the event's action list: the
        # professional-quality gate would otherwise treat the last overlay as
        # the reveal end and report a zero post-reveal hold.  Keep one focus
        # statement (the first sentence) for the focus gate.
        overlay_roles = {
            "focus_statement",
            "focus_kicker",
            "case_card",
            "section_rail",
            "section_handoff",
            "concept_tick",
            "case_detail",
        }
        composition_ids = [
            action.action_id
            for action in builder.actions
            if action.segment_id == segment_id
            and (action.semantic_role or "") not in overlay_roles
        ]
        focus_ids = [
            action.action_id
            for action in builder.actions
            if action.segment_id == segment_id
            and action.semantic_role == "focus_statement"
        ]
        action_ids = composition_ids + focus_ids[:1]
        if definition is not None:
            builder.record_event(
                segment_id=segment_id,
                start_fraction=start,
                end_fraction=end,
                start_seconds=beat_start,
                end_seconds=beat_end,
                objective=f"{composition_kind} visual: {beat.text[:120]}",
                visual_type="concept",
                key_terms=_terms(beat.text),
                excerpt=beat.text,
                action_ids=action_ids,
                concept=beat.spec.label_en,
                concept_id=event_concept_id,
                composition_family=definition.family,
                expected_understanding=beat.spec.takeaway_en,
                relationships=RELATIONSHIPS_BY_BEAT.get(beat.beat_id, ()),
                visual_intent=beat.spec.title_en,
                semantic_source="lesson_structure",
            )
        timeline.append(
            {
                "beat_id": beat.beat_id,
                "section": beat.section,
                "role": beat.spec.role,
                "label": beat.spec.label_en,
                "title": beat.spec.title_en,
                "focus": beat.spec.focus_en,
                "case": record["case"],
                "composition": beat.spec.composition,
                "start_seconds": round(beat_start, 3),
                "end_seconds": round(beat_end, 3),
                "sentences": record["sentences"],
                "action_count": len(action_ids),
            }
        )

    visual = VisualSpec(
        background_color="#FBFAF6",
        accent_color="#1D4ED8",
        instructions=["English Phase 5: LTR reading path, section rail, case card"],
        text_elements=[],
        drawing_steps=[event.objective for event in builder.events],
        drawing_actions=builder.actions,
        story_events=builder.events,
        highlight_cues=[],
        show_scene_title=False,
    )
    narration = " ".join(beat.text for beat in plan.beats)
    scene = SceneSpec(
        scene_id="english-phase5",
        scene_index=0,
        title="Machine Learning: From Examples to Generalization",
        learning_objective=(
            "Understand how a model learns from examples and how to judge whether it generalizes to unseen data."
        ),
        narration=narration,
        speech_narration=narration,
        narration_segments=[
            {
                "segment_id": f"en-{index:02d}",
                "text": beat.text,
                "speech_text": beat.text,
                "visual_text": beat.text,
                "estimated_duration_seconds": float(record["audio"]["duration_seconds"]),
            }
            for index, (beat, record) in enumerate(zip(plan.beats, manifest["beats"]), start=1)
        ],
        visual=visual,
        target_duration_seconds=total_seconds,
        language="en",
    )
    timeline_payload = {
        "language": "en",
        "total_seconds": round(total_seconds, 3),
        "beats": timeline,
        "handoffs": handoffs,
        "rail_sections": list(RAIL_SECTIONS),
        "action_count": len(builder.actions),
        "event_count": len(builder.events),
        "panel_x_range": [0.50, 0.96],
        "text_x_range": [0.045, 0.475],
    }
    return visual, scene, timeline_payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest",
        type=Path,
        default=ROOT / "artifacts/production_final_v6/phase5/english/english_phase5_manifest.json",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "artifacts/production_final_v6/phase5/english",
    )
    args = parser.parse_args(argv)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(args.manifest.resolve().read_text(encoding="utf-8"))
    visual, scene, timeline = build_visual(manifest, output)
    (output / "english_phase5_visual_spec.json").write_text(
        json.dumps(visual.model_dump(mode="json"), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (output / "english_phase5_scene_spec.json").write_text(
        json.dumps(scene.model_dump(mode="json"), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (output / "english_phase5_visual_timeline.json").write_text(
        json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "beats": len(timeline["beats"]),
                "actions": timeline["action_count"],
                "events": timeline["event_count"],
                "handoffs": len(timeline["handoffs"]),
                "sections": timeline["rail_sections"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
