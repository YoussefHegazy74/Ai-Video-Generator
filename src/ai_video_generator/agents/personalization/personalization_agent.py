"""Deterministic personalization for the MVP lesson configuration.

The agent resolves audience, language, and teaching style into the existing
``PersonalizationBrief`` contract consumed by the scene-planning agents.
"""

from __future__ import annotations

from ...models.lesson_plan import AudienceLevel, PersonalizationBrief
from ...models.base import ContractError

_STYLE_GUIDANCE = {
    "whiteboard": (
        "Use a clean whiteboard-only lesson. Explain one idea at a time, define "
        "technical terms precisely, use short concrete examples, and connect each "
        "new concept to the previous one. Never mention an on-screen instructor, "
        "presenter, face, or avatar."
    ),
    "football": (
        "Use football analogies where they genuinely clarify the concept, while "
        "preserving every fact from the source. Keep the whiteboard-only format."
    ),
    "cooking": (
        "Use cooking analogies where they genuinely clarify the concept, while "
        "preserving every fact from the source. Keep the whiteboard-only format."
    ),
    "gaming": (
        "Use gaming analogies where they genuinely clarify the concept, while "
        "preserving every fact from the source. Keep the whiteboard-only format."
    ),
}

_AUDIENCE_GUIDANCE = {
    AudienceLevel.BEGINNER: (
        "The learner is new to deep learning. Prefer plain language, define every "
        "term, and use familiar examples before introducing notation."
    ),
    AudienceLevel.INTERMEDIATE: (
        "The learner understands basic programming and algebra and has seen "
        "machine-learning ideas, but needs precise explanations of deep-learning "
        "mechanics, training, architectures, and trade-offs."
    ),
    AudienceLevel.ADVANCED: (
        "The learner is comfortable with the mathematics and engineering of deep "
        "learning. Emphasize mechanisms, assumptions, and trade-offs."
    ),
}


class PersonalizationAgent:
    """Resolve lesson configuration into a validated personalization brief."""

    agent_name = "personalization_agent"

    def personalize(
        self,
        *,
        audience_level: str | AudienceLevel,
        language: str,
        teaching_style: str,
        custom_guidance: str = "",
    ) -> PersonalizationBrief:
        if isinstance(audience_level, str):
            try:
                audience = AudienceLevel(audience_level.lower())
            except ValueError as exc:
                raise ContractError(
                    f"Unsupported audience level '{audience_level}'. "
                    "Use beginner, intermediate, or advanced."
                ) from exc
        elif isinstance(audience_level, AudienceLevel):
            audience = audience_level
        else:
            raise ContractError("audience_level must be a string or AudienceLevel")

        style = " ".join(teaching_style.strip().split())
        if not style:
            raise ContractError("teaching_style must not be empty")
        base_guidance = _STYLE_GUIDANCE.get(
            style.lower(),
            (
                f"Apply the requested teaching style '{style}' through examples and "
                "framing without changing the source facts. Keep the whiteboard-only "
                "format."
            ),
        )
        guidance = (
            f"{_AUDIENCE_GUIDANCE[audience]} {base_guidance} Keep the lesson a "
            "continuous whiteboard presentation: never use scene or slide "
            "numbers, and prefer progressive drawings that grow with the "
            "narration."
        )
        if custom_guidance.strip():
            guidance = f"{guidance} Additional guidance: {custom_guidance.strip()}"
        return PersonalizationBrief(
            audience_level=audience,
            language=language,
            teaching_style=style,
            style_guidance=guidance[:4_000],
        )


__all__ = ["PersonalizationAgent"]
