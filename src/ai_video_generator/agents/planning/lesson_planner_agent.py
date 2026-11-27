"""LLM-backed source-to-LessonPlan planner.

Responsibility: turn selected source excerpts into a validated ``LessonPlan``
using the existing structured ``LLMClient`` boundary.
Workflow: PDF ingestion -> ``LessonPlannerRequest`` -> prompt -> structured
response -> deterministic parse/validation/duration normalization -> existing
``LessonPlanningPipeline``.
Inputs: a validated ``LessonPlannerRequest`` and an injected ``LLMClient``.
Outputs: ``LessonPlanningResult`` with the strict ``LessonPlan`` and provenance.
Interacts with: ``prompts``, ``schemas``, ``validation``, provider adapters, and
the PDF workflow service.
"""

from __future__ import annotations

import re

from ...models.base import ContractError, require_number
from ..scene_planning.errors import (
    AgentOutputError,
    LLMProviderError,
    ScenePlanningError,
)
from ..scene_planning.llm import LLMClient, LLMRequest, LLMResponse, parse_json_object
from .contracts import LessonPlannerRequest, LessonPlanningResult
from .prompts import (
    LESSON_PLANNER_PROMPT_VERSION,
    build_lesson_planner_prompt,
)
from .schemas import LESSON_PLAN_OUTPUT_SCHEMA
from .validation import (
    PlannerOutputError,
    build_lesson_plan,
    parse_planner_output,
    validate_lesson_plan,
    validate_planner_draft,
)


class LessonPlannerAgent:
    """Generate and validate one lesson plan using a structured LLM client."""

    agent_name = "lesson_planner_agent"
    prompt_version = LESSON_PLANNER_PROMPT_VERSION

    def __init__(self, llm_client: LLMClient, *, temperature: float = 0.2) -> None:
        if not hasattr(llm_client, "generate"):
            raise TypeError(
                "llm_client must implement generate(request) -> LLMResponse"
            )
        self._llm_client = llm_client
        self._temperature = require_number(
            temperature,
            "lesson_planner_agent.temperature",
            min_value=0.0,
            max_value=2.0,
        )

    def plan(self, request: LessonPlannerRequest) -> LessonPlanningResult:
        """Generate, validate, and normalize a lesson plan.

        Raises:
            AgentOutputError: malformed or invalid model output.
            LLMProviderError: the provider call failed.
        """
        if not isinstance(request, LessonPlannerRequest):
            raise AgentOutputError(
                self.agent_name,
                "request must be a LessonPlannerRequest",
            )

        prompt = build_lesson_planner_prompt(request)
        llm_request = LLMRequest(
            system_prompt=prompt.system_prompt,
            user_prompt=prompt.user_prompt,
            response_schema_name="LessonPlanDraft",
            response_schema=LESSON_PLAN_OUTPUT_SCHEMA,
            temperature=self._temperature,
            max_output_tokens=2800,
            metadata={
                "agent": self.agent_name,
                "prompt_version": self.prompt_version,
                "lesson_id": request.lesson_id,
                "document_id": request.document_id,
            },
        )

        try:
            response = self._llm_client.generate(llm_request)
        except ScenePlanningError:
            raise
        except Exception as exc:
            raise LLMProviderError(
                f"lesson planner provider call failed for lesson "
                f"'{request.lesson_id}'"
            ) from exc

        if not isinstance(response, LLMResponse):
            raise AgentOutputError(
                self.agent_name,
                "provider returned an unsupported response type",
            )

        try:
            payload = parse_json_object(response.content)
        except ScenePlanningError as exc:
            raise AgentOutputError(
                self.agent_name,
                str(exc),
                raw_output=response.content,
            ) from exc

        if isinstance(payload, dict):
            objectives = payload.get("learning_objectives")
            if isinstance(objectives, list):
                payload["learning_objectives"] = [
                    item
                    for item in objectives
                    if isinstance(item, str) and item.strip()
                ]
            objectives = payload.get("learning_objectives") or []
            canonical = {
                re.sub(r"[^a-z0-9]+", " ", str(item).casefold()).strip(): item
                for item in objectives
                if isinstance(item, str) and item.strip()
            }

            def canonical_objective(value: str) -> str:
                key = re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()
                return canonical.get(key, value)

            scenes = payload.get("scenes")
            if isinstance(scenes, list):
                for scene in scenes:
                    if not isinstance(scene, dict):
                        continue
                    if isinstance(scene.get("objective"), str):
                        scene["objective"] = canonical_objective(
                            scene["objective"]
                        )
                    for key in ("topics", "covered_objectives"):
                        values = scene.get(key)
                        if isinstance(values, list):
                            cleaned = [
                                item
                                for item in values
                                if isinstance(item, str) and item.strip()
                            ]
                            if key == "covered_objectives":
                                cleaned = [
                                    canonical_objective(item) for item in cleaned
                                ]
                            scene[key] = cleaned
                    if not scene.get("covered_objectives"):
                        objective = scene.get("objective")
                        if isinstance(objective, str):
                            key = re.sub(
                                r"[^a-z0-9]+", " ", objective.casefold()
                            ).strip()
                            if key in canonical:
                                scene["covered_objectives"] = [
                                    canonical[key]
                                ]

        try:
            draft = parse_planner_output(payload, request)
        except ContractError as exc:
            raise AgentOutputError(
                self.agent_name,
                f"planner contract validation failed: {exc}",
                raw_output=response.content,
            ) from exc

        report = validate_planner_draft(draft, request)
        if not report.is_valid:
            raise AgentOutputError(
                self.agent_name,
                "planner output failed semantic validation",
                details=tuple(
                    f"{issue.code}: {issue.message}" for issue in report.errors
                ),
                raw_output=response.content,
            )

        try:
            lesson_plan = build_lesson_plan(
                draft,
                request,
                duration_report=report,
            )
        except PlannerOutputError as exc:
            raise AgentOutputError(
                self.agent_name,
                f"planner output could not be built: {exc}",
                details=tuple(
                    f"{issue.code}: {issue.message}" for issue in report.issues
                ),
                raw_output=response.content,
            ) from exc

        final_report = validate_lesson_plan(lesson_plan, request)
        if not final_report.is_valid:
            raise AgentOutputError(
                self.agent_name,
                "constructed lesson plan failed validation",
                details=tuple(
                    f"{issue.code}: {issue.message}"
                    for issue in final_report.errors
                ),
                raw_output=response.content,
            )

        warning_messages = tuple(
            f"{issue.code}: {issue.message}"
            for issue in (*report.warnings, *final_report.warnings)
        )
        return LessonPlanningResult(
            lesson_plan=lesson_plan,
            request=request,
            prompt_version=self.prompt_version,
            provider=response.provider,
            model=response.model,
            warnings=warning_messages,
        )


__all__ = ["LessonPlannerAgent"]
