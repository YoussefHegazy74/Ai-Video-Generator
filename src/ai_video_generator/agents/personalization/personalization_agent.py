"""Deterministic personalization for the MVP lesson configuration.

The agent resolves audience, language, and analogy style into the existing
``PersonalizationBrief`` contract consumed by the scene-planning agents.

The public field name ``teaching_style`` is retained for compatibility, but it
now stores the analogy style. The visual format is always whiteboard.
"""

from __future__ import annotations

from ...models.lesson_plan import AudienceLevel, PersonalizationBrief
from ...models.base import ContractError

_STYLE_GUIDANCE = {
    "none": (
        "Use direct technical explanations. Use concrete practical examples when "
        "they genuinely help, but do not force football, cooking, or gaming "
        "comparisons."
    ),
    "football": (
        "Use football analogies only where they genuinely clarify the concept, "
        "while preserving every fact from the source. Do not force a football "
        "comparison when it would distort or oversimplify the explanation."
    ),
    "cooking": (
        "Use cooking analogies only where they genuinely clarify the concept, "
        "while preserving every fact from the source. Do not force a cooking "
        "comparison when it would distort or oversimplify the explanation."
    ),
    "gaming": (
        "Use gaming analogies only where they genuinely clarify the concept, "
        "while preserving every fact from the source. Do not force a gaming "
        "comparison when it would distort or oversimplify the explanation."
    ),
}

_AUDIENCE_GUIDANCE = {
    AudienceLevel.BEGINNER: (
        "The learner is new to the subject. Prefer plain language, define every "
        "term, and use familiar examples before introducing notation."
    ),
    AudienceLevel.INTERMEDIATE: (
        "The learner understands foundational technical material and basic study "
        "skills, but needs precise explanations of mechanisms, evidence, and "
        "trade-offs."
    ),
    AudienceLevel.ADVANCED: (
        "The learner is comfortable with the subject's technical depth. Emphasize "
        "mechanisms, assumptions, evidence, and trade-offs."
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
        teaching_style: str = "none",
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
        style_key = style.casefold()
        # The old website exposed "whiteboard" as a teaching style. It is now
        # the fixed visual format, so stored requests are treated as "none"
        # without rewriting existing lesson plans or job rows.
        if style_key == "whiteboard":
            style = "none"
            style_key = "none"
        elif style_key == "none":
            style = "none"
        base_guidance = _STYLE_GUIDANCE.get(
            style_key,
            (
                f"Apply the requested analogy style '{style}' through examples and "
                "framing only where it genuinely clarifies the source, without "
                "changing the source facts. Do not force comparisons."
            ),
        )
        guidance = (
            f"{_AUDIENCE_GUIDANCE[audience]} {base_guidance} The visual format is "
            "always a whiteboard-only lesson. Never mention an on-screen instructor, "
            "presenter, face, or avatar. Keep the lesson a continuous whiteboard "
            "presentation: never use scene or slide numbers, and prefer progressive "
            "drawings that grow with the narration."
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
