"""Token-budget preflight for document-aware planner requests.

The provider metadata for the configured model reports a 1,000,000-token
context window and a 384,000-token output limit. This project deliberately
keeps a much smaller configured output limit and reserves additional prompt
space for system instructions, JSON overhead, and other planner context.

The provider limit is configurable through Settings so a provider change does
not silently overrun the context window.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil

# Conservative character/token ratio for mixed technical prose. It intentionally
# overestimates token usage rather than risking an oversized request.
CHARS_PER_TOKEN = 3.0

DEFAULT_CONTEXT_WINDOW_TOKENS = 1_000_000
DEFAULT_RESERVED_OUTPUT_TOKENS = 16_384
DEFAULT_SAFETY_TOKENS = 16_000
DEFAULT_PROMPT_OVERHEAD_TOKENS = 20_000


def estimate_tokens(text: str) -> int:
    """Estimate tokens without provider-specific tokenizer dependencies."""
    if not text:
        return 0
    return max(1, ceil(len(text) / CHARS_PER_TOKEN))


@dataclass(frozen=True, slots=True)
class PromptBudget:
    """A conservative budget for one structured LLM request."""

    context_window_tokens: int = DEFAULT_CONTEXT_WINDOW_TOKENS
    reserved_output_tokens: int = DEFAULT_RESERVED_OUTPUT_TOKENS
    safety_tokens: int = DEFAULT_SAFETY_TOKENS
    prompt_overhead_tokens: int = DEFAULT_PROMPT_OVERHEAD_TOKENS

    def __post_init__(self) -> None:
        if self.context_window_tokens < 1:
            raise ValueError("context_window_tokens must be positive")
        if self.reserved_output_tokens < 0:
            raise ValueError("reserved_output_tokens must not be negative")
        if self.safety_tokens < 0:
            raise ValueError("safety_tokens must not be negative")
        if self.prompt_overhead_tokens < 0:
            raise ValueError("prompt_overhead_tokens must not be negative")

    @classmethod
    def from_settings(cls, settings) -> "PromptBudget":
        return cls(
            context_window_tokens=int(
                getattr(settings, "opencode_go_context_window_tokens", DEFAULT_CONTEXT_WINDOW_TOKENS)
            ),
            reserved_output_tokens=int(
                getattr(settings, "opencode_go_max_output_tokens", DEFAULT_RESERVED_OUTPUT_TOKENS)
            ),
        )

    @property
    def max_prompt_tokens(self) -> int:
        return max(
            1,
            self.context_window_tokens
            - self.reserved_output_tokens
            - self.safety_tokens,
        )

    @property
    def max_document_tokens(self) -> int:
        """Budget available to document/analysis payload before prompt scaffolding."""
        return max(1, self.max_prompt_tokens - self.prompt_overhead_tokens)

    def content_fits(self, content: str, *, extra_tokens: int = 0) -> bool:
        return estimate_tokens(content) + extra_tokens <= self.max_document_tokens

    def request_fits(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_text: str = "",
    ) -> bool:
        used = (
            estimate_tokens(system_prompt)
            + estimate_tokens(user_prompt)
            + estimate_tokens(schema_text)
        )
        return used + self.reserved_output_tokens + self.safety_tokens <= (
            self.context_window_tokens
        )


__all__ = [
    "CHARS_PER_TOKEN",
    "DEFAULT_CONTEXT_WINDOW_TOKENS",
    "DEFAULT_PROMPT_OVERHEAD_TOKENS",
    "DEFAULT_RESERVED_OUTPUT_TOKENS",
    "DEFAULT_SAFETY_TOKENS",
    "PromptBudget",
    "estimate_tokens",
]
