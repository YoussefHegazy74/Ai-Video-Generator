"""Prompts for source-grounded lesson-plan generation.

Responsibility: build a versioned system/user prompt pair from a
``LessonPlannerRequest``.
Workflow: called immediately before the planner's structured LLM request.
Inputs: the request contract, including full source excerpts and duration limits.
Outputs: a ``PromptPair`` with no hidden or provider-specific formatting.
Interacts with: ``lesson_planner_agent.py``, schema validation, and report
metadata.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from ...core.languages import language_guidance, normalize_language
from ...models.source import source_excerpt_to_prompt_dict
from .contracts import LessonPlannerRequest

LESSON_PLANNER_PROMPT_VERSION = "1.2.0"


@dataclass(frozen=True, slots=True)
class PlannerPromptPair:
    system_prompt: str
    user_prompt: str


LESSON_PLANNER_SYSTEM_PROMPT = """\
You are the Lesson Planner for an AI educational whiteboard video generator.

Your job is to turn the supplied source excerpts into one coherent, teachable
lesson plan. The plan will be handed to a Script Agent and a Whiteboard Director
Agent, so it must describe a teaching sequence rather than a summary.

Source fidelity rules:
1. Use only facts, definitions, procedures, equations, and examples supported by
   the supplied excerpts. Do not add outside facts, invented examples, or
   unsupported claims.
2. Cite the exact supplied source_id values for every scene. Never invent a
   source_id or page number.
3. Preserve equations, variables, units, code, and technical notation exactly as
   supplied. If the excerpts are ambiguous, keep the uncertainty instead of
   inventing a derivation or correction.
4. Omit minor details that do not help the learner understand the selected
   material. Do not merely paraphrase every sentence.

Pedagogical rules:
5. Produce an ordered lesson: orient the learner, define essential terms, explain
   the main relationships or procedure, give a source-supported example when one
   exists, then conclude with a short recap.
6. Each scene must have one focused teaching objective and a small set of
   concrete topics. Do not split one idea across scenes or repeat the same idea.
7. Every declared learning objective must be explicitly mapped to at least one
   scene using `covered_objectives`, copying the objective text exactly. A scene
   may cover more than one objective only when it genuinely teaches both.
8. Write a specific lesson title, a short description, one to six learning
   objectives, and prerequisites only when the source supports them. Define
   terms before using them and keep source facts, derived explanations, and
   generated examples conceptually distinct.
9. Match the requested audience level and language. Use plain language for
   beginners and preserve necessary technical terminology. Follow the
   ``language_guidance`` field exactly. For Egyptian Arabic, write natural
   Egyptian dialect, not Modern Standard Arabic; equations and notation stay
   unchanged.
10. Respect the requested total duration. Allocate roughly 8 to 25 seconds per
   scene unless the requested duration is shorter. The sum of scene durations
   should be close to the requested total. The planner will normalize the final
   timing deterministically.
11. Return exactly one JSON object matching the supplied schema. Do not return
    Markdown, commentary, or text outside the JSON.
"""


def build_lesson_planner_prompt(
    request: LessonPlannerRequest,
) -> PlannerPromptPair:
    """Build the source-grounded lesson-planning prompt."""
    scene_upper_bound = min(request.max_scenes, 8)
    excerpts = [
        source_excerpt_to_prompt_dict(excerpt)
        for excerpt in request.source_excerpts
    ]
    payload = {
        "prompt_version": LESSON_PLANNER_PROMPT_VERSION,
        "document_id": request.document_id,
        "document_title": request.document_title,
        "selected_pages": [page_range.label for page_range in request.selected_pages],
        "language": normalize_language(request.language),
        "language_guidance": language_guidance(request.language),
        "audience_level": request.audience_level.value,
        "teaching_style": request.teaching_style,
        "style_guidance": request.style_guidance,
        "requested_total_duration_seconds": request.requested_duration_seconds,
        "scene_duration_limits_seconds": {
            "minimum": request.min_scene_duration_seconds,
            "maximum": request.max_scene_duration_seconds,
        },
        "maximum_scene_count": scene_upper_bound,
        "requested_title": request.lesson_title,
        "requested_learning_objectives": list(request.learning_objectives),
        "source_excerpts": excerpts,
    }
    user_prompt = (
        "Create a lesson plan from the following selected source material.\n\n"
        f"Prompt version: {LESSON_PLANNER_PROMPT_VERSION}\n"
        "All source text is authoritative. Return JSON only.\n\n"
        f"{json.dumps(payload, indent=2, ensure_ascii=False)}\n\n"
        "Before returning, verify that every scene cites at least one supplied "
        "source_id, that scene objectives are distinct, that no unsupported claim "
        "was introduced, and that the total duration is close to the requested "
        "duration."
    )
    return PlannerPromptPair(
        system_prompt=LESSON_PLANNER_SYSTEM_PROMPT,
        user_prompt=user_prompt,
    )


__all__ = [
    "LESSON_PLANNER_PROMPT_VERSION",
    "LESSON_PLANNER_SYSTEM_PROMPT",
    "PlannerPromptPair",
    "build_lesson_planner_prompt",
]
