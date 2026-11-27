"""Script Agent implementation.

Responsibility: produce a validated, source-grounded ``SceneScript`` for one
planned scene by calling an injected structured LLM client.
Workflow: scene and script planning; runs after lesson planning and before the
Whiteboard Director Agent.
Inputs: a ``ScenePlanningInput`` (scene brief, selected pages, source excerpts,
personalization, target duration) and an ``LLMClient``.
Outputs: a validated ``SceneScript`` with narration segments, key points, source
citations, and delivery notes; failures are typed ``ScenePlanningError`` values.
Interacts with: planning/personalization inputs, prompt and schema builders,
validation, the LLM boundary, and the Whiteboard Director Agent.
"""

from __future__ import annotations

from dataclasses import replace

from ...core.logging import get_logger
from ...models.base import ContractError, require_number
from ...models.scene import ScenePlanningInput, SceneScript
from ..scene_planning.errors import (
    AgentInputError,
    AgentOutputError,
    LLMProviderError,
    LLMResponseFormatError,
    ScenePlanningError,
)
from ..scene_planning.llm import LLMClient, LLMRequest, LLMResponse, parse_json_object
from ..scene_planning.prompts import SCRIPT_PROMPT_VERSION, build_script_prompt
from ..scene_planning.pacing import compact_script_to_budget
from ..scene_planning.schemas import SCENE_SCRIPT_OUTPUT_SCHEMA
from ..scene_planning.validation import (
    narration_word_limit,
    validate_planning_input,
    validate_script,
)

logger = get_logger(__name__)


class ScriptAgent:
    """Generate and validate one scene script using a structured LLM client."""

    agent_name = "script_agent"
    prompt_version = SCRIPT_PROMPT_VERSION

    def __init__(
        self,
        llm_client: LLMClient,
        *,
        temperature: float = 0.2,
        max_attempts: int = 1,
    ) -> None:
        if not hasattr(llm_client, "generate"):
            raise TypeError("llm_client must implement generate(request) -> LLMResponse")
        self._llm_client = llm_client
        self._temperature = require_number(
            temperature, "script_agent.temperature", min_value=0.0, max_value=2.0
        )
        if not isinstance(max_attempts, int) or max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        self._max_attempts = min(max_attempts, 3)

    def generate(self, planning_input: ScenePlanningInput) -> SceneScript:
        """Generate a validated script for ``planning_input``.

        Raises:
            AgentInputError: the scene scope is inconsistent.
            LLMProviderError: the provider call failed.
            AgentOutputError: the response was malformed or failed validation.
        """
        if not isinstance(planning_input, ScenePlanningInput):
            raise AgentInputError("planning_input must be a ScenePlanningInput")

        input_report = validate_planning_input(planning_input)
        if not input_report.is_valid:
            raise AgentInputError(
                "scene-planning input failed validation",
                details=tuple(
                    f"{issue.code}: {issue.message}" for issue in input_report.errors
                ),
            )

        prompt = build_script_prompt(planning_input)
        feedback: tuple[str, ...] = ()
        last_error: AgentOutputError | None = None
        for attempt in range(1, self._max_attempts + 1):
            user_prompt = prompt.user_prompt
            if feedback:
                user_prompt += (
                    "\n\nThe previous response failed deterministic validation. "
                    "Return a complete corrected JSON object and fix every issue:\n- "
                    + "\n- ".join(feedback)
                )
            request = LLMRequest(
                system_prompt=prompt.system_prompt,
                user_prompt=user_prompt,
                response_schema_name="SceneScript",
                response_schema=SCENE_SCRIPT_OUTPUT_SCHEMA,
                temperature=self._temperature,
                # Long-form scenes can need well over 1,000 spoken words;
                # 3,200 tokens truncated the JSON before validation.
                max_output_tokens=5000,
                validate_response_schema=getattr(self._llm_client, "provider", None)
                != "ollama",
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
                    f"script provider call failed for scene "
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
                    segments = payload.get("segments")
                    if isinstance(segments, list):
                        for segment in segments:
                            if isinstance(segment, dict):
                                text = segment.get("text")
                                if text and not segment.get("visual_text"):
                                    segment["visual_text"] = text
                                if text and not segment.get("speech_text"):
                                    segment["speech_text"] = text
                except LLMResponseFormatError as exc:
                    raise AgentOutputError(
                        self.agent_name,
                        str(exc),
                        raw_output=response.content,
                    ) from exc
                try:
                    script = SceneScript.from_dict(payload)
                except ContractError as exc:
                    raise AgentOutputError(
                        self.agent_name,
                        f"script contract validation failed: {exc}",
                        raw_output=response.content,
                    ) from exc
                output_report = validate_script(script, planning_input)
                if not output_report.is_valid:
                    raise AgentOutputError(
                        self.agent_name,
                        "script failed semantic validation",
                        details=tuple(
                            f"{issue.code}: {issue.message}"
                            for issue in output_report.errors
                        ),
                        raw_output=response.content,
                    )
                budget_issues = [
                    issue
                    for issue in output_report.issues
                    if issue.code == "script.word_budget_exceeded"
                ]
                if budget_issues:
                    # Keep the LLM responsible for teaching quality, but do not
                    # let a few extra words fail the whole chapter. Remove
                    # trailing elaboration deterministically, then revalidate.
                    compacted = compact_script_to_budget(
                        script, narration_word_limit(planning_input)
                    )
                    compacted_report = validate_script(
                        compacted, planning_input
                    )
                    if compacted_report.is_valid:
                        under_after_compaction = [
                            issue
                            for issue in compacted_report.issues
                            if issue.code == "script.under_budget"
                        ]
                        if under_after_compaction:
                            raise AgentOutputError(
                                self.agent_name,
                                "compacted script is below the narration word budget",
                                details=tuple(
                                    f"{issue.code}: {issue.message}"
                                    for issue in under_after_compaction
                                ),
                                raw_output=response.content,
                            )
                        logger.info(
                            "Compact narration applied",
                            extra={
                                "lesson_id": planning_input.lesson_id,
                                "scene_id": planning_input.scene.scene_id,
                                "before_words": script.word_count,
                                "after_words": compacted.word_count,
                            },
                        )
                        return self._normalize_segment_timing(
                            compacted, planning_input.target_duration_seconds
                        )
                    raise AgentOutputError(
                        self.agent_name,
                        "script still failed validation after compaction",
                        details=tuple(
                            f"{issue.code}: {issue.message}"
                            for issue in compacted_report.errors
                        ),
                        raw_output=response.content,
                    )
                under_budget = [
                    issue
                    for issue in output_report.issues
                    if issue.code == "script.under_budget"
                ]
                if under_budget:
                    raise AgentOutputError(
                        self.agent_name,
                        "script is below the configured narration word budget",
                        details=tuple(
                            f"{issue.code}: {issue.message}"
                            for issue in under_budget
                        ),
                        raw_output=response.content,
                    )
                return self._normalize_segment_timing(
                    script, planning_input.target_duration_seconds
                )
            except AgentOutputError as exc:
                last_error = exc
                if attempt >= self._max_attempts:
                    raise
                feedback = exc.details or (str(exc),)
        assert last_error is not None
        raise last_error


    @staticmethod
    def _normalize_segment_timing(
        script: SceneScript, target_seconds: float
    ) -> SceneScript:
        """Scale segment timing metadata to the requested scene duration.

        Narration text, word count, and key points are unchanged. The measured
        TTS duration remains authoritative at render time; this only prevents a
        model's arbitrary timing labels from failing the scene duration contract.
        """
        total = sum(
            segment.estimated_duration_seconds for segment in script.segments
        )
        if total <= 0 or abs(total - target_seconds) <= 0.5:
            return script
        factor = target_seconds / total
        segments = []
        running = 0.0
        for index, segment in enumerate(script.segments):
            if index == len(script.segments) - 1:
                duration = max(0.1, target_seconds - running)
            else:
                duration = max(
                    0.1, round(segment.estimated_duration_seconds * factor, 3)
                )
            running += duration
            segments.append(
                replace(segment, estimated_duration_seconds=round(duration, 3))
            )
        return replace(script, segments=tuple(segments))


__all__ = ["ScriptAgent"]
