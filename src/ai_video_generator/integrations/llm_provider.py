"""Provider-agnostic LLM boundary and implemented LLM adapters.

Responsibility: define the stable interface consumed by planning agents and expose
the configured production adapter without leaking SDK details into agent code.
Workflow: agents construct ``LLMRequest`` values; the configured adapter
(``GeminiLLMClient`` or ``GroqLLMClient``) sends them with structured output and
returns ``LLMResponse`` objects.
Inputs: prompts, JSON Schema, temperature, and provider configuration.
Outputs: validated JSON text plus provider/model metadata or typed errors.
Interacts with: ``agents.scene_planning.llm``, the provider adapters, core
settings/exceptions, and the optional ``google-genai``/``groq`` SDKs.

Both adapters satisfy ``LLMClient``. Selection happens in
``provider_factory.build_llm_client``; agents must not change.
"""

from ai_video_generator.agents.scene_planning.llm import (
    LLMClient,
    LLMRequest,
    LLMResponse,
)
from ai_video_generator.integrations.gemini_llm_client import (
    DEFAULT_MODEL as GEMINI_DEFAULT_MODEL,
    PROVIDER_ID as GEMINI_PROVIDER_ID,
    GeminiLLMClient,
    describe_request as describe_gemini_request,
)
from ai_video_generator.integrations.groq_llm_client import (
    DEFAULT_MODEL as GROQ_DEFAULT_MODEL,
    PROVIDER_ID as GROQ_PROVIDER_ID,
    GroqLLMClient,
    describe_request as describe_groq_request,
)
from ai_video_generator.integrations.opencode_go_llm_client import (
    DEFAULT_BASE_URL as OPENCODE_GO_DEFAULT_BASE_URL,
    DEFAULT_MODEL as OPENCODE_GO_DEFAULT_MODEL,
    PROVIDER_ID as OPENCODE_GO_PROVIDER_ID,
    OpenCodeGoLLMClient,
    describe_request as describe_opencode_go_request,
)

__all__ = [
    "GEMINI_DEFAULT_MODEL",
    "GEMINI_PROVIDER_ID",
    "GROQ_DEFAULT_MODEL",
    "GROQ_PROVIDER_ID",
    "OPENCODE_GO_DEFAULT_BASE_URL",
    "OPENCODE_GO_DEFAULT_MODEL",
    "OPENCODE_GO_PROVIDER_ID",
    "GeminiLLMClient",
    "GroqLLMClient",
    "LLMClient",
    "LLMRequest",
    "LLMResponse",
    "OpenCodeGoLLMClient",
    "describe_gemini_request",
    "describe_groq_request",
    "describe_opencode_go_request",
]
