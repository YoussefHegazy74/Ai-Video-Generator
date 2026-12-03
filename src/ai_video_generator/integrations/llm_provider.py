"""OpenCode Go provider adapter implementing the scene-planning LLM boundary.

The adapter uses the official application endpoint:
``https://opencode.ai/inference/go/openai/v1``.

Text requests send a stable ``x-opencode-session`` header. Embedding requests
do not. Credentials are never logged or included in error messages.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

import httpx

from ..agents.scene_planning.errors import LLMProviderError
from ..agents.scene_planning.llm import LLMRequest, LLMResponse
from ..core.settings import Settings
from .retry import RetryPolicy, parse_retry_after

LOGGER = logging.getLogger(__name__)


class UsageLimitError(LLMProviderError):
    """Raised when the configured Go usage guard would be exceeded."""


@dataclass(slots=True)
class ProviderUsage:
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    allowance: float = 0.0
    embedding_tokens: int = 0
    embedding_allowance: float = 0.0
    records: list[dict[str, Any]] = field(default_factory=list)

    def add_chat(self, usage: dict[str, Any], *, model: str, agent: str) -> None:
        self.calls += 1
        self.prompt_tokens += int(usage.get("prompt_tokens") or 0)
        self.completion_tokens += int(usage.get("completion_tokens") or 0)
        allowance = float((usage.get("opencode") or {}).get("allowance") or 0.0)
        self.allowance += allowance
        self.records.append(
            {
                "kind": "chat",
                "model": model,
                "agent": agent,
                "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                "completion_tokens": int(usage.get("completion_tokens") or 0),
                "allowance": allowance,
            }
        )

    def add_embedding(self, usage: dict[str, Any]) -> None:
        self.embedding_tokens += int(usage.get("prompt_tokens") or 0)
        allowance = float((usage.get("opencode") or {}).get("allowance") or 0.0)
        self.embedding_allowance += allowance
        self.records.append(
            {
                "kind": "embedding",
                "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                "allowance": allowance,
            }
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "calls": self.calls,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "allowance": round(self.allowance, 8),
            "embedding_tokens": self.embedding_tokens,
            "embedding_allowance": round(self.embedding_allowance, 8),
            "total_allowance": round(self.allowance + self.embedding_allowance, 8),
            "records": list(self.records),
        }


class OpenCodeGoClient:
    """HTTP client for the OpenCode Go OpenAI-compatible API."""

    def __init__(
        self,
        settings: Settings,
        *,
        session_id: str | None = None,
        max_output_tokens: int | None = None,
        read_timeout_seconds: float | None = None,
        connect_timeout_seconds: float | None = None,
        retry_policy: RetryPolicy | None = None,
        sleep: Callable[[float], None] = time.sleep,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._settings = settings
        self._max_output_tokens = (
            max_output_tokens
            if max_output_tokens is not None
            else settings.opencode_go_max_output_tokens
        )
        self.session_id = session_id or (
            f"{settings.opencode_go_session_prefix}_{uuid.uuid4().hex}"
        )
        self.usage = ProviderUsage()
        read_timeout = float(
            read_timeout_seconds
            if read_timeout_seconds is not None
            else settings.opencode_go_timeout_seconds
        )
        connect_timeout = float(
            connect_timeout_seconds
            if connect_timeout_seconds is not None
            else settings.opencode_go_connect_timeout_seconds
        )
        self._retry_policy = retry_policy or RetryPolicy.from_settings(settings)
        self._sleep = sleep
        self._http = http_client or httpx.Client(
            timeout=httpx.Timeout(
                connect=max(0.001, connect_timeout),
                read=max(0.001, read_timeout),
                write=min(max(1.0, read_timeout), 60.0),
                pool=min(max(1.0, read_timeout), 30.0),
            ),
            follow_redirects=False,
        )

    def __repr__(self) -> str:
        return (
            f"OpenCodeGoClient(model={self._settings.opencode_go_model!r}, "
            f"session_id={self.session_id!r})"
        )

    @property
    def model(self) -> str:
        return self._settings.opencode_go_model

    @property
    def embedding_model(self) -> str:
        return self._settings.opencode_go_embedding_model

    def _headers(self, *, include_session: bool) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self._settings.opencode_go_api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": self._settings.opencode_go_user_agent,
        }
        if include_session:
            headers["x-opencode-session"] = self.session_id
        return headers

    def _chat_url(self) -> str:
        return f"{self._settings.opencode_go_base_url}/chat/completions"

    def _embeddings_url(self) -> str:
        return f"{self._settings.opencode_go_base_url}/embeddings"

    def _usage_url(self) -> str:
        base = self._settings.opencode_go_base_url
        suffix = "/openai/v1"
        if base.endswith(suffix):
            base = base[: -len(suffix)]
        return f"{base}/v1/usage"

    def _sanitize(self, text: str) -> str:
        key = self._settings.opencode_go_api_key
        if key and key in text:
            text = text.replace(key, "[REDACTED]")
        return text

    def _raise_for_status(self, response: httpx.Response, *, context: str) -> None:
        if response.status_code == 200:
            return
        body = self._sanitize(response.text[:1_500])
        if response.status_code == 400:
            raise LLMProviderError(
                f"{context} rejected by OpenCode Go: HTTP 400: {body}"
            )
        if response.status_code == 401:
            raise LLMProviderError(
                f"{context} failed: HTTP 401. Check OPENCODE_GO_API_KEY."
            )
        if response.status_code == 403:
            raise LLMProviderError(
                f"{context} failed: HTTP 403. The Go subscription or workspace "
                f"entitlement may not cover this request: {body}"
            )
        raise LLMProviderError(
            f"{context} failed: HTTP {response.status_code}: {body}"
        )

    def _log_retry(
        self,
        *,
        agent: str,
        scene_id: str,
        lesson_id: str,
        attempt: int,
        category: str,
        delay: float,
    ) -> None:
        # Never include headers, request bodies, or credentials here.
        LOGGER.warning(
            "LLM retry agent=%s scene=%s lesson=%s attempt=%d/%d "
            "category=%s delay=%.2fs",
            agent or "llm",
            scene_id or "-",
            lesson_id or "-",
            attempt,
            self._retry_policy.max_attempts,
            category,
            delay,
        )

    def _request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str],
        json_body: dict[str, Any] | None = None,
        context: str,
        agent: str = "llm",
        scene_id: str = "",
        lesson_id: str = "",
    ) -> httpx.Response:
        max_attempts = self._retry_policy.max_attempts
        for attempt in range(1, max_attempts + 1):
            try:
                response = self._http.request(
                    method, url, headers=headers, json=json_body
                )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                category = type(exc).__name__
                if attempt >= max_attempts:
                    raise LLMProviderError(
                        f"{context} failed after {attempt} attempts: {category}"
                    ) from exc
                delay = self._retry_policy.delay_seconds(attempt - 1)
                self._log_retry(
                    agent=agent,
                    scene_id=scene_id,
                    lesson_id=lesson_id,
                    attempt=attempt,
                    category=category,
                    delay=delay,
                )
                self._sleep(delay)
                continue

            if response.status_code == 429:
                if attempt >= max_attempts:
                    raise LLMProviderError(
                        f"{context} rate-limited by OpenCode Go (HTTP 429). "
                        "Try again later."
                    )
                retry_after = parse_retry_after(
                    response.headers.get("retry-after")
                )
                delay = self._retry_policy.delay_seconds(
                    attempt - 1, retry_after=retry_after
                )
                self._log_retry(
                    agent=agent,
                    scene_id=scene_id,
                    lesson_id=lesson_id,
                    attempt=attempt,
                    category="http_429",
                    delay=delay,
                )
                self._sleep(delay)
                continue

            if 500 <= response.status_code < 600 and attempt < max_attempts:
                retry_after = parse_retry_after(
                    response.headers.get("retry-after")
                )
                delay = self._retry_policy.delay_seconds(
                    attempt - 1, retry_after=retry_after
                )
                self._log_retry(
                    agent=agent,
                    scene_id=scene_id,
                    lesson_id=lesson_id,
                    attempt=attempt,
                    category=f"http_{response.status_code}",
                    delay=delay,
                )
                self._sleep(delay)
                continue

            # Non-retryable 4xx (including 401/403/400), final 5xx, and success.
            self._raise_for_status(response, context=context)
            return response
        raise LLMProviderError(f"{context} failed after {max_attempts} attempts.")

    def generate(self, request: LLMRequest) -> LLMResponse:
        """Generate one JSON response through OpenCode Go."""
        schema_text = json.dumps(
            request.response_schema,
            ensure_ascii=False,
            separators=(",", ":"),
        )
        system_prompt = (
            f"{request.system_prompt}\n\n"
            "Return exactly one JSON object matching the following JSON Schema. "
            "Do not include Markdown fences, commentary, or text outside the "
            "JSON object.\n"
            f"{schema_text}"
        )
        agent = str(request.metadata.get("agent", "llm"))
        scene_id = str(request.metadata.get("scene_id", "") or "")
        lesson_id = str(request.metadata.get("lesson_id", "") or "")
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
            "temperature": request.temperature,
            "max_tokens": self._max_output_tokens,
            "reasoning_effort": "low",
            "response_format": {"type": "json_object"},
        }

        response = self._request(
            "POST",
            self._chat_url(),
            headers=self._headers(include_session=True),
            json_body=body,
            context=f"chat completion for {agent}",
            agent=agent,
            scene_id=scene_id,
            lesson_id=lesson_id,
        )
        payload = response.json()
        choices = payload.get("choices") or []
        content = ""
        if choices:
            content = (choices[0].get("message") or {}).get("content") or ""
        usage = payload.get("usage") or {}
        self.usage.add_chat(usage, model=self.model, agent=agent)
        finish_reason = choices[0].get("finish_reason") if choices else None

        if finish_reason == "length":
            if self._max_output_tokens < 32_768:
                # The model can spend part of its completion budget on reasoning
                # tokens. Retry once with a larger budget before surfacing a
                # provider error.
                self._max_output_tokens = 32_768
                return self.generate(request)
            raise LLMProviderError(
                f"OpenCode Go output was truncated for {agent} even at "
                f"{self._max_output_tokens} completion tokens."
            )

        if not content.strip():
            reasoning = int(
                (usage.get("completion_tokens_details") or {}).get(
                    "reasoning_tokens", 0
                )
                or 0
            )
            if reasoning and self._max_output_tokens < 16_384:
                self._max_output_tokens = 16_384
                return self.generate(request)
            raise LLMProviderError(
                f"OpenCode Go returned empty content for {agent} "
                f"(reasoning tokens: {reasoning})."
            )

        return LLMResponse(
            content=content,
            model=payload.get("model") or self.model,
            provider="opencode-go",
        )

    def embed(self, texts: Sequence[str], *, batch_size: int = 64) -> list[list[float]]:
        """Create embeddings through OpenCode Go. No session header is sent."""
        if not texts:
            return []
        vectors: list[list[float]] = []
        for start in range(0, len(texts), batch_size):
            batch = list(texts[start : start + batch_size])
            body = {
                "model": self.embedding_model,
                "input": batch,
                "encoding_format": "float",
            }
            response = self._request(
                "POST",
                self._embeddings_url(),
                headers=self._headers(include_session=False),
                json_body=body,
                context="embedding request",
                agent="embeddings",
            )
            payload = response.json()
            items = sorted(
                payload.get("data") or [], key=lambda item: item.get("index", 0)
            )
            batch_vectors = [item.get("embedding") for item in items]
            if len(batch_vectors) != len(batch) or any(
                not isinstance(vector, list) for vector in batch_vectors
            ):
                raise LLMProviderError(
                    "OpenCode Go returned an invalid embedding response."
                )
            vectors.extend(batch_vectors)
            self.usage.add_embedding(payload.get("usage") or {})
        return vectors

    def get_usage(self) -> dict[str, Any]:
        response = self._request(
            "GET",
            self._usage_url(),
            headers=self._headers(include_session=False),
            context="usage request",
            agent="usage",
        )
        return response.json().get("usage") or {}

    def check_usage_limits(self) -> dict[str, Any]:
        """Fail before inference if the configured usage guard would be crossed."""
        usage = self.get_usage()
        weekly = usage.get("weekly") or {}
        monthly = usage.get("monthly") or {}
        rolling = usage.get("rolling") or {}
        if rolling.get("status") == "rate-limited":
            raise UsageLimitError(
                "OpenCode Go 5-hour rolling limit is exhausted. "
                "Wait for the reset before running the pipeline."
            )
        weekly_percent = int(weekly.get("percent") or 0)
        monthly_percent = int(monthly.get("percent") or 0)
        if weekly_percent >= self._settings.opencode_go_max_weekly_percent:
            raise UsageLimitError(
                f"OpenCode Go weekly usage is {weekly_percent}% and the configured "
                f"guard is {self._settings.opencode_go_max_weekly_percent}%."
            )
        if monthly_percent >= self._settings.opencode_go_max_monthly_percent:
            raise UsageLimitError(
                f"OpenCode Go monthly usage is {monthly_percent}% and the configured "
                f"guard is {self._settings.opencode_go_max_monthly_percent}%."
            )
        return usage

    def usage_summary(self) -> dict[str, Any]:
        return self.usage.to_dict()

    def close(self) -> None:
        self._http.close()


__all__ = ["OpenCodeGoClient", "ProviderUsage", "UsageLimitError"]
