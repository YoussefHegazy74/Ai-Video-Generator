"""Adaptive full-document Planner context construction.

The active website path uses this module:

- direct mode when every extracted chunk fits the configured token budget;
- hierarchical mode when the complete document does not fit;
- a retrieval-selected fallback remains in ``context.py`` for compatibility,
  but is not used by full website generation.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Sequence

from ...ingestion.chunking import Chunk
from ...ingestion.pdf_parser import ParsedDocument
from ..scene_planning.llm import LLMClient
from .budget import PromptBudget, estimate_tokens
from .context import PlannerContext, _build_outline, _group_sections
from .document_analysis import DocumentUnderstandingError, analyze_document


def _full_document_payload(
    document: ParsedDocument,
    chunks: Sequence[Chunk],
    outline: Sequence[dict[str, object]],
) -> dict[str, object]:
    return {
        "document_id": document.document_id,
        "title": document.title,
        "sections": list(outline),
        "all_source_chunks": [
            {
                "chunk_id": chunk.chunk_id,
                "page": chunk.page_number,
                "section": chunk.section_title,
                "ordinal": chunk.ordinal,
                "text": chunk.text,
            }
            for chunk in chunks
        ],
    }


LOGGER = logging.getLogger(__name__)


def _load_cached_analysis(
    lesson_dir: Path | None,
    document: ParsedDocument,
    chunks: Sequence[Chunk],
) -> dict[str, object] | None:
    if lesson_dir is None:
        return None
    path = lesson_dir / "document_analysis.json"
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    if payload.get("document_id") != document.document_id:
        return None
    coverage = payload.get("coverage") or {}
    if coverage.get("all_chunks_processed") is not True:
        return None
    sections = payload.get("sections")
    if not isinstance(sections, list) or not sections:
        return None
    processed: list[str] = []
    for section in sections:
        if not isinstance(section, dict):
            return None
        ids = section.get("chunk_ids")
        if not isinstance(ids, list) or not ids:
            return None
        processed.extend(str(value) for value in ids)
    if set(processed) != {chunk.chunk_id for chunk in chunks}:
        return None
    if len(processed) != len(chunks):
        return None
    LOGGER.info(
        "planner_analysis_cache_reused document_id=%s sections=%d chunks=%d",
        document.document_id,
        len(sections),
        len(processed),
    )
    return payload


def build_adaptive_planner_context(
    document: ParsedDocument,
    chunks: Sequence[Chunk],
    llm: LLMClient | None,
    *,
    budget: PromptBudget,
    lesson_dir: Path | None = None,
) -> PlannerContext:
    """Build a full-document or hierarchical Planner context.

    A direct request is selected only after serializing the entire document
    outline and every chunk and checking it against the conservative budget.
    If it does not fit, every section is analyzed in bounded batches; no chunk
    is silently omitted.
    """
    ordered = tuple(
        sorted(chunks, key=lambda chunk: (chunk.ordinal, chunk.chunk_id))
    )
    if not ordered:
        raise DocumentUnderstandingError(
            "Cannot build Planner context from an empty document"
        )
    sections = _group_sections(ordered)
    outline = _build_outline(sections, ordered)
    full_payload = _full_document_payload(document, ordered, outline)
    full_payload_text = json.dumps(
        full_payload, ensure_ascii=False, indent=1
    )
    full_payload_tokens = estimate_tokens(full_payload_text)

    if budget.content_fits(full_payload_text):
        stats = {
            "mode": "direct",
            "candidate_chunks": len(ordered),
            "processed_chunks": len(ordered),
            "selected_chunks": len(ordered),
            "selected_chars": sum(chunk.char_count for chunk in ordered),
            "section_count": len(sections),
            "prompt_estimated_tokens": full_payload_tokens,
            "max_document_tokens": budget.max_document_tokens,
            "retrieval_status": "not_used_direct_full_document",
        }
        return PlannerContext(
            chunks=ordered,
            outline=outline,
            queries=(),
            selected_ids=tuple(chunk.chunk_id for chunk in ordered),
            stats=stats,
            mode="direct",
            analysis=None,
            processed_ids=tuple(chunk.chunk_id for chunk in ordered),
        )

    if llm is None:
        raise DocumentUnderstandingError(
            "The complete document exceeds the Planner budget, but no LLM "
            "client was provided for hierarchical analysis."
        )

    cached_analysis = _load_cached_analysis(lesson_dir, document, ordered)
    if cached_analysis is not None:
        analysis_payload = cached_analysis
        processed_ids = tuple(
            str(value)
            for section in analysis_payload["sections"]
            for value in section.get("chunk_ids", [])
        )
        batch_count = int(analysis_payload.get("batch_count") or 0)
        cache_reused = True
    else:
        analysis = analyze_document(document, ordered, llm, budget=budget)
        analysis_payload = analysis.to_dict()
        processed_ids = analysis.processed_chunk_ids
        batch_count = analysis.batch_count
        cache_reused = False
        if lesson_dir is not None:
            lesson_dir.mkdir(parents=True, exist_ok=True)
            (lesson_dir / "document_analysis.json").write_text(
                json.dumps(analysis_payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

    planner_analysis_text = json.dumps(
        {"sections": analysis_payload["sections"]},
        ensure_ascii=False,
        indent=1,
    )
    analysis_tokens = estimate_tokens(planner_analysis_text)
    if not budget.content_fits(planner_analysis_text):
        raise DocumentUnderstandingError(
            "The consolidated document analysis exceeds the Planner budget "
            f"({analysis_tokens} estimated tokens > "
            f"{budget.max_document_tokens} available). Refusing to truncate "
            "important document content silently."
        )

    stats = {
        "mode": "hierarchical",
        "candidate_chunks": len(ordered),
        "processed_chunks": len(processed_ids),
        "selected_chunks": len(ordered),
        "selected_chars": sum(chunk.char_count for chunk in ordered),
        "section_count": len(sections),
        "analysis_batches": batch_count,
        "analysis_cache_reused": cache_reused,
        "prompt_estimated_tokens": analysis_tokens,
        "max_document_tokens": budget.max_document_tokens,
        "retrieval_status": "not_used_hierarchical_analysis",
    }
    return PlannerContext(
        chunks=ordered,
        outline=outline,
        queries=(),
        selected_ids=tuple(chunk.chunk_id for chunk in ordered),
        stats=stats,
        mode="hierarchical",
        analysis=analysis_payload,
        processed_ids=processed_ids,
    )


__all__ = ["build_adaptive_planner_context"]
