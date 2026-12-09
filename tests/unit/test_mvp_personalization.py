"""MVP personalization tests."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from ai_video_generator.agents.orchestration.workflow_orchestrator import (
    WorkflowOrchestrator,
)
from ai_video_generator.agents.personalization import PersonalizationAgent
from ai_video_generator.models.base import ContractError
from ai_video_generator.models.lesson_plan import AudienceLevel


def test_intermediate_default_is_no_analogies():
    brief = PersonalizationAgent().personalize(
        audience_level="intermediate",
        language="en",
    )
    assert brief.audience_level is AudienceLevel.INTERMEDIATE
    assert brief.language == "en"
    assert brief.teaching_style == "none"
    assert "learner understands" in brief.style_guidance.lower()
    assert "whiteboard" in brief.style_guidance.lower()
    assert "direct technical explanations" in brief.style_guidance.lower()


def test_legacy_whiteboard_style_normalizes_to_no_analogies():
    brief = PersonalizationAgent().personalize(
        audience_level="intermediate",
        language="en",
        teaching_style="whiteboard",
    )
    assert brief.teaching_style == "none"
    assert "direct technical explanations" in brief.style_guidance.lower()
    assert "whiteboard-only" in brief.style_guidance.lower()


def test_invalid_audience_is_rejected():
    with pytest.raises(ContractError):
        PersonalizationAgent().personalize(
            audience_level="expert",
            language="en",
            teaching_style="none",
        )


@pytest.mark.parametrize(
    ("audience", "expected"),
    [
        ("beginner", AudienceLevel.BEGINNER),
        ("intermediate", AudienceLevel.INTERMEDIATE),
        ("advanced", AudienceLevel.ADVANCED),
    ],
)
def test_all_audience_levels_reach_the_brief(audience, expected):
    brief = PersonalizationAgent().personalize(
        audience_level=audience,
        language="en",
        teaching_style="none",
    )
    assert brief.audience_level is expected
    assert "deep learning" not in brief.style_guidance.lower()


@pytest.mark.parametrize(
    ("style", "expected_phrase"),
    [
        ("none", "direct technical explanations"),
        ("football", "football analogies"),
        ("cooking", "cooking analogies"),
        ("gaming", "gaming analogies"),
    ],
)
def test_supported_analogy_styles_reach_the_brief(style, expected_phrase):
    brief = PersonalizationAgent().personalize(
        audience_level="intermediate",
        language="en",
        teaching_style=style,
    )
    assert brief.teaching_style == style
    guidance = brief.style_guidance.lower()
    assert expected_phrase in guidance
    assert "whiteboard-only" in guidance
    assert "on-screen instructor" in guidance
    assert "progressive drawings" in guidance
    assert "never use scene or slide numbers" in guidance


def test_no_analogies_does_not_force_an_analogy():
    brief = PersonalizationAgent().personalize(
        audience_level="intermediate",
        language="en",
        teaching_style="none",
    )
    guidance = brief.style_guidance.lower()
    assert "use football analogies" not in guidance
    assert "use cooking analogies" not in guidance
    assert "use gaming analogies" not in guidance


def test_custom_guidance_is_appended_to_style_guidance():
    brief = PersonalizationAgent().personalize(
        audience_level="beginner",
        language="en",
        teaching_style="cooking",
        custom_guidance="Use a short kitchen example.",
    )
    assert "Additional guidance: Use a short kitchen example." in brief.style_guidance


def test_orchestrator_run_injects_personalization_state(tmp_path):
    orchestrator = WorkflowOrchestrator.__new__(WorkflowOrchestrator)
    captured = {}

    def fake_invoke(initial, config):  # noqa: ANN001 - test double
        captured.update(initial)
        return initial

    orchestrator._llm = SimpleNamespace(check_usage_limits=lambda: {})
    orchestrator.graph = SimpleNamespace(invoke=fake_invoke)
    orchestrator.run(
        pdf_path=tmp_path / "source.pdf",
        lesson_id="lesson-config",
        lesson_dir=tmp_path / "lesson",
        video_path=tmp_path / "lesson.mp4",
        target_duration_seconds=None,
        audience_level="advanced",
        language="en",
        teaching_style="cooking",
        scene_count=None,
        custom_guidance="Use a kitchen example.",
    )
    assert captured["audience_level"] == "advanced"
    assert captured["teaching_style"] == "cooking"
    assert captured["custom_guidance"] == "Use a kitchen example."


def test_orchestrator_personalization_state_passes_custom_guidance():
    orchestrator = WorkflowOrchestrator.__new__(WorkflowOrchestrator)
    orchestrator._personalization = PersonalizationAgent()
    result = orchestrator._personalize(
        {
            "audience_level": "advanced",
            "language": "en",
            "teaching_style": "gaming",
            "custom_guidance": "Use a level-design example.",
        }
    )
    brief = result["preferences"]
    assert brief.audience_level is AudienceLevel.ADVANCED
    assert brief.teaching_style == "gaming"
    assert "Additional guidance: Use a level-design example." in brief.style_guidance


def test_empty_teaching_style_is_rejected():
    with pytest.raises(ContractError):
        PersonalizationAgent().personalize(
            audience_level="intermediate",
            language="en",
            teaching_style="   ",
        )
