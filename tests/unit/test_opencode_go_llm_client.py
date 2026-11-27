"""Tests for the OpenCode Go structured-output adapter."""

from __future__ import annotations

import json

import httpx
import pytest

from ai_video_generator.agents.scene_planning.errors import (
    LLMProviderError,
    LLMResponseFormatError,
)
from ai_video_generator.agents.scene_planning.llm import LLMRequest
from ai_video_generator.core.exceptions import ConfigurationError
from ai_video_generator.integrations.opencode_go_llm_client import (
    DEFAULT_BASE_URL,
    OpenCodeGoLLMClient,
)

SCHEMA = {
    "type": "object",
    "properties": {"ok": {"type": "boolean"}},
    "required": ["ok"],
    "additionalProperties": False,
}


def _request() -> LLMRequest:
    return LLMRequest(
        system_prompt="system",
        user_prompt="user",
        response_schema_name="demo",
        response_schema=SCHEMA,
        temperature=0.0,
        max_output_tokens=128,
        metadata={"agent": "test_agent"},
    )


def _success_body(*, list_cost: float = 0.01) -> dict:
    return {
        "id": "chatcmpl-test",
        "object": "chat.completion",
        "model": "deepseek-v4.1-flash",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": '{"ok": true}'},
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": 10,
            "completion_tokens": 5,
            "total_tokens": 15,
            "cost": 0,
            "opencode": {
                "billing_source": "go",
                "list_cost": list_cost,
                "allowance": list_cost * 0.6,
                "tokens": {"input": 10, "output": 5},
            },
        },
    }


def _client(handler, **kwargs) -> OpenCodeGoLLMClient:
    transport = httpx.MockTransport(handler)
    http_client = httpx.Client(transport=transport)
    return OpenCodeGoLLMClient(
        api_key="oc_sk_test_secret",
        client=http_client,
        sleep=lambda _: None,
        **kwargs,
    )


def test_generate_returns_validated_json_and_usage():
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json=_success_body())

    client = _client(handler)
    response = client.generate(_request())

    assert json.loads(response.content) == {"ok": True}
    assert response.provider == "opencode_go"
    assert response.model == "deepseek-v4.1-flash"
    assert response.usage["total_tokens"] == 15
    assert client.list_cost_usd == pytest.approx(0.01)
    assert client.usage_history[0]["agent"] == "test_agent"

    request = captured[0]
    assert str(request.url) == f"{DEFAULT_BASE_URL}/chat/completions"
    assert request.headers["authorization"] == "Bearer oc_sk_test_secret"
    assert request.headers["user-agent"] == "ai-video-generator/0.1"
    assert request.headers["x-opencode-session"] == client.session_id

    body = json.loads(request.content)
    assert body["model"] == "deepseek-v4.1-flash"
    assert body["response_format"]["type"] == "json_schema"
    assert body["messages"][0] == {"role": "system", "content": "system"}
    assert body["max_tokens"] == 128
    assert body["thinking"] == {"type": "disabled"}
    assert "reasoning_effort" not in body


def test_reasoning_effort_is_configurable():
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json=_success_body())

    client = _client(handler, reasoning="low")
    client.generate(_request())

    body = json.loads(captured[0].content)
    assert body["reasoning_effort"] == "low"
    assert "thinking" not in body


def test_output_limit_truncation_is_reported_clearly():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        body = _success_body()
        body["choices"][0]["message"]["content"] = '{"ok":'
        body["choices"][0]["finish_reason"] = "length"
        return httpx.Response(200, json=body)

    client = _client(handler, max_attempts=1)

    with pytest.raises(LLMResponseFormatError, match="output token limit"):
        client.generate(_request())
    assert calls == 1


def test_schema_mismatch_is_retried_only_up_to_the_bound():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        body = _success_body()
        body["choices"][0]["message"]["content"] = '{"ok": "yes"}'
        return httpx.Response(200, json=body)

    client = _client(handler, max_attempts=2)

    with pytest.raises(LLMResponseFormatError, match="does not match"):
        client.generate(_request())
    assert calls == 2


def test_transient_server_error_is_bounded_and_retried():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(503, json={"error": {"message": "unavailable"}})
        return httpx.Response(200, json=_success_body())

    client = _client(handler, max_attempts=2)
    response = client.generate(_request())

    assert calls == 2
    assert json.loads(response.content) == {"ok": True}


def test_server_error_exhausts_attempts():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(500, json={"error": {"message": "boom"}})

    client = _client(handler, max_attempts=3)

    with pytest.raises(LLMProviderError, match="temporarily unavailable"):
        client.generate(_request())
    assert calls == 3


def test_quota_exhaustion_fails_fast_without_extra_usage():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            429,
            json={
                "error": {
                    "message": "Monthly allowance exhausted. Top up to continue.",
                    "type": "insufficient_quota",
                }
            },
        )

    client = _client(handler, max_attempts=3)

    with pytest.raises(LLMProviderError, match="quota"):
        client.generate(_request())
    assert calls == 1


def test_payment_required_is_quota_failure():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            402,
            json={
                "error": {
                    "message": "Billed to OpenCode Models credits. Top up.",
                }
            },
        )

    client = _client(handler)

    with pytest.raises(LLMProviderError, match="quota"):
        client.generate(_request())
    assert calls == 1


def test_authentication_failure_does_not_leak_key():
    key = "oc_sk_leaky_secret_value"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            401,
            json={
                "error": {
                    "message": f"Invalid API key {key}",
                }
            },
        )

    transport = httpx.MockTransport(handler)
    client = OpenCodeGoLLMClient(
        api_key=key,
        client=httpx.Client(transport=transport),
        sleep=lambda _: None,
    )

    with pytest.raises(LLMProviderError) as error:
        client.generate(_request())

    details = " ".join(str(item) for item in (error.value.details or ()))
    rendered = str(error.value) + repr(error.value) + details
    assert key not in rendered
    assert "<redacted>" in rendered
    assert error.value.details is not None


def test_rate_limit_without_quota_is_retried():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(
                429, json={"error": {"message": "Too many requests"}}
            )
        return httpx.Response(200, json=_success_body())

    client = _client(handler, max_attempts=2)
    client.generate(_request())

    assert calls == 2


def test_per_job_cost_budget_blocks_further_requests():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json=_success_body(list_cost=0.01))

    client = _client(handler, max_job_cost_usd=0.005)
    client.generate(_request())

    with pytest.raises(LLMProviderError, match="cost limit"):
        client.generate(_request())
    assert calls == 1


def test_missing_key_is_rejected_at_construction():
    with pytest.raises(ConfigurationError, match="OPENCODE_API_KEY"):
        OpenCodeGoLLMClient(api_key=None)


def test_base_url_is_configurable():
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json=_success_body())

    client = _client(handler, base_url="https://example.test/v1/")
    client.generate(_request())

    assert str(captured[0].url) == "https://example.test/v1/chat/completions"
