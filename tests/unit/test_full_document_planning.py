"""Tests for full-document and hierarchical Planner context selection."""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Sequence

import pytest

from ai_video_generator.agents.planning.adaptive_context import (
    build_adaptive_planner_context,
)
from ai_video_generator.agents.planning.budget import PromptBudget
from ai_video_generator.agents.planning.coverage import build_planner_coverage
from ai_video_generator.agents.planning.document_analysis import (
    DocumentUnderstandingError,
)
from ai_video_generator.agents.orchestration.workflow_orchestrator import (
    WorkflowOrchestrator,
)
from ai_video_generator.agents.planning.planning_agent import PlanningAgent
from ai_video_generator.agents.personalization import PersonalizationAgent
from ai_video_generator.agents.scene_planning.llm import (
    LLMRequest,
    LLMResponse,
)
from ai_video_generator.ingestion.chunking import Chunk
from ai_video_generator.ingestion.pdf_parser import (
    ParsedDocument,
    ParsedPage,
    ParsedSection,
)
from ai_video_generator.models.lesson_plan import (
    AudienceLevel,
    LessonPlan,
    PersonalizationBrief,
    SceneBrief,
)
from ai_video_generator.models.source import (
    PageRange,
    SourceExcerpt,
    SourceReference,
)


def _fixture(
    document_id: str,
    section_specs: Sequence[tuple[str, Sequence[str]]],
    *,
    title: str = "Audit Fixture",
) -> tuple[ParsedDocument, list[Chunk]]:
    pages: list[ParsedPage] = []
    sections: list[ParsedSection] = []
    chunks: list[Chunk] = []
    page_number = 1
    ordinal = 1
    for section_title, texts in section_specs:
        start = page_number
        for text in texts:
            normalized = " ".join(text.split())
            pages.append(ParsedPage(page_number, normalized, section_title))
            chunks.append(
                Chunk(
                    chunk_id=f"chunk-{ordinal:03d}",
                    document_id=document_id,
                    page_number=page_number,
                    section_title=section_title,
                    text=normalized,
                    char_count=len(normalized),
                    token_estimate=max(1, len(normalized) // 4),
                    ordinal=ordinal,
                    metadata={
                        "document_id": document_id,
                        "chunk_id": f"chunk-{ordinal:03d}",
                        "chunk_index": ordinal - 1,
                        "source_filename": "fixture.pdf",
                        "page_number": page_number,
                        "section_title": section_title,
                        "ordinal": ordinal,
                    },
                )
            )
            page_number += 1
            ordinal += 1
        sections.append(ParsedSection(section_title, start, page_number - 1))
    document = ParsedDocument(
        document_id=document_id,
        title=title,
        source_path=Path("fixture.pdf"),
        pages=pages,
        sections=sections,
    )
    return document, chunks


def _section_payload(request: LLMRequest) -> dict[str, Any]:
    ids = re.findall(r'"chunk_id": "([^"]+)"', request.user_prompt)
    section_match = re.search(r"Section: (.+)\n", request.user_prompt)
    section_title = section_match.group(1).strip() if section_match else "Section"
    assert ids, request.user_prompt[:500]
    return {
        "section_title": section_title,
        "summary": f"Summary of {section_title}.",
        "concepts": [
            {
                "title": f"Concept from {ids[0]}",
                "kind": "concept",
                "explanation": f"An explanation grounded in {ids[0]}.",
                "source_chunk_ids": [ids[0]],
                "page_numbers": [1],
                "details": ["A retained source detail."],
                "formulas": [],
                "examples": ["A source example."],
                "prerequisites": [],
                "relationships": [],
                "terms": [section_title],
            }
        ],
    }


class SectionLLM:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.requests: list[LLMRequest] = []

    def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        if self.fail:
            return LLMResponse(
                content=json.dumps(
                    {"section_title": "Section", "summary": "", "concepts": []}
                )
            )
        return LLMResponse(content=json.dumps(_section_payload(request)))


class PlanningLLM(SectionLLM):
    def __init__(self, plan_payload: dict[str, Any]) -> None:
        super().__init__()
        self.plan_payload = plan_payload

    def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        if request.metadata.get("agent") == "document_section_analyst":
            return LLMResponse(content=json.dumps(_section_payload(request)))
        return LLMResponse(content=json.dumps(self.plan_payload))


def _planning_payload(ids: Sequence[str]) -> dict[str, Any]:
    scenes = []
    for index, title in enumerate(("Concept One", "Concept Two", "Concept Three")):
        scenes.append(
            {
                "title": title,
                "objective": f"Explain {title.lower()} from the source.",
                "main_concept": f"{title} mechanism",
                "visual_focus": f"A source-grounded diagram for {title.lower()}.",
                "topics": [title.lower(), "source evidence"],
                "target_duration_seconds": 60,
                "source_chunk_ids": [ids[min(index, len(ids) - 1)]],
            }
        )
    return {"lesson_title": "Full Context Lesson", "scenes": scenes}


def _preferences() -> PersonalizationBrief:
    return PersonalizationAgent().personalize(
        audience_level="intermediate",
        language="en",
        teaching_style="none",
    )


def test_direct_mode_passes_every_chunk_and_metadata():
    sections = [
        (f"Section {section}", [f"content-{section}-{index} " * 8 for index in range(10)])
        for section in range(4)
    ]
    document, chunks = _fixture("direct-doc", sections)
    assert len(chunks) > 36

    context = build_adaptive_planner_context(
        document,
        chunks,
        None,
        budget=PromptBudget(context_window_tokens=1_000_000),
    )

    assert context.mode == "direct"
    assert context.chunks == tuple(chunks)
    assert context.processed_ids == tuple(chunk.chunk_id for chunk in chunks)
    assert [chunk.chunk_id for chunk in context.chunks] == [
        f"chunk-{index:03d}" for index in range(1, len(chunks) + 1)
    ]
    assert [chunk.page_number for chunk in context.chunks] == [
        chunk.page_number for chunk in chunks
    ]
    assert context.stats["selected_chunks"] == len(chunks)


def test_many_sections_and_topics_are_all_processed_directly():
    sections = [
        (
            f"Domain Topic {section}",
            [
                f"domain-{section}-concept-{index} has a distinct mechanism and example."
                for index in range(3)
            ],
        )
        for section in range(12)
    ]
    document, chunks = _fixture("many-topics-doc", sections)
    context = build_adaptive_planner_context(
        document, chunks, None, budget=PromptBudget(context_window_tokens=1_000_000)
    )
    assert context.mode == "direct"
    assert len(context.outline) == 12
    assert len(context.processed_ids) == len(chunks)
    assert {entry["section"] for entry in context.outline} == {
        f"Domain Topic {section}" for section in range(12)
    }


def test_direct_mode_prompt_contains_all_source_chunks():
    document, chunks = _fixture(
        "prompt-doc",
        [
            ("First Section", ["alpha source text " * 30]),
            ("Second Section", ["beta source text " * 30]),
        ],
    )
    context = build_adaptive_planner_context(
        document, chunks, None, budget=PromptBudget(context_window_tokens=1_000_000)
    )
    llm = PlanningLLM(_planning_payload([chunks[0].chunk_id]))
    plan = PlanningAgent(llm, temperature=0.0).generate(
        lesson_id="prompt-lesson",
        document=document,
        chunks=chunks,
        preferences=_preferences(),
        context_chunks=context.chunks,
        document_outline=context.outline,
        prompt_budget=PromptBudget(context_window_tokens=1_000_000),
    )
    prompt = llm.requests[-1].user_prompt
    assert "Complete source evidence" in prompt
    for chunk in chunks:
        assert chunk.chunk_id in prompt
        assert chunk.text in prompt
    assert len(plan.scenes) == 3


def test_hierarchical_mode_analyzes_every_section_and_chunk(tmp_path: Path):
    sections = [
        (
            "Chapter One",
            [f"chapter-one detail-{index} " * 100 for index in range(5)],
        ),
        (
            "Chapter Two",
            [f"chapter-two detail-{index} " * 100 for index in range(5)],
        ),
    ]
    document, chunks = _fixture("hierarchical-doc", sections)
    budget = PromptBudget(
        context_window_tokens=5_000,
        reserved_output_tokens=500,
        safety_tokens=500,
        prompt_overhead_tokens=500,
    )
    llm = SectionLLM()
    context = build_adaptive_planner_context(
        document,
        chunks,
        llm,
        budget=budget,
        lesson_dir=tmp_path,
    )

    assert context.mode == "hierarchical"
    assert context.analysis is not None
    assert [section["section"] for section in context.analysis["sections"]] == [
        "Chapter One",
        "Chapter Two",
    ]
    assert set(context.processed_ids) == {
        chunk.chunk_id for chunk in chunks
    }
    for section in context.analysis["sections"]:
        assert section["chunk_ids"]
        assert section["pages"]
        assert section["concepts"][0]["source_chunk_ids"]
    assert (tmp_path / "document_analysis.json").is_file()
    assert llm.requests
    assert all(
        request.metadata["agent"] == "document_section_analyst"
        for request in llm.requests
    )


def test_hierarchical_analysis_cache_is_reused_for_unchanged_chunks(
    tmp_path: Path,
):
    document, chunks = _fixture(
        "cache-doc",
        [
            ("Cached Section", ["cached source content " * 100 for _ in range(8)]),
        ],
    )
    budget = PromptBudget(
        context_window_tokens=4_000,
        reserved_output_tokens=500,
        safety_tokens=500,
        prompt_overhead_tokens=500,
    )
    first_llm = SectionLLM()
    first = build_adaptive_planner_context(
        document,
        chunks,
        first_llm,
        budget=budget,
        lesson_dir=tmp_path,
    )
    second_llm = SectionLLM()
    second = build_adaptive_planner_context(
        document,
        chunks,
        second_llm,
        budget=budget,
        lesson_dir=tmp_path,
    )
    assert first.mode == "hierarchical"
    assert second.mode == "hierarchical"
    assert second.stats["analysis_cache_reused"] is True
    assert second_llm.requests == []
    assert len(first_llm.requests) > 0


def test_large_section_is_split_into_multiple_batches():
    document, chunks = _fixture(
        "large-section-doc",
        [
            (
                "One Huge Section",
                [f"unique-section-content-{index} " * 30 for index in range(14)],
            )
        ],
    )
    budget = PromptBudget(
        context_window_tokens=4_000,
        reserved_output_tokens=500,
        safety_tokens=500,
        prompt_overhead_tokens=500,
    )
    llm = SectionLLM()
    context = build_adaptive_planner_context(document, chunks, llm, budget=budget)

    assert context.mode == "hierarchical"
    assert context.analysis is not None
    assert context.analysis["batch_count"] > 1
    assert len(llm.requests) == context.analysis["batch_count"]
    assert set(context.processed_ids) == {chunk.chunk_id for chunk in chunks}


def test_failed_section_analysis_is_not_silently_ignored():
    document, chunks = _fixture(
        "failure-doc",
        [("Section A", ["failure section content " * 100, "more failure content " * 100, "extra failure content " * 100])],
    )
    budget = PromptBudget(
        context_window_tokens=3_000,
        reserved_output_tokens=400,
        safety_tokens=400,
        prompt_overhead_tokens=400,
    )
    with pytest.raises(DocumentUnderstandingError):
        build_adaptive_planner_context(
            document, chunks, SectionLLM(fail=True), budget=budget
        )


def test_hierarchical_planner_receives_analysis_not_full_chunk_catalog():
    document, chunks = _fixture(
        "analysis-prompt-doc",
        [
            ("Section A", ["analysis source alpha " * 100 for _ in range(10)]),
            ("Section B", ["analysis source beta " * 100 for _ in range(10)]),
        ],
    )
    analysis_llm = SectionLLM()
    budget = PromptBudget(
        context_window_tokens=10_000,
        reserved_output_tokens=500,
        safety_tokens=500,
        prompt_overhead_tokens=500,
    )
    context = build_adaptive_planner_context(
        document, chunks, analysis_llm, budget=budget
    )
    plan_payload = _planning_payload(
        [section["chunk_ids"][0] for section in context.analysis["sections"]]
    )
    planning_llm = PlanningLLM(plan_payload)
    # Reuse the section analysis from the first fake for the planning call.
    class CombinedLLM:
        def generate(self, request: LLMRequest) -> LLMResponse:
            if request.metadata.get("agent") == "document_section_analyst":
                return analysis_llm.generate(request)
            return planning_llm.generate(request)

    PlanningAgent(CombinedLLM(), temperature=0.0).generate(
        lesson_id="analysis-lesson",
        document=document,
        chunks=chunks,
        preferences=_preferences(),
        document_analysis=context.analysis,
        document_outline=context.outline,
        prompt_budget=budget,
    )
    prompt = planning_llm.requests[-1].user_prompt
    assert "Comprehensive document analysis" in prompt
    assert "Section A" in prompt
    assert "Section B" in prompt


def test_budget_reserves_output_and_safety_tokens():
    budget = PromptBudget(
        context_window_tokens=10_000,
        reserved_output_tokens=1_000,
        safety_tokens=500,
        prompt_overhead_tokens=2_000,
    )
    assert budget.max_prompt_tokens == 8_500
    assert budget.max_document_tokens == 6_500
    assert not budget.request_fits(
        system_prompt="x" * 30_000,
        user_prompt="y" * 30_000,
        schema_text="z" * 30_000,
    )


def test_coverage_report_flags_unrepresented_section():
    document, chunks = _fixture(
        "coverage-doc",
        [
            ("Covered Section", ["covered content " * 30]),
            ("Omitted Section", ["omitted content " * 30]),
        ],
    )
    context = build_adaptive_planner_context(
        document, chunks, None, budget=PromptBudget(context_window_tokens=1_000_000)
    )
    first = chunks[0]
    excerpt = SourceExcerpt(
        source_id=f"src-{first.chunk_id}",
        reference=SourceReference(
            document_id=document.document_id,
            page_number=first.page_number,
            section_title=first.section_title,
        ),
        text=first.text,
    )
    scene = SceneBrief(
        scene_id="scene-001",
        sequence=1,
        title="Covered Section",
        objective="Explain the covered section from the source.",
        topics=("covered",),
        target_duration_seconds=60,
        source_excerpts=(excerpt,),
        main_concept="Covered concept",
        visual_focus="A source-grounded diagram.",
    )
    plan = LessonPlan(
        lesson_id="coverage-lesson",
        title="Coverage Lesson",
        selected_pages=(PageRange(1, document.page_count),),
        preferences=PersonalizationBrief(
            audience_level=AudienceLevel.INTERMEDIATE,
            language="en",
            teaching_style="none",
        ),
        scenes=(scene,),
    )
    report = build_planner_coverage(plan, context)
    assert report["status"] == "partial"
    assert report["uncovered_sections"]
    assert report["unprocessed_chunk_ids"] == []


def test_orchestrator_plan_node_passes_all_chunks_to_planner(tmp_path: Path):
    document, chunks = _fixture(
        "orchestrator-doc",
        [
            ("Section A", ["orchestrator alpha " * 30, "orchestrator alpha two " * 30]),
            ("Section B", ["orchestrator beta " * 30]),
        ],
    )
    excerpts = []
    for chunk in chunks:
        excerpts.append(
            SourceExcerpt(
                source_id=f"src-{chunk.chunk_id}",
                reference=SourceReference(
                    document_id=document.document_id,
                    page_number=chunk.page_number,
                    section_title=chunk.section_title,
                ),
                text=chunk.text,
            )
        )
    scenes = tuple(
        SceneBrief(
            scene_id=f"scene-{index:03d}",
            sequence=index,
            title=f"Scene {index}",
            objective="Explain this source concept.",
            topics=("source",),
            target_duration_seconds=60,
            source_excerpts=(excerpts[index - 1],),
            main_concept="Source concept",
            visual_focus="A source-grounded diagram.",
        )
        for index in range(1, len(excerpts) + 1)
    )
    plan = LessonPlan(
        lesson_id="orchestrator-plan",
        title="Orchestrator Plan",
        selected_pages=(PageRange(1, document.page_count),),
        preferences=_preferences(),
        scenes=scenes,
    )

    class FakePlanner:
        def __init__(self) -> None:
            self.kwargs: dict[str, Any] = {}

        def generate(self, **kwargs):
            self.kwargs = kwargs
            return plan

    orchestrator = WorkflowOrchestrator.__new__(WorkflowOrchestrator)
    orchestrator._settings = SimpleNamespace(
        opencode_go_context_window_tokens=1_000_000,
        opencode_go_max_output_tokens=16_384,
    )
    orchestrator._planning = FakePlanner()
    orchestrator._llm = None
    state = {
        "document": document,
        "chunks": chunks,
        "lesson_id": "orchestrator-plan",
        "lesson_dir": str(tmp_path),
        "preferences": _preferences(),
        "target_duration_seconds": None,
        "scene_count": None,
    }

    result = orchestrator._plan(state)

    assert len(orchestrator._planning.kwargs["context_chunks"]) == len(chunks)
    assert orchestrator._planning.kwargs["document_analysis"] is None
    assert result["planner_coverage"]["status"] == "complete"
    assert (tmp_path / "planner_coverage.json").is_file()
    assert (tmp_path / "lesson_plan.json").is_file()


def test_planner_can_explicitly_exclude_a_section():
    document, chunks = _fixture(
        "exclusion-doc",
        [
            ("Core Section", ["core content " * 30]),
            ("Administrative Section", ["administrative content " * 30]),
        ],
    )
    context = build_adaptive_planner_context(
        document, chunks, None, budget=PromptBudget(context_window_tokens=1_000_000)
    )
    first = chunks[0]
    excerpt = SourceExcerpt(
        source_id=f"src-{first.chunk_id}",
        reference=SourceReference(
            document_id=document.document_id,
            page_number=first.page_number,
            section_title=first.section_title,
        ),
        text=first.text,
    )
    scene = SceneBrief(
        scene_id="scene-001",
        sequence=1,
        title="Core Section",
        objective="Explain the core source section.",
        topics=("core",),
        target_duration_seconds=60,
        source_excerpts=(excerpt,),
        main_concept="Core concept",
        visual_focus="A source-grounded diagram.",
    )
    plan = LessonPlan(
        lesson_id="exclusion-lesson",
        title="Exclusion Lesson",
        selected_pages=(PageRange(1, document.page_count),),
        preferences=PersonalizationBrief(
            audience_level=AudienceLevel.INTERMEDIATE,
            language="en",
            teaching_style="none",
        ),
        scenes=(scene,),
        coverage={
            "excluded_sections": [
                {
                    "section": "Administrative Section",
                    "reason": "Non-instructional administrative metadata.",
                }
            ]
        },
    )
    report = build_planner_coverage(plan, context)
    assert report["status"] == "complete_with_exclusions"
    assert report["uncovered_sections"] == []
    assert report["intentionally_excluded_sections"][0]["section"] == (
        "Administrative Section"
    )


def test_domain_neutral_hierarchical_analysis_does_not_require_deep_learning():
    document, chunks = _fixture(
        "embedded-doc",
        [
            (
                "Embedded Systems",
                [
                    "An embedded system combines a processor, memory, and "
                    "peripherals for a dedicated real-time function. " * 100
                    for _ in range(3)
                ],
            ),
            (
                "Computer Networks",
                [
                    "TCP provides reliable ordered delivery using acknowledgements. " * 100
                    for _ in range(3)
                ],
            ),
        ],
        title="Embedded Systems and Networks",
    )
    budget = PromptBudget(
        context_window_tokens=8_000,
        reserved_output_tokens=500,
        safety_tokens=500,
        prompt_overhead_tokens=500,
    )
    llm = SectionLLM()
    context = build_adaptive_planner_context(document, chunks, llm, budget=budget)
    sent = "\n".join(request.user_prompt for request in llm.requests).lower()
    assert "embedded" in sent
    assert "tcp" in sent
    assert "deep learning" not in sent
