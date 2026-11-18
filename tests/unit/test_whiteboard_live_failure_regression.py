"""Regression test built from the actual rejected live Groq whiteboard output."""

from __future__ import annotations

import json
from pathlib import Path

from ai_video_generator.agents.scene_planning.validation import validate_whiteboard
from ai_video_generator.agents.whiteboard.whiteboard_director_agent import (
    WhiteboardDirectorAgent,
)
from ai_video_generator.models.lesson_plan import (
    AudienceLevel,
    PersonalizationBrief,
    SceneBrief,
)
from ai_video_generator.models.scene import (
    KeyPoint,
    NarrationSegment,
    ScenePlanningInput,
    SceneScript,
)
from ai_video_generator.models.source import (
    PageRange,
    SourceExcerpt,
    SourceReference,
)
from ai_video_generator.whiteboard.plan import WhiteboardPlan

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "whiteboard_invalid_fraction_bar.json"


class _UnusedLLM:
    def generate(self, request):  # pragma: no cover - fallback is called directly
        raise AssertionError("no provider call expected")


def _input_and_script():
    excerpt = SourceExcerpt(
        source_id="src-p1",
        reference=SourceReference(
            document_id="mini_lesson",
            page_number=1,
            section_title="What Is a Fraction?",
        ),
        text="A fraction represents a part of a whole. The numerator is the top number. The denominator is the bottom number.",
    )
    brief = SceneBrief(
        scene_id="scene-001",
        sequence=1,
        title="What Is a Fraction?",
        objective="Identify the numerator and denominator of a fraction.",
        topics=("fraction", "numerator", "denominator"),
        target_duration_seconds=15.0,
        source_excerpts=(excerpt,),
    )
    planning_input = ScenePlanningInput(
        lesson_id="lesson-mini_lesson",
        scene=brief,
        preferences=PersonalizationBrief(
            audience_level=AudienceLevel.BEGINNER,
            language="en",
            teaching_style="clear step-by-step explanation",
        ),
        selected_pages=(PageRange(1, 1),),
    )
    script = SceneScript(
        scene_id="scene-001",
        language="en",
        segments=(
            NarrationSegment(
                segment_id="s1",
                text="A fraction represents a part of a whole.",
                estimated_duration_seconds=5.0,
                key_point_ids=("kp-1",),
            ),
            NarrationSegment(
                segment_id="s2",
                text="The numerator is the top number.",
                estimated_duration_seconds=5.0,
                key_point_ids=("kp-2",),
            ),
            NarrationSegment(
                segment_id="s3",
                text="The denominator is the bottom number.",
                estimated_duration_seconds=5.0,
                key_point_ids=("kp-3",),
            ),
        ),
        key_points=(
            KeyPoint(key_point_id="kp-1", text="A fraction is part of a whole.", source_ids=("src-p1",)),
            KeyPoint(key_point_id="kp-2", text="The numerator is the top number.", source_ids=("src-p1",)),
            KeyPoint(key_point_id="kp-3", text="The denominator is the bottom number.", source_ids=("src-p1",)),
        ),
    )
    return planning_input, script


def test_actual_live_fraction_bar_rejection_falls_back_to_valid_text_plan():
    payload = json.loads(FIXTURE.read_text())
    plan = WhiteboardPlan.from_dict(payload)
    planning_input, script = _input_and_script()

    rejected = validate_whiteboard(plan, script, planning_input)
    assert not rejected.is_valid
    codes = {issue.code for issue in rejected.errors}
    assert "diagram.rectangle_object_invalid" in codes
    assert "diagram.partition_missing" in codes

    agent = WhiteboardDirectorAgent(_UnusedLLM(), max_attempts=1)
    fallback = agent._text_only_fallback(plan, script, planning_input, None)

    assert fallback is not None
    assert fallback.diagrams == ()
    assert all(
        action.action_type.value in {"write_text", "write_equation"}
        for action in fallback.drawing.actions
    )
    assert validate_whiteboard(fallback, script, planning_input).is_valid
    assert any("Text-only fallback" in note for note in fallback.presentation_notes)


def test_missing_continuity_is_normalized_before_contract_validation():
    payload = json.loads(FIXTURE.read_text())
    payload.pop("continuity", None)
    normalized = WhiteboardDirectorAgent._normalize_optional_sections(payload)
    assert normalized["continuity"]["mode"] == "fresh_board"
    # The rest of this real payload still fails diagram validation; normalization
    # must not hide substantive content errors.
    plan = WhiteboardPlan.from_dict(normalized)
    assert plan.diagrams


def test_provider_schema_relaxes_only_optional_empty_sections():
    from ai_video_generator.agents.whiteboard.whiteboard_director_agent import (
        _provider_whiteboard_schema,
    )

    required = set(_provider_whiteboard_schema()["required"])
    assert {"drawing", "layout", "scene_id"} <= required
    assert not ({"continuity", "handwriting", "highlights"} & required)


def test_presentation_only_highlight_metadata_is_ignored():
    payload = json.loads(FIXTURE.read_text())
    payload["highlights"]["cues"][0]["instructional"] = True
    payload["highlights"]["cues"][0]["priority"] = 80
    normalized = WhiteboardDirectorAgent._normalize_optional_sections(payload)
    assert "instructional" not in normalized["highlights"]["cues"][0]
    assert "priority" not in normalized["highlights"]["cues"][0]
    assert "target_action_id" in normalized["highlights"]["cues"][0]
