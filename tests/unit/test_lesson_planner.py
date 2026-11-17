"""Tests for source-grounded lesson-plan generation and validation."""

from __future__ import annotations

import json
import pytest

from ai_video_generator.agents.planning.contracts import (
    LessonPlannerRequest,
    LessonPlanningResult,
)
from ai_video_generator.agents.planning.durations import (
    DurationAllocationError,
    normalize_scene_durations,
)
from ai_video_generator.agents.planning.lesson_planner_agent import (
    LessonPlannerAgent,
)
from ai_video_generator.agents.planning.validation import (
    build_lesson_plan,
    parse_planner_output,
    validate_lesson_plan,
    validate_planner_draft,
)
from ai_video_generator.agents.scene_planning.errors import AgentOutputError
from ai_video_generator.agents.scene_planning.llm import LLMRequest, LLMResponse
from ai_video_generator.models.lesson_plan import AudienceLevel
from ai_video_generator.models.source import (
    PageRange,
    SourceExcerpt,
    SourceReference,
)


class FakePlannerLLM:
    def __init__(self, *responses: object) -> None:
        self.responses = list(responses)
        self.requests: list[LLMRequest] = []

    def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        if not self.responses:
            raise AssertionError("planner made an unexpected LLM call")
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        if isinstance(response, LLMResponse):
            return response
        if isinstance(response, str):
            return LLMResponse(content=response)
        return LLMResponse(content=json.dumps(response))


def _request(**overrides) -> LessonPlannerRequest:
    excerpts = (
        SourceExcerpt(
            source_id="src-p1",
            reference=SourceReference(
                document_id="mini_lesson",
                page_number=1,
                section_title="What Is a Fraction?",
            ),
            text=(
                "A fraction represents a part of a whole. The numerator is the top "
                "number and the denominator is the bottom number. For example, "
                "x^2 + y^2 = r^2 preserves its meaning."
            ),
        ),
        SourceExcerpt(
            source_id="src-p2",
            reference=SourceReference(
                document_id="mini_lesson",
                page_number=2,
                section_title="Adding Fractions",
            ),
            text=(
                "To add fractions with the same denominator, add the numerators and "
                "keep the denominator unchanged."
            ),
        ),
    )
    values = dict(
        lesson_id="lesson-mini_lesson",
        document_id="mini_lesson",
        document_title="Mini Lesson",
        selected_pages=(PageRange(1, 2),),
        source_excerpts=excerpts,
        language="en",
        audience_level=AudienceLevel.BEGINNER,
        requested_duration_seconds=30.0,
        teaching_style="clear step-by-step explanation",
        min_scene_duration_seconds=4.0,
        max_scene_duration_seconds=120.0,
        max_scenes=4,
    )
    values.update(overrides)
    return LessonPlannerRequest(**values)


def _payload(**overrides) -> dict:
    payload = {
        "title": "Fractions from Parts to Sums",
        "description": "A short beginner lesson introducing fractions and sums.",
        "learning_objectives": [
            "Identify the numerator and denominator of a fraction.",
            "Add fractions with the same denominator.",
        ],
        "prerequisites": ["Whole-number addition"],
        "scenes": [
            {
                "title": "What a Fraction Means",
                "objective": "Explain numerator and denominator using one whole.",
                "topics": ["fraction", "numerator", "denominator"],
                "target_duration_seconds": 8.0,
                "source_ids": ["src-p1"],
            },
            {
                "title": "Adding Like Fractions",
                "objective": "Add two fractions that share a denominator.",
                "topics": ["addition", "common denominator"],
                "target_duration_seconds": 22.0,
                "source_ids": ["src-p2"],
            },
        ],
    }
    payload.update(overrides)
    return payload


def _build(payload: dict, request: LessonPlannerRequest):
    draft = parse_planner_output(payload, request)
    return draft, build_lesson_plan(draft, request)


def test_valid_payload_maps_to_strict_lesson_plan_with_provenance():
    request = _request()
    draft, plan = _build(_payload(), request)

    assert [scene.scene_id for scene in plan.scenes] == ["scene-001", "scene-002"]
    assert [scene.sequence for scene in plan.scenes] == [1, 2]
    assert [scene.source_ids for scene in plan.scenes] == [("src-p1",), ("src-p2",)]
    assert [scene.source_excerpts[0].page_number for scene in plan.scenes] == [1, 2]
    assert plan.total_target_duration_seconds == pytest.approx(30.0)
    assert plan.learning_objectives[0] == (
        "Identify the numerator and denominator of a fraction."
    )
    assert plan.preferences.language == "en"
    assert validate_lesson_plan(plan, request).is_valid


def test_model_durations_are_normalized_to_the_requested_total():
    payload = _payload()
    payload["scenes"][0]["target_duration_seconds"] = 3.0
    payload["scenes"][1]["target_duration_seconds"] = 3.0
    request = _request()
    _, plan = _build(payload, request)

    assert plan.total_target_duration_seconds == pytest.approx(30.0)
    assert [scene.target_duration_seconds for scene in plan.scenes] == [15.0, 15.0]


def test_unknown_source_id_is_a_blocking_error():
    payload = _payload()
    payload["scenes"][0]["source_ids"] = ["src-missing"]
    request = _request()
    draft = parse_planner_output(payload, request)
    report = validate_planner_draft(draft, request)

    assert not report.is_valid
    assert any(issue.code == "planner.unknown_source_ids" for issue in report.errors)
    with pytest.raises(ValueError, match="not present in the selected pages"):
        build_lesson_plan(draft, request)


def test_duplicate_or_meaningless_scenes_are_rejected():
    payload = _payload()
    payload["scenes"][1]["objective"] = payload["scenes"][0]["objective"].lower()
    request = _request()
    draft = parse_planner_output(payload, request)
    report = validate_planner_draft(draft, request)

    assert not report.is_valid
    assert any(
        issue.code == "planner.duplicate_scene_objective" for issue in report.errors
    )

    payload = _payload()
    payload["scenes"][0]["title"] = "a"
    draft = parse_planner_output(payload, request)
    report = validate_planner_draft(draft, request)
    assert any(
        issue.code == "planner.meaningless_scene_title" for issue in report.errors
    )


def test_user_title_and_objectives_take_precedence():
    request = _request(
        lesson_title="Fractions, Clearly",
        learning_objectives=("Use fractions confidently.",),
    )
    payload = _payload()
    payload["learning_objectives"].append("Use fractions confidently.")
    _, plan = _build(payload, request)

    assert plan.title == "Fractions, Clearly"
    assert plan.learning_objectives[0] == "Use fractions confidently."
    assert sum(
        objective.casefold() == "use fractions confidently."
        for objective in plan.learning_objectives
    ) == 1


def test_equation_text_is_preserved_byte_for_byte():
    request = _request()
    _, plan = _build(_payload(), request)
    assert "x^2 + y^2 = r^2" in plan.scenes[0].source_excerpts[0].text
    assert plan.scenes[0].source_excerpts[0].text.startswith(
        "A fraction represents a part of a whole."
    )


def test_unused_source_excerpts_are_reported_as_warnings():
    payload = _payload()
    payload["scenes"] = [payload["scenes"][0]]
    request = _request(max_scenes=2)
    draft = parse_planner_output(payload, request)
    report = validate_planner_draft(draft, request)

    assert report.is_valid
    assert any(issue.code == "planner.unused_source_excerpts" for issue in report.warnings)


def test_invalid_or_malformed_payloads_are_rejected():
    request = _request()
    with pytest.raises(ValueError):
        parse_planner_output({"title": "Missing fields"}, request)

    payload = _payload()
    payload["scenes"][0]["target_duration_seconds"] = "eight"
    with pytest.raises(ValueError):
        parse_planner_output(payload, request)


def test_duration_allocation_rejects_infeasible_limits():
    with pytest.raises(DurationAllocationError, match="minimum"):
        normalize_scene_durations([1.0, 1.0], total_seconds=5.0, min_seconds=4.0, max_seconds=10.0)
    with pytest.raises(DurationAllocationError, match="maximum"):
        normalize_scene_durations([1.0], total_seconds=50.0, min_seconds=4.0, max_seconds=10.0)


def test_planner_agent_calls_exactly_one_structured_request():
    llm = FakePlannerLLM(_payload())
    result = LessonPlannerAgent(llm).plan(_request())

    assert isinstance(result, LessonPlanningResult)
    assert result.lesson_plan.title == "Fractions from Parts to Sums"
    assert len(llm.requests) == 1
    request = llm.requests[0]
    assert request.response_schema_name == "LessonPlanDraft"
    assert "x^2 + y^2 = r^2" in request.user_prompt
    assert "src-p1" in request.user_prompt
    assert request.metadata["agent"] == "lesson_planner_agent"


def test_planner_agent_retries_are_provider_owned_and_errors_are_typed():
    llm = FakePlannerLLM("not json")
    with pytest.raises(AgentOutputError, match="not valid JSON"):
        LessonPlannerAgent(llm).plan(_request())
    assert len(llm.requests) == 1


def test_planner_result_exposes_used_and_unused_sources():
    llm = FakePlannerLLM(_payload())
    result = LessonPlannerAgent(llm).plan(_request())

    assert result.source_ids_used == ("src-p1", "src-p2")
    assert result.source_ids_unused == ()
    assert result.source_pages_used == (1, 2)
