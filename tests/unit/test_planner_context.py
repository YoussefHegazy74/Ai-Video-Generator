"""Regression tests for document-derived planning context and retrieval.

The tests use synthetic documents and a deterministic retriever so they do not
need ChromaDB, API keys, or real model calls.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Sequence

import pytest

from ai_video_generator.agents.personalization import PersonalizationAgent
from ai_video_generator.agents.planning.context import (
    build_planner_context,
    generate_retrieval_queries,
)
from ai_video_generator.agents.planning.planning_agent import PlanningAgent
from ai_video_generator.agents.scene_planning.errors import (
    AgentInputError,
    AgentOutputError,
)
from ai_video_generator.agents.scene_planning.llm import LLMRequest, LLMResponse
from ai_video_generator.ingestion.chunking import Chunk
from ai_video_generator.ingestion.pdf_parser import (
    ParsedDocument,
    ParsedPage,
    ParsedSection,
)
from ai_video_generator.rag.retriever import KnowledgeRetriever
from ai_video_generator.rag.vector_store import RetrievedChunk

_WORDS = re.compile(r"[a-z0-9]+")


class FakeRetriever:
    """Keyword-overlap retriever with optional empty/failure behavior."""

    def __init__(
        self,
        chunks: Sequence[Chunk],
        *,
        empty: bool = False,
        fail: bool = False,
    ) -> None:
        self.chunks = list(chunks)
        self.empty = empty
        self.fail = fail
        self.queries: list[str] = []

    def retrieve_many(
        self,
        queries: Sequence[str],
        *,
        top_k: int = 12,
        document_id: str | None = None,
    ) -> list[list[RetrievedChunk]]:
        self.queries.extend(queries)
        if self.fail:
            raise RuntimeError("retriever unavailable")
        if self.empty:
            return [[] for _ in queries]
        batches: list[list[RetrievedChunk]] = []
        for query in queries:
            query_terms = set(_WORDS.findall(query.lower()))
            ranked: list[tuple[float, Chunk]] = []
            for chunk in self.chunks:
                if document_id and chunk.document_id != document_id:
                    continue
                chunk_terms = set(
                    _WORDS.findall(f"{chunk.section_title} {chunk.text}".lower())
                )
                overlap = len(query_terms & chunk_terms)
                score = overlap / max(1, len(query_terms))
                ranked.append((score, chunk))
            ranked.sort(key=lambda item: (-item[0], item[1].ordinal))
            batches.append(
                [
                    RetrievedChunk(
                        chunk_id=chunk.chunk_id,
                        text=chunk.text,
                        page_number=chunk.page_number,
                        section_title=chunk.section_title,
                        distance=max(0.0, 1.0 - score),
                        document_id=chunk.document_id,
                        source_filename=chunk.metadata.get("source_filename", ""),
                        chunk_index=chunk.ordinal - 1,
                        ordinal=chunk.ordinal,
                    )
                    for score, chunk in ranked[:top_k]
                ]
            )
        return batches


class CapturingLLM:
    def __init__(self, payload: Any) -> None:
        self.payload = payload
        self.requests: list[LLMRequest] = []

    def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        return LLMResponse(content=json.dumps(self.payload))


def _chunk(
    document_id: str,
    chunk_id: str,
    page: int,
    section: str,
    text: str,
    ordinal: int,
) -> Chunk:
    normalized = " ".join(text.split())
    return Chunk(
        chunk_id=chunk_id,
        document_id=document_id,
        page_number=page,
        section_title=section,
        text=normalized,
        char_count=len(normalized),
        token_estimate=max(1, len(normalized) // 4),
        ordinal=ordinal,
        metadata={
            "document_id": document_id,
            "chunk_id": chunk_id,
            "chunk_index": ordinal - 1,
            "source_filename": "deep_learning_guide.pdf",
            "page_number": page,
            "section_title": section,
            "ordinal": ordinal,
        },
    )


def _fixture(
    document_id: str,
    title: str,
    section_specs: Sequence[tuple[str, Sequence[str]]],
    *,
    source_filename: str = "deep_learning_guide.pdf",
) -> tuple[ParsedDocument, list[Chunk]]:
    pages: list[ParsedPage] = []
    sections: list[ParsedSection] = []
    chunks: list[Chunk] = []
    page_number = 1
    ordinal = 1
    for section_title, texts in section_specs:
        start_page = page_number
        for text in texts:
            pages.append(
                ParsedPage(
                    page_number=page_number,
                    text=text,
                    section_title=section_title,
                )
            )
            chunks.append(
                _chunk(
                    document_id,
                    f"chunk-{ordinal:03d}",
                    page_number,
                    section_title,
                    text,
                    ordinal,
                )
            )
            page_number += 1
            ordinal += 1
        sections.append(
            ParsedSection(section_title, start_page, page_number - 1)
        )
    document = ParsedDocument(
        document_id=document_id,
        title=title,
        source_path=Path(source_filename),
        pages=pages,
        sections=sections,
    )
    return document, chunks


def _embedded_fixture() -> tuple[ParsedDocument, list[Chunk]]:
    return _fixture(
        "embedded-doc",
        "Embedded Systems",
        [
            (
                "Embedded System Foundations",
                [
                    "An embedded system combines a processor, memory, and peripherals "
                    "to perform a dedicated function under real-time constraints.",
                    "Firmware is stored in flash memory and starts the controller "
                    "through a deterministic boot sequence.",
                ],
            ),
            (
                "Real-Time Operating Systems",
                [
                    "A real-time operating system schedules tasks with priorities "
                    "and bounded interrupt latency.",
                    "A mutex protects shared data when multiple tasks access the same "
                    "peripheral concurrently.",
                ],
            ),
            (
                "Interrupts and Scheduling",
                [
                    "An interrupt service routine must be short and defer heavy work "
                    "to a task.",
                    "Round-robin scheduling gives each ready task a fixed time slice "
                    "while a watchdog timer detects missed deadlines.",
                ],
            ),
        ],
    )


def _network_fixture() -> tuple[ParsedDocument, list[Chunk]]:
    return _fixture(
        "network-doc",
        "Computer Networks",
        [
            (
                "Network Layering",
                [
                    "The OSI model separates network communication into seven layers "
                    "with distinct responsibilities.",
                    "Encapsulation adds protocol headers as data moves down the stack.",
                ],
            ),
            (
                "TCP and UDP",
                [
                    "TCP provides reliable, ordered delivery using acknowledgements "
                    "and retransmission.",
                    "UDP is connectionless and favors low latency over guaranteed "
                    "delivery.",
                ],
            ),
            (
                "Subnetting and Routing",
                [
                    "Subnetting divides an IP address range into smaller logical "
                    "networks.",
                    "A router forwards packets between subnets using a routing table "
                    "and CIDR prefix.",
                ],
            ),
        ],
    )


def _deep_learning_fixture() -> tuple[ParsedDocument, list[Chunk]]:
    return _fixture(
        "dl-doc",
        "Deep Learning",
        [
            (
                "Neural Networks",
                [
                    "A neural network stacks layers of weighted units to learn "
                    "representations from data.",
                    "A convolutional layer shares filters across spatial positions.",
                ],
            ),
            (
                "Training",
                [
                    "Backpropagation computes gradients for each parameter in the "
                    "network.",
                    "Regularization reduces overfitting by penalizing large weights.",
                ],
            ),
            (
                "Evaluation",
                [
                    "Evaluation measures generalization on held-out data.",
                    "Attention lets a model weigh relationships between tokens.",
                ],
            ),
        ],
    )


def _coverage_fixture() -> tuple[ParsedDocument, list[Chunk]]:
    sections = [
        (
            "Foundations",
            [
                "Foundations define the basic vocabulary and assumptions of the field.",
                "A definition establishes the scope of the first major concept.",
                "The chapter introduces a foundational model and its constraints.",
            ],
        ),
        (
            "Mechanisms",
            [
                "A mechanism describes how the system transforms an input into an output.",
                "The mechanism has three stages and a feedback path.",
                "Each stage exposes a measurable intermediate result.",
            ],
        ),
        (
            "Worked Example",
            [
                "A worked example applies the mechanism to a small realistic case.",
                "The example traces inputs, intermediate values, and the final result.",
                "A second example changes one parameter and compares outcomes.",
            ],
        ),
        (
            "Trade-offs",
            [
                "Trade-offs compare accuracy, cost, latency, and maintainability.",
                "A design choice improves one property while weakening another.",
                "The chapter explains when each trade-off is acceptable.",
            ],
        ),
        (
            "Applications",
            [
                "Applications show where the concept is used in practice.",
                "A deployment example connects the concept to an operational setting.",
                "The final application summarizes the end-to-end benefit.",
            ],
        ),
    ]
    return _fixture("coverage-doc", "Coverage", sections)


def _planning_payload(source_ids: Sequence[str]) -> dict[str, Any]:
    ids = list(source_ids)
    scenes = []
    for index, title in enumerate(
        ("First Concept", "Second Concept", "Third Concept")
    ):
        scenes.append(
            {
                "title": title,
                "objective": f"Explain {title.lower()} using the supplied evidence.",
                "main_concept": f"{title} mechanism",
                "visual_focus": f"A labelled diagram that explains {title.lower()}.",
                "topics": [title.lower(), "evidence"],
                "target_duration_seconds": 60,
                "source_chunk_ids": [ids[min(index, len(ids) - 1)]],
            }
        )
    return {"lesson_title": "Test Lesson", "scenes": scenes}


def _preferences():
    return PersonalizationAgent().personalize(
        audience_level="intermediate",
        language="en",
        teaching_style="none",
    )


class RecordingEmbeddings:
    def __init__(self) -> None:
        self.batches: list[list[str]] = []

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        self.batches.append(list(texts))
        return [[1.0, 0.0] for _ in texts]


class RecordingStore:
    def __init__(self) -> None:
        self.calls: list[tuple[list[float], int, str | None]] = []

    def query(
        self,
        embedding: list[float],
        *,
        top_k: int = 12,
        document_id: str | None = None,
    ) -> list[RetrievedChunk]:
        self.calls.append((embedding, top_k, document_id))
        return []


def test_retrieve_many_batches_query_embeddings_once():
    embeddings = RecordingEmbeddings()
    store = RecordingStore()
    retriever = KnowledgeRetriever(store, embeddings)  # type: ignore[arg-type]

    results = retriever.retrieve_many(
        ["alpha query", "beta query"], top_k=3, document_id="doc-1"
    )

    assert results == [[], []]
    assert embeddings.batches == [["alpha query", "beta query"]]
    assert store.calls == [
        ([1.0, 0.0], 3, "doc-1"),
        ([1.0, 0.0], 3, "doc-1"),
    ]


def test_queries_are_content_derived_not_filename_or_domain():
    document, chunks = _embedded_fixture()
    retriever = FakeRetriever(chunks)
    context = build_planner_context(document, chunks, retriever)

    joined = " ".join(query.text.lower() for query in context.queries)
    assert "embedded" in joined
    assert "real-time" in joined or "rtos" in joined
    assert "deep learning" not in joined
    assert "neural" not in joined
    assert "deep_learning_guide" not in joined
    assert retriever.queries == [query.text for query in context.queries]


@pytest.mark.parametrize(
    ("fixture", "expected", "forbidden"),
    [
        (_embedded_fixture, "embedded", "neural"),
        (_network_fixture, "tcp", "neural"),
        (_deep_learning_fixture, "neural", "embedded"),
    ],
)
def test_dynamic_queries_generalize_across_domains(fixture, expected, forbidden):
    document, chunks = fixture()
    context = build_planner_context(document, chunks, FakeRetriever(chunks))
    joined = " ".join(query.text.lower() for query in context.queries)
    assert expected in joined
    assert forbidden not in joined


def test_context_covers_all_sections_with_traceable_ids():
    document, chunks = _coverage_fixture()
    context = build_planner_context(
        document, chunks, FakeRetriever(chunks), max_chunks=15, max_chars=30_000
    )

    assert len(context.outline) == 5
    assert [entry["section"] for entry in context.outline] == [
        "Foundations",
        "Mechanisms",
        "Worked Example",
        "Trade-offs",
        "Applications",
    ]
    for entry in context.outline:
        assert entry["evidence_chunk_ids"]
    assert len({chunk.chunk_id for chunk in context.chunks}) == len(context.chunks)
    assert [chunk.ordinal for chunk in context.chunks] == sorted(
        chunk.ordinal for chunk in context.chunks
    )
    assert set(context.selected_ids) == {
        chunk.chunk_id for chunk in context.chunks
    }


def test_large_document_budget_keeps_full_outline_and_caps_evidence():
    sections = []
    for section_index in range(12):
        texts = [
            f"Section {section_index} concept {item} explains a distinct mechanism, "
            f"its inputs, outputs, and measurable behavior in detail."
            for item in range(10)
        ]
        sections.append((f"Topic {section_index}", texts))
    document, chunks = _fixture("large-doc", "Large", sections)

    context = build_planner_context(
        document, chunks, FakeRetriever(chunks), max_chunks=24, max_chars=12_000
    )

    assert len(context.chunks) <= 24
    assert sum(chunk.char_count for chunk in context.chunks) <= 12_000
    assert len(context.outline) == 12
    assert all(entry["section"].startswith("Topic ") for entry in context.outline)


def test_many_sections_still_have_an_outline_entry_each():
    sections = [
        (
            f"Topic {index}",
            [
                f"Topic {index} introduces concept {index} and its purpose.",
                f"Topic {index} explains one mechanism and one measurable result.",
            ],
        )
        for index in range(40)
    ]
    document, chunks = _fixture("many-sections", "Many", sections)
    context = build_planner_context(
        document, chunks, FakeRetriever(chunks), max_chunks=12, max_chars=20_000
    )
    assert len(context.chunks) <= 12
    assert len(context.outline) == 40
    assert all(entry["section"] for entry in context.outline)
    assert len({chunk.chunk_id for chunk in context.chunks}) == len(context.chunks)


def test_relevant_section_does_not_crowd_out_other_topics():
    document, chunks = _fixture(
        "diversity-doc",
        "Diversity",
        [
            (
                "Dominant Topic",
                [
                    "The dominant topic repeats a central mechanism with many "
                    f"supporting details number {index}."
                    for index in range(20)
                ],
            ),
            (
                "Supporting Topic A",
                [
                    "Supporting topic A has an independent definition and one example.",
                    "Supporting topic A also has a second clarifying explanation.",
                ],
            ),
            (
                "Supporting Topic B",
                [
                    "Supporting topic B has a different mechanism and result.",
                    "Supporting topic B closes with a separate application.",
                ],
            ),
        ],
    )
    context = build_planner_context(
        document, chunks, FakeRetriever(chunks), max_chunks=12, max_chars=30_000
    )
    counts: dict[str, int] = {}
    for chunk in context.chunks:
        counts[chunk.section_title] = counts.get(chunk.section_title, 0) + 1
    assert counts.get("Supporting Topic A", 0) >= 1
    assert counts.get("Supporting Topic B", 0) >= 1
    assert counts.get("Dominant Topic", 0) <= 8


def test_duplicate_context_is_controlled():
    duplicate_text = (
        "A duplicate passage explains the same mechanism with identical wording "
        "and no additional information."
    )
    document, chunks = _fixture(
        "duplicate-doc",
        "Duplicates",
        [
            ("First Section", [duplicate_text, "A distinct first-section detail."]),
            ("Second Section", [duplicate_text, "A distinct second-section detail."]),
        ],
    )
    context = build_planner_context(
        document, chunks, FakeRetriever(chunks), max_chunks=10, max_chars=30_000
    )
    texts = [chunk.text for chunk in context.chunks]
    assert texts.count(duplicate_text) == 1
    assert context.stats["duplicate_chunks_skipped"] >= 1


def test_retrieval_failure_falls_back_to_content_selection():
    document, chunks = _embedded_fixture()
    context = build_planner_context(
        document, chunks, FakeRetriever(chunks, fail=True)
    )
    assert context.stats["retrieval_status"] == "failed"
    assert context.chunks
    assert all(chunk.text for chunk in context.chunks)
    assert all(query.text for query in context.queries)


def test_empty_retrieval_still_preserves_section_coverage():
    document, chunks = _embedded_fixture()
    context = build_planner_context(
        document, chunks, FakeRetriever(chunks, empty=True)
    )
    assert context.stats["retrieval_status"] == "empty"
    assert context.chunks
    assert all(entry["evidence_chunk_ids"] for entry in context.outline)


def test_query_generation_failure_uses_content_fallback(monkeypatch):
    document, chunks = _embedded_fixture()

    def fail_query_builder(section):  # noqa: ANN001 - intentional failure
        raise RuntimeError("query synthesis failed")

    monkeypatch.setattr(
        "ai_video_generator.agents.planning.context._section_query",
        fail_query_builder,
    )
    context = build_planner_context(document, chunks, FakeRetriever(chunks))
    assert context.queries
    assert "embedded" in context.queries[0].text.lower()
    assert context.chunks


def test_empty_chunks_return_empty_context_and_planner_rejects_it():
    document, _ = _embedded_fixture()
    context = build_planner_context(
        document, [], FakeRetriever([])
    )
    assert context.chunks == ()
    assert context.outline == ()
    assert context.queries == ()
    assert context.stats["retrieval_status"] == "no_chunks"

    with pytest.raises(AgentInputError):
        PlanningAgent(CapturingLLM({})).generate(
            lesson_id="empty-lesson",
            document=document,
            chunks=[],
            preferences=_preferences(),
            context_chunks=(),
            document_outline=(),
        )


def test_missing_metadata_is_handled_safely():
    text = "A topic without heading metadata still contains useful technical content."
    chunk = _chunk("missing-meta", "chunk-001", 0, "", text, 1)
    document = ParsedDocument(
        document_id="missing-meta",
        title="Metadata",
        source_path=Path("deep_learning_guide.pdf"),
        pages=[ParsedPage(0, text, None)],
    )
    context = build_planner_context(document, [chunk], FakeRetriever([chunk]))
    assert context.chunks
    assert context.outline[0]["section"] == "Document"
    assert context.outline[0]["pages"] == "unknown"
    assert context.queries[0].text


def test_poor_quality_text_uses_a_content_fallback_query():
    text = "123 456 !!!"
    chunk = _chunk("poor-text", "chunk-001", 1, "", text, 1)
    document = ParsedDocument(
        document_id="poor-text",
        title="Poor",
        source_path=Path("deep_learning_guide.pdf"),
        pages=[ParsedPage(1, text, None)],
    )
    queries = generate_retrieval_queries([chunk])
    assert queries
    assert queries[0].text
    assert "deep learning" not in queries[0].text.lower()


def test_planner_prompt_contains_outline_and_only_selected_evidence():
    document, chunks = _embedded_fixture()
    context = build_planner_context(
        document, chunks, FakeRetriever(chunks), max_chunks=5, max_chars=8_000
    )
    selected_ids = [chunk.chunk_id for chunk in context.chunks]
    assert selected_ids
    payload = _planning_payload(selected_ids)
    llm = CapturingLLM(payload)
    plan = PlanningAgent(llm).generate(
        lesson_id="planner-context",
        document=document,
        chunks=chunks,
        preferences=_preferences(),
        context_chunks=context.chunks,
        document_outline=context.outline,
    )

    prompt = llm.requests[0].user_prompt
    assert "Document outline" in prompt
    assert "Complete source evidence" in prompt
    assert "only allowed source IDs" in prompt
    assert "deep learning" not in prompt.lower()
    assert "deep_learning_guide" not in prompt
    for chunk in context.chunks:
        assert chunk.chunk_id in prompt
        assert chunk.section_title in prompt
    for entry in context.outline:
        assert str(entry["section"]) in prompt
    excluded = [chunk for chunk in chunks if chunk.chunk_id not in set(selected_ids)]
    assert excluded
    # Sections without evidence retain a compact preview, so compare against a
    # chunk from a section that does have evidence.
    selected_sections = {chunk.section_title for chunk in context.chunks}
    excluded_text = next(
        chunk.text for chunk in excluded if chunk.section_title in selected_sections
    )
    assert excluded_text not in prompt
    assert len(plan.scenes) == 3
    assert llm.requests[0].metadata["planner_context_chunks"] == str(
        len(context.chunks)
    )
    assert llm.requests[0].metadata["planner_outline_sections"] == str(
        len(context.outline)
    )


def test_planner_rejects_source_id_outside_selected_context():
    document, chunks = _embedded_fixture()
    context = build_planner_context(
        document, chunks, FakeRetriever(chunks), max_chunks=4, max_chars=8_000
    )
    selected = {chunk.chunk_id for chunk in context.chunks}
    excluded = next(chunk for chunk in chunks if chunk.chunk_id not in selected)
    payload = _planning_payload([excluded.chunk_id])
    llm = CapturingLLM(payload)
    with pytest.raises(AgentOutputError):
        PlanningAgent(llm).generate(
            lesson_id="bad-citation",
            document=document,
            chunks=chunks,
            preferences=_preferences(),
            context_chunks=context.chunks,
            document_outline=context.outline,
        )


def test_personalization_guidance_is_domain_neutral():
    for audience in ("beginner", "intermediate", "advanced"):
        brief = PersonalizationAgent().personalize(
            audience_level=audience,
            language="en",
            teaching_style="none",
        )
        lowered = brief.style_guidance.lower()
        assert "deep learning" not in lowered
        assert "machine learning" not in lowered
        assert "neural" not in lowered
