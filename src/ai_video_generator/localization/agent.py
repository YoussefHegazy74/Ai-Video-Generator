"""Egyptian Arabic localization agent for approved English scene packages."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from typing import Any

from ..agents.scene_planning.errors import (
    AgentInputError,
    AgentOutputError,
    LLMProviderError,
    LLMResponseFormatError,
    ScenePlanningError,
)
from ..agents.scene_planning.llm import (
    LLMClient,
    LLMRequest,
    LLMResponse,
    parse_json_object,
)
from ..models.lesson_plan import SceneBrief
from ..models.scene import (
    KeyPoint,
    KeyPointImportance,
    NarrationSegment,
    SceneScript,
)
from ..models.visual_plan import ExplanationCard, VisualPlan
from ..prompts import find_counter_patterns
from ..whiteboard.drawing_instructions import DrawingActionType
from ..whiteboard.plan import WhiteboardPlan
from .glossary import terms_in_text
from .prompts import (
    ARABIC_LOCALIZATION_SCHEMA,
    LOCALIZATION_PROMPT_VERSION,
    TITLE_SCHEMA,
    build_localization_prompt,
    build_title_prompt,
)

_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
_WORD_RE = re.compile(r"[A-Za-z0-9]+|[\u0600-\u06FF]+")


class LocalizationValidationError(AgentOutputError):
    """The localized scene does not preserve the approved scene structure."""


@dataclass(frozen=True, slots=True)
class LocalizedSceneData:
    scene: SceneBrief
    script: SceneScript
    visual: VisualPlan
    whiteboard: WhiteboardPlan
    validation: dict[str, Any]


def _estimated_duration(text: str) -> float:
    words = len(_WORD_RE.findall(text))
    return round(max(2.0, words / 2.1 + 0.8), 2)


def _has_arabic(text: str) -> bool:
    return bool(_ARABIC_RE.search(text))


class ArabicLocalizer:
    """Localize one approved English scene without changing its structure."""

    agent_name = "arabic_localizer"
    prompt_version = LOCALIZATION_PROMPT_VERSION

    def __init__(self, llm_client: LLMClient, *, temperature: float = 0.2) -> None:
        if not hasattr(llm_client, "generate"):
            raise TypeError("llm_client must implement generate(request)")
        self._llm = llm_client
        self._temperature = temperature

    def localize_title(self, lesson_title: str) -> str:
        system, user = build_title_prompt(lesson_title)
        request = LLMRequest(
            system_prompt=system,
            user_prompt=user,
            response_schema_name="ArabicLessonTitle",
            response_schema=TITLE_SCHEMA,
            temperature=self._temperature,
            metadata={
                "agent": self.agent_name,
                "prompt_version": self.prompt_version,
                "target_language": "ar-EG",
            },
        )
        try:
            response = self._llm.generate(request)
        except ScenePlanningError:
            raise
        except Exception as exc:
            raise LLMProviderError("Arabic title localization failed") from exc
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
        title = str(payload.get("title") or "").strip()
        if not title or not _has_arabic(title):
            raise AgentOutputError(
                self.agent_name,
                "Arabic lesson title is missing or not Arabic",
                raw_output=response.content,
            )
        return title

    def localize_scene(
        self,
        *,
        lesson_title: str,
        scene: SceneBrief,
        script: SceneScript,
        visual: VisualPlan,
        whiteboard: WhiteboardPlan,
    ) -> LocalizedSceneData:
        if not isinstance(scene, SceneBrief):
            raise AgentInputError("scene must be a SceneBrief")
        if script.scene_id != scene.scene_id:
            raise AgentInputError("script scene_id must match scene")
        if visual.scene_id != scene.scene_id:
            raise AgentInputError("visual scene_id must match scene")
        if whiteboard.scene_id != scene.scene_id:
            raise AgentInputError("whiteboard scene_id must match scene")

        system, user = build_localization_prompt(
            lesson_title=lesson_title,
            scene=scene,
            script=script,
            visual=visual,
            whiteboard=whiteboard,
        )
        request = LLMRequest(
            system_prompt=system,
            user_prompt=user,
            response_schema_name="ArabicLocalizedScene",
            response_schema=ARABIC_LOCALIZATION_SCHEMA,
            temperature=self._temperature,
            metadata={
                "agent": self.agent_name,
                "prompt_version": self.prompt_version,
                "lesson_id": scene.scene_id,
                "scene_id": scene.scene_id,
                "target_language": "ar-EG",
            },
        )
        try:
            response = self._llm.generate(request)
        except ScenePlanningError:
            raise
        except Exception as exc:
            raise LLMProviderError(
                f"Arabic localization failed for {scene.scene_id}"
            ) from exc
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
            return self._build_localized_scene(
                payload=payload,
                scene=scene,
                script=script,
                visual=visual,
                whiteboard=whiteboard,
            )
        except (AgentOutputError, ValueError, KeyError, TypeError) as exc:
            if isinstance(exc, AgentOutputError):
                raise
            raise LocalizationValidationError(
                self.agent_name,
                f"Arabic localization validation failed: {exc}",
                raw_output=response.content,
            ) from exc

    def _build_localized_scene(
        self,
        *,
        payload: dict[str, Any],
        scene: SceneBrief,
        script: SceneScript,
        visual: VisualPlan,
        whiteboard: WhiteboardPlan,
    ) -> LocalizedSceneData:
        if payload.get("scene_id") != scene.scene_id:
            raise ValueError("scene_id must match the approved scene")
        title = str(payload.get("title") or "").strip()
        objective = str(payload.get("objective") or "").strip()
        main_concept = str(payload.get("main_concept") or "").strip()
        visual_focus = str(payload.get("visual_focus") or "").strip()
        topics_raw = payload.get("topics")
        if not title or not objective or not main_concept or not visual_focus:
            raise ValueError("localized scene metadata is incomplete")
        if not _has_arabic(" ".join((title, objective, main_concept, visual_focus))):
            raise ValueError("localized scene metadata is not Arabic")
        if not isinstance(topics_raw, list) or not topics_raw:
            raise ValueError("localized topics are missing")
        topics = tuple(
            " ".join(str(item).strip().split())
            for item in topics_raw
            if str(item).strip()
        )
        if not topics:
            raise ValueError("localized topics are empty")
        if find_counter_patterns(" ".join((title, objective, main_concept, visual_focus, *topics))):
            raise ValueError("localized scene metadata contains a scene counter")

        segment_payloads = payload.get("segments")
        key_point_payloads = payload.get("key_points")
        explanation_payloads = payload.get("explanations")
        action_payloads = payload.get("action_texts")
        if not isinstance(segment_payloads, list) or not isinstance(
            key_point_payloads, list
        ):
            raise ValueError("segments and key_points must be lists")
        if not isinstance(explanation_payloads, list) or not isinstance(
            action_payloads, list
        ):
            raise ValueError("explanations and action_texts must be lists")

        expected_segment_ids = [segment.segment_id for segment in script.segments]
        localized_segments_by_id = {
            str(item.get("segment_id")): item for item in segment_payloads
        }
        if list(localized_segments_by_id) != expected_segment_ids:
            raise ValueError(
                "segment IDs must match the approved scene in the same order"
            )
        localized_key_points_by_id = {
            str(item.get("key_point_id")): item for item in key_point_payloads
        }
        expected_key_point_ids = [point.key_point_id for point in script.key_points]
        if list(localized_key_points_by_id) != expected_key_point_ids:
            raise ValueError("key_point IDs must match the approved scene")

        missing_terms: list[str] = []
        missing_acronyms: list[str] = []
        segments: list[NarrationSegment] = []
        for original in script.segments:
            item = localized_segments_by_id[original.segment_id]
            text = " ".join(str(item.get("text") or "").split())
            if not text or not _has_arabic(text):
                raise ValueError(
                    f"segment '{original.segment_id}' has no Arabic narration"
                )
            if find_counter_patterns(text):
                raise ValueError(
                    f"segment '{original.segment_id}' contains a scene counter"
                )
            for term in terms_in_text(original.text):
                if term.term.lower() not in text.lower():
                    missing_terms.append(term.term)
                    if term.classification in {"acronym", "model"}:
                        missing_acronyms.append(term.term)
            segments.append(
                NarrationSegment(
                    segment_id=original.segment_id,
                    text=text,
                    estimated_duration_seconds=_estimated_duration(text),
                    key_point_ids=original.key_point_ids,
                )
            )
        if missing_acronyms:
            raise ValueError(
                "English technical acronyms/models were not preserved: "
                + ", ".join(sorted(set(missing_acronyms)))
            )

        key_points: list[KeyPoint] = []
        for original in script.key_points:
            item = localized_key_points_by_id[original.key_point_id]
            text = " ".join(str(item.get("text") or "").split())
            if not text or not _has_arabic(text):
                raise ValueError(
                    f"key point '{original.key_point_id}' has no Arabic text"
                )
            key_points.append(
                KeyPoint(
                    key_point_id=original.key_point_id,
                    text=text,
                    source_ids=original.source_ids,
                    importance=original.importance,
                )
            )

        original_cards = {card.explanation_id: card for card in visual.explanations}
        localized_cards_by_id = {
            str(item.get("explanation_id")): item for item in explanation_payloads
        }
        if list(localized_cards_by_id) != list(original_cards):
            raise ValueError(
                "explanation IDs must match the approved scene in the same order"
            )
        explanations: list[ExplanationCard] = []
        for explanation_id, original in original_cards.items():
            item = localized_cards_by_id[explanation_id]
            localized = {
                "explanation_id": explanation_id,
                "segment_ids": list(original.segment_ids),
                "title": str(item.get("title") or "").strip(),
                "definition": str(item.get("definition") or "").strip(),
                "how_it_works": [
                    " ".join(str(step).split())
                    for step in item.get("how_it_works", [])
                    if str(step).strip()
                ],
                "takeaway": str(item.get("takeaway") or "").strip(),
                "key_terms": [
                    " ".join(str(term).split())
                    for term in item.get("key_terms", [])
                    if str(term).strip()
                ],
                "relationship": item.get("relationship"),
                "formula": original.formula,
                "example": item.get("example"),
                "why_it_matters": str(
                    item.get("why_it_matters") or ""
                ).strip(),
            }
            if not localized["title"] or not _has_arabic(localized["title"]):
                raise ValueError(
                    f"explanation '{explanation_id}' has no Arabic title"
                )
            if not localized["definition"] or not _has_arabic(
                localized["definition"]
            ):
                raise ValueError(
                    f"explanation '{explanation_id}' has no Arabic definition"
                )
            if len(localized["how_it_works"]) < 2:
                raise ValueError(
                    f"explanation '{explanation_id}' needs 2+ Arabic steps"
                )
            if not localized["key_terms"]:
                raise ValueError(
                    f"explanation '{explanation_id}' needs key terms"
                )
            if not localized["takeaway"] or not _has_arabic(
                localized["takeaway"]
            ):
                raise ValueError(
                    f"explanation '{explanation_id}' has no Arabic takeaway"
                )
            if not localized["why_it_matters"] or not _has_arabic(
                localized["why_it_matters"]
            ):
                raise ValueError(
                    f"explanation '{explanation_id}' has no Arabic why-it-matters"
                )
            explanations.append(ExplanationCard.from_dict(localized))

        action_map = {
            str(item.get("action_id")): str(item.get("text") or "").strip()
            for item in action_payloads
        }
        text_actions = [
            action
            for action in whiteboard.drawing.actions
            if action.action_type.value
            in {"write_label", "write_text", "write_equation"}
        ]
        expected_action_ids = [action.action_id for action in text_actions]
        if set(action_map) != set(expected_action_ids):
            raise ValueError(
                "action_texts must cover every on-screen text action exactly once"
            )
        localized_actions = []
        for action in whiteboard.drawing.actions:
            if action.action_id not in action_map:
                localized_actions.append(action)
                continue
            if action.action_type is DrawingActionType.WRITE_EQUATION:
                text = action.text
            else:
                text = action_map[action.action_id]
                if not text:
                    raise ValueError(
                        f"action '{action.action_id}' has empty Arabic text"
                    )
            localized_actions.append(replace(action, text=text))

        localized_whiteboard = WhiteboardPlan(
            scene_id=whiteboard.scene_id,
            layout=whiteboard.layout,
            drawing=replace(whiteboard.drawing, actions=tuple(localized_actions)),
            handwriting=whiteboard.handwriting,
            highlights=whiteboard.highlights,
            continuity=whiteboard.continuity,
            presentation_notes=whiteboard.presentation_notes,
            schema_version=whiteboard.schema_version,
        )
        localized_visual = VisualPlan(
            scene_id=visual.scene_id,
            items=visual.items,
            explanations=tuple(explanations),
            schema_version=visual.schema_version,
        )
        localized_script = SceneScript(
            scene_id=script.scene_id,
            language="ar-EG",
            segments=tuple(segments),
            key_points=tuple(key_points),
            delivery_notes=script.delivery_notes,
            schema_version=script.schema_version,
        )
        target_duration = round(
            max(20.0, min(180.0, sum(s.estimated_duration_seconds for s in segments))),
            2,
        )
        localized_scene = SceneBrief(
            scene_id=scene.scene_id,
            sequence=scene.sequence,
            title=title,
            objective=objective,
            topics=topics,
            target_duration_seconds=target_duration,
            source_excerpts=scene.source_excerpts,
            main_concept=main_concept,
            visual_focus=visual_focus,
        )
        return LocalizedSceneData(
            scene=localized_scene,
            script=localized_script,
            visual=localized_visual,
            whiteboard=localized_whiteboard,
            validation={
                "missing_terms": sorted(set(missing_terms)),
                "missing_acronyms": sorted(set(missing_acronyms)),
                "estimated_duration_seconds": target_duration,
                "action_text_count": len(action_map),
                "explanation_count": len(explanations),
            },
        )


__all__ = [
    "ArabicLocalizer",
    "LocalizationValidationError",
    "LocalizedSceneData",
]
