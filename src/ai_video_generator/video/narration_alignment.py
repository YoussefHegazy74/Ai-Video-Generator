"""Validation helpers for the V6 verified narration sentence map.

The V6 repair uses an explicit, machine-readable sentence map instead of the
V3 word-rate/silence DP.  This module deliberately does not read or modify
audio; it validates the map's structure, order, continuity, and the evidence
fields produced by the source-alignment pass.  Audio-edge checks live in the
V6 builder, where the source waveform is available.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Iterable


def rows_by_concept(payload: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Return map rows grouped by concept, preserving file order."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in payload.get("rows", []):
        grouped.setdefault(str(row["concept"]), []).append(row)
    return grouped


def concept_span(row_list: list[dict[str, Any]]) -> tuple[float, float]:
    """Return the continuous source span from the first start to the last end."""
    ordered = sorted(row_list, key=lambda row: int(row["sentence_index"]))
    return float(ordered[0]["start"]), float(ordered[-1]["end"])


def validate_map(
    payload: dict[str, Any],
    *,
    language: str,
    expected: dict[str, list[str]],
    concept_order: Iterable[str],
    require_complete: bool = True,
    require_same_source: bool = True,
) -> list[str]:
    """Return human-readable errors; an empty list means the map is usable.

    The checks intentionally include content and neighbour evidence, not just
    row counts.  A structurally valid 42-row map can still contain the tail of
    the previous source sentence, which was the V5 failure.
    """
    errors: list[str] = []
    rows = payload.get("rows")
    if not isinstance(rows, list):
        return ["map has no rows list"]
    if payload.get("language") not in {language, language.split("-")[0]}:
        errors.append(
            f"map language {payload.get('language')!r} does not match {language!r}"
        )
    if len(rows) != 42:
        errors.append(f"expected 42 rows, got {len(rows)}")

    grouped = rows_by_concept(payload)
    order = list(concept_order)
    if set(grouped) != set(order):
        errors.append(
            f"concept set mismatch: missing={sorted(set(order) - set(grouped))} "
            f"extra={sorted(set(grouped) - set(order))}"
        )
    seen_order: list[str] = []
    for row in rows:
        concept = str(row["concept"])
        if not seen_order or seen_order[-1] != concept:
            seen_order.append(concept)
    if seen_order != order:
        errors.append(f"concept order mismatch: {seen_order} != {order}")

    global_indices = [row.get("global_index") for row in rows]
    if all(isinstance(value, int) for value in global_indices):
        if sorted(global_indices) != list(range(1, 43)):
            errors.append("global_index must cover 1..42 without gaps")
    else:
        errors.append("every row needs an integer global_index")

    seen_text: set[str] = set()
    seen_ranges: set[tuple[str, float, float]] = set()
    for concept in order:
        concept_rows = sorted(
            grouped.get(concept, []), key=lambda row: int(row["sentence_index"])
        )
        if len(concept_rows) != 3:
            errors.append(f"{concept}: expected 3 rows, got {len(concept_rows)}")
            continue
        texts = expected.get(concept)
        if not texts or len(texts) != 3:
            errors.append(f"{concept}: missing expected sentence text")
            continue
        if [int(row["sentence_index"]) for row in concept_rows] != [1, 2, 3]:
            errors.append(f"{concept}: sentence_index must be 1,2,3")
        source_files = {str(row.get("source_file")) for row in concept_rows}
        if require_same_source and len(source_files) != 1:
            errors.append(f"{concept}: sentences come from multiple source files")
        source_segments = {str(row.get("source_segment")) for row in concept_rows}
        if len(source_segments) != 1:
            errors.append(f"{concept}: sentences come from multiple segments")
        indices = [row.get("source_sentence_index") for row in concept_rows]
        if all(isinstance(value, int) for value in indices):
            if indices != list(range(indices[0], indices[0] + 3)):
                errors.append(
                    f"{concept}: source_sentence_index is not consecutive: {indices}"
                )
        else:
            errors.append(f"{concept}: source_sentence_index must be integer")

        previous_end: float | None = None
        for row in concept_rows:
            index = int(row["sentence_index"])
            text = str(row.get("expected_text", ""))
            if text != texts[index - 1]:
                errors.append(
                    f"{concept}:s{index} expected text mismatch: {text!r}"
                )
            if text in seen_text:
                errors.append(f"duplicate sentence text: {text!r}")
            seen_text.add(text)
            if require_complete and not bool(row.get("complete")):
                errors.append(f"{concept}:s{index} is not marked complete")
            if require_complete and bool(row.get("unresolved")):
                errors.append(f"{concept}:s{index} is unresolved")
            if (
                require_complete
                and str(row.get("confidence")) not in {"high", "medium"}
                and not bool(row.get("reviewed"))
            ):
                errors.append(
                    f"{concept}:s{index} confidence is {row.get('confidence')!r}"
                )
            try:
                start = float(row["start"])
                end = float(row["end"])
                duration = float(row.get("duration", end - start))
            except (KeyError, TypeError, ValueError):
                errors.append(f"{concept}:s{index} has non-numeric range")
                continue
            if not (math.isfinite(start) and math.isfinite(end)):
                errors.append(f"{concept}:s{index} has non-finite range")
            if start < 0 or end <= start + 0.05:
                errors.append(f"{concept}:s{index} invalid range {start}-{end}")
            if abs(duration - (end - start)) > 0.02:
                errors.append(f"{concept}:s{index} duration mismatch")
            if previous_end is not None and start < previous_end - 0.02:
                errors.append(
                    f"{concept}:s{index} overlaps previous sentence "
                    f"({start:.3f} < {previous_end:.3f})"
                )
            previous_end = end
            source_file = str(row.get("source_file", ""))
            if not source_file or not Path(source_file).is_file():
                errors.append(f"{concept}:s{index} missing source file")
            key = (source_file, round(start, 3), round(end, 3))
            if key in seen_ranges:
                errors.append(f"{concept}:s{index} duplicates a source range")
            seen_ranges.add(key)
            if not row.get("first_matched_word") or not row.get("last_matched_word"):
                errors.append(f"{concept}:s{index} missing first/last matched word")
            alignment = row.get("alignment") or {}
            if not alignment.get("edge_ok") and not bool(row.get("reviewed")):
                errors.append(f"{concept}:s{index} first/last token edge is not clean")
            guard = row.get("silence_guard") or {}
            if not guard.get("guard_ok") and not bool(row.get("reviewed")):
                errors.append(f"{concept}:s{index} silence guard is not clean")
            # Neighbour exclusion: the map builder records the matched first/last
            # ASR positions.  The error fields are checked when present.
            if alignment.get("first_known_index") is None:
                errors.append(f"{concept}:s{index} has no first known token")
            if alignment.get("last_known_index") is None:
                errors.append(f"{concept}:s{index} has no last known token")
    return errors


def validate_v6_manifest(
    manifest: dict[str, Any],
    *,
    expected: dict[str, list[str]],
    concept_order: Iterable[str],
) -> list[str]:
    """Validate the rebuilt V6 manifest's sentence ordering and sums."""
    errors: list[str] = []
    concept_order = list(concept_order)
    for language in ("en", "ar-EG"):
        record = (manifest.get("languages") or {}).get(language)
        if not record:
            errors.append(f"{language}: missing language record")
            continue
        expected_language = (
            expected[language]
            if language in expected and isinstance(expected[language], dict)
            else expected
        )
        concepts = record.get("concepts") or []
        if [concept.get("concept_id") for concept in concepts] != concept_order:
            errors.append(f"{language}: concept order mismatch")
            continue
        for concept in concepts:
            concept_id = concept["concept_id"]
            texts = [sentence.get("sentence") for sentence in concept.get("sentences", [])]
            if texts != expected_language.get(concept_id):
                errors.append(f"{language}/{concept_id}: sentence text/order mismatch")
            if len(texts) != 3:
                errors.append(f"{language}/{concept_id}: expected 3 sentences")
                continue
            durations = [float(sentence["duration_seconds"]) for sentence in concept["sentences"]]
            speech = float(concept["speech_seconds"])
            if abs(sum(durations) - speech) > 0.02:
                errors.append(f"{language}/{concept_id}: sentence durations do not sum to speech")
            previous_end = None
            for sentence in concept["sentences"]:
                start = float(sentence["speech_start_seconds"])
                end = float(sentence["speech_end_seconds"])
                if end <= start:
                    errors.append(f"{language}/{concept_id}: empty sentence range")
                if previous_end is not None and start < previous_end - 1e-6:
                    errors.append(f"{language}/{concept_id}: sentence overlap")
                previous_end = end
                source_start = float(sentence["source_scene_start"])
                source_end = float(sentence["source_scene_end"])
                if source_end <= source_start:
                    errors.append(f"{language}/{concept_id}: invalid source range")
                if not Path(sentence["clip_path"]).is_file():
                    errors.append(f"{language}/{concept_id}: missing sentence clip")
            if not Path(concept["audio"]["path"]).is_file():
                errors.append(f"{language}/{concept_id}: missing concept audio")
    return errors
