"""Local Ollama structured-output adapter for the planning agents.

Uses only the standard library HTTP client. The request passes the caller's JSON
Schema as Ollama's ``format`` value, so the local model decodes against the
contract instead of producing unconstrained JSON. The schema is also included in
the prompt for readability, and the response is validated locally with Draft
2020-12 before it reaches the agents.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Mapping

import jsonschema

from ..agents.scene_planning.errors import LLMProviderError, LLMResponseFormatError
from ..agents.scene_planning.llm import LLMRequest, LLMResponse, parse_json_object
from ..core.exceptions import ConfigurationError
from ..core.logging import get_logger

logger = get_logger(__name__)

PROVIDER_ID = "ollama"
DEFAULT_MODEL = "qwen2.5:3b"

# Ollama 0.32.1 rejects the whole grammar for three JSON Schema constructs used
# by the internal contracts: ``maxLength``, unanchored/regex ``pattern`` values,
# and ``not`` clauses. They are guard rails rather than structural fields. The
# complete schema is still enforced locally after generation, so only the
# provider-facing grammar copy is reduced.
_UNSUPPORTED_GRAMMAR_KEYS = frozenset({"maxLength", "not", "pattern"})


def _provider_schema(value: Any) -> Any:
    """Return the subset of a JSON Schema that Ollama's grammar accepts."""
    if isinstance(value, Mapping):
        return {
            key: _provider_schema(item)
            for key, item in value.items()
            if key not in _UNSUPPORTED_GRAMMAR_KEYS
        }
    if isinstance(value, list):
        return [_provider_schema(item) for item in value]
    return value


@dataclass(frozen=True, slots=True)
class _Failure:
    retryable: bool
    category: str
    status_code: int | None
    message: str


def _transport_post(url: str, payload: Mapping[str, Any], timeout: float) -> dict[str, Any]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:1000]
        raise LLMProviderError(
            f"Ollama request failed with HTTP {exc.code}: {body}",
            details=(
                f"provider={PROVIDER_ID}",
                f"status_code={exc.code}",
                f"error_category={'rate_limit' if exc.code == 429 else 'invalid_request'}",
            ),
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise LLMProviderError(
            f"Ollama is unreachable: {type(exc).__name__}",
            details=(f"provider={PROVIDER_ID}", "error_category=connection"),
        ) from exc
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise LLMResponseFormatError("Ollama returned non-JSON response") from exc
    if not isinstance(value, dict):
        raise LLMResponseFormatError("Ollama returned a non-object response")
    return value


class OllamaLLMClient:
    """Structured-output client for a local Ollama chat model."""

    provider = PROVIDER_ID

    def __init__(
        self,
        *,
        model: str = DEFAULT_MODEL,
        base_url: str = "http://127.0.0.1:11434",
        max_attempts: int = 2,
        timeout_seconds: float = 120.0,
        max_output_tokens: int = 4096,
        temperature: float = 0.2,
        transport: Callable[[str, Mapping[str, Any], float], dict[str, Any]] | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not model.strip():
            raise ConfigurationError("llm.ollama_model must not be empty")
        if not base_url.startswith(("http://", "https://")):
            raise ConfigurationError("llm.ollama_base_url must be an HTTP(S) URL")
        if max_attempts < 1 or timeout_seconds <= 0 or max_output_tokens < 1:
            raise ConfigurationError("Ollama client settings must be positive")
        self.model = model.strip()
        self.base_url = base_url.rstrip("/")
        self.max_attempts = min(max_attempts, 3)
        self.timeout_seconds = timeout_seconds
        self.max_output_tokens = max_output_tokens
        self.temperature = temperature
        self._transport = transport or _transport_post
        self._sleep = sleep
        self.usage_history: list[dict[str, Any]] = []

    def __repr__(self) -> str:
        return f"{type(self).__name__}(provider={self.provider!r}, model={self.model!r})"

    def check_ready(self) -> None:
        # Connectivity is checked by the first bounded request; no separate
        # health request is needed and this avoids extra model work.
        return None

    def generate(self, request: LLMRequest) -> LLMResponse:
        if not isinstance(request, LLMRequest):
            raise TypeError("request must be an LLMRequest")
        schema_text = json.dumps(request.response_schema, ensure_ascii=False, separators=(",", ":"))
        base_user_prompt = (
            request.user_prompt
            + "\n\nReturn only one JSON object matching this JSON Schema. "
            "Do not use Markdown fences.\n"
            + schema_text
        )
        feedback = ""
        max_tokens = min(
            self.max_output_tokens,
            request.max_output_tokens or self.max_output_tokens,
        )
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": base_user_prompt + feedback},
            ],
            "stream": False,
            # Ollama 0.5+ accepts a JSON Schema here and constrains decoding to
            # it. Generic ``"json"`` only guarantees parseable JSON and is not
            # enough for required cross-referenced fields such as key_point_ids.
            "format": _provider_schema(request.response_schema),
            "options": {
                "temperature": self.temperature,
                "num_predict": max_tokens,
                "num_ctx": 8192,
            },
        }
        started = time.monotonic()
        last_error: LLMProviderError | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                response = self._transport(
                    f"{self.base_url}/api/chat",
                    payload,
                    self.timeout_seconds,
                )
                content = str(
                    (response.get("message") or {}).get("content") or ""
                )
                parsed = parse_json_object(content)
                if request.validate_response_schema:
                    validator = jsonschema.Draft202012Validator(
                        request.response_schema
                    )
                    error = jsonschema.exceptions.best_match(
                        validator.iter_errors(parsed)
                    )
                    if error is not None:
                        raise LLMResponseFormatError(
                            "Ollama response does not match the requested JSON "
                            f"Schema at {list(error.absolute_path)}: {error.message}",
                            raw_output=content,
                        )
                usage = {
                    "prompt_tokens": response.get("prompt_eval_count"),
                    "completion_tokens": response.get("eval_count"),
                    "total_tokens": (
                        int(response.get("prompt_eval_count") or 0)
                        + int(response.get("eval_count") or 0)
                    ),
                }
                self.usage_history.append(
                    {
                        "agent": request.metadata.get("agent", "unknown"),
                        "model": response.get("model") or self.model,
                        "schema": request.response_schema_name,
                        "usage": usage,
                        "duration_ms": int((time.monotonic() - started) * 1000),
                    }
                )
                return LLMResponse(
                    content=content,
                    model=str(response.get("model") or self.model),
                    provider=self.provider,
                    usage=usage,
                )
            except LLMResponseFormatError as exc:
                if attempt >= self.max_attempts:
                    raise
                feedback = (
                    "\n\nThe previous response failed schema validation: "
                    + str(exc)
                    + ". Return a complete corrected JSON object."
                )
                logger.warning(
                    "Ollama structured response failed; retrying",
                    extra={"provider": self.provider, "attempt": attempt},
                )
                self._sleep(0.2)
            except LLMProviderError as exc:
                last_error = exc
                if attempt >= self.max_attempts:
                    raise
                logger.warning(
                    "Ollama request failed; retrying",
                    extra={"provider": self.provider, "attempt": attempt},
                )
                self._sleep(0.2)
        assert last_error is not None
        raise last_error


__all__ = ["DEFAULT_MODEL", "OllamaLLMClient", "PROVIDER_ID"]
