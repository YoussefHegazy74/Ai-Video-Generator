"""MVP personalization tests."""

from __future__ import annotations

import pytest

from ai_video_generator.agents.personalization import PersonalizationAgent
from ai_video_generator.models.base import ContractError
from ai_video_generator.models.lesson_plan import AudienceLevel


def test_intermediate_whiteboard_brief_contains_guidance():
    brief = PersonalizationAgent().personalize(
        audience_level="intermediate",
        language="en",
        teaching_style="whiteboard",
    )
    assert brief.audience_level is AudienceLevel.INTERMEDIATE
    assert brief.language == "en"
    assert brief.teaching_style == "whiteboard"
    assert "learner understands" in brief.style_guidance.lower()
    assert "whiteboard" in brief.style_guidance.lower()


def test_invalid_audience_is_rejected():
    with pytest.raises(ContractError):
        PersonalizationAgent().personalize(
            audience_level="expert",
            language="en",
            teaching_style="whiteboard",
        )
