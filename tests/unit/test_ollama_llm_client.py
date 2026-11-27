"""Tests for the local Ollama structured-output adapter."""

from __future__ import annotations

import json

import pytest

from ai_video_generator.agents.scene_planning.errors import LLMResponseFormatError
from ai_video_generator.agents.scene_planning.llm import LLMRequest
from ai_video_generator.integrations.ollama_llm_client import (
    OllamaLLMClient,
    _provider_schema,
)


SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
}


def _request(schema=SCHEMA, validate=True):
    return LLMRequest(
        system_prompt="Return JSON.",
        user_prompt="Say ok.",
        response_schema_name="Test",
        response_schema=schema,
        validate_response_schema=validate,
        max_output_tokens=256,
        metadata={"agent": "test"},
    )


def test_ollama_structured_response_and_usage():
    def transport(url, payload, timeout):
        assert url.endswith("/api/chat")
        assert payload["model"] == "qwen2.5:3b"
        assert payload["format"] == SCHEMA
        assert payload["format"] != "json"
        return {
            "model": "qwen2.5:3b",
            "message": {"content": json.dumps({"answer": "ok"})},
            "prompt_eval_count": 20,
            "eval_count": 3,
        }

    client = OllamaLLMClient(transport=transport)
    response = client.generate(_request())

    assert response.provider == "ollama"
    assert json.loads(response.content) == {"answer": "ok"}
    assert response.usage["total_tokens"] == 23
    assert client.usage_history[0]["usage"]["completion_tokens"] == 3


def test_ollama_schema_failure_is_bounded():
    calls = []

    def transport(url, payload, timeout):
        calls.append(payload)
        return {"message": {"content": json.dumps({"wrong": True})}}

    client = OllamaLLMClient(transport=transport, max_attempts=2, sleep=lambda _: None)
    with pytest.raises(LLMResponseFormatError):
        client.generate(_request())

    assert len(calls) == 2


def test_ollama_can_defer_whitepaper_style_validation_to_agent_contract():
    def transport(url, payload, timeout):
        return {"message": {"content": json.dumps({"scene_id": "scene-1"})}}

    client = OllamaLLMClient(transport=transport)
    response = client.generate(_request(validate=False))
    assert json.loads(response.content) == {"scene_id": "scene-1"}


def test_ollama_is_selectable_through_existing_settings_and_factory():
    import os

    from ai_video_generator.core.settings import load_settings
    from ai_video_generator.integrations.ollama_llm_client import OllamaLLMClient
    from ai_video_generator.integrations.provider_factory import build_llm_client

    env = {
        **os.environ,
        "AIVG_LLM_PROVIDER": "ollama",
        "AIVG_LLM_OLLAMA_MODEL": "qwen2.5:3b",
        "AIVG_LLM_OLLAMA_BASE_URL": "http://127.0.0.1:11434",
    }
    settings = load_settings(config_dir="config", env=env, load_dotenv_file=False)
    assert settings.llm.selected_model == "qwen2.5:3b"
    client = build_llm_client(settings)
    assert isinstance(client, OllamaLLMClient)
    assert client.base_url == "http://127.0.0.1:11434"


def test_ollama_grammar_schema_drops_unsupported_guards():
    schema = {
        "type": "object",
        "properties": {
            "answer": {
                "type": "string",
                "maxLength": 3,
                "minLength": 1,
                "pattern": r"\S",
                "not": {"pattern": r"[\r\n]"},
            },
            "nested": {
                "type": "array",
                "items": {"type": "string", "maxLength": 5},
            },
        },
        "required": ["answer"],
    }

    provider = _provider_schema(schema)

    for key in ("maxLength", "pattern", "not"):
        assert key not in provider["properties"]["answer"]
    assert "maxLength" not in provider["properties"]["nested"]["items"]
    assert provider["properties"]["answer"]["minLength"] == 1
    assert schema["properties"]["answer"]["maxLength"] == 3
    assert schema["properties"]["answer"]["pattern"] == r"\S"


def test_ollama_local_validation_still_enforces_full_schema():
    schema = {
        "type": "object",
        "properties": {"answer": {"type": "string", "maxLength": 3}},
        "required": ["answer"],
    }

    def transport(url, payload, timeout):
        assert "maxLength" not in payload["format"]["properties"]["answer"]
        return {"message": {"content": json.dumps({"answer": "too long"})}}

    client = OllamaLLMClient(transport=transport, max_attempts=1)
    with pytest.raises(LLMResponseFormatError, match="too long"):
        client.generate(_request(schema=schema))
