"""Egyptian Arabic localization prompts and provider schema."""

from __future__ import annotations

import json
from typing import Any

from ..models.scene import SceneBrief, SceneScript
from ..models.visual_plan import VisualPlan
from ..prompts import (
    ARABIC_LOCALIZATION_POLICY,
    ARABIC_TYPOGRAPHY_POLICY,
    KEY_TAKEAWAY_POLICY,
    PROJECT_POLICY_VERSION,
    prompt_with_policy,
)
from ..whiteboard.plan import WhiteboardPlan
from .glossary import glossary_for_prompt

LOCALIZATION_PROMPT_VERSION = "1.0.0"

_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$"
_ID = {
    "type": "string",
    "minLength": 1,
    "maxLength": 128,
    "pattern": _ID_PATTERN,
    "not": {"pattern": r"[\r\n]"},
}
_TEXT = {"type": "string", "minLength": 1, "pattern": r"\S"}


def _text(max_length: int) -> dict[str, Any]:
    return {**_TEXT, "maxLength": max_length}


ARABIC_LOCALIZATION_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "ArabicLocalizedScene",
    "type": "object",
    "additionalProperties": False,
    "required": [
        "scene_id",
        "title",
        "objective",
        "main_concept",
        "visual_focus",
        "topics",
        "segments",
        "key_points",
        "explanations",
        "action_texts",
    ],
    "properties": {
        "scene_id": _ID,
        "title": _text(200),
        "objective": _text(1_200),
        "main_concept": _text(300),
        "visual_focus": _text(1_200),
        "topics": {
            "type": "array",
            "minItems": 1,
            "maxItems": 6,
            "items": _text(200),
        },
        "segments": {
            "type": "array",
            "minItems": 1,
            "maxItems": 40,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["segment_id", "text"],
                "properties": {
                    "segment_id": _ID,
                    "text": _text(4_000),
                },
            },
        },
        "key_points": {
            "type": "array",
            "minItems": 1,
            "maxItems": 30,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["key_point_id", "text"],
                "properties": {
                    "key_point_id": _ID,
                    "text": _text(2_000),
                },
            },
        },
        "explanations": {
            "type": "array",
            "minItems": 1,
            "maxItems": 12,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "explanation_id",
                    "title",
                    "definition",
                    "how_it_works",
                    "key_terms",
                    "takeaway",
                    "why_it_matters",
                ],
                "properties": {
                    "explanation_id": _ID,
                    "title": _text(160),
                    "definition": _text(700),
                    "how_it_works": {
                        "type": "array",
                        "minItems": 2,
                        "maxItems": 5,
                        "items": _text(320),
                    },
                    "key_terms": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 6,
                        "items": _text(220),
                    },
                    "takeaway": _text(400),
                    "relationship": _text(500),
                    "formula": _text(300),
                    "example": _text(600),
                    "why_it_matters": _text(500),
                },
            },
        },
        "action_texts": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["action_id", "text"],
                "properties": {
                    "action_id": _ID,
                    "text": _text(600),
                },
            },
        },
    },
}


LOCALIZATION_SYSTEM_PROMPT = prompt_with_policy(
    """\
You are the Egyptian Arabic localization editor for an approved educational
whiteboard lesson.

You receive one scene from an English deep-learning lesson, including its
validated narration segments, key points, explanation cards, and on-screen
labels. Rewrite the scene in natural, professional Egyptian Arabic for an
intermediate learner while preserving the exact structure and technical meaning.

You are not writing a separate lesson. You are adapting this approved scene into
Egyptian Arabic so the same diagrams, source grounding, and teaching sequence
remain valid.

Rules:
1. Use natural Egyptian Arabic for explanations. It must sound like a
   knowledgeable Egyptian instructor talking to an intermediate student, not
   formal Modern Standard Arabic read aloud and not a literal word-for-word
   translation. Arabic verbs, prepositions, adjectives, pronouns, and sentence
   structure carry the explanation.
2. Keep every English technical term, model name, acronym, formula, code token,
   and symbol in its original Latin spelling. Do not transliterate terms into
   Arabic letters. Do not replace a technical term with an approximate Arabic
   word.
3. A technical term is a named concept, architecture, model, optimizer, metric,
   operation, acronym, formula, or code/API identifier. Ordinary English words
   are NOT technical terms and must be written in Egyptian Arabic. For example:
   subfield = فرع، classical = تقليدي، trade-off = مقايضة، compute = قدرة
   حسابية، raw data = بيانات خام، hand-crafted = مصممة يدويًا، engineered
   features = features مصممة يدويًا، ordinary = عادي، useful = مفيد. Do not
   write English sentence fragments such as "هو subfield من" or "الـ classical
   methods".
4. Explain around the English term in Arabic. Acronyms such as CNN, RNN, LSTM,
   RAG, GAN, VAE, GNN, API, GPU, and TPU stay uppercase and are spoken with
   English letter names. Do not put "الـ" before every single term; use the
   article only when it makes the Arabic sentence natural.
5. Preserve every segment_id, key_point_id, explanation_id, and action_id. Return
   the same IDs in the same order. Do not add, remove, merge, split, or reorder
   segments, cards, key points, or actions.
6. Preserve the meaning, examples, equations, and formulas. Never translate or
   modify a formula; keep the exact formula string from the input.
7. Write each narration segment as natural spoken Egyptian Arabic. Use Egyptian
   discourse markers naturally (خلينا، الفكرة إن، يعني إيه، عشان، بعد كده،
   وبالتالي) without turning the lesson into slang. Avoid long English sentences.
   English is only for technical terms, acronyms, model names, and formulas.
8. Keep board labels short (one to four words where possible). Detailed
   definitions and mechanisms belong in the explanation cards.
9. Explanation cards must be concise and readable at 1920x1080. Each card needs
   an Arabic definition, 2-5 Arabic how-it-works steps, key terms, a takeaway,
   and a why-it-matters sentence, with English technical terms retained in Latin
   script. The surrounding grammar, verbs, and explanations stay Arabic.
10. Never put scene numbers, slide numbers, or progress counters in any text.
11. Return exactly one JSON object matching the supplied schema. No Markdown,
    commentary, or text outside the JSON.

Desired narration style (this is a style example, not a script to copy):
"خلينا نفهم الأول إزاي الـ Neural Network بتتعلم من البيانات. بنمرر الـ Input
خلال مجموعة من الطبقات، وكل Layer بتستخرج Features مختلفة. بعد كده بنستخدم الـ
Loss Function عشان نقيس الخطأ ونحدّث الـ Weights."
""",
    ARABIC_LOCALIZATION_POLICY,
    ARABIC_TYPOGRAPHY_POLICY,
    KEY_TAKEAWAY_POLICY,
)

TITLE_SYSTEM_PROMPT = prompt_with_policy(
    """\
Write a concise, natural Egyptian Arabic title for an intermediate deep-learning
whiteboard lesson. This is not a literal translation: make it sound like a title
an Egyptian instructor would actually say. Keep only genuine English technical
terms and model names in Latin spelling; everything else is Egyptian Arabic.
Do not use English words such as "and", "the", or "practice" as sentence glue.
Prefer a flowing title over a comma-separated list. Return
exactly one JSON object with a single "title" string. Do not add commentary.
""",
    ARABIC_LOCALIZATION_POLICY,
)

TITLE_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "ArabicLessonTitle",
    "type": "object",
    "additionalProperties": False,
    "required": ["title"],
    "properties": {"title": _text(500)},
}


def _json_block(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)


def build_localization_prompt(
    *,
    lesson_title: str,
    scene: SceneBrief,
    script: SceneScript,
    visual: VisualPlan,
    whiteboard: WhiteboardPlan,
) -> tuple[str, str]:
    action_texts = [
        {
            "action_id": action.action_id,
            "action_type": action.action_type.value,
            "english_text": action.text,
        }
        for action in whiteboard.drawing.actions
        if action.action_type.value
        in {"write_label", "write_text", "write_equation"}
    ]
    context = {
        "lesson_title": lesson_title,
        "scene": {
            "scene_id": scene.scene_id,
            "title": scene.title,
            "objective": scene.objective,
            "main_concept": scene.main_concept,
            "visual_focus": scene.visual_focus,
            "topics": list(scene.topics),
            "source_excerpts": [
                {
                    "source_id": excerpt.source_id,
                    "page": excerpt.reference.page_number,
                    "section": excerpt.reference.section_title,
                    "text": excerpt.text[:2_500],
                }
                for excerpt in scene.source_excerpts
            ],
        },
        "script": {
            "segments": [
                {
                    "segment_id": segment.segment_id,
                    "english_text": segment.text,
                    "key_point_ids": list(segment.key_point_ids),
                }
                for segment in script.segments
            ],
            "key_points": [
                {
                    "key_point_id": point.key_point_id,
                    "english_text": point.text,
                    "source_ids": list(point.source_ids),
                    "importance": point.importance.value,
                }
                for point in script.key_points
            ],
        },
        "explanations": [
            {
                "explanation_id": card.explanation_id,
                "segment_ids": list(card.segment_ids),
                "english_title": card.title,
                "english_definition": card.definition,
                "english_how_it_works": list(card.how_it_works),
                "english_key_terms": list(card.key_terms),
                "english_takeaway": card.takeaway,
                "relationship": card.relationship,
                "formula": card.formula,
                "example": card.example,
                "why_it_matters": card.why_it_matters,
            }
            for card in visual.explanations
        ],
        "on_screen_text_actions": action_texts,
    }
    user_prompt = (
        f"Localize this approved scene into Egyptian Arabic.\n\n"
        f"Project policy: {PROJECT_POLICY_VERSION}\n"
        f"Localization prompt: {LOCALIZATION_PROMPT_VERSION}\n\n"
        f"Technical glossary:\n{glossary_for_prompt()}\n\n"
        "Approved English scene data:\n"
        f"{_json_block(context)}\n\n"
        "Return one JSON object matching the ArabicLocalizedScene schema. "
        "Use the exact scene_id, segment_ids, key_point_ids, explanation_ids, and "
        "action_ids from the input. Return exactly one action_texts entry for every "
        "on_screen_text_action. For write_equation actions, return the original "
        "formula unchanged. Keep English technical terms in Latin script. Write "
        "natural Egyptian Arabic explanations; do not produce an English lesson "
        "with Arabic subtitles."
    )
    return LOCALIZATION_SYSTEM_PROMPT, user_prompt


def build_title_prompt(lesson_title: str) -> tuple[str, str]:
    return (
        TITLE_SYSTEM_PROMPT,
        f"English title: {lesson_title}\n\n"
        "Return one JSON object with a concise, natural Egyptian Arabic title. "
        "Keep genuine English technical terms in Latin spelling, but do not leave "
        "English sentence glue or a literal translated list.",
    )


__all__ = [
    "ARABIC_LOCALIZATION_SCHEMA",
    "LOCALIZATION_PROMPT_VERSION",
    "LOCALIZATION_SYSTEM_PROMPT",
    "TITLE_SCHEMA",
    "build_localization_prompt",
    "build_title_prompt",
]
