"""Whiteboard Director Agent implementation.

Responsibility: turn a validated ``SceneScript`` into a validated
``WhiteboardPlan`` containing board layout, drawing actions, progressive
handwriting, highlights, and continuity decisions.
Workflow: scene planning after the Script Agent; before scene packaging and
audio/video generation.
Inputs: a ``WhiteboardDirectionInput`` (scene scope, validated script, optional
previous whiteboard plan) and an ``LLMClient``.
Outputs: a validated ``WhiteboardPlan``; failures are typed ``ScenePlanningError``
values.
Interacts with: Script Agent output, prompt/schema builders, whiteboard contracts,
validation, and the downstream Scene Packager.
"""

from __future__ import annotations

import copy

from ...core.logging import get_logger
from ...models.base import ContractError, require_int, require_number
from ...models.scene import ScenePlanningInput, SceneScript
from ...whiteboard.plan import WhiteboardDirectionInput, WhiteboardPlan
from ..scene_planning.errors import (
    AgentInputError,
    AgentOutputError,
    LLMProviderError,
    LLMResponseFormatError,
    ScenePlanningError,
)
from ..scene_planning.llm import LLMClient, LLMRequest, LLMResponse, parse_json_object
from ..scene_planning.prompts import (
    SEMANTIC_WHITEBOARD_PROMPT_VERSION,
    WHITEBOARD_PROMPT_VERSION,
    build_semantic_whiteboard_prompt,
    build_whiteboard_prompt,
)
from ..scene_planning.schemas import WHITEBOARD_PLAN_OUTPUT_SCHEMA
from ...whiteboard.semantic_plan import (
    SemanticWhiteboardError,
    SemanticWhiteboardPlan,
    compile_semantic_whiteboard,
    semantic_whiteboard_schema,
)


def _provider_whiteboard_schema():
    """Relax only optional-empty presentation sections at the provider boundary."""
    schema = copy.deepcopy(WHITEBOARD_PLAN_OUTPUT_SCHEMA)
    schema["required"] = [
        key
        for key in schema.get("required", [])
        if key not in {"continuity", "handwriting", "highlights"}
    ]
    return schema
from ..scene_planning.validation import (
    validate_planning_input,
    validate_script,
    validate_whiteboard,
)

logger = get_logger(__name__)


class WhiteboardDirectorAgent:
    """Generate and validate whiteboard direction for one scene."""

    agent_name = "whiteboard_director_agent"
    prompt_version = WHITEBOARD_PROMPT_VERSION

    def __init__(
        self,
        llm_client: LLMClient,
        *,
        temperature: float = 0.2,
        max_attempts: int = 1,
        semantic: bool = False,
    ) -> None:
        if not hasattr(llm_client, "generate"):
            raise TypeError("llm_client must implement generate(request) -> LLMResponse")
        self._llm_client = llm_client
        self._temperature = require_number(
            temperature,
            "whiteboard_director_agent.temperature",
            min_value=0.0,
            max_value=2.0,
        )
        # Semantic validation failures are correctable model mistakes, not
        # provider failures. Retries are bounded and include the exact validator
        # findings so the next sample can fix the geometry instead of guessing.
        self._max_attempts = require_int(
            max_attempts,
            "whiteboard_director_agent.max_attempts",
            min_value=1,
            max_value=5,
        )
        self._semantic = bool(semantic)

    def generate(self, direction_input: WhiteboardDirectionInput) -> WhiteboardPlan:
        """Generate a validated whiteboard plan for ``direction_input``.

        Raises:
            AgentInputError: the scene scope or upstream script is inconsistent.
            LLMProviderError: the provider call failed.
            AgentOutputError: the response was malformed or failed validation.
        """
        if not isinstance(direction_input, WhiteboardDirectionInput):
            raise AgentInputError(
                "direction_input must be a WhiteboardDirectionInput"
            )

        planning_input = direction_input.planning_input
        script = direction_input.script

        input_report = validate_planning_input(planning_input)
        if not input_report.is_valid:
            raise AgentInputError(
                "scene-planning input failed validation",
                details=tuple(
                    f"{issue.code}: {issue.message}" for issue in input_report.errors
                ),
            )
        script_report = validate_script(script, planning_input)
        if not script_report.is_valid:
            raise AgentInputError(
                "upstream script failed validation",
                details=tuple(
                    f"{issue.code}: {issue.message}" for issue in script_report.errors
                ),
            )

        if self._semantic:
            return self._generate_semantic(direction_input)

        prompt = build_whiteboard_prompt(
            planning_input,
            script,
            direction_input.previous_plan,
        )
        feedback: tuple[str, ...] = ()
        for attempt in range(1, self._max_attempts + 1):
            user_prompt = prompt.user_prompt
            if feedback:
                user_prompt = (
                    user_prompt
                    + "\n\nYour previous response was rejected by deterministic "
                    "validation. Return a corrected, complete whiteboard plan. "
                    "Fix every issue listed below and keep all action points "
                    "inside their declared regions:\n- "
                    + "\n- ".join(feedback)
                )
            request = LLMRequest(
                system_prompt=prompt.system_prompt,
                user_prompt=user_prompt,
                response_schema_name="WhiteboardPlan",
                response_schema=_provider_whiteboard_schema(),
                temperature=self._temperature,
                max_output_tokens=4096,
                metadata={
                    "agent": self.agent_name,
                    "prompt_version": self.prompt_version,
                    "lesson_id": planning_input.lesson_id,
                    "scene_id": planning_input.scene.scene_id,
                    "attempt": str(attempt),
                },
            )

            try:
                response = self._llm_client.generate(request)
            except ScenePlanningError:
                raise
            except Exception as exc:  # provider adapters should raise typed errors
                raise LLMProviderError(
                    f"whiteboard provider call failed for scene "
                    f"'{planning_input.scene.scene_id}'"
                ) from exc

            if not isinstance(response, LLMResponse):
                raise AgentOutputError(
                    self.agent_name,
                    "provider returned an unsupported response type",
                )

            try:
                payload = parse_json_object(response.content)
            except LLMResponseFormatError as exc:
                raise AgentOutputError(
                    self.agent_name,
                    str(exc),
                    raw_output=response.content,
                ) from exc

            payload = self._normalize_optional_sections(payload)
            try:
                plan = WhiteboardPlan.from_dict(payload)
            except ContractError as exc:
                error: AgentOutputError = AgentOutputError(
                    self.agent_name,
                    f"whiteboard contract validation failed: {exc}",
                    raw_output=response.content,
                )
                if attempt < self._max_attempts:
                    feedback = (f"contract validation: {exc}",)
                    continue
                raise error from exc

            output_report = validate_whiteboard(
                plan,
                script,
                planning_input,
                direction_input.previous_plan,
            )
            if not output_report.is_valid:
                details = tuple(
                    f"{issue.code}: {issue.message}"
                    for issue in output_report.errors
                )
                if attempt < self._max_attempts:
                    feedback = details
                    continue
                diagram_only_failure = bool(details) and all(
                    detail.startswith("diagram.") for detail in details
                )
                fallback = (
                    self._text_only_fallback(
                        plan,
                        script,
                        planning_input,
                        direction_input.previous_plan,
                    )
                    if diagram_only_failure
                    else None
                )
                if fallback is not None:
                    logger.warning(
                        "Using validated text-only whiteboard fallback",
                        extra={
                            "scene_id": planning_input.scene.scene_id,
                            "rejected_details": list(details),
                        },
                    )
                    return fallback
                raise AgentOutputError(
                    self.agent_name,
                    "whiteboard plan failed semantic validation: "
                    + "; ".join(details),
                    details=details,
                    raw_output=response.content,
                )
            return plan

        raise AgentOutputError(
            self.agent_name,
            "whiteboard plan failed semantic validation after bounded retries",
        )

    @staticmethod
    def _normalize_optional_sections(payload):
        """Supply unambiguous empty optional sections omitted by a model.

        These are presentation defaults, not educational content. Missing
        drawing/geometry is never invented.
        """
        if not isinstance(payload, dict):
            return payload
        normalized = dict(payload)
        normalized.setdefault(
            "continuity",
            {
                "mode": "fresh_board",
                "carry_over_action_ids": [],
                "clear_region_ids": [],
                "notes": [],
            },
        )
        normalized.setdefault("handwriting", {"cues": []})
        normalized.setdefault("highlights", {"cues": []})
        highlight = normalized.get("highlights")
        if isinstance(highlight, dict):
            allowed = {
                "highlight_id",
                "target_action_id",
                "segment_id",
                "style",
                "color",
                "duration_seconds",
                "order",
            }
            highlight["cues"] = [
                {key: value for key, value in cue.items() if key in allowed}
                for cue in highlight.get("cues") or []
                if isinstance(cue, dict)
            ]
        return normalized

    def _generate_semantic(
        self,
        direction_input: WhiteboardDirectionInput,
    ) -> WhiteboardPlan:
        planning_input = direction_input.planning_input
        script = direction_input.script
        prompt = build_semantic_whiteboard_prompt(
            planning_input, script, direction_input.previous_plan
        )
        feedback: tuple[str, ...] = ()
        last_error: AgentOutputError | None = None
        for attempt in range(1, self._max_attempts + 1):
            user_prompt = prompt.user_prompt
            if feedback:
                user_prompt += (
                    "\n\nPrevious semantic plan failed deterministic validation. "
                    "Return a corrected semantic plan and fix:\n- "
                    + "\n- ".join(feedback)
                )
            request = LLMRequest(
                system_prompt=prompt.system_prompt,
                user_prompt=user_prompt,
                response_schema_name="SemanticWhiteboardPlan",
                response_schema=semantic_whiteboard_schema(),
                temperature=self._temperature,
                max_output_tokens=1800,
                metadata={
                    "agent": f"{self.agent_name}_semantic",
                    "prompt_version": SEMANTIC_WHITEBOARD_PROMPT_VERSION,
                    "lesson_id": planning_input.lesson_id,
                    "scene_id": planning_input.scene.scene_id,
                    "attempt": str(attempt),
                },
            )
            try:
                response = self._llm_client.generate(request)
            except ScenePlanningError:
                raise
            except Exception as exc:
                raise LLMProviderError(
                    f"semantic whiteboard provider call failed for scene "
                    f"'{planning_input.scene.scene_id}'"
                ) from exc
            try:
                if not isinstance(response, LLMResponse):
                    raise AgentOutputError(
                        self.agent_name,
                        "provider returned an unsupported response type",
                    )
                try:
                    payload = parse_json_object(response.content)
                except LLMResponseFormatError as exc:
                    raise AgentOutputError(
                        self.agent_name,
                        str(exc),
                        raw_output=response.content,
                    ) from exc
                try:
                    if isinstance(payload, dict) and "drawing" in payload:
                        # Compatibility adapter: accept an existing validated
                        # low-level plan from legacy clients/tests.
                        plan = WhiteboardPlan.from_dict(payload)
                    else:
                        semantic = SemanticWhiteboardPlan.model_validate(payload)
                        plan = compile_semantic_whiteboard(
                            semantic,
                            script=script,
                            planning_input=planning_input,
                        )
                except (SemanticWhiteboardError, ValueError, ContractError) as exc:
                    raise AgentOutputError(
                        self.agent_name,
                        f"semantic whiteboard compilation failed: {exc}",
                        raw_output=response.content,
                    ) from exc
                report = validate_whiteboard(
                    plan,
                    script,
                    planning_input,
                    direction_input.previous_plan,
                )
                if not report.is_valid:
                    details = tuple(
                        f"{issue.code}: {issue.message}"
                        for issue in report.errors
                    )
                    raise AgentOutputError(
                        self.agent_name,
                        "semantic whiteboard failed validation: "
                        + "; ".join(details),
                        details=details,
                        raw_output=response.content,
                    )
                return plan
            except AgentOutputError as exc:
                last_error = exc
                if attempt >= self._max_attempts:
                    raise
                feedback = exc.details or (str(exc),)
        assert last_error is not None
        raise last_error

    def _text_only_fallback(
        self,
        plan: WhiteboardPlan,
        script: SceneScript,
        planning_input: ScenePlanningInput,
        previous_plan: WhiteboardPlan | None,
    ) -> WhiteboardPlan | None:
        """Remove invalid diagram geometry and retain validated writing only.

        This is a bounded fallback after the model has failed semantic diagram
        validation. It never weakens the validator: the fallback itself must
        pass the same semantic checks. It preserves authoritative narration,
        text/equation actions, and the board layout, while dropping geometry
        and diagram metadata that could mislead learners.
        """
        payload = plan.to_dict()
        drawing = payload.get("drawing") or {}
        actions = [
            action
            for action in drawing.get("actions") or []
            if action.get("action_type") in {"write_text", "write_equation"}
        ]
        if not actions:
            return None
        kept_ids = {str(action.get("action_id")) for action in actions}
        drawing["actions"] = actions
        payload["drawing"] = drawing
        handwriting = payload.get("handwriting") or {}
        handwriting["cues"] = [
            cue
            for cue in handwriting.get("cues") or []
            if cue.get("action_id") in kept_ids
        ]
        payload["handwriting"] = handwriting
        highlights = payload.get("highlights") or {}
        highlights["cues"] = [
            cue
            for cue in highlights.get("cues") or []
            if cue.get("target_action_id") in kept_ids
        ]
        payload["highlights"] = highlights
        payload["diagrams"] = []
        continuity = payload.get("continuity") or {}
        continuity.update(
            {
                "mode": "fresh_board",
                "carry_over_action_ids": [],
                "clear_region_ids": [],
                "notes": [
                    *list(continuity.get("notes") or []),
                    "Invalid model diagram removed; text-only fallback applied.",
                ],
            }
        )
        payload["continuity"] = continuity
        notes = list(payload.get("presentation_notes") or [])
        notes.append(
            "Text-only fallback: rejected diagram geometry was removed after "
            "deterministic semantic validation."
        )
        payload["presentation_notes"] = notes
        try:
            fallback = WhiteboardPlan.from_dict(payload)
        except ContractError:
            return None
        report = validate_whiteboard(
            fallback,
            script,
            planning_input,
            previous_plan,
        )
        if not report.is_valid:
            return None
        return fallback

    # Convenience wrapper for callers that already hold the two upstream objects.
    def generate_for_scene(
        self,
        planning_input: ScenePlanningInput,
        script: SceneScript,
        *,
        previous_plan: WhiteboardPlan | None = None,
    ) -> WhiteboardPlan:
        """Build the structured input and delegate to :meth:`generate`."""
        return self.generate(
            WhiteboardDirectionInput(
                planning_input=planning_input,
                script=script,
                previous_plan=previous_plan,
            )
        )


__all__ = ["WhiteboardDirectorAgent"]
