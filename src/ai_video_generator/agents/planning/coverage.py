"""Coverage reporting between analyzed document content and the lesson plan."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ...models.lesson_plan import LessonPlan
from .context import PlannerContext


def _plan_chunk_ids(plan: LessonPlan) -> set[str]:
    ids: set[str] = set()
    for scene in plan.scenes:
        for excerpt in scene.source_excerpts:
            ids.add(excerpt.source_id.removeprefix("src-"))
    return ids


def build_planner_coverage(
    plan: LessonPlan,
    context: PlannerContext,
) -> dict[str, Any]:
    """Compare processed document content with content represented in the plan."""
    plan_ids = _plan_chunk_ids(plan)
    processed_ids = set(context.processed_ids)
    all_ids = {chunk.chunk_id for chunk in context.chunks}
    unprocessed_ids = sorted(all_ids - processed_ids)

    sections: list[dict[str, Any]] = []
    if context.analysis:
        for section in context.analysis.get("sections", []):
            sections.append(
                {
                    "section": str(section.get("section", "Document")),
                    "chunk_ids": [
                        str(value) for value in section.get("chunk_ids", [])
                    ],
                }
            )
    else:
        for entry in context.outline:
            sections.append(
                {
                    "section": str(entry.get("section", "Document")),
                    "chunk_ids": [
                        str(value)
                        for value in entry.get("evidence_chunk_ids", [])
                    ],
                }
            )

    excluded_by_title = {
        str(item.get("section")): str(item.get("reason"))
        for item in (plan.coverage or {}).get("excluded_sections", [])
        if isinstance(item, dict)
    }

    covered_sections: list[dict[str, Any]] = []
    uncovered_sections: list[dict[str, Any]] = []
    intentionally_excluded_sections: list[dict[str, Any]] = []
    for section in sections:
        section_ids = set(section["chunk_ids"])
        hit_ids = section_ids & plan_ids
        item = {
            "section": section["section"],
            "covered_chunk_ids": sorted(hit_ids),
            "section_chunk_count": len(section_ids),
        }
        if hit_ids:
            covered_sections.append(item)
        elif section["section"] in excluded_by_title:
            intentionally_excluded_sections.append(
                {
                    **item,
                    "reason": excluded_by_title[section["section"]],
                }
            )
        else:
            uncovered_sections.append(item)

    concepts: list[dict[str, Any]] = []
    if context.analysis:
        for section in context.analysis.get("sections", []):
            section_title = str(section.get("section", "Document"))
            for concept in section.get("concepts", []):
                source_ids = {
                    str(value) for value in concept.get("source_chunk_ids", [])
                }
                concepts.append(
                    {
                        "section": section_title,
                        "title": str(concept.get("title", "")),
                        "source_chunk_ids": sorted(source_ids),
                        "covered": bool(source_ids & plan_ids),
                    }
                )
    uncovered_concepts = [
        concept for concept in concepts if not concept["covered"]
    ]
    intentionally_excluded_concepts = [
        concept
        for concept in uncovered_concepts
        if concept["section"] in excluded_by_title
    ]
    uncovered_concepts = [
        concept
        for concept in uncovered_concepts
        if concept["section"] not in excluded_by_title
    ]

    status = "complete"
    if unprocessed_ids:
        status = "processing_failed"
    elif uncovered_sections or uncovered_concepts:
        status = "partial"
    elif intentionally_excluded_sections or intentionally_excluded_concepts:
        status = "complete_with_exclusions"

    return {
        "status": status,
        "mode": context.mode,
        "processed_chunks": len(processed_ids),
        "total_chunks": len(all_ids),
        "unprocessed_chunk_ids": unprocessed_ids,
        "plan_chunk_ids": sorted(plan_ids),
        "covered_sections": covered_sections,
        "uncovered_sections": uncovered_sections,
        "intentionally_excluded_sections": intentionally_excluded_sections,
        "covered_concepts": [
            concept for concept in concepts if concept["covered"]
        ],
        "uncovered_concepts": uncovered_concepts,
        "intentionally_excluded_concepts": intentionally_excluded_concepts,
    }


def write_planner_coverage(
    plan: LessonPlan,
    context: PlannerContext,
    lesson_dir: Path,
) -> dict[str, Any]:
    report = build_planner_coverage(plan, context)
    lesson_dir.mkdir(parents=True, exist_ok=True)
    (lesson_dir / "planner_coverage.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return report


__all__ = ["build_planner_coverage", "write_planner_coverage"]
