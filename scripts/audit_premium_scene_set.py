#!/usr/bin/env python
"""Audit every premium scene's text, labels, and focus synchronization.

This does not encode video. It renders one audited frame per StoryEvent through
the same deterministic provider used by production and writes machine-readable
and human-readable evidence.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
for path in (ROOT, SRC):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from ai_video_generator.integrations.deterministic_whiteboard_provider import (  # noqa: E402
    DeterministicWhiteboardProvider,
)
from ai_video_generator.video.generation_contract import SceneSet  # noqa: E402
from ai_video_generator.video.professional_quality import (  # noqa: E402
    evaluate_professional_scenes,
)

_KIND_RE = re.compile(r"^([a-z_]+) visual:")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene-set", required=True)
    parser.add_argument("--language", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)

    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    scene_set = SceneSet.model_validate_json(
        Path(args.scene_set).read_text(encoding="utf-8")
    )
    provider = DeterministicWhiteboardProvider(
        None,
        None,
        width=960,
        height=540,
        fps=15,
        premium_visuals=True,
    )
    records: list[dict[str, object]] = []
    scene_results: list[dict[str, object]] = []
    failures: list[dict[str, object]] = []
    kinds: Counter[str] = Counter()
    ellipsis = 0
    out_of_canvas = 0
    missing_labels = 0
    minimum_text_font: int | None = None

    for scene in scene_set.ordered_scenes:
        try:
            scene_records = provider.audit_scene_text(scene)
        except Exception as exc:  # preserve the exact failure for the report
            failure = {
                "scene_id": scene.scene_id,
                "error_type": type(exc).__name__,
                "message": str(exc),
                "details": getattr(exc, "details", None),
            }
            failures.append(failure)
            scene_results.append(
                {
                    "scene_id": scene.scene_id,
                    "passed": False,
                    "error": failure,
                }
            )
            continue
        for record in scene_records:
            record["scene_id"] = scene.scene_id
            records.append(record)
            text = str(record.get("text") or record.get("label") or "")
            if "…" in text:
                ellipsis += 1
            bbox = record.get("bbox")
            if bbox and (
                bbox[0] < -1
                or bbox[1] < -1
                or bbox[2] > 1921
                or bbox[3] > 1081
            ):
                out_of_canvas += 1
            if record.get("kind") == "label" and not record.get("fits"):
                missing_labels += 1
            if record.get("kind") != "label" and record.get("font_size"):
                if minimum_text_font is None or record["font_size"] < minimum_text_font:
                    minimum_text_font = int(record["font_size"])

        focus_statements = [
            action
            for action in scene.visual.drawing_actions
            if action.semantic_role == "focus_statement"
        ]
        derived = 0
        max_lag = 0.0
        for event in scene.visual.story_events:
            match = _KIND_RE.match(event.objective)
            if match:
                kinds[match.group(1)] += 1
            focus = next(
                (
                    action
                    for action in focus_statements
                    if action.action_id in event.action_ids
                ),
                None,
            )
            if focus is None:
                continue
            normalized = "".join(
                char for char in (focus.text or "").casefold()
                if char.isalnum() or char == " "
            )
            normalized_excerpt = "".join(
                char
                for char in event.narration_excerpt.casefold()
                if char.isalnum() or char == " "
            )
            if normalized and normalized in normalized_excerpt:
                derived += 1
            max_lag = max(
                max_lag,
                focus.start_fraction * scene.target_duration_seconds
                - event.start_seconds,
            )
        missing_focus = max(0, len(scene.visual.story_events) - len(focus_statements))
        scene_results.append(
            {
                "scene_id": scene.scene_id,
                "passed": True,
                "events": len(scene.visual.story_events),
                "actions": len(scene.visual.drawing_actions),
                "records": len(scene_records),
                "focus_statements": len(focus_statements),
                "derived_focus_statements": derived,
                "missing_focus_statements": missing_focus,
                "max_focus_lag_seconds": round(max_lag, 3),
                "missing_labels": sum(
                    1
                    for record in scene_records
                    if record.get("kind") == "label" and not record.get("fits")
                ),
            }
        )

    summary = {
        "scene_set": args.scene_set,
        "language": args.language,
        "premium_visuals": True,
        "scenes": len(scene_set.scenes),
        "scene_results": scene_results,
        "failures": failures,
        "records": len(records),
        "missing_labels": missing_labels,
        "ellipsis": ellipsis,
        "out_of_canvas": out_of_canvas,
        "minimum_text_font_render_px": minimum_text_font,
        "minimum_text_font_output_px": (
            minimum_text_font / 2 if minimum_text_font else None
        ),
        "event_kinds": dict(sorted(kinds.items())),
    }
    (output / "text_integrity.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (output / "audit_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    lines = [
        "# Premium Full-Timeline Preflight Audit",
        "",
        f"- Language: {args.language}",
        f"- Scenes: {len(scene_set.scenes)}",
        f"- StoryEvents: {sum(item.get('events', 0) for item in scene_results)}",
        f"- Text/label records: {len(records)}",
        f"- Missing labels: {missing_labels}",
        f"- Ellipses: {ellipsis}",
        f"- Out-of-canvas boxes: {out_of_canvas}",
        f"- Minimum narrative text: {minimum_text_font} px render / "
        f"{(minimum_text_font or 0) / 2:.1f} px output",
        f"- Scene failures: {len(failures)}",
        "",
        "## Event kinds",
        "",
        "| Kind | Events |",
        "| --- | ---: |",
        *[f"| {kind} | {count} |" for kind, count in sorted(kinds.items())],
        "",
        "## Scene results",
        "",
        "| Scene | Events | Actions | Focus | Derived | Missing focus | Max lag | Missing labels |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for item in scene_results:
        if not item.get("passed"):
            lines.append(
                f"| {item['scene_id']} | FAILED | | | | | | |"
            )
            continue
        lines.append(
            f"| {item['scene_id']} | {item['events']} | {item['actions']} | "
            f"{item['focus_statements']} | {item['derived_focus_statements']} | "
            f"{item['missing_focus_statements']} | {item['max_focus_lag_seconds']} | "
            f"{item['missing_labels']} |"
        )
    if failures:
        lines.extend(["", "## Failures", ""])
        for failure in failures:
            lines.append(
                f"- `{failure['scene_id']}`: {failure['error_type']}: "
                f"{failure['message']} {failure.get('details') or ''}"
            )
    (output / "audit_summary.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )
    by_scene: dict[str, list[dict]] = {}
    for record in records:
        by_scene.setdefault(str(record.get("scene_id") or ""), []).append(record)
    quality = evaluate_professional_scenes(
        scene_set.ordered_scenes,
        text_records_by_scene=by_scene,
    )
    (output / "professional_quality.json").write_text(
        json.dumps(quality.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (output / "professional_quality.md").write_text(
        quality.to_markdown(), encoding="utf-8"
    )
    summary["professional_quality"] = quality.to_dict()
    (output / "audit_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if not failures and quality.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
