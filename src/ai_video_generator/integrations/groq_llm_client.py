"""Groq structured-output adapter for the planning agents.

Responsibility: implement the provider-agnostic ``LLMClient`` protocol with
Groq's OpenAI-compatible Chat Completions API, keeping SDK usage, credentials,
retries, and error mapping out of agent logic.
Workflow: constructed from ``core.settings.LLMSettings`` by
``integrations.provider_factory`` and injected into the Script, Whiteboard
Director, and Example & Visual agents.
Inputs: an ``LLMRequest`` with system/user prompts and a JSON Schema, plus
configuration for model, temperature, timeout, output budget, and retry policy.
Outputs: an ``LLMResponse`` containing a JSON object validated against the
request schema.
Interacts with: ``agents.scene_planning.llm``, typed planning errors, core
settings/exceptions/logging, and the optional ``groq`` SDK.

Provider facts:

- Authentication uses ``GROQ_API_KEY`` only; the key is never logged or included
  in errors.
- ``openai/gpt-oss-120b`` supports Groq Structured Outputs with JSON Schema.
  Best-effort mode (``strict: false``) is used because this project's strict
  contracts contain optional fields; rewriting them to satisfy strict mode would
  weaken or change the contracts. Local Draft 2020-12 validation and agent
  semantic validation remain authoritative.
- Retries are bounded and only apply to timeouts, connection failures, rate
  limits, and transient 5xx/409/408 statuses. Authentication, invalid-request,
  unknown-model, and malformed-response errors are never retried.
- Tests inject a fake SDK client, so no network call is required by the suite.
"""

from __future__ import annotations

import json
import os
import random
import re
import time
from dataclasses import dataclass
from typing import Any, Callable, Mapping

import jsonschema
from pydantic import SecretStr

from ..agents.scene_planning.errors import LLMProviderError, LLMResponseFormatError
from ..agents.scene_planning.llm import LLMRequest, LLMResponse, parse_json_object
from ..core.exceptions import ConfigurationError
from ..core.logging import get_logger

logger = get_logger(__name__)

PROVIDER_ID = "groq"
DEFAULT_MODEL = "openai/gpt-oss-120b"

# Groq Structured Outputs supports a JSON Schema subset: primitives, objects,
# arrays, enums, and anyOf. The full internal schemas contain patterns,
# conditionals, and additionalProperties that the local validators enforce.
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


def _sanitize_schema(value: Any) -> Any:
    """Return the Groq-compatible subset of a JSON Schema value."""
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
    """Normalize a schema name to Groq's 64-character identifier format."""
    normalized = re.sub(r"[^A-Za-z0-9_-]", "_", name).strip("_")
    return (normalized or "structured_response")[:64]


@dataclass(frozen=True, slots=True)
class _Failure:
    retryable: bool
    category: str
    status_code: int | None
    message: str
    provider_message: str | None = None
    reason: str | None = None
    field: str | None = None


def _safe_provider_text(value: Any, *, api_key: str | None) -> str:
    text = str(value or "")
    if api_key:
        text = text.replace(api_key, "<redacted>")
    return " ".join(text.split())[:500]


def _extract_body_facts(body: Any) -> tuple[str | None, str | None, str | None]:
    """Extract safe message/code/param fields from a Groq error body."""
    message: str | None = None
    reason: str | None = None
    field: str | None = None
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
            if field is None:
                raw_field = candidate.get("param")
                if isinstance(raw_field, str) and raw_field.strip():
                    field = raw_field
    return message, reason, field


def _failure_for(exc: BaseException, *, api_key: str | None) -> _Failure:
    raw_status = getattr(exc, "status_code", None)
    status_code = raw_status if isinstance(raw_status, int) else None
    body_message, reason, field = _extract_body_facts(
        getattr(exc, "body", None)
    )
    provider_message = _safe_provider_text(
        body_message or getattr(exc, "message", None) or exc,
        api_key=api_key,
    )
    error_type = type(exc).__name__
    lowered_type = error_type.lower()

    def message_for(category: str) -> str:
        if category == "authentication":
            text = (
                "Groq authentication failed. Verify GROQ_API_KEY is valid, "
                "active, and permitted to use the configured model."
            )
        elif category == "model_not_found":
            text = (
                "Groq could not find or grant access to the configured model. "
                "Check llm.groq_model and the project's model permissions."
            )
        elif category == "invalid_request":
            text = (
                "Groq rejected the request (HTTP "
                f"{status_code or '400'}/invalid_request). The response "
                "schema, messages, or generation parameters may be unsupported. "
                "No automatic retry was attempted."
            )
        elif category == "rate_limit":
            text = "Groq rate limit or quota exceeded."
        elif category == "quota_exhausted":
            text = (
                "Groq daily quota is exhausted. Wait for the provider quota to "
                "reset or upgrade the plan; no automatic retry was attempted."
            )
        elif category == "timeout":
            text = "Groq request timed out."
        elif category == "connection":
            text = "The connection to Groq failed."
        elif category == "malformed_generation":
            text = (
                "Groq failed to generate JSON matching the requested schema. "
                "This is a retryable model-output failure; local validation "
                "still applies."
            )
        elif category == "malformed_response":
            text = "Groq returned a response the SDK could not validate."
        elif category == "provider_unavailable":
            text = "Groq is temporarily unavailable."
        else:
            text = f"Groq request failed ({error_type})."
        if provider_message:
            text += f" Provider message: {provider_message}"
        if reason:
            text += f" Reason: {reason}."
        if field:
            text += f" Invalid field: {field}."
        return text

    if status_code in _AUTH_STATUS_CODES:
        category, retryable = "authentication", False
    elif status_code in _MODEL_STATUS_CODES:
        category, retryable = "model_not_found", False
    elif status_code in _INVALID_REQUEST_STATUS_CODES:
        lowered = f"{provider_message} {reason or ''}".lower()
        if "json_validate_failed" in lowered or "failed to generate json" in lowered:
            category, retryable = "malformed_generation", True
        else:
            category, retryable = "invalid_request", False
    elif status_code == 429:
        lowered = f"{provider_message} {reason or ''}".lower()
        if (
            "per day" in lowered
            or "tpd" in lowered
            or "daily quota" in lowered
            or "requests per day" in lowered
        ):
            category, retryable = "quota_exhausted", False
        elif "tokens per minute" in lowered or "tpm" in lowered:
            # A TPM rejection is a capacity signal, not a malformed request.
            # Stop the run instead of burning the remaining window on retries.
            category, retryable = "rate_limit_tpm", False
        else:
            category, retryable = "rate_limit", True
    elif status_code in _RETRYABLE_STATUS_CODES or (
        status_code is not None and status_code >= 500
    ):
        category, retryable = "provider_unavailable", True
    elif "timeout" in lowered_type:
        category, retryable = "timeout", True
    elif "connection" in lowered_type:
        category, retryable = "connection", True
    elif "responsevalidation" in lowered_type:
        category, retryable = "malformed_response", False
    else:
        category, retryable = "unknown", False

    return _Failure(
        retryable=retryable,
        category=category,
        status_code=status_code,
        message=message_for(category),
        provider_message=provider_message or None,
        reason=reason,
        field=field,
    )


def _extract_text(response: Any) -> str:
    try:
        choices = response.choices
    except Exception as exc:
        raise LLMResponseFormatError(
            "Groq returned a response without choices"
        ) from exc
    if not choices:
        raise LLMResponseFormatError("Groq returned no completion choices")
    choice = choices[0]
    message = getattr(choice, "message", None)
    content = getattr(message, "content", None)
    if isinstance(content, list):
        content = "".join(
            part.get("text", "")
            for part in content
            if isinstance(part, Mapping)
        )
    if not isinstance(content, str) or not content.strip():
        finish_reason = getattr(choice, "finish_reason", None)
        refusal = getattr(message, "refusal", None)
        detail = f" finish_reason={finish_reason}" if finish_reason else ""
        if refusal:
            detail += f" refusal={_safe_provider_text(refusal, api_key=None)}"
        raise LLMResponseFormatError(
            "Groq returned no usable text; the response may have been refused "
            "or truncated" + detail
        )
    return content


def _schema_path(parts: Any) -> str:
    path = "$"
    for part in parts:
        if isinstance(part, int):
            path += f"[{part}]"
        else:
            path += f".{part}"
    return path


def describe_request(request: LLMRequest, *, model: str) -> dict[str, Any]:
    """Return safe Groq request diagnostics without prompts, keys, or schemas."""
    if not isinstance(request, LLMRequest):
        raise TypeError("request must be an LLMRequest")
    schema = _sanitize_schema(dict(request.response_schema))
    return {
        "provider": PROVIDER_ID,
        "model": model,
        "response_schema_name": request.response_schema_name,
        "request_parameters": [
            "messages",
            "response_format",
            "temperature",
            "max_completion_tokens",
        ],
        "structured_output_mode": "json_schema_best_effort",
        "schema_properties": len(schema.get("properties", {})),
        "schema_chars": len(json.dumps(schema, separators=(",", ":"))),
        "system_prompt_chars": len(request.system_prompt),
        "user_prompt_chars": len(request.user_prompt),
    }


def _usage_dict(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if isinstance(value, Mapping):
        return {str(key): item for key, item in value.items()}
    result: dict[str, Any] = {}
    for name in ("prompt_tokens", "completion_tokens", "total_tokens"):
        item = getattr(value, name, None)
        if item is not None:
            result[name] = item
    return result or None


class GroqLLMClient:
    """Structured-output ``LLMClient`` backed by Groq Chat Completions.

    ``client`` and ``client_factory`` exist for deterministic tests and alternate
    SDK transports. Production callers pass only ``api_key`` and configuration;
    the SDK client is created lazily on first use.
    """

    provider = PROVIDER_ID

    def __init__(
        self,
        *,
        api_key: str | None,
        model: str = DEFAULT_MODEL,
        max_attempts: int = 3,
        timeout_seconds: float = 120.0,
        max_output_tokens: int = 8192,
        backoff_base_seconds: float = 1.0,
        backoff_max_seconds: float = 8.0,
        backoff_jitter_seconds: float = 0.25,
        client: Any | None = None,
        client_factory: Callable[[str, float], Any] | None = None,
        sleep: Callable[[float], None] = time.sleep,
        random_source: random.Random | None = None,
        tpm_budget: int = 0,
        tpm_window_seconds: float = 60.0,
    ) -> None:
        if not isinstance(model, str) or not model.strip():
            raise ConfigurationError("llm.groq_model must be a non-empty string")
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
        if client is None and client_factory is None and not api_key:
            raise ConfigurationError(
                "GROQ_API_KEY is not configured. Set it in the environment or "
                "local .env file to use the Groq planning adapter.",
                details={"variable": "GROQ_API_KEY"},
            )

        self.model = model.strip()
        self.max_attempts = max_attempts
        self.timeout_seconds = timeout_seconds
        self.max_output_tokens = max_output_tokens
        self.backoff_base_seconds = backoff_base_seconds
        self.backoff_max_seconds = backoff_max_seconds
        self.backoff_jitter_seconds = backoff_jitter_seconds
        self._api_key = SecretStr(api_key) if api_key else None
        self._client = client
        self._client_factory = client_factory
        self._sleep = sleep
        self._random = random_source or random.Random()
        self._tpm_budget = max(0, int(tpm_budget))
        self._tpm_window_seconds = max(1.0, float(tpm_window_seconds))
        self._tpm_requests: list[tuple[float, int]] = []
        self.usage_history: list[dict[str, Any]] = []

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(provider={self.provider!r}, "
            f"model={self.model!r}, max_attempts={self.max_attempts})"
        )

    def check_ready(self) -> None:
        """Construct the SDK client if needed without making a model call."""
        self._ensure_client()

    def describe_request(self, request: LLMRequest) -> dict[str, Any]:
        """Return safe, non-sensitive diagnostics for the effective request."""
        return describe_request(request, model=self.model)

    def _ensure_client(self) -> Any:
        if self._client is not None:
            return self._client
        if self._api_key is None:
            raise ConfigurationError(
                "GROQ_API_KEY is not configured for the Groq planning adapter",
                details={"variable": "GROQ_API_KEY"},
            )
        api_key = self._api_key.get_secret_value()
        if self._client_factory is not None:
            self._client = self._client_factory(api_key, self.timeout_seconds)
            return self._client
        try:
            from groq import Groq
        except ImportError as exc:
            raise ConfigurationError(
                "groq is not installed. Install the optional 'groq' extra to "
                "use the Groq planning adapter.",
                details={"package": "groq"},
                cause=exc,
            ) from exc
        self._client = Groq(
            api_key=api_key,
            timeout=self.timeout_seconds,
            max_retries=0,
        )
        return self._client

    def _throttle_for_tpm(self, estimated_tokens: int) -> None:
        """Wait for sliding-window capacity without bypassing provider limits."""
        if self._tpm_budget <= 0:
            return
        while True:
            now = time.monotonic()
            self._tpm_requests = [
                (stamp, tokens)
                for stamp, tokens in self._tpm_requests
                if now - stamp < self._tpm_window_seconds
            ]
            used = sum(tokens for _, tokens in self._tpm_requests)
            if used + estimated_tokens <= self._tpm_budget or not self._tpm_requests:
                self._tpm_requests.append((now, estimated_tokens))
                return
            wait_until = (
                min(stamp for stamp, _ in self._tpm_requests)
                + self._tpm_window_seconds
                + 0.25
            )
            delay = max(0.05, wait_until - now)
            logger.info(
                "Waiting for Groq TPM capacity",
                extra={
                    "provider": self.provider,
                    "estimated_tokens": estimated_tokens,
                    "window_used_tokens": used,
                    "wait_seconds": round(delay, 3),
                },
            )
            self._sleep(delay)

    def generate(self, request: LLMRequest) -> LLMResponse:
        """Generate one JSON object and validate it against the request schema."""
        if not isinstance(request, LLMRequest):
            raise TypeError("request must be an LLMRequest")

        client = self._ensure_client()
        schema = _sanitize_schema(dict(request.response_schema))
        try:
            jsonschema.Draft202012Validator.check_schema(schema)
        except jsonschema.SchemaError as exc:
            raise ConfigurationError(
                "The request response schema is not valid JSON Schema after "
                "Groq compatibility filtering",
                details={"schema": request.response_schema_name},
                cause=exc,
            ) from exc

        response_format = (
            {
                "type": "json_schema",
                "json_schema": {
                    "name": _response_format_name(request.response_schema_name),
                    "strict": False,
                    "schema": schema,
                },
            }
            if request.validate_response_schema
            else {"type": "json_object"}
        )
        parameters: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
            "response_format": response_format,
            "temperature": request.temperature,
            "max_completion_tokens": (
                min(self.max_output_tokens, request.max_output_tokens)
                if request.max_output_tokens is not None
                else self.max_output_tokens
            ),
        }
        if "gpt-oss" in self.model.casefold():
            effort = os.environ.get("AIVG_GROQ_REASONING_EFFORT", "low").strip()
            if effort and effort.casefold() != "default":
                parameters["reasoning_effort"] = effort
        request_parameters = tuple(
            sorted(key for key in parameters if key != "messages")
        )
        schema_summary = (
            f"properties={len(schema.get('properties', {}))},"
            f"chars={len(json.dumps(schema, separators=(',', ':')))}"
        )
        agent = request.metadata.get("agent", "unknown")
        started = time.monotonic()
        selected_budget = (
            min(self.max_output_tokens, request.max_output_tokens)
            if request.max_output_tokens is not None
            else self.max_output_tokens
        )
        estimated_tokens = (
            (len(request.system_prompt) + len(request.user_prompt) + 3) // 4
            + selected_budget
        )
        for attempt in range(1, self.max_attempts + 1):
            self._throttle_for_tpm(estimated_tokens)
            try:
                response = client.chat.completions.create(**parameters)
                text = _extract_text(response)
                try:
                    payload = parse_json_object(text)
                except LLMResponseFormatError as exc:
                    raise LLMResponseFormatError(
                        str(exc), raw_output=text
                    ) from exc
                if request.validate_response_schema:
                    self._validate_payload(
                        payload,
                        schema,
                        request.response_schema_name,
                        raw_output=text,
                    )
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
                    },
                )
                usage = _usage_dict(getattr(response, "usage", None))
                self.usage_history.append(
                    {
                        "agent": agent,
                        "model": str(getattr(response, "model", None) or self.model),
                        "schema": request.response_schema_name,
                        "usage": usage,
                    }
                )
                return LLMResponse(
                    content=text,
                    model=str(getattr(response, "model", None) or self.model),
                    provider=self.provider,
                    usage=usage,
                )
            except LLMResponseFormatError:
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
                        "retry_in_seconds": round(delay, 3),
                    },
                )
                self._sleep(delay)
            except ConfigurationError:
                raise
            except Exception as exc:
                failure = _failure_for(
                    exc,
                    api_key=(
                        self._api_key.get_secret_value()
                        if self._api_key is not None
                        else None
                    ),
                )
                if not failure.retryable or attempt >= self.max_attempts:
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
                            "provider_field": failure.field,
                            "request_parameters": ",".join(request_parameters),
                            "schema": request.response_schema_name,
                            "schema_summary": schema_summary,
                        },
                    )
                    raise LLMProviderError(
                        failure.message,
                        details=(
                            f"provider={self.provider}",
                            f"model={self.model}",
                            f"attempts={attempt}",
                            f"error_type={type(exc).__name__}",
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
                                if failure.field is None
                                else (f"provider_field={failure.field}",)
                            ),
                            *(
                                ()
                                if failure.provider_message is None
                                else (
                                    "provider_message="
                                    + failure.provider_message,
                                )
                            ),
                            f"request_parameters={','.join(request_parameters)}",
                            f"schema={request.response_schema_name}",
                            f"schema_summary={schema_summary}",
                        ),
                    ) from exc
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
                        "status_code": failure.status_code,
                        "retry_in_seconds": round(delay, 3),
                    },
                )
                self._sleep(delay)

        raise LLMProviderError(  # pragma: no cover - loop always returns/raises
            "Groq request exhausted its retry budget",
            details=(f"provider={self.provider}", f"model={self.model}"),
        )

    def _validate_payload(
        self,
        payload: Mapping[str, Any],
        schema: Mapping[str, Any],
        schema_name: str,
        *,
        raw_output: str | None = None,
    ) -> None:
        validator = jsonschema.Draft202012Validator(schema)
        error = jsonschema.exceptions.best_match(validator.iter_errors(payload))
        if error is not None:
            raise LLMResponseFormatError(
                "Groq response does not match the requested JSON Schema "
                f"'{schema_name}' at {_schema_path(error.absolute_path)}: "
                f"{error.message}",
                raw_output=raw_output,
            )

    def _backoff_delay(self, attempt: int) -> float:
        exponential = self.backoff_base_seconds * (2 ** (attempt - 1))
        capped = min(exponential, self.backoff_max_seconds)
        jitter = (
            self._random.uniform(0, self.backoff_jitter_seconds)
            if self.backoff_jitter_seconds > 0
            else 0.0
        )
        return capped + jitter


__all__ = [
    "DEFAULT_MODEL",
    "GroqLLMClient",
    "PROVIDER_ID",
    "describe_request",
]
