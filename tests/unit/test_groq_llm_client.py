"""Tests for the production Groq structured-output LLM adapter.

Responsibility: verify request construction, structured-output validation, retry
policy, credential handling, and compatibility with the existing agents.
Workflow: unit tests use a fake Groq SDK client at the network boundary; no
request leaves the process.
Inputs: deterministic request/response fixtures and synthetic SDK errors.
Outputs: assertions on responses, typed errors, retry counts, and agent contracts.
Interacts with: ``integrations.groq_llm_client``, the planning agents, and the
existing ``LLMClient`` protocol.
"""

from __future__ import annotations

import copy
import json
import sys
from types import SimpleNamespace
from typing import Any

import pytest

from ai_video_generator.agents.scene_planning.errors import (
    LLMProviderError,
    LLMResponseFormatError,
)
from ai_video_generator.agents.scene_planning.llm import LLMRequest
from ai_video_generator.agents.scene_planning.schemas import (
    SCENE_SCRIPT_OUTPUT_SCHEMA,
    WHITEBOARD_PLAN_OUTPUT_SCHEMA,
)
from ai_video_generator.agents.scripting.script_agent import ScriptAgent
from ai_video_generator.agents.visual_design.schemas import (
    VISUAL_PLAN_OUTPUT_SCHEMA,
)
from ai_video_generator.agents.whiteboard.whiteboard_director_agent import (
    WhiteboardDirectorAgent,
)
from ai_video_generator.core.exceptions import ConfigurationError
from ai_video_generator.integrations.groq_llm_client import (
    GroqLLMClient,
    _response_format_name,
    _sanitize_schema,
    describe_request,
)

VALID_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "answer": {"type": "string", "pattern": r"\S"},
        "count": {"type": "integer", "minimum": 0},
    },
    "required": ["answer"],
    "allOf": [{"if": {"required": ["count"]}, "then": {"required": ["answer"]}}],
}


class FakeSdkError(Exception):
    """Minimal stand-in for groq APIStatusError/APIConnectionError."""

    def __init__(
        self,
        message: str = "provider failure",
        *,
        status_code: int | None = None,
        body: Any | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.body = body or {}


class FakeTimeoutError(Exception):
    """Class name is used by the adapter to detect timeouts."""


class FakeConnectionError(Exception):
    """Class name is used by the adapter to detect connection failures."""


class FakeResponse:
    def __init__(
        self,
        text: str | None,
        *,
        model: str = "openai/gpt-oss-120b",
        refusal: str | None = None,
        finish_reason: str = "stop",
    ) -> None:
        self.model = model
        self.choices = [
            SimpleNamespace(
                message=SimpleNamespace(content=text, refusal=refusal),
                finish_reason=finish_reason,
            )
        ]


class FakeCompletions:
    def __init__(self, outcomes: list[Any]) -> None:
        self.outcomes = list(outcomes)
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(copy.deepcopy(kwargs))
        if not self.outcomes:
            raise AssertionError("fake SDK received more calls than expected")
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


class FakeGroqClient:
    def __init__(self, *outcomes: Any) -> None:
        self.chat = SimpleNamespace(completions=FakeCompletions(list(outcomes)))


def _request() -> LLMRequest:
    return LLMRequest(
        system_prompt="Return a test object.",
        user_prompt="Say ok.",
        response_schema_name="TestObject",
        response_schema=VALID_SCHEMA,
        temperature=0.1,
        metadata={"agent": "test_agent"},
    )


def _client(*outcomes: Any, **kwargs: Any) -> tuple[GroqLLMClient, FakeGroqClient]:
    sdk = FakeGroqClient(*outcomes)
    kwargs.setdefault("model", "openai/gpt-oss-120b")
    return (
        GroqLLMClient(
            api_key="test-secret-key",
            client=sdk,
            **kwargs,
        ),
        sdk,
    )


def test_generate_returns_validated_json_with_structured_request():
    client, sdk = _client(FakeResponse('{"answer": "ok", "count": 1}'))

    response = client.generate(_request())

    assert response.content == '{"answer": "ok", "count": 1}'
    assert response.provider == "groq"
    assert response.model == "openai/gpt-oss-120b"
    assert len(sdk.chat.completions.calls) == 1
    call = sdk.chat.completions.calls[0]
    assert call["model"] == "openai/gpt-oss-120b"
    assert call["messages"] == [
        {"role": "system", "content": "Return a test object."},
        {"role": "user", "content": "Say ok."},
    ]
    assert call["temperature"] == 0.1
    assert call["max_completion_tokens"] == 8192
    response_format = call["response_format"]
    assert response_format["type"] == "json_schema"
    assert response_format["json_schema"]["name"] == "TestObject"
    assert response_format["json_schema"]["strict"] is False
    schema = response_format["json_schema"]["schema"]
    assert schema["required"] == ["answer"]
    assert schema["properties"]["count"]["minimum"] == 0
    assert "$schema" not in schema
    assert "additionalProperties" not in schema
    assert "allOf" not in schema
    assert "pattern" not in schema["properties"]["answer"]


def test_schema_name_is_normalized_for_groq():
    assert _response_format_name("SceneScript") == "SceneScript"
    assert _response_format_name("bad name/with spaces") == "bad_name_with_spaces"
    assert len(_response_format_name("x" * 200)) == 64


def test_invalid_json_is_retried_to_the_bounded_limit():
    sleeps: list[float] = []
    client, sdk = _client(
        FakeResponse("not valid json"),
        FakeResponse("still invalid"),
        sleep=sleeps.append,
        max_attempts=2,
        backoff_base_seconds=0.0,
        backoff_jitter_seconds=0.0,
    )

    with pytest.raises(LLMResponseFormatError, match="not valid JSON"):
        client.generate(_request())

    assert len(sdk.chat.completions.calls) == 2
    assert len(sleeps) == 1


def test_malformed_output_can_succeed_on_retry():
    sleeps: list[float] = []
    client, sdk = _client(
        FakeResponse("not valid json"),
        FakeResponse('{"answer": "ok"}'),
        sleep=sleeps.append,
        max_attempts=2,
        backoff_base_seconds=0.0,
        backoff_jitter_seconds=0.0,
    )

    response = client.generate(_request())

    assert response.content == '{"answer": "ok"}'
    assert len(sdk.chat.completions.calls) == 2
    assert len(sleeps) == 1


def test_schema_mismatch_is_retried_to_the_bounded_limit():
    sleeps: list[float] = []
    client, sdk = _client(
        FakeResponse('{"count": 2}'),
        FakeResponse('{"count": 3}'),
        sleep=sleeps.append,
        max_attempts=2,
        backoff_base_seconds=0.0,
        backoff_jitter_seconds=0.0,
    )

    with pytest.raises(LLMResponseFormatError, match="does not match.*TestObject"):
        client.generate(_request())

    assert len(sdk.chat.completions.calls) == 2
    assert len(sleeps) == 1


def test_invalid_field_type_is_retried_to_the_bounded_limit():
    sleeps: list[float] = []
    client, sdk = _client(
        FakeResponse('{"answer": 42}'),
        FakeResponse('{"answer": 43}'),
        sleep=sleeps.append,
        max_attempts=2,
        backoff_base_seconds=0.0,
        backoff_jitter_seconds=0.0,
    )

    with pytest.raises(LLMResponseFormatError, match="does not match.*TestObject"):
        client.generate(_request())

    assert len(sdk.chat.completions.calls) == 2
    assert len(sleeps) == 1


def test_missing_choices_or_content_is_rejected():
    client, sdk = _client(
        SimpleNamespace(choices=[], model="openai/gpt-oss-120b"),
        max_attempts=1,
    )
    with pytest.raises(LLMResponseFormatError, match="no completion choices"):
        client.generate(_request())

    empty = FakeGroqClient(FakeResponse(None, finish_reason="length"))
    client, _ = (
        GroqLLMClient(api_key="test-secret-key", client=empty, max_attempts=1),
        empty,
    )
    with pytest.raises(LLMResponseFormatError, match="no usable text"):
        client.generate(_request())


def test_timeout_is_retried_then_succeeds():
    sleeps: list[float] = []
    client, sdk = _client(
        FakeTimeoutError("timed out"),
        FakeResponse('{"answer": "ok"}'),
        sleep=sleeps.append,
        max_attempts=3,
        backoff_base_seconds=0.0,
        backoff_jitter_seconds=0.0,
    )

    response = client.generate(_request())

    assert response.content == '{"answer": "ok"}'
    assert len(sdk.chat.completions.calls) == 2
    assert len(sleeps) == 1


def test_connection_failure_is_retried():
    sleeps: list[float] = []
    client, sdk = _client(
        FakeConnectionError("connection reset"),
        FakeResponse('{"answer": "ok"}'),
        sleep=sleeps.append,
        max_attempts=3,
        backoff_base_seconds=0.0,
        backoff_jitter_seconds=0.0,
    )

    client.generate(_request())

    assert len(sdk.chat.completions.calls) == 2
    assert len(sleeps) == 1


def test_rate_limit_is_retried_to_the_bounded_limit():
    sleeps: list[float] = []
    failures = [
        FakeSdkError(
            "rate limit",
            status_code=429,
            body={"error": {"message": "rate limit", "code": "rate_limit_exceeded"}},
        )
        for _ in range(3)
    ]
    client, sdk = _client(
        *failures,
        sleep=sleeps.append,
        max_attempts=3,
        backoff_base_seconds=0.0,
        backoff_jitter_seconds=0.0,
    )

    with pytest.raises(LLMProviderError, match="rate limit") as excinfo:
        client.generate(_request())

    assert len(sdk.chat.completions.calls) == 3
    assert len(sleeps) == 2
    assert "error_category=rate_limit" in excinfo.value.details


def test_server_error_is_retried_then_succeeds():
    sleeps: list[float] = []
    client, sdk = _client(
        FakeSdkError("overloaded", status_code=503),
        FakeResponse('{"answer": "ok"}'),
        sleep=sleeps.append,
        max_attempts=3,
        backoff_base_seconds=0.0,
        backoff_jitter_seconds=0.0,
    )

    client.generate(_request())

    assert len(sdk.chat.completions.calls) == 2
    assert len(sleeps) == 1


def test_authentication_failure_is_not_retried_and_redacts_key():
    client, sdk = _client(
        FakeSdkError(
            "invalid api key test-secret-key",
            status_code=401,
            body={"error": {"message": "Invalid API Key", "code": "invalid_api_key"}},
        )
    )

    with pytest.raises(LLMProviderError, match="authentication failed") as excinfo:
        client.generate(_request())

    assert len(sdk.chat.completions.calls) == 1
    rendered = str(excinfo.value) + repr(excinfo.value.details)
    assert "test-secret-key" not in rendered
    assert "Say ok." not in rendered
    assert "error_category=authentication" in excinfo.value.details


def test_invalid_request_is_not_retried_and_preserves_sanitized_details():
    client, sdk = _client(
        FakeSdkError(
            "bad schema",
            status_code=400,
            body={
                "error": {
                    "message": "Invalid schema for response_format",
                    "type": "invalid_request_error",
                    "param": "response_format.json_schema.schema",
                    "code": "invalid_request_error",
                }
            },
        )
    )

    with pytest.raises(LLMProviderError, match="rejected the request") as excinfo:
        client.generate(_request())

    assert len(sdk.chat.completions.calls) == 1
    details = "\n".join(excinfo.value.details)
    assert "error_category=invalid_request" in details
    assert "status_code=400" in details
    assert "provider_message=Invalid schema for response_format" in details
    assert "provider_field=response_format.json_schema.schema" in details
    assert "model=openai/gpt-oss-120b" in details
    assert "test-secret-key" not in details


def test_json_validation_failure_is_retried_then_succeeds():
    sleeps: list[float] = []
    client, sdk = _client(
        FakeSdkError(
            "Failed to generate JSON",
            status_code=400,
            body={
                "error": {
                    "message": "Failed to generate JSON. Please adjust your prompt.",
                    "code": "json_validate_failed",
                }
            },
        ),
        FakeResponse('{"answer": "ok"}'),
        sleep=sleeps.append,
        max_attempts=2,
        backoff_base_seconds=0.0,
        backoff_jitter_seconds=0.0,
    )

    response = client.generate(_request())

    assert response.content == '{"answer": "ok"}'
    assert len(sdk.chat.completions.calls) == 2
    assert len(sleeps) == 1


def test_json_validation_failure_exhausts_the_bounded_retry_budget():
    sleeps: list[float] = []
    failure = FakeSdkError(
        "Failed to generate JSON",
        status_code=400,
        body={
            "error": {
                "message": "Failed to generate JSON. Please adjust your prompt.",
                "code": "json_validate_failed",
            }
        },
    )
    client, sdk = _client(
        failure,
        failure,
        sleep=sleeps.append,
        max_attempts=2,
        backoff_base_seconds=0.0,
        backoff_jitter_seconds=0.0,
    )

    with pytest.raises(
        LLMProviderError, match="failed to generate JSON"
    ) as excinfo:
        client.generate(_request())

    assert len(sdk.chat.completions.calls) == 2
    assert len(sleeps) == 1
    assert "error_category=malformed_generation" in excinfo.value.details


def test_unknown_model_is_not_retried():
    client, sdk = _client(
        FakeSdkError(
            "model not found",
            status_code=404,
            body={
                "error": {
                    "message": "The model does not exist or you do not have access",
                    "code": "model_not_found",
                }
            },
        )
    )

    with pytest.raises(LLMProviderError, match="could not find or grant access"):
        client.generate(_request())

    assert len(sdk.chat.completions.calls) == 1


def test_missing_api_key_fails_at_construction():
    with pytest.raises(ConfigurationError, match="GROQ_API_KEY"):
        GroqLLMClient(api_key=None)


def test_missing_sdk_dependency_is_a_configuration_error(monkeypatch):
    client = GroqLLMClient(api_key="test-secret-key")
    monkeypatch.setitem(sys.modules, "groq", None)

    with pytest.raises(ConfigurationError, match="groq is not installed"):
        client.generate(_request())


def test_sanitizer_drops_unsupported_keywords_but_keeps_structure():
    schema = _sanitize_schema(
        {
            "type": "object",
            "title": "T",
            "required": ["a"],
            "properties": {
                "a": {
                    "type": "array",
                    "minLength": 1,
                    "items": {"type": "string", "enum": ["x", "y"]},
                }
            },
            "not": {"required": ["b"]},
        }
    )

    assert schema["required"] == ["a"]
    assert schema["properties"]["a"]["items"]["enum"] == ["x", "y"]
    assert "title" not in schema
    assert "minLength" not in schema["properties"]["a"]
    assert "not" not in schema


def test_all_agent_schemas_sanitize_to_valid_draft_2020_12():
    import jsonschema

    for schema, expected_required in (
        (SCENE_SCRIPT_OUTPUT_SCHEMA, "scene_id"),
        (WHITEBOARD_PLAN_OUTPUT_SCHEMA, "drawing"),
        (VISUAL_PLAN_OUTPUT_SCHEMA, "items"),
    ):
        sanitized = _sanitize_schema(schema)
        jsonschema.Draft202012Validator.check_schema(sanitized)
        assert sanitized["type"] == "object"
        assert expected_required in sanitized["properties"]
        assert "required" in sanitized
        assert "$schema" not in sanitized
        assert "allOf" not in json.dumps(sanitized)


def test_script_and_whiteboard_agents_use_the_groq_adapter(
    planning_input, script_payload, whiteboard_payload
):
    client, sdk = _client(
        FakeResponse(json.dumps(script_payload)),
        FakeResponse(json.dumps(whiteboard_payload)),
    )

    script = ScriptAgent(client).generate(planning_input)
    plan = WhiteboardDirectorAgent(client).generate_for_scene(
        planning_input, script
    )

    assert script.scene_id == "scene-001"
    assert script.narration.startswith("A neural network is like")
    assert plan.scene_id == "scene-001"
    assert len(plan.drawing.actions) == 4
    assert len(sdk.chat.completions.calls) == 2
    for call in sdk.chat.completions.calls:
        assert call["response_format"]["type"] == "json_schema"
        assert call["response_format"]["json_schema"]["strict"] is False


def test_describe_request_is_safe_and_model_aware():
    info = describe_request(_request(), model="openai/gpt-oss-120b")

    assert info["provider"] == "groq"
    assert info["model"] == "openai/gpt-oss-120b"
    assert info["structured_output_mode"] == "json_schema_best_effort"
    assert info["response_schema_name"] == "TestObject"
    assert "response_format" in info["request_parameters"]
    rendered = json.dumps(info)
    assert "Say ok." not in rendered
    assert "Return a test object." not in rendered
    assert "test-secret-key" not in rendered


def test_daily_quota_exhaustion_is_not_retried():
    sleeps: list[float] = []
    client, sdk = _client(
        FakeSdkError(
            "daily quota",
            status_code=429,
            body={
                "error": {
                    "message": (
                        "Rate limit reached for model on tokens per day (TPD): "
                        "Limit 200000, Used 199000"
                    ),
                    "code": "rate_limit_exceeded",
                }
            },
        ),
        sleep=sleeps.append,
        max_attempts=3,
        backoff_base_seconds=0.0,
        backoff_jitter_seconds=0.0,
    )

    with pytest.raises(LLMProviderError, match="daily quota") as excinfo:
        client.generate(_request())

    assert len(sdk.chat.completions.calls) == 1
    assert sleeps == []
    assert "error_category=quota_exhausted" in excinfo.value.details


def test_groq_captures_token_usage_when_provider_exposes_it():
    response = FakeResponse(json.dumps({"answer": "ok"}))
    response.usage = SimpleNamespace(
        prompt_tokens=120,
        completion_tokens=30,
        total_tokens=150,
    )
    client, _sdk = _client(response)

    result = client.generate(_request())

    assert result.usage == {
        "prompt_tokens": 120,
        "completion_tokens": 30,
        "total_tokens": 150,
    }
    assert client.usage_history[0]["usage"]["total_tokens"] == 150
    assert client.usage_history[0]["agent"] == "test_agent"


def test_request_level_output_budget_limits_max_completion_tokens():
    response = FakeResponse(json.dumps({"answer": "ok"}))
    client, sdk = _client(response)
    request = LLMRequest(
        system_prompt="Return a test object.",
        user_prompt="Say ok.",
        response_schema_name="TestObject",
        response_schema=VALID_SCHEMA,
        max_output_tokens=123,
    )

    client.generate(request)

    assert sdk.chat.completions.calls[0]["max_completion_tokens"] == 123


def test_tpm_rate_limit_is_fail_fast_not_retried():
    client, sdk = _client(
        FakeSdkError(
            "Rate limit reached on tokens per minute (TPM): Limit 8000",
            status_code=429,
            body={
                "error": {
                    "message": "Rate limit reached on tokens per minute (TPM)",
                    "code": "rate_limit_exceeded",
                }
            },
        )
    )

    with pytest.raises(LLMProviderError) as excinfo:
        client.generate(_request())

    assert len(sdk.chat.completions.calls) == 1
    assert "error_category=rate_limit_tpm" in excinfo.value.details


def test_tpm_budget_waits_between_requests_without_changing_response():
    import time as _time

    sleeps: list[float] = []

    def sleeper(seconds: float) -> None:
        sleeps.append(seconds)
        _time.sleep(min(seconds, 0.02))

    client, sdk = _client(
        FakeResponse(json.dumps({"answer": "one"})),
        FakeResponse(json.dumps({"answer": "two"})),
        tpm_budget=1000,
        tpm_window_seconds=0.1,
        sleep=sleeper,
    )
    request = LLMRequest(
        system_prompt="Return a test object.",
        user_prompt="Say ok.",
        response_schema_name="TestObject",
        response_schema=VALID_SCHEMA,
        max_output_tokens=800,
    )
    client.generate(request)
    client.generate(request)
    assert len(sdk.chat.completions.calls) == 2
    assert sleeps and sleeps[0] > 0


def test_whiteboard_style_request_can_defer_schema_validation_to_local_contract():
    client, sdk = _client(FakeResponse(json.dumps({"scene_id": "scene-001"})))
    request = LLMRequest(
        system_prompt="Return a whiteboard plan.",
        user_prompt="Return JSON.",
        response_schema_name="WhiteboardPlan",
        response_schema=WHITEBOARD_PLAN_OUTPUT_SCHEMA,
        validate_response_schema=False,
    )
    response = client.generate(request)
    assert response.content == json.dumps({"scene_id": "scene-001"})
    assert sdk.chat.completions.calls[0]["response_format"] == {"type": "json_object"}
