"""OpenCode Go structured-output adapter for the planning agents.

Responsibility: implement the provider-agnostic ``LLMClient`` protocol against
OpenCode Go's OpenAI-compatible Chat Completions endpoint.
Workflow: constructed by ``integrations.provider_factory`` from
``core.settings.LLMSettings`` and injected into the Script and Whiteboard
Director agents.
Inputs: an ``LLMRequest`` with system/user prompts and a JSON Schema, plus
configuration for model, base URL, timeout, output budget, retry policy, and an
optional per-job cost ceiling.
Outputs: an ``LLMResponse`` containing a JSON object validated against the
request schema, with provider usage/cost metadata when supplied.
Interacts with: ``agents.scene_planning.llm``, typed planning errors, core
settings/logging, and the ``httpx`` HTTP client.

Provider facts:

- Endpoint: ``https://opencode.ai/inference/go/v1`` (OpenAI Chat Completions).
- Authentication: ``Authorization: Bearer $OPENCODE_API_KEY`` only. The key is
  never logged, serialized, or included in error text.
- DeepSeek V4.1 Flash accepts ``response_format`` with a JSON Schema. The
  provider receives a compatibility-filtered schema while local validation uses
  the original, stricter request schema.
- Recorded usage includes ``cost`` and ``opencode.list_cost`` / allowance
  fields when present.
- Retries are bounded and apply to timeouts, connection failures, rate limits,
  transient 5xx/408/409 statuses, and malformed or schema-invalid output.
  Authentication, billing/quota exhaustion, invalid requests, and unknown
  models are never retried.
"""

from __future__ import annotations

import json
import random
import re
import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Mapping

import httpx
import jsonschema
from pydantic import SecretStr

from ..agents.scene_planning.errors import LLMProviderError, LLMResponseFormatError
from ..agents.scene_planning.llm import LLMRequest, LLMResponse, parse_json_object
from ..core.exceptions import ConfigurationError
from ..core.logging import get_logger

logger = get_logger(__name__)

PROVIDER_ID = "opencode_go"
DEFAULT_MODEL = "deepseek-v4.1-flash"
DEFAULT_BASE_URL = "https://opencode.ai/inference/go/v1"
USER_AGENT = "ai-video-generator/0.1"

# DeepSeek structured output supports the same conservative JSON Schema subset
# used by OpenAI-compatible providers. Local validation keeps the full schema.
_ALLOWED_SCHEMA_KEYS = frozenset(
    {
        "anyOf",
        "description",
        "enum",
        "format",
        "items",
        "maxItems",
        "maximum",
        "minItems",
        "minimum",
        "properties",
        "required",
        "type",
    }
)

_RETRYABLE_STATUS_CODES = frozenset({408, 409, 425, 429, 500, 502, 503, 504})
_AUTH_STATUS_CODES = frozenset({401, 403})
_INVALID_REQUEST_STATUS_CODES = frozenset({400, 422})
_MODEL_STATUS_CODES = frozenset({404})
_QUOTA_PATTERN = re.compile(
    r"quota|usage limit|monthly limit|allowance|insufficient|no credit|"
    r"out of credit|billing|payment required|top up|exhausted|credit balance",
    re.IGNORECASE,
)


def _sanitize_schema(value: Any) -> Any:
    """Return the provider-compatible subset of a JSON Schema value."""
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, item in value.items():
            if key not in _ALLOWED_SCHEMA_KEYS:
                continue
            if key == "properties" and isinstance(item, Mapping):
                result[key] = {
                    name: _sanitize_schema(subschema)
                    for name, subschema in item.items()
                }
            elif key in {"items", "anyOf"}:
                if isinstance(item, list):
                    result[key] = [_sanitize_schema(entry) for entry in item]
                else:
                    result[key] = _sanitize_schema(item)
            else:
                result[key] = item
        return result
    if isinstance(value, list):
        return [_sanitize_schema(item) for item in value]
    return value


def _response_format_name(name: str) -> str:
    """Normalize a schema name to the provider's identifier format."""
    normalized = re.sub(r"[^A-Za-z0-9_-]", "_", name).strip("_")
    return (normalized or "structured_response")[:64]


def _schema_path(parts: Any) -> str:
    path = "$"
    for part in parts:
        if isinstance(part, int):
            path += f"[{part}]"
        else:
            path += f".{part}"
    return path


def _safe_provider_text(value: Any, *, api_key: str | None) -> str:
    text = str(value or "")
    if api_key:
        text = text.replace(api_key, "<redacted>")
    return " ".join(text.split())[:500]


@dataclass(frozen=True, slots=True)
class _Failure:
    retryable: bool
    category: str
    status_code: int | None
    message: str
    provider_message: str | None = None
    reason: str | None = None


def _error_facts(body: Any) -> tuple[str | None, str | None]:
    message: str | None = None
    reason: str | None = None
    if isinstance(body, Mapping):
        error = body.get("error")
        candidates = [error, body] if isinstance(error, Mapping) else [body]
        for candidate in candidates:
            if message is None:
                raw_message = candidate.get("message")
                if isinstance(raw_message, str) and raw_message.strip():
                    message = raw_message
            if reason is None:
                for key in ("code", "type"):
                    raw_reason = candidate.get(key)
                    if isinstance(raw_reason, str) and raw_reason.strip():
                        reason = raw_reason
                        break
    return message, reason


def _failure_for(
    *,
    status_code: int | None,
    body: Any,
    api_key: str | None,
    transport_error: BaseException | None = None,
) -> _Failure:
    body_message, reason = _error_facts(body)
    provider_message = _safe_provider_text(
        body_message or (transport_error if transport_error else ""),
        api_key=api_key,
    )
    haystack = f"{body_message or ''} {reason or ''}"

    if transport_error is not None:
        if isinstance(transport_error, httpx.TimeoutException):
            return _Failure(
                True, "timeout", status_code, "OpenCode Go request timed out."
            )
        return _Failure(
            True,
            "connection",
            status_code,
            "Could not connect to OpenCode Go.",
        )

    if status_code == 402 or (status_code == 429 and _QUOTA_PATTERN.search(haystack)):
        return _Failure(
            False,
            "quota_exhausted",
            status_code,
            "OpenCode Go reported exhausted quota, allowance, or credit. "
            "Generation stopped; no extra paid usage was enabled.",
            provider_message or None,
            reason,
        )
    if status_code in _AUTH_STATUS_CODES:
        return _Failure(
            False,
            "authentication",
            status_code,
            "OpenCode Go authentication failed. Verify OPENCODE_API_KEY is valid "
            "and has access to OpenCode Go.",
            provider_message or None,
            reason,
        )
    if status_code in _MODEL_STATUS_CODES:
        return _Failure(
            False,
            "model_not_found",
            status_code,
            "OpenCode Go could not find or grant access to the configured model. "
            "Check llm.opencode_model.",
            provider_message or None,
            reason,
        )
    if status_code in _INVALID_REQUEST_STATUS_CODES:
        return _Failure(
            False,
            "invalid_request",
            status_code,
            "OpenCode Go rejected the request as invalid.",
            provider_message or None,
            reason,
        )
    if status_code is not None and status_code >= 500:
        return _Failure(
            True,
            "provider_unavailable",
            status_code,
            "OpenCode Go is temporarily unavailable.",
            provider_message or None,
            reason,
        )
    if status_code == 429:
        return _Failure(
            True,
            "rate_limit",
            status_code,
            "OpenCode Go rate limit reached.",
            provider_message or None,
            reason,
        )
    return _Failure(
        False,
        "unknown",
        status_code,
        "OpenCode Go request failed.",
        provider_message or None,
        reason,
    )


def _extract_text(response: Mapping[str, Any]) -> str:
    choices = response.get("choices")
    if not isinstance(choices, list) or not choices:
        raise LLMResponseFormatError("OpenCode Go returned no completion choices")
    choice = choices[0]
    message = choice.get("message") if isinstance(choice, Mapping) else None
    content = message.get("content") if isinstance(message, Mapping) else None
    if isinstance(content, list):
        content = "".join(
            part.get("text", "")
            for part in content
            if isinstance(part, Mapping)
        )
    if not isinstance(content, str) or not content.strip():
        finish_reason = choice.get("finish_reason") if isinstance(choice, Mapping) else None
        detail = f" finish_reason={finish_reason}" if finish_reason else ""
        raise LLMResponseFormatError(
            "OpenCode Go returned no usable text; the response may have been "
            "refused or truncated" + detail
        )
    return content


def _usage_dict(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, Mapping):
        return None
    return {str(key): item for key, item in value.items()}


def _list_cost(usage: Mapping[str, Any] | None) -> float:
    if not usage:
        return 0.0
    opencode = usage.get("opencode")
    if isinstance(opencode, Mapping):
        for key in ("list_cost", "cost"):
            raw = opencode.get(key)
            if isinstance(raw, (int, float)):
                return float(raw)
    raw = usage.get("cost")
    return float(raw) if isinstance(raw, (int, float)) else 0.0


def describe_request(request: LLMRequest, *, model: str, base_url: str) -> dict[str, Any]:
    """Return safe OpenCode Go request diagnostics without prompts or keys."""
    if not isinstance(request, LLMRequest):
        raise TypeError("request must be an LLMRequest")
    schema = _sanitize_schema(dict(request.response_schema))
    return {
        "provider": PROVIDER_ID,
        "model": model,
        "base_url": base_url,
        "response_schema_name": request.response_schema_name,
        "request_parameters": [
            "messages",
            "response_format",
            "temperature",
            "max_tokens",
        ],
        "structured_output_mode": "json_schema_best_effort",
        "schema_properties": len(schema.get("properties", {})),
        "schema_chars": len(json.dumps(schema, separators=(",", ":"))),
        "system_prompt_chars": len(request.system_prompt),
        "user_prompt_chars": len(request.user_prompt),
    }


class OpenCodeGoLLMClient:
    """Structured-output ``LLMClient`` backed by OpenCode Go.

    ``client`` exists for deterministic tests. Production callers pass only the
    API key and configuration; the HTTP client is created lazily on first use.
    """

    provider = PROVIDER_ID

    def __init__(
        self,
        *,
        api_key: str | None,
        model: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_BASE_URL,
        max_attempts: int = 3,
        timeout_seconds: float = 120.0,
        max_output_tokens: int = 8192,
        backoff_base_seconds: float = 1.0,
        backoff_max_seconds: float = 8.0,
        backoff_jitter_seconds: float = 0.25,
        max_job_cost_usd: float = 2.0,
        reasoning: str = "disabled",
        client: httpx.Client | None = None,
        client_factory: Callable[[str, float], httpx.Client] | None = None,
        sleep: Callable[[float], None] = time.sleep,
        random_source: random.Random | None = None,
        session_id: str | None = None,
    ) -> None:
        if not isinstance(model, str) or not model.strip():
            raise ConfigurationError(
                "llm.opencode_model must be a non-empty string"
            )
        if not isinstance(base_url, str) or not base_url.strip():
            raise ConfigurationError(
                "llm.opencode_base_url must be a non-empty string"
            )
        if max_attempts < 1:
            raise ConfigurationError("llm.max_attempts must be at least 1")
        if timeout_seconds <= 0:
            raise ConfigurationError("llm.timeout_seconds must be positive")
        if max_output_tokens < 1:
            raise ConfigurationError("llm.max_output_tokens must be positive")
        if min(
            backoff_base_seconds,
            backoff_max_seconds,
            backoff_jitter_seconds,
        ) < 0:
            raise ConfigurationError("LLM backoff values must be non-negative")
        if backoff_max_seconds < backoff_base_seconds:
            raise ConfigurationError(
                "llm.backoff_max_seconds must be >= llm.backoff_base_seconds"
            )
        if max_job_cost_usd < 0:
            raise ConfigurationError("llm.max_job_cost_usd must be non-negative")
        if reasoning not in {"disabled", "low", "high", "max"}:
            raise ConfigurationError(
                "llm.opencode_reasoning must be disabled, low, high, or max"
            )
        if client is None and client_factory is None and not api_key:
            raise ConfigurationError(
                "OPENCODE_API_KEY is not configured. Set it in the environment "
                "or local .env file to use the OpenCode Go planning adapter.",
                details={"variable": "OPENCODE_API_KEY"},
            )

        self.model = model.strip()
        self.base_url = base_url.strip().rstrip("/")
        self.max_attempts = max_attempts
        self.timeout_seconds = timeout_seconds
        self.max_output_tokens = max_output_tokens
        self.backoff_base_seconds = backoff_base_seconds
        self.backoff_max_seconds = backoff_max_seconds
        self.backoff_jitter_seconds = backoff_jitter_seconds
        self.max_job_cost_usd = max_job_cost_usd
        self.reasoning = reasoning
        self._api_key = SecretStr(api_key) if api_key else None
        self._client = client
        self._client_factory = client_factory
        self._sleep = sleep
        self._random = random_source or random.Random()
        self.session_id = session_id or uuid.uuid4().hex
        self.usage_history: list[dict[str, Any]] = []
        self.list_cost_usd = 0.0

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(provider={self.provider!r}, "
            f"model={self.model!r}, max_attempts={self.max_attempts})"
        )

    def check_ready(self) -> None:
        """Construct the HTTP client if needed without making a model call."""
        self._ensure_client()

    def describe_request(self, request: LLMRequest) -> dict[str, Any]:
        return describe_request(
            request, model=self.model, base_url=self.base_url
        )

    def _ensure_client(self) -> httpx.Client:
        if self._client is not None:
            return self._client
        if self._api_key is None:
            raise ConfigurationError(
                "OPENCODE_API_KEY is not configured for the OpenCode Go "
                "planning adapter",
                details={"variable": "OPENCODE_API_KEY"},
            )
        api_key = self._api_key.get_secret_value()
        if self._client_factory is not None:
            self._client = self._client_factory(api_key, self.timeout_seconds)
            return self._client
        self._client = httpx.Client(
            timeout=httpx.Timeout(self.timeout_seconds),
            follow_redirects=False,
        )
        return self._client

    def _headers(self, api_key: str) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
            "x-opencode-session": self.session_id,
        }

    def _backoff_delay(self, attempt: int) -> float:
        exponential = self.backoff_base_seconds * (2 ** (attempt - 1))
        capped = min(exponential, self.backoff_max_seconds)
        jitter = (
            self._random.uniform(0, self.backoff_jitter_seconds)
            if self.backoff_jitter_seconds > 0
            else 0.0
        )
        return capped + jitter

    def _raise_failure(
        self,
        failure: _Failure,
        *,
        attempt: int,
        agent: str,
        schema_name: str,
        error_type: str,
    ) -> None:
        logger.error(
            "LLM request failed",
            extra={
                "provider": self.provider,
                "model": self.model,
                "agent": agent,
                "attempt": attempt,
                "max_attempts": self.max_attempts,
                "retryable": failure.retryable,
                "error_category": failure.category,
                "status_code": failure.status_code,
                "provider_reason": failure.reason,
                "schema": schema_name,
            },
        )
        raise LLMProviderError(
            failure.message,
            details=(
                f"provider={self.provider}",
                f"model={self.model}",
                f"attempts={attempt}",
                f"error_type={error_type}",
                f"error_category={failure.category}",
                *(
                    ()
                    if failure.status_code is None
                    else (f"status_code={failure.status_code}",)
                ),
                *(
                    ()
                    if failure.reason is None
                    else (f"provider_reason={failure.reason}",)
                ),
                *(
                    ()
                    if failure.provider_message is None
                    else ("provider_message=" + failure.provider_message,)
                ),
                f"schema={schema_name}",
            ),
        )

    def generate(self, request: LLMRequest) -> LLMResponse:
        """Generate one JSON object and validate it against the request schema."""
        if not isinstance(request, LLMRequest):
            raise TypeError("request must be an LLMRequest")
        if (
            self.max_job_cost_usd > 0
            and self.list_cost_usd >= self.max_job_cost_usd
        ):
            raise LLMProviderError(
                "OpenCode Go per-job cost limit reached; no further requests "
                "were sent.",
                details=(
                    f"provider={self.provider}",
                    f"model={self.model}",
                    "error_category=budget_exhausted",
                    f"list_cost_usd={self.list_cost_usd:.6f}",
                    f"max_job_cost_usd={self.max_job_cost_usd:.6f}",
                ),
            )

        client = self._ensure_client()
        if self._api_key is None:
            raise ConfigurationError(
                "OPENCODE_API_KEY is not configured for the OpenCode Go "
                "planning adapter",
                details={"variable": "OPENCODE_API_KEY"},
            )
        api_key = self._api_key.get_secret_value()

        provider_schema = _sanitize_schema(dict(request.response_schema))
        try:
            jsonschema.Draft202012Validator.check_schema(request.response_schema)
        except jsonschema.SchemaError as exc:
            raise ConfigurationError(
                "The request response schema is not valid JSON Schema",
                details={"schema": request.response_schema_name},
                cause=exc,
            ) from exc

        response_format = (
            {
                "type": "json_schema",
                "json_schema": {
                    "name": _response_format_name(request.response_schema_name),
                    "strict": False,
                    "schema": provider_schema,
                },
            }
            if request.validate_response_schema
            else {"type": "json_object"}
        )
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
            "response_format": response_format,
            "temperature": request.temperature,
            "max_tokens": (
                min(self.max_output_tokens, request.max_output_tokens)
                if request.max_output_tokens is not None
                else self.max_output_tokens
            ),
        }
        if self.reasoning == "disabled":
            # DeepSeek counts hidden reasoning against max_tokens. Disabling it
            # keeps the full budget available for the requested JSON object.
            payload["thinking"] = {"type": "disabled"}
        else:
            payload["reasoning_effort"] = self.reasoning
        agent = request.metadata.get("agent", "unknown")
        url = f"{self.base_url}/chat/completions"
        started = time.monotonic()

        for attempt in range(1, self.max_attempts + 1):
            body: Any = None
            status_code: int | None = None
            try:
                response = client.post(
                    url, json=payload, headers=self._headers(api_key)
                )
                status_code = response.status_code
                try:
                    body = response.json()
                except ValueError:
                    body = None
                if status_code >= 400:
                    failure = _failure_for(
                        status_code=status_code,
                        body=body,
                        api_key=api_key,
                    )
                    if not failure.retryable or attempt >= self.max_attempts:
                        self._raise_failure(
                            failure,
                            attempt=attempt,
                            agent=agent,
                            schema_name=request.response_schema_name,
                            error_type="HTTPStatusError",
                        )
                    delay = self._backoff_delay(attempt)
                    logger.warning(
                        "LLM request failed; retrying",
                        extra={
                            "provider": self.provider,
                            "model": self.model,
                            "agent": agent,
                            "attempt": attempt,
                            "max_attempts": self.max_attempts,
                            "error_category": failure.category,
                            "status_code": status_code,
                            "retry_in_seconds": round(delay, 3),
                        },
                    )
                    self._sleep(delay)
                    continue

                if not isinstance(body, Mapping):
                    raise LLMResponseFormatError(
                        "OpenCode Go returned a non-JSON response body"
                    )
                text = _extract_text(body)
                choices = body.get("choices") or []
                finish_reason = (
                    choices[0].get("finish_reason")
                    if choices and isinstance(choices[0], Mapping)
                    else None
                )
                if finish_reason == "length":
                    raise LLMResponseFormatError(
                        "OpenCode Go stopped at the output token limit; the "
                        "JSON response is incomplete",
                        raw_output=text,
                    )
                try:
                    parsed = parse_json_object(text)
                except LLMResponseFormatError as exc:
                    raise LLMResponseFormatError(
                        str(exc), raw_output=text
                    ) from exc
                if request.validate_response_schema:
                    validator = jsonschema.Draft202012Validator(
                        request.response_schema
                    )
                    error = jsonschema.exceptions.best_match(
                        validator.iter_errors(parsed)
                    )
                    if error is not None:
                        raise LLMResponseFormatError(
                            "OpenCode Go response does not match the requested "
                            f"JSON Schema '{request.response_schema_name}' at "
                            f"{_schema_path(error.absolute_path)}: "
                            f"{error.message}",
                            raw_output=text,
                        )

                usage = _usage_dict(body.get("usage"))
                cost = _list_cost(usage)
                self.list_cost_usd += cost
                elapsed_ms = int((time.monotonic() - started) * 1000)
                logger.info(
                    "LLM structured response received",
                    extra={
                        "provider": self.provider,
                        "model": self.model,
                        "agent": agent,
                        "attempt": attempt,
                        "duration_ms": elapsed_ms,
                        "schema": request.response_schema_name,
                        "structured_output_mode": "json_schema_best_effort",
                        "finish_reason": finish_reason,
                        "list_cost_usd": round(cost, 6),
                        "cumulative_list_cost_usd": round(
                            self.list_cost_usd, 6
                        ),
                    },
                )
                if (
                    self.max_job_cost_usd > 0
                    and self.list_cost_usd > self.max_job_cost_usd
                ):
                    logger.warning(
                        "OpenCode Go per-job cost limit exceeded",
                        extra={
                            "provider": self.provider,
                            "model": self.model,
                            "list_cost_usd": round(self.list_cost_usd, 6),
                            "max_job_cost_usd": self.max_job_cost_usd,
                        },
                    )
                self.usage_history.append(
                    {
                        "agent": agent,
                        "model": str(body.get("model") or self.model),
                        "schema": request.response_schema_name,
                        "finish_reason": finish_reason,
                        "usage": usage,
                    }
                )
                return LLMResponse(
                    content=text,
                    model=str(body.get("model") or self.model),
                    provider=self.provider,
                    usage=usage,
                )
            except LLMResponseFormatError as exc:
                if attempt >= self.max_attempts:
                    logger.error(
                        "LLM structured response failed",
                        extra={
                            "provider": self.provider,
                            "model": self.model,
                            "agent": agent,
                            "attempt": attempt,
                            "max_attempts": self.max_attempts,
                            "error_category": "malformed_output",
                            "error_detail": str(exc)[:300],
                        },
                    )
                    raise
                delay = self._backoff_delay(attempt)
                logger.warning(
                    "LLM structured response failed; retrying",
                    extra={
                        "provider": self.provider,
                        "model": self.model,
                        "agent": agent,
                        "attempt": attempt,
                        "max_attempts": self.max_attempts,
                        "error_category": "malformed_output",
                        "error_detail": str(exc)[:300],
                        "retry_in_seconds": round(delay, 3),
                    },
                )
                self._sleep(delay)
            except ConfigurationError:
                raise
            except httpx.HTTPError as exc:
                failure = _failure_for(
                    status_code=status_code,
                    body=body,
                    api_key=api_key,
                    transport_error=exc,
                )
                if not failure.retryable or attempt >= self.max_attempts:
                    self._raise_failure(
                        failure,
                        attempt=attempt,
                        agent=agent,
                        schema_name=request.response_schema_name,
                        error_type=type(exc).__name__,
                    )
                delay = self._backoff_delay(attempt)
                logger.warning(
                    "LLM request failed; retrying",
                    extra={
                        "provider": self.provider,
                        "model": self.model,
                        "agent": agent,
                        "attempt": attempt,
                        "max_attempts": self.max_attempts,
                        "error_category": failure.category,
                        "retry_in_seconds": round(delay, 3),
                    },
                )
                self._sleep(delay)

        raise LLMProviderError(  # pragma: no cover - loop always returns/raises
            "OpenCode Go request exhausted its retry budget",
            details=(f"provider={self.provider}", f"model={self.model}"),
        )


__all__ = [
    "DEFAULT_BASE_URL",
    "DEFAULT_MODEL",
    "OpenCodeGoLLMClient",
    "PROVIDER_ID",
    "describe_request",
]
