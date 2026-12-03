"""Focused timeout/retry and final-scene reliability tests.

No real provider, network, TTS, renderer, or paid API is used.
"""

from __future__ import annotations

import json

import httpx
import pytest

from ai_video_generator.agents.orchestration.workflow_orchestrator import (
    PipelineError,
    WorkflowOrchestrator,
)
from ai_video_generator.agents.scene_planning.errors import (
    AgentOutputError,
    LLMProviderError,
)
from ai_video_generator.agents.scene_planning.llm import LLMRequest
from ai_video_generator.agents.whiteboard import WhiteboardDirectorAgent
from ai_video_generator.core.settings import Settings
from ai_video_generator.integrations.llm_provider import OpenCodeGoClient
from ai_video_generator.integrations.retry import RetryPolicy
from ai_video_generator.models.scene import SceneScript


def _request() -> LLMRequest:
    return LLMRequest(
        system_prompt="Return a JSON object.",
        user_prompt="Generate the whiteboard plan.",
        response_schema_name="WhiteboardPlan",
        response_schema={"type": "object"},
        metadata={
            "agent": "whiteboard_director_agent",
            "scene_id": "scene-009",
            "lesson_id": "lesson-001",
        },
    )


def _chat_response(payload: object) -> httpx.Response:
    content = payload if isinstance(payload, str) else json.dumps(payload)
    return httpx.Response(
        200,
        json={
            "model": "test-model",
            "choices": [
                {
                    "message": {"content": content},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 10, "completion_tokens": 10},
        },
    )


def _client(
    handler,
    *,
    max_attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 4.0,
    sleeps: list[float] | None = None,
) -> OpenCodeGoClient:
    policy = RetryPolicy(
        max_attempts=max_attempts,
        base_delay_seconds=base_delay,
        max_delay_seconds=max_delay,
        jitter_ratio=0.0,
        random_source=lambda: 0.0,
    )
    return OpenCodeGoClient(
        Settings.load(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        retry_policy=policy,
        sleep=(sleeps.append if sleeps is not None else (lambda _: None)),
    )


def test_read_timeout_retries_then_succeeds() -> None:
    calls: list[int] = []
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ReadTimeout("simulated read timeout", request=request)
        return _chat_response({"ok": True})

    client = _client(handler, sleeps=sleeps)
    try:
        response = client.generate(_request())
    finally:
        client.close()
    assert json.loads(response.content) == {"ok": True}
    assert len(calls) == 2
    assert sleeps == [1.0]


def test_exhausted_read_timeouts_fail_clearly_after_bounded_attempts() -> None:
    calls: list[int] = []
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        raise httpx.ReadTimeout("simulated read timeout", request=request)

    client = _client(handler, sleeps=sleeps)
    try:
        with pytest.raises(
            LLMProviderError,
            match="failed after 3 attempts: ReadTimeout",
        ):
            client.generate(_request())
    finally:
        client.close()
    assert len(calls) == 3
    assert sleeps == [1.0, 2.0]


def test_non_retryable_http_400_is_not_retried() -> None:
    calls: list[int] = []
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(400, text="invalid request")

    client = _client(handler, sleeps=sleeps)
    try:
        with pytest.raises(LLMProviderError, match="HTTP 400"):
            client.generate(_request())
    finally:
        client.close()
    assert len(calls) == 1
    assert sleeps == []


def test_http_429_respects_retry_after_without_unbounded_wait() -> None:
    calls: list[int] = []
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"retry-after": "7"})
        return _chat_response({"ok": True})

    client = _client(handler, sleeps=sleeps)
    try:
        client.generate(_request())
    finally:
        client.close()
    assert len(calls) == 2
    assert sleeps == [7.0]


def test_retry_policy_backoff_is_bounded_and_deterministic() -> None:
    policy = RetryPolicy(
        max_attempts=5,
        base_delay_seconds=1.0,
        max_delay_seconds=3.0,
        jitter_ratio=0.5,
        random_source=lambda: 1.0,
    )
    assert policy.delay_seconds(0) == 1.5
    assert policy.delay_seconds(1) == 3.0
    assert policy.delay_seconds(2) == 3.0
    assert policy.delay_seconds(0, retry_after=7.0) == 7.0
    assert policy.delay_seconds(0, retry_after=999.0) == 60.0


def test_timeout_configuration_is_applied_to_the_client() -> None:
    client = OpenCodeGoClient(
        Settings.load(),
        read_timeout_seconds=42.0,
        connect_timeout_seconds=7.0,
    )
    try:
        assert client._http.timeout.read == 42.0
        assert client._http.timeout.connect == 7.0
    finally:
        client.close()


def test_provider_error_is_not_retried_again_by_agent_orchestrator(
    monkeypatch,
) -> None:
    calls: list[int] = []
    monkeypatch.setattr(
        "ai_video_generator.agents.orchestration.workflow_orchestrator.time.sleep",
        lambda _: None,
    )

    def provider_failure():
        calls.append(1)
        raise LLMProviderError(
            "chat completion for whiteboard_director_agent failed after "
            "3 attempts: ReadTimeout"
        )

    orchestrator = WorkflowOrchestrator.__new__(WorkflowOrchestrator)
    with pytest.raises(PipelineError, match="failed:"):
        orchestrator._with_retries(
            "WhiteboardDirectorAgent[scene-009]",
            provider_failure,
            attempts=2,
        )
    assert len(calls) == 1


def test_output_validation_still_gets_one_bounded_agent_retry(
    monkeypatch,
) -> None:
    calls: list[int] = []
    monkeypatch.setattr(
        "ai_video_generator.agents.orchestration.workflow_orchestrator.time.sleep",
        lambda _: None,
    )

    def output_failure():
        calls.append(1)
        raise AgentOutputError("whiteboard_director_agent", "invalid action count")

    orchestrator = WorkflowOrchestrator.__new__(WorkflowOrchestrator)
    with pytest.raises(PipelineError, match="output-validation attempts"):
        orchestrator._with_retries(
            "WhiteboardDirectorAgent[scene-009]",
            output_failure,
            attempts=2,
        )
    assert len(calls) == 2


def test_whiteboard_final_scene_completes_after_transient_timeout(
    planning_input, script_payload, whiteboard_payload
) -> None:
    calls: list[int] = []
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ReadTimeout("simulated final-scene timeout", request=request)
        return _chat_response(whiteboard_payload)

    client = _client(handler, sleeps=sleeps)
    try:
        plan = WhiteboardDirectorAgent(client).generate_for_scene(
            planning_input,
            SceneScript.from_dict(script_payload),
        )
    finally:
        client.close()
    assert plan.scene_id == planning_input.scene.scene_id
    assert len(calls) == 2
    assert sleeps == [1.0]
