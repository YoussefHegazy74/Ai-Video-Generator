"""Bounded retry policy for OpenCode Go transport failures.

The policy is shared by the HTTP client. Agent-level retries are intentionally
limited to retryable agent output errors in the orchestrator; provider transport
errors do not get a second full agent retry after this policy is exhausted.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Callable


MAX_RETRY_AFTER_SECONDS = 60.0


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    max_attempts: int = 3
    base_delay_seconds: float = 1.5
    max_delay_seconds: float = 30.0
    jitter_ratio: float = 0.25
    random_source: Callable[[], float] = field(
        default=random.random, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        if self.base_delay_seconds < 0 or self.max_delay_seconds < 0:
            raise ValueError("retry delays must not be negative")
        if not 0 <= self.jitter_ratio <= 1:
            raise ValueError("jitter_ratio must be between 0 and 1")

    def delay_seconds(
        self,
        retry_index: int,
        *,
        retry_after: float | None = None,
        random_value: float | None = None,
    ) -> float:
        """Return a bounded exponential delay with jitter.

        ``retry_index`` is zero-based: 0 is the delay before the second
        attempt. Retry-After is honored up to the hard safety cap.
        """
        exponent = max(0, retry_index)
        base = min(
            self.max_delay_seconds,
            self.base_delay_seconds * (2.0**exponent),
        )
        sample = self.random_source() if random_value is None else random_value
        delay = min(
            self.max_delay_seconds,
            base + (base * self.jitter_ratio * sample),
        )
        if retry_after is not None and retry_after > 0:
            delay = max(delay, retry_after)
        return round(min(delay, MAX_RETRY_AFTER_SECONDS), 3)

    @classmethod
    def from_settings(cls, settings) -> "RetryPolicy":
        return cls(
            max_attempts=max(1, int(settings.opencode_go_max_retries) + 1),
            base_delay_seconds=max(0.0, settings.opencode_go_retry_base_seconds),
            max_delay_seconds=max(0.0, settings.opencode_go_retry_max_seconds),
            jitter_ratio=max(0.0, min(1.0, settings.opencode_go_retry_jitter)),
        )


def parse_retry_after(value: str | None) -> float | None:
    """Parse Retry-After seconds or an HTTP date. Never waits indefinitely."""
    if not value:
        return None
    text = value.strip()
    try:
        seconds = float(text)
        return max(0.0, min(seconds, MAX_RETRY_AFTER_SECONDS))
    except ValueError:
        pass
    try:
        retry_at = parsedate_to_datetime(text)
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=timezone.utc)
        seconds = (retry_at - datetime.now(timezone.utc)).total_seconds()
        return max(0.0, min(seconds, MAX_RETRY_AFTER_SECONDS))
    except (TypeError, ValueError, OverflowError):
        return None


__all__ = ["MAX_RETRY_AFTER_SECONDS", "RetryPolicy", "parse_retry_after"]
