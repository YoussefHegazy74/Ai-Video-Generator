"""Planning Agent: grounded lesson outline and scene briefs.

The agent uses the supplied document outline and selected evidence chunks as its
only knowledge source and returns a validated ``LessonPlan``. It never invents
source IDs or topics.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Sequence

from ...ingestion.chunking import Chunk
from ...ingestion.pdf_parser import ParsedDocument
from ...models.base import ContractError
from ...models.lesson_plan import (
    LessonPlan,
    PersonalizationBrief,
    SceneBrief,
)
from ...models.source import PageRange, SourceExcerpt, SourceReference
from ...prompts import (
    ANNOTATION_LAYOUT_POLICY,
    CORE_VIDEO_POLICY,
    DURATION_POLICY,
    KEY_TAKEAWAY_POLICY,
    PAGE_COMPOSITION_POLICY,
    VISUAL_PLANNING_POLICY,
    find_counter_patterns,
    prompt_with_policy,
)
from ..scene_planning.errors import (
    AgentInputError,
    AgentOutputError,
    LLMProviderError,
    LLMResponseFormatError,
    ScenePlanningError,
)
from ..scene_planning.llm import LLMClient, LLMRequest, LLMResponse, parse_json_object
from .budget import PromptBudget

PLANNING_PROMPT_VERSION = "4.2.0"
MAX_LESSON_SCENES = 18

PLANNING_OUTPUT_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "LessonPlanDraft",
    "type": "object",
    "additionalProperties": False,
    "required": ["lesson_title", "scenes"],
    "properties": {
        "lesson_title": {"type": "string", "minLength": 3, "maxLength": 300},
        "coverage": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "excluded_sections": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["section", "reason"],
                        "properties": {
                            "section": {
                                "type": "string",
                                "minLength": 1,
                                "maxLength": 300,
                            },
                            "reason": {
                                "type": "string",
                                "minLength": 3,
                                "maxLength": 500,
                            },
                        },
                    },
                }
            },
        },
        "scenes": {
            "type": "array",
            "minItems": 3,
            "maxItems": MAX_LESSON_SCENES,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "title",
                    "objective",
                    "main_concept",
                    "visual_focus",
                    "topics",
                    "target_duration_seconds",
                    "source_chunk_ids",
                ],
                "properties": {
                    "title": {"type": "string", "minLength": 3, "maxLength": 200},
                    "objective": {"type": "string", "minLength": 10, "maxLength": 1_200},
                    "main_concept": {
                        "type": "string",
                        "minLength": 3,
                        "maxLength": 300,
                    },
                    "visual_focus": {
                        "type": "string",
                        "minLength": 10,
                        "maxLength": 1_200,
                    },
                    "topics": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 6,
                        "items": {"type": "string", "minLength": 2, "maxLength": 200},
                    },
                    "target_duration_seconds": {
                        "type": "number",
                        "minimum": 20,
                        "maximum": 180,
                    },
                    "source_chunk_ids": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 5,
                        "items": {"type": "string", "minLength": 3, "maxLength": 80},
                    },
                },
            },
        },
    },
}

PLANNING_SYSTEM_PROMPT = prompt_with_policy(
    """\
You are the Planning Agent for an intermediate-level educational whiteboard
video about the supplied document.

Your job is to turn the supplied source outline and evidence chunks into a
coherent lesson outline. The video must teach the document's actual content, in
a logical order, without inventing facts, examples, page numbers, or source IDs.

Planning rules:
1. Use only the supplied source chunks. Do not add outside facts.
2. Build a sequence that starts with an introduction and ends with a conclusion.
3. Every scene must cite at least one real source_chunk_id from the supplied
   evidence.
4. Keep the plan appropriate for an intermediate learner: precise definitions,
   mechanisms, trade-offs, and concrete examples.
5. The whiteboard is the only visual medium. Do not plan an on-screen instructor,
   presenter, face, body, hands, or avatar.
6. Use meaningful section titles. Never put scene numbers, slide numbers, or
   progress counters in titles or objectives.
7. ONE MAIN CONCEPT PER SCENE. Each scene's main_concept must name exactly one
   educational idea or one tightly connected mechanism. Topics are supporting
   facets of that same concept, not a list of unrelated chapters. If a genuinely
   different idea needs explanation, create a separate scene. Do not routinely
   bundle several distinct mechanisms, methods, or applications into one page.
8. visual_focus must describe one dominant educational illustration for the
   scene: the actual components, structure, data flow, curve, grid, or process
   the learner should see. It is not a list of four independent diagrams.
9. Choose the number of scenes and per-scene durations from the content's
   concepts, structure, and complexity. Do not force a fixed total duration.
   Short documents should produce shorter lessons; dense documents may produce
   more scenes. Do not split scenes only to inflate duration and do not merge
   distinct concepts only to shorten it.
10. Every scene must identify a concrete visual explanation opportunity that the
    Whiteboard Director can build progressively with detailed, subject-specific
    drawing primitives.
11. The requested output language is English. Keep the plan in English.
12. Return exactly one JSON object matching the supplied schema.
""",
    CORE_VIDEO_POLICY,
    PAGE_COMPOSITION_POLICY,
    DURATION_POLICY,
    VISUAL_PLANNING_POLICY,
    ANNOTATION_LAYOUT_POLICY,
    KEY_TAKEAWAY_POLICY,
)


def planning_system_prompt(language: str) -> str:
    """Keep the plan in the requested language.

    English output is byte-for-byte identical to the original prompt. Arabic
    uses the same structure and policies but asks for an Arabic plan so the
    existing Arabic scene/visual prompts and Arabic TTS voice receive Arabic
    scene titles and objectives.
    """
    label = "Arabic" if language.lower().startswith("ar") else "English"
    return PLANNING_SYSTEM_PROMPT.replace(
        "11. The requested output language is English. Keep the plan in English.",
        f"11. The requested output language is {label}. Keep the plan in {label}.",
    )


@dataclass(frozen=True, slots=True)
class ContentProfile:
    word_count: int
    section_count: int
    chunk_count: int
    recommended_scene_count: int
    recommended_min_seconds: int
    recommended_max_seconds: int


def _clean_planning_text(value: str) -> str:
    return " ".join(value.replace("\ufffd", " - ").split())


def estimate_content_profile(
    document: ParsedDocument, chunks: Sequence[Chunk]
) -> ContentProfile:
    """Estimate lesson scope from source size and structure, not page count."""
    word_count = len(document.full_text.split())
    section_count = len(document.sections)
    chunk_count = len(chunks)
    recommended_scene_count = max(
        3, min(MAX_LESSON_SCENES, round(word_count / 250) or 3)
    )
    # A narrated lesson is a curated explanation, not a full read-through. One
    # main concept per page and a rich dominant diagram need enough time to
    # explain and draw, so the allowance is slightly wider than v2's.
    minimum = max(180, min(1_800, round(word_count * 0.18)))
    maximum = max(minimum + 120, min(3_600, round(word_count * 0.40)))
    return ContentProfile(
        word_count=word_count,
        section_count=section_count,
        chunk_count=chunk_count,
        recommended_scene_count=recommended_scene_count,
        recommended_min_seconds=minimum,
        recommended_max_seconds=maximum,
    )


class PlanningAgent:
    agent_name = "planning_agent"
    prompt_version = PLANNING_PROMPT_VERSION

    def __init__(self, llm_client: LLMClient, *, temperature: float = 0.2) -> None:
        if not hasattr(llm_client, "generate"):
            raise TypeError("llm_client must implement generate(request) -> LLMResponse")
        self._llm = llm_client
        self._temperature = temperature

    def generate(
        self,
        *,
        lesson_id: str,
        document: ParsedDocument,
        chunks: Sequence[Chunk],
        preferences: PersonalizationBrief,
        target_duration_seconds: float | None = None,
        scene_count: int | None = None,
        retrieved_chunk_ids: Sequence[str] = (),
        context_chunks: Sequence[Chunk] | None = None,
        document_outline: Sequence[dict[str, Any]] = (),
        document_analysis: dict[str, Any] | None = None,
        prompt_budget: PromptBudget | None = None,
    ) -> LessonPlan:
        if not chunks:
            raise AgentInputError("Planning Agent requires at least one source chunk")
        if scene_count is not None and not 3 <= scene_count <= MAX_LESSON_SCENES:
            raise AgentInputError(
                f"scene_count must be between 3 and {MAX_LESSON_SCENES} when provided"
            )
        if target_duration_seconds is not None and not 60 <= target_duration_seconds <= 3600:
            raise AgentInputError(
                "target_duration_seconds must be between 60 and 3600 when provided"
            )

        chunk_by_id = {chunk.chunk_id: chunk for chunk in chunks}
        if len(chunk_by_id) != len(chunks):
            raise AgentInputError("chunk IDs must be unique")
        profile = estimate_content_profile(document, chunks)

        if document_analysis is not None:
            # Hierarchical analysis references IDs from the complete source
            # catalog, so the Planner may cite any analyzed chunk.
            evidence_chunks = tuple(chunks)
        elif context_chunks is None:
            evidence_chunks = tuple(chunks)
        else:
            canonical_chunks: list[Chunk] = []
            seen_ids: set[str] = set()
            for candidate in context_chunks:
                if candidate.chunk_id not in chunk_by_id:
                    raise AgentInputError(
                        "planner context contains an unknown source chunk id "
                        f"'{candidate.chunk_id}'"
                    )
                if candidate.chunk_id in seen_ids:
                    continue
                seen_ids.add(candidate.chunk_id)
                canonical_chunks.append(chunk_by_id[candidate.chunk_id])
            evidence_chunks = tuple(canonical_chunks)
            if not evidence_chunks:
                raise AgentInputError(
                    "planner context selection returned no source chunks"
                )
        evidence_by_id = {chunk.chunk_id: chunk for chunk in evidence_chunks}

        catalog = [
            {
                "chunk_id": chunk.chunk_id,
                "page": chunk.page_number,
                "section": chunk.section_title,
                "text": chunk.text,
            }
            for chunk in evidence_chunks
        ]
        retrieved = [
            {
                "chunk_id": chunk.chunk_id,
                "page": chunk.page_number,
                "section": chunk.section_title,
                "text": chunk.text,
            }
            for chunk in evidence_chunks
            if chunk.chunk_id in set(retrieved_chunk_ids)
        ]

        if target_duration_seconds is None:
            duration_instruction = (
                "Automatic. Choose a duration that is appropriate for the "
                "content and this learner; do not force a fixed number."
            )
        else:
            duration_instruction = (
                f"Preferred target: {target_duration_seconds:.0f} seconds. Treat "
                "this as guidance; do not omit important concepts or add filler "
                "to hit it."
            )
        if scene_count is None:
            scene_instruction = (
                f"Automatic. Content profile suggests about "
                f"{profile.recommended_scene_count} scenes; use between 3 and "
                f"{MAX_LESSON_SCENES} depending on distinct concepts and "
                "complexity. Each scene is one main concept."
            )
        else:
            scene_instruction = f"Use exactly {scene_count} scenes."

        if document_analysis is not None:
            source_block = (
                "Comprehensive document analysis (all document sections and "
                "batches were analyzed; the source IDs below are allowed):\n"
                f"{json.dumps(document_analysis, ensure_ascii=False, indent=1)}"
                "\n\n"
                "Use this representation to plan comprehensive coverage of the "
                "document. Every scene must cite one or more source chunk IDs "
                "that appear in this analysis; do not cite IDs that are absent "
                "from it.\n\n"
            )
        elif context_chunks is not None:
            source_block = ""
            if document_outline:
                source_block += (
                    "Document outline (ordered; every source section is listed):\n"
                    f"{json.dumps(list(document_outline), ensure_ascii=False, indent=1)}"
                    "\n\n"
                )
            source_block += (
                "Complete source evidence (all extracted chunks; the only "
                "allowed source IDs):\n"
                f"{json.dumps(catalog, ensure_ascii=False, indent=1)}\n\n"
                "Use the outline to preserve the document's full topic coverage. "
                "Every scene must cite one or more evidence chunk IDs listed "
                "above; do not cite any other chunk ID.\n\n"
            )
        else:
            source_block = (
                "Retrieved high-relevance context (use as a starting point):\n"
                f"{json.dumps(retrieved, ensure_ascii=False, indent=1)}\n\n"
                "Complete source chunk catalog (the only allowed source IDs):\n"
                f"{json.dumps(catalog, ensure_ascii=False, indent=1)}\n\n"
            )

        user_prompt = (
            f"Lesson ID: {lesson_id}\n"
            f"Document title: {document.title}\n"
            f"Audience: {preferences.audience_level.value}\n"
            f"Language: {preferences.language}\n"
            f"Analogy style: {preferences.teaching_style}\n"
            f"Style guidance: {preferences.style_guidance}\n"
            f"Content profile: {profile.word_count} words, "
            f"{profile.section_count} sections, {profile.chunk_count} source "
            f"chunks ({len(evidence_chunks)} selected evidence chunks).\n"
            f"Recommended duration range for this content: "
            f"{profile.recommended_min_seconds}-{profile.recommended_max_seconds} "
            "seconds. Prefer a total inside this range; exceed it only when needed "
            "to cover a clearly distinct core concept, not for minor details.\n"
            f"Preferred total duration: {duration_instruction}\n"
            f"Scene count: {scene_instruction}\n\n"
            "Create a lesson that teaches the source's own concepts in a logical "
            "progression. Start with an introduction and end with a conclusion. "
            "Cover the major ideas actually present in the supplied outline and "
            "evidence, not a generic syllabus. Each scene must have exactly one "
            "main_concept and one dominant visual_focus; put a genuinely different "
            "concept on a new scene rather than combining it into the same page. "
            "Every scene should have a clear visual explanation opportunity for "
            "progressive, subject-specific whiteboard drawing.\n\n"
            f"{source_block}"
            "If you intentionally exclude a non-core section, list it in "
            "coverage.excluded_sections with a short factual reason. Do not use "
            "exclusions to omit core concepts or required curriculum content.\n\n"
            "Return JSON with lesson_title and the required scenes. Each scene "
            "must include title, objective, main_concept, visual_focus, topics, "
            "target_duration_seconds, and source_chunk_ids. main_concept is the "
            "single idea the page teaches; visual_focus is the one dominant "
            "illustration that explains it. Do not put scene numbers or slide "
            "numbers in titles, objectives, main concepts, visual focus, or "
            "topics."
        )

        request = LLMRequest(
            system_prompt=planning_system_prompt(preferences.language),
            user_prompt=user_prompt,
            response_schema_name="LessonPlanDraft",
            response_schema=PLANNING_OUTPUT_SCHEMA,
            temperature=self._temperature,
            metadata={
                "agent": self.agent_name,
                "prompt_version": self.prompt_version,
                "lesson_id": lesson_id,
                "planner_context_chunks": str(len(evidence_chunks)),
                "planner_outline_sections": str(len(document_outline)),
                "planning_mode": (
                    "hierarchical"
                    if document_analysis is not None
                    else "direct"
                    if context_chunks is not None
                    else "selected_legacy"
                ),
            },
        )
        budget = prompt_budget or PromptBudget()
        if not budget.request_fits(
            system_prompt=request.system_prompt,
            user_prompt=request.user_prompt,
            schema_text=json.dumps(PLANNING_OUTPUT_SCHEMA, ensure_ascii=False),
        ):
            raise AgentInputError(
                "planner request exceeds the configured context budget; "
                "refusing to truncate or send an oversized request"
            )
        try:
            response = self._llm.generate(request)
        except ScenePlanningError:
            raise
        except Exception as exc:
            raise LLMProviderError("planning provider call failed") from exc

        if not isinstance(response, LLMResponse):
            raise AgentOutputError(
                self.agent_name, "provider returned an unsupported response type"
            )
        try:
            payload = parse_json_object(response.content)
        except LLMResponseFormatError as exc:
            raise AgentOutputError(
                self.agent_name, str(exc), raw_output=response.content
            ) from exc

        try:
            plan = self._build_lesson_plan(
                lesson_id=lesson_id,
                document=document,
                payload=payload,
                chunk_by_id=evidence_by_id,
                preferences=preferences,
                target_duration_seconds=target_duration_seconds,
                scene_count=scene_count,
                content_profile=profile,
            )
        except (ContractError, KeyError, TypeError, ValueError) as exc:
            raise AgentOutputError(
                self.agent_name,
                f"planning output validation failed: {exc}",
                raw_output=response.content,
            ) from exc
        return plan

    def _build_lesson_plan(
        self,
        *,
        lesson_id: str,
        document: ParsedDocument,
        payload: dict[str, Any],
        chunk_by_id: dict[str, Chunk],
        preferences: PersonalizationBrief,
        target_duration_seconds: float | None,
        scene_count: int | None,
        content_profile: ContentProfile,
    ) -> LessonPlan:
        lesson_title = _clean_planning_text(
            str(payload.get("lesson_title") or "").strip()
        )
        if not lesson_title:
            raise ValueError("lesson_title is required")
        if find_counter_patterns(lesson_title):
            raise ValueError("lesson_title contains a scene/slide counter")
        coverage_payload = payload.get("coverage")
        coverage: dict[str, Any] | None = None
        if coverage_payload is not None:
            if not isinstance(coverage_payload, dict):
                raise ValueError("planning coverage must be an object")
            excluded = coverage_payload.get("excluded_sections", [])
            if not isinstance(excluded, list):
                raise ValueError("coverage.excluded_sections must be a list")
            normalized_excluded: list[dict[str, str]] = []
            for item in excluded:
                if not isinstance(item, dict):
                    raise ValueError("coverage exclusion must be an object")
                section_title = _clean_planning_text(
                    str(item.get("section") or "").strip()
                )
                reason = _clean_planning_text(
                    str(item.get("reason") or "").strip()
                )
                if not section_title or not reason:
                    raise ValueError(
                        "coverage exclusion requires section and reason"
                    )
                normalized_excluded.append(
                    {"section": section_title, "reason": reason}
                )
            coverage = {"excluded_sections": normalized_excluded}
        scenes_data = payload.get("scenes")
        if not isinstance(scenes_data, list):
            raise ValueError("planning scenes must be a list")
        if scene_count is not None and len(scenes_data) != scene_count:
            raise ValueError(
                f"planning must return exactly {scene_count} scenes, got "
                f"{len(scenes_data)}"
            )
        if not 3 <= len(scenes_data) <= MAX_LESSON_SCENES:
            raise ValueError(
                f"planning returned {len(scenes_data)} scenes; expected 3-"
                f"{MAX_LESSON_SCENES}"
            )

        selected_pages = (PageRange(1, document.page_count),)
        default_duration = max(
            20.0,
            min(
                180.0,
                content_profile.recommended_max_seconds / max(1, len(scenes_data)),
            ),
        )
        raw_durations: list[float] = []
        for index, raw in enumerate(scenes_data, start=1):
            if not isinstance(raw, dict):
                raise ValueError(f"scene {index} must be an object")
            try:
                raw_duration = float(
                    raw.get("target_duration_seconds", default_duration)
                )
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"scene {index} target_duration_seconds is not numeric"
                ) from exc
            if raw_duration <= 0:
                raise ValueError(
                    f"scene {index} target_duration_seconds must be positive"
                )
            raw_durations.append(max(20.0, min(180.0, raw_duration)))

        if target_duration_seconds is not None:
            raw_total = sum(raw_durations)
            scale = target_duration_seconds / raw_total if raw_total else 1.0
            durations = [
                max(20.0, min(180.0, round(duration * scale, 3)))
                for duration in raw_durations
            ]
        else:
            durations = raw_durations

        scenes: list[SceneBrief] = []
        for index, raw in enumerate(scenes_data, start=1):
            title = _clean_planning_text(str(raw.get("title") or "").strip())
            objective = _clean_planning_text(
                str(raw.get("objective") or "").strip()
            )
            main_concept = _clean_planning_text(
                str(raw.get("main_concept") or "").strip()
            )
            visual_focus = _clean_planning_text(
                str(raw.get("visual_focus") or "").strip()
            )
            topics_raw = raw.get("topics")
            if not isinstance(topics_raw, list) or not topics_raw:
                raise ValueError(f"scene {index} must have topics")
            topics = tuple(
                _clean_planning_text(str(item).strip())
                for item in topics_raw
                if str(item).strip()
            )
            if not title or not objective or not main_concept or not visual_focus:
                raise ValueError(f"scene {index} has empty required fields")
            if not topics:
                raise ValueError(f"scene {index} must have topics")
            if len(topics) > 6:
                raise ValueError(
                    f"scene {index} has {len(topics)} topics; one-main-concept "
                    "pages may have at most 6 supporting topics"
                )
            if find_counter_patterns(
                " ".join((title, objective, main_concept, visual_focus, *topics))
            ):
                raise ValueError(
                    f"scene {index} contains a scene/slide counter in its title, "
                    "objective, main concept, visual focus, or topics"
                )

            chunk_ids = raw.get("source_chunk_ids")
            if not isinstance(chunk_ids, list) or not chunk_ids:
                raise ValueError(f"scene {index} must cite source_chunk_ids")
            unique_chunk_ids = []
            for chunk_id in chunk_ids:
                chunk_id = str(chunk_id)
                if chunk_id not in chunk_by_id:
                    raise ValueError(
                        f"scene {index} cites unknown source_chunk_id '{chunk_id}'"
                    )
                if chunk_id not in unique_chunk_ids:
                    unique_chunk_ids.append(chunk_id)
            if not unique_chunk_ids:
                raise ValueError(f"scene {index} has no usable source_chunk_ids")

            excerpts = []
            for chunk_id in unique_chunk_ids:
                chunk = chunk_by_id[chunk_id]
                source_id = f"src-{chunk.chunk_id}"
                excerpts.append(
                    SourceExcerpt(
                        source_id=source_id,
                        reference=SourceReference(
                            document_id=document.document_id,
                            page_number=chunk.page_number,
                            section_title=chunk.section_title,
                        ),
                        text=chunk.text,
                    )
                )
            scenes.append(
                SceneBrief(
                    scene_id=f"scene-{index:03d}",
                    sequence=index,
                    title=title,
                    objective=objective,
                    topics=topics,
                    target_duration_seconds=durations[index - 1],
                    source_excerpts=tuple(excerpts),
                    main_concept=main_concept,
                    visual_focus=visual_focus,
                )
            )

        return LessonPlan(
            lesson_id=lesson_id,
            title=lesson_title,
            selected_pages=selected_pages,
            preferences=preferences,
            scenes=tuple(scenes),
            coverage=coverage,
        )


__all__ = [
    "ContentProfile",
    "MAX_LESSON_SCENES",
    "PLANNING_OUTPUT_SCHEMA",
    "PLANNING_PROMPT_VERSION",
    "PlanningAgent",
    "estimate_content_profile",
]
