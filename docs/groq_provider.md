# Groq LLM Provider

**Status:** implemented and live-verified for structured planning calls on
`openai/gpt-oss-120b`. Gemini remains available as an alternative provider.
**Implementation:** `src/ai_video_generator/integrations/groq_llm_client.py`
**Interface:** unchanged `LLMClient.generate(LLMRequest) -> LLMResponse`

## Why Groq and why this model

Groq is the default planning provider for current live tests because it is
fast, offers an OpenAI-compatible Chat Completions API, and exposes JSON Schema
structured outputs on production models.

**Selected model:** `openai/gpt-oss-120b`

- Production model on Groq, not a preview model.
- Explicitly supports Groq Structured Outputs in both best-effort and strict
  modes.
- 131k input context and up to 65k output tokens, sufficient for the large
  whiteboard-plan responses.
- Strong general reasoning/JSON adherence for planning and structured output.
- No fine-tuning or preview access is required.

`openai/gpt-oss-20b` is a valid fallback if cost or latency matters, but 120B was
selected for planning quality.

## Structured-output mode

The adapter uses **best-effort JSON Schema mode** (`strict: false`).

Groq's strict mode (`strict: true`) requires every object property to be
required and every object to set `additionalProperties: false`. The project's
existing contracts intentionally contain optional fields and must not be
rewritten to satisfy a provider. Best-effort mode accepts the schema; every
response is then validated locally:

1. the adapter parses exactly one JSON object and validates it with
   `jsonschema` Draft 2020-12 against the provider-facing schema;
2. the agents run their full contract and semantic validators.

Invalid JSON, missing fields, wrong types, unsupported values, and semantic
violations fail with typed errors. They are never repaired into a fake success.

## Configuration

`.env` (Git-ignored):

```dotenv
GROQ_API_KEY=...
AIVG_LLM_PROVIDER=groq
AIVG_LLM_GROQ_MODEL=openai/gpt-oss-120b
```

`config/settings.yaml`:

```yaml
llm:
  provider: groq
  groq_model: openai/gpt-oss-120b
  model: gemini-3.8-flash   # only used when provider is gemini
  temperature: 0.2
  max_attempts: 3
  timeout_seconds: 120
  max_output_tokens: 8192
```

Environment overrides:

| Variable | Purpose |
| --- | --- |
| `GROQ_API_KEY` | Groq credential, read from the environment only |
| `AIVG_LLM_PROVIDER` | `groq` or `gemini` |
| `AIVG_LLM_GROQ_MODEL` | Groq model ID |
| `AIVG_LLM_MODEL` | Gemini model ID |
| `AIVG_LLM_TEMPERATURE` | Sampling temperature for providers that honor it |
| `AIVG_LLM_MAX_ATTEMPTS` | Bounded retry budget |
| `AIVG_LLM_TIMEOUT_SECONDS` | Per-request timeout |
| `AIVG_LLM_MAX_OUTPUT_TOKENS` | Output/completion budget |

## Switching between Groq and Gemini

No agent code changes are required.

Groq (default):

```bash
export AIVG_LLM_PROVIDER=groq
export GROQ_API_KEY=...
python scripts/llm_smoke_test.py --show-request --json
```

Gemini:

```bash
export AIVG_LLM_PROVIDER=gemini
export GEMINI_API_KEY=...
python scripts/llm_smoke_test.py --show-request --json
```

The smoke test uses the provider factory. `--provider` and `--model` can
override the configured provider/model for a single request.

## Retry and error policy

Retryable with bounded exponential backoff and jitter:

- timeouts and connection failures;
- HTTP 408, 409, 425, 429;
- HTTP 5xx.

Never retried:

- HTTP 401/403 authentication/permission failures;
- HTTP 400/422 invalid request or schema;
- HTTP 404 unknown model or missing access;
- malformed/empty responses and schema mismatches;
- missing credentials or missing SDK.

Diagnostics include provider, model, status code, safe provider message,
`error_category`, reason, invalid field when reported, request parameter names,
and schema size. API keys and prompt/document content are never included.

## Tests

- `python -m pytest -q`: **478 passed** (21 Groq adapter/agent tests plus
  provider-selection and renderer regressions).
- Groq unit tests mock the SDK at the network boundary; no paid or network call
  is made by the suite.
- `compileall`, the 113-module import walk, and `git diff --check` pass.

## Live verification record

Executed from this checkout with a valid `GROQ_API_KEY` stored only in the
Git-ignored `.env`:

```text
LLM smoke test:
  provider=groq
  model=openai/gpt-oss-120b
  schema=LLMSmokeResult
  status=ok
  latency≈889 ms

Script Agent:
  scene=fractions-intro
  segments=2
  estimated_duration=11.0s
  key_points=3
  cited_source_ids=[src-frac-1]

Whiteboard Director:
  scene=fractions-intro
  drawing_actions=5
  handwriting_cues=2
  highlight_cues=2
```

Both agent responses passed the original strict contracts and semantic
validators. No API key is committed.

A later one-scene end-to-end run with a 15 s target completed all live planning
and media stages and produced a validated MP4. A multi-scene and shorter-target
run exposed the duration-estimation/TTS mismatch documented in
[`live_pipeline_run_report.md`](live_pipeline_run_report.md).

## Limitations

- live verification covers the smoke request and one Script/Whiteboard planning
  pair, not a full live lesson-to-video run;
- best-effort structured output can still produce a contract mismatch, which is
  rejected locally; it is not retried automatically;
- reasoning tokens count toward `max_completion_tokens`, so large plans may need
  `AIVG_LLM_MAX_OUTPUT_TOKENS` increased;
- no token/cost accounting or per-job budget yet;
- the Groq SDK is optional (`pip install -e ".[groq]"`); offline artifact mode
  does not need it.
