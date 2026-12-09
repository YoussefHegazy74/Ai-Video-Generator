"""Build a document-derived, coverage-aware context for lesson planning.

Responsibility: turn an uploaded document's chunks into retrieval queries and a
compact but representative planner context.
Workflow: group chunks into ordered sections, derive section queries from their
own text, retrieve document-scoped evidence, then select a balanced subset with
an explicit context budget.
Inputs: parsed document, chunks, and the existing knowledge retriever.
Outputs: selected chunks, a complete section outline, dynamic queries, and
selection statistics for logging and tests.
Interacts with: ``KnowledgeRetriever`` and ``PlanningAgent``; it does not own
embeddings, chunk storage, or lesson-plan contracts.
"""

from __future__ import annotations

import logging
import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Sequence

from ...ingestion.chunking import Chunk
from ...ingestion.pdf_parser import ParsedDocument
from ...rag.retriever import KnowledgeRetriever

logger = logging.getLogger(__name__)

MAX_PLANNER_CONTEXT_CHUNKS = 36
MAX_PLANNER_CONTEXT_CHARS = 32_000
MAX_RETRIEVAL_QUERIES = 16
SECTION_RETRIEVAL_TOP_K = 3
MAX_CHUNKS_PER_SECTION = 8
MAX_KEY_TERMS = 8
QUERY_PREVIEW_CHARS = 240
OUTLINE_PREVIEW_CHARS = 260
MAX_OUTLINE_PREVIEW_CHARS = 12_000
REDUNDANCY_JACCARD = 0.9

_WORD_RE = re.compile(r"[^\W\d_][\w'-]{2,}", re.UNICODE)
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+", re.UNICODE)

# Generic function and document-navigation words only. Domain terms are never
# filtered here: section titles and content determine the actual topics.
_STOPWORDS = frozenset(
    """
    a about above after again against all also am an and any are as at be
    because been before being below between both but by can could did do does
    doing down during each few for from further had has have having he her here
    hers herself him himself his how i if in into is it its itself just let me
    more most my myself no nor not now of off on once only or other our ours
    ourselves out over own same she should so some such than that the their
    theirs them themselves then there these they this those through to too
    under until up very was we were what when where which while who whom why
    will with would you your yours yourself yourselves
    chapter chapters section sections figure figures table tables page pages
    example examples diagram diagrams appendix contents
    use used uses using one two three four five may might must could each
    every like well often typically generally shown called known given however
    therefore thus within without across along among around
    """.split()
)


@dataclass(frozen=True, slots=True)
class SectionUnit:
    """One contiguous run of chunks sharing a source section title."""

    title: str
    start_page: int
    end_page: int
    chunks: tuple[Chunk, ...]


@dataclass(frozen=True, slots=True)
class RetrievalQuery:
    """A content-derived query for one document section."""

    text: str
    section_title: str
    key_terms: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PlannerContext:
    """Document context handed to the Planner.

    ``mode`` distinguishes direct full-document context from hierarchical
    analysis and the legacy retrieval-selected fallback.
    """

    chunks: tuple[Chunk, ...]
    outline: tuple[dict[str, object], ...]
    queries: tuple[RetrievalQuery, ...]
    selected_ids: tuple[str, ...]
    stats: dict[str, object]
    mode: str = "selected"
    analysis: dict[str, object] | None = None
    processed_ids: tuple[str, ...] = ()


def _clean(value: str) -> str:
    return " ".join(value.replace("\ufffd", " ").split())


def _tokens(value: str) -> set[str]:
    return {token for token in _WORD_RE.findall(value.lower()) if token not in _STOPWORDS}


def _key_terms(texts: Sequence[str], limit: int) -> tuple[str, ...]:
    counts: Counter[str] = Counter()
    first_position: dict[str, int] = {}
    for text in texts:
        for token in _WORD_RE.findall(text.lower()):
            if token in _STOPWORDS:
                continue
            counts[token] += 1
            first_position.setdefault(token, len(first_position))
    if not counts:
        return ()
    ranked = sorted(
        counts,
        key=lambda token: (
            -(counts[token] * (1.0 + min(len(token), 12) / 40.0)),
            first_position[token],
        ),
    )
    return tuple(ranked[:limit])


def _first_sentence(text: str, limit: int) -> str:
    cleaned = _clean(text)
    if not cleaned:
        return ""
    sentences = [part.strip() for part in _SENTENCE_RE.split(cleaned) if part.strip()]
    candidate = sentences[0] if sentences else cleaned
    if len(candidate) <= limit:
        return candidate
    cut = candidate[:limit].rsplit(" ", 1)[0].strip()
    return (cut or candidate[:limit]).rstrip(" ,;:")


def _page_label(start_page: int, end_page: int) -> str:
    if start_page <= 0 and end_page <= 0:
        return "unknown"
    start = start_page if start_page > 0 else end_page
    end = end_page if end_page > 0 else start
    return str(start) if start == end else f"{start}-{end}"


def _group_sections(chunks: Sequence[Chunk]) -> tuple[SectionUnit, ...]:
    sections: list[SectionUnit] = []
    for chunk in chunks:
        title = _clean(chunk.section_title or "") or "Document"
        page = chunk.page_number if chunk.page_number > 0 else 0
        if sections and sections[-1].title == title:
            previous = sections[-1]
            start = previous.start_page or page
            end = page or previous.end_page
            sections[-1] = SectionUnit(
                title=title,
                start_page=start,
                end_page=end,
                chunks=previous.chunks + (chunk,),
            )
        else:
            sections.append(
                SectionUnit(
                    title=title,
                    start_page=page,
                    end_page=page,
                    chunks=(chunk,),
                )
            )
    return tuple(sections)


def _sample_indices(count: int, limit: int) -> tuple[int, ...]:
    if count <= limit:
        return tuple(range(count))
    if limit <= 1:
        return (0,)
    indices = {
        round(index * (count - 1) / (limit - 1))
        for index in range(limit)
    }
    indices.add(0)
    indices.add(count - 1)
    return tuple(sorted(indices))


def _section_query(section: SectionUnit) -> RetrievalQuery:
    terms = _key_terms([chunk.text for chunk in section.chunks], MAX_KEY_TERMS)
    lead = _first_sentence(section.chunks[0].text, QUERY_PREVIEW_CHARS)
    parts = [section.title]
    if terms:
        parts.append(" ".join(terms))
    if lead and lead.lower() != section.title.lower():
        parts.append(lead)
    text = _clean(". ".join(part.rstrip(".") for part in parts if part))
    if not text:
        text = _clean(section.chunks[0].text[:QUERY_PREVIEW_CHARS]) or section.title
    return RetrievalQuery(
        text=text[:900],
        section_title=section.title,
        key_terms=terms,
    )


def _fallback_query(section: SectionUnit) -> RetrievalQuery:
    body = (
        _first_sentence(section.chunks[0].text, QUERY_PREVIEW_CHARS)
        if section.chunks
        else ""
    )
    text = _clean(f"{section.title}. {body}".strip()) or section.title
    return RetrievalQuery(
        text=text[:900],
        section_title=section.title,
        key_terms=(),
    )


def generate_retrieval_queries(
    chunks: Sequence[Chunk],
    *,
    max_queries: int = MAX_RETRIEVAL_QUERIES,
) -> tuple[RetrievalQuery, ...]:
    """Generate section-aware queries from actual document text.

    No document title, filename, or domain label is used. If a document has no
    usable headings, the chunk text still supplies the query terms and preview.
    """
    ordered = tuple(sorted(chunks, key=lambda chunk: (chunk.ordinal, chunk.chunk_id)))
    if not ordered:
        return ()
    sections = _group_sections(ordered)
    indices = _sample_indices(len(sections), max(1, max_queries))
    queries: list[RetrievalQuery] = []
    seen: set[str] = set()
    for index in indices:
        query = _section_query(sections[index])
        marker = query.text.lower()
        if marker and marker not in seen:
            seen.add(marker)
            queries.append(query)
    if queries:
        return tuple(queries)
    # Degenerate extraction: retain a content-derived fallback, never a domain
    # constant.
    terms = _key_terms([chunk.text for chunk in ordered], MAX_KEY_TERMS)
    fallback = _clean(" ".join(terms)) or _first_sentence(ordered[0].text, 240)
    if not fallback:
        fallback = "document content"
    return (RetrievalQuery(text=fallback, section_title="Document", key_terms=terms),)


def _retrieve_scores(
    retriever: KnowledgeRetriever,
    document: ParsedDocument,
    queries: Sequence[RetrievalQuery],
) -> tuple[list[dict[str, float]], str]:
    if not queries:
        return [], "no_queries"
    try:
        results = retriever.retrieve_many(
            [query.text for query in queries],
            top_k=SECTION_RETRIEVAL_TOP_K,
            document_id=document.document_id,
        )
    except Exception as exc:  # retrieval must not block deterministic planning
        logger.warning(
            "planner_context_retrieval_failed document_id=%s queries=%d error=%s",
            document.document_id,
            len(queries),
            exc,
        )
        return [], "failed"
    if len(results) != len(queries):
        logger.warning(
            "planner_context_retrieval_incomplete document_id=%s queries=%d results=%d",
            document.document_id,
            len(queries),
            len(results),
        )
    scores_by_query: list[dict[str, float]] = []
    for batch in results:
        scores: dict[str, float] = {}
        for item in batch:
            if (
                item.document_id
                and document.document_id
                and item.document_id != document.document_id
            ):
                continue
            similarity = max(0.0, min(1.0, float(item.similarity)))
            scores[item.chunk_id] = max(scores.get(item.chunk_id, 0.0), similarity)
        scores_by_query.append(scores)
    if not any(scores_by_query):
        logger.warning(
            "planner_context_retrieval_empty document_id=%s queries=%d",
            document.document_id,
            len(queries),
        )
        return scores_by_query, "empty"
    return scores_by_query, "ok"


def _lexical_overlap(text: str, terms: Sequence[str]) -> float:
    if not terms:
        return 0.0
    token_set = _tokens(text)
    if not token_set:
        return 0.0
    matched = sum(1 for term in terms if term in token_set)
    return matched / len(terms)


def _rank_section_chunks(
    section: SectionUnit,
    query: RetrievalQuery,
    retrieval_scores: dict[str, float],
) -> tuple[Chunk, ...]:
    ranked: list[tuple[float, int, Chunk]] = []
    for position, chunk in enumerate(section.chunks):
        similarity = retrieval_scores.get(chunk.chunk_id, 0.0)
        lexical = _lexical_overlap(chunk.text, query.key_terms)
        anchor_bonus = 0.15 if position == 0 else 0.0
        score = (2.0 * similarity) + lexical + anchor_bonus
        ranked.append((score, position, chunk))
    ranked.sort(key=lambda item: (-item[0], item[1]))
    return tuple(chunk for _, _, chunk in ranked)


def _is_redundant(
    chunk: Chunk,
    selected_token_sets: Sequence[set[str]],
) -> bool:
    tokens = _tokens(chunk.text)
    if not tokens:
        return False
    for existing in selected_token_sets:
        union = tokens | existing
        if not union:
            continue
        if (len(tokens & existing) / len(union)) >= REDUNDANCY_JACCARD:
            return True
    return False


def _select_chunks(
    ordered: Sequence[Chunk],
    sections: Sequence[SectionUnit],
    queries: Sequence[RetrievalQuery],
    retrieval_scores: Sequence[dict[str, float]],
    *,
    max_chunks: int,
    max_chars: int,
) -> tuple[tuple[Chunk, ...], dict[str, object]]:
    if not ordered:
        return (), {
            "selected_chunks": 0,
            "selected_chars": 0,
            "duplicate_chunks_skipped": 0,
            "budget_chunks_skipped": 0,
            "sections_without_evidence": 0,
        }

    rankings = [
        _rank_section_chunks(
            section,
            query,
            retrieval_scores[index] if index < len(retrieval_scores) else {},
        )
        for index, (section, query) in enumerate(zip(sections, queries))
    ]
    selected: list[Chunk] = []
    selected_ids: set[str] = set()
    selected_token_sets: list[set[str]] = []
    total_chars = 0
    duplicate_skipped = 0
    budget_skipped = 0

    def add(chunk: Chunk, *, force: bool = False) -> bool:
        nonlocal total_chars, duplicate_skipped, budget_skipped
        if chunk.chunk_id in selected_ids:
            return False
        if _is_redundant(chunk, selected_token_sets):
            duplicate_skipped += 1
            return False
        if not force and selected and total_chars + chunk.char_count > max_chars:
            budget_skipped += 1
            return False
        selected.append(chunk)
        selected_ids.add(chunk.chunk_id)
        selected_token_sets.append(_tokens(chunk.text))
        total_chars += chunk.char_count
        return True

    # Preserve the opening and closing material, then cover sections evenly.
    add(ordered[0], force=True)
    if max_chunks > 1 and len(ordered) > 1:
        add(ordered[-1])

    anchor_indices = _sample_indices(len(sections), max(1, min(len(sections), max_chunks)))
    anchored_rankings = [rankings[index] for index in anchor_indices]
    for ranking in anchored_rankings:
        if len(selected) >= max_chunks:
            break
        for chunk in ranking:
            if add(chunk):
                break

    # Round-robin expansion keeps one section from dominating the context.
    per_section_cap = max(
        2,
        min(
            MAX_CHUNKS_PER_SECTION,
            math.ceil(max_chunks / max(1, len(anchored_rankings))),
        ),
    )
    for rank in range(1, per_section_cap):
        for ranking in anchored_rankings:
            if len(selected) >= max_chunks:
                break
            if rank < len(ranking):
                add(ranking[rank])
        if len(selected) >= max_chunks:
            break

    final = tuple(sorted(selected, key=lambda chunk: (chunk.ordinal, chunk.chunk_id)))
    selected_set = {chunk.chunk_id for chunk in final}
    sections_without_evidence = sum(
        1
        for section in sections
        if not any(chunk.chunk_id in selected_set for chunk in section.chunks)
    )
    return final, {
        "selected_chunks": len(final),
        "selected_chars": sum(chunk.char_count for chunk in final),
        "duplicate_chunks_skipped": duplicate_skipped,
        "budget_chunks_skipped": budget_skipped,
        "sections_without_evidence": sections_without_evidence,
    }


def _build_outline(
    sections: Sequence[SectionUnit],
    selected: Sequence[Chunk],
) -> tuple[dict[str, object], ...]:
    selected_ids = {chunk.chunk_id for chunk in selected}
    outline: list[dict[str, object]] = []
    preview_budget = MAX_OUTLINE_PREVIEW_CHARS
    for section in sections:
        evidence_ids = [
            chunk.chunk_id for chunk in section.chunks if chunk.chunk_id in selected_ids
        ]
        terms = _key_terms([chunk.text for chunk in section.chunks], 6)
        entry: dict[str, object] = {
            "section": section.title,
            "pages": _page_label(section.start_page, section.end_page),
            "chunk_count": len(section.chunks),
            "key_concepts": list(terms),
            "evidence_chunk_ids": evidence_ids,
        }
        if not evidence_ids and preview_budget > 0:
            # Keep a compact representation for sections that did not fit the
            # evidence budget, so no major part of the document disappears.
            preview = _first_sentence(section.chunks[0].text, OUTLINE_PREVIEW_CHARS)
            if preview:
                entry["preview"] = preview
                preview_budget -= len(preview)
        outline.append(entry)
    return tuple(outline)


def build_planner_context(
    document: ParsedDocument,
    chunks: Sequence[Chunk],
    retriever: KnowledgeRetriever,
    *,
    max_chunks: int = MAX_PLANNER_CONTEXT_CHUNKS,
    max_chars: int = MAX_PLANNER_CONTEXT_CHARS,
) -> PlannerContext:
    """Legacy retrieval-selected context fallback.

    Full website generation uses ``build_adaptive_planner_context`` instead. This
    function remains for callers that explicitly need the older bounded
    retrieval behavior and for its regression tests.
    """
    if max_chunks < 1:
        raise ValueError("max_chunks must be at least 1")
    if max_chars < 1:
        raise ValueError("max_chars must be at least 1")

    ordered = tuple(sorted(chunks, key=lambda chunk: (chunk.ordinal, chunk.chunk_id)))
    if not ordered:
        return PlannerContext(
            chunks=(),
            outline=(),
            queries=(),
            selected_ids=(),
            stats={
                "document_id": document.document_id,
                "candidate_chunks": 0,
                "section_count": 0,
                "query_count": 0,
                "retrieval_status": "no_chunks",
                "selected_chunks": 0,
                "selected_chars": 0,
                "sections_without_evidence": 0,
                "duplicate_chunks_skipped": 0,
                "budget_chunks_skipped": 0,
            },
        )

    sections = _group_sections(ordered)
    try:
        aligned_queries = tuple(_section_query(section) for section in sections)
    except Exception as exc:  # keep planning available with content-only queries
        logger.warning(
            "planner_context_query_generation_failed document_id=%s error=%s",
            document.document_id,
            exc,
        )
        aligned_queries = tuple(_fallback_query(section) for section in sections)
    query_indices = _sample_indices(
        len(aligned_queries), MAX_RETRIEVAL_QUERIES
    )
    queries = tuple(aligned_queries[index] for index in query_indices)
    sampled_scores, retrieval_status = _retrieve_scores(
        retriever, document, queries
    )
    retrieval_scores: list[dict[str, float]] = [{} for _ in sections]
    for query_position, section_index in enumerate(query_indices):
        if query_position < len(sampled_scores):
            retrieval_scores[section_index] = sampled_scores[query_position]
    selected, selection_stats = _select_chunks(
        ordered,
        sections,
        aligned_queries,
        retrieval_scores,
        max_chunks=max_chunks,
        max_chars=max_chars,
    )
    outline = _build_outline(sections, selected)
    if selection_stats["sections_without_evidence"]:
        logger.info(
            "planner_context_outline_only_sections document_id=%s sections=%s",
            document.document_id,
            selection_stats["sections_without_evidence"],
        )
    if selection_stats["budget_chunks_skipped"]:
        logger.info(
            "planner_context_budget_truncated document_id=%s skipped=%s",
            document.document_id,
            selection_stats["budget_chunks_skipped"],
        )
    stats: dict[str, object] = {
        "document_id": document.document_id,
        "candidate_chunks": len(ordered),
        "section_count": len(sections),
        "query_count": len(queries),
        "retrieval_status": retrieval_status,
        **selection_stats,
    }
    return PlannerContext(
        chunks=selected,
        outline=outline,
        queries=queries,
        selected_ids=tuple(chunk.chunk_id for chunk in selected),
        stats=stats,
    )


__all__ = [
    "MAX_PLANNER_CONTEXT_CHARS",
    "MAX_PLANNER_CONTEXT_CHUNKS",
    "PlannerContext",
    "RetrievalQuery",
    "SectionUnit",
    "build_planner_context",
    "generate_retrieval_queries",
]
