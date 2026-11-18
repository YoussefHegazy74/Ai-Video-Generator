# Gemini + Ollama Provider Verification Report

**Date:** 2026-11-19  
**Branch:** `integration/full-team-integration`  
**Base HEAD:** `0c4179c`  
**New implementation:** Ollama LLM adapter behind the existing `LLMClient` boundary

No push, merge, reset, rebase, clean, or history rewrite was performed. No
credentials, `.env` contents, API keys, MP4s, frames, caches, or provider logs
were committed.

## 1. Executive summary

- **Gemini:** configured model is `gemini-3.8-flash`, but no Gemini API key is
  configured. Free-tier availability cannot be confirmed without a credential.
  No Gemini live request was made.
- **Ollama/Qwen:** `qwen2.5:3b` is installed and reachable at
  `http://127.0.0.1:11434`.
- A new minimal Ollama adapter is selectable through the existing settings and
  `LLMClient` abstraction.
- Qwen passed a structured-output smoke test and produced a validated lesson
  plan, but failed the Script Agent contract by omitting required
  `key_point_ids`; bounded retry feedback did not fix it.
- **No Gemini or Qwen MP4 was produced.** The existing authored-plan offline
  MP4s remain valid and are kept separate.
- Recommended default for the next live attempt: do not switch providers
  silently. Use Gemini only after a key and free-tier confirmation are
  available; otherwise keep the offline deterministic baseline and retry Groq
  after quota reset. Qwen is not yet reliable enough for the script contract.

## 2. Repository/config audit

- Branch: `integration/full-team-integration`
- Starting HEAD: `0c4179c`
- LLM default: `groq`
- Gemini model configured: `gemini-3.8-flash`
- Gemini key configured: **false**
- Groq key configured: **true**
- Ollama binary: `/usr/local/bin/ollama`
- Ollama model installed: `qwen2.5:3b`
- Ollama endpoint: `http://127.0.0.1:11434`

No key values were read into the report or printed.

## 3. Gemini verification

### Result: blocked before live request

The configured Gemini key is absent. The existing adapter can be inspected and
tested offline with fake SDK clients, but a live request would fail authentication
and cannot establish free-tier availability.

Exact blocker:

```text
gemini_key_configured=False
configured_model=gemini-3.8-flash
free-tier availability: not confirmable without a key
```

No Gemini smoke request, lesson generation, or MP4 attempt was made. No claim of
Gemini success is made.

### Existing Gemini implementation

The existing `GeminiLLMClient` already supports:

- structured JSON schema requests;
- local schema validation;
- bounded retries;
- safe error diagnostics;
- no credential logging.

No Gemini adapter changes were necessary for this milestone.

## 4. Ollama / Qwen verification

### Configuration

Added to the existing settings/provider factory:

- `llm.ollama_model` (default `qwen2.5:3b`)
- `llm.ollama_base_url` (default `http://127.0.0.1:11434`)
- `AIVG_LLM_PROVIDER=ollama`
- `AIVG_LLM_OLLAMA_MODEL=qwen2.5:3b`
- `AIVG_LLM_OLLAMA_BASE_URL=http://127.0.0.1:11434`

The adapter is `src/ai_video_generator/integrations/ollama_llm_client.py`. It uses
the same `LLMRequest`/`LLMResponse` contracts as Groq/Gemini, appends a compact
schema to the local prompt, validates JSON locally, records token counts when
Ollama returns them, and uses bounded retries.

### Smoke test

```bash
python scripts/llm_smoke_test.py --provider ollama --json --plain-logs
```

Result:

```text
status: ok
provider: ollama
model: qwen2.5:3b
latency_ms: 2675
usage:
  prompt_tokens: 100
  completion_tokens: 23
  total_tokens: 123
```

### PDF pipeline attempt

Command pattern:

```bash
AIVG_LLM_PROVIDER=ollama \
AIVG_LLM_OLLAMA_MODEL=qwen2.5:3b \
AIVG_LLM_MAX_ATTEMPTS=2 \
python scripts/run_pdf_to_video.py \
  --pdf examples/mini_lesson.pdf --pages 1-2 \
  --duration 30 --max-scenes 2 --language en --level beginner \
  --job-id ollama-fractions-v4-20261118 \
  --output-dir artifacts/provider_validation/ollama-fractions-v4 \
  --width 640 --height 360 --fps 12 --no-intro --no-outro \
  --reuse-planning \
  --usage-json artifacts/provider_validation/ollama-fractions-v4/llm_usage.json \
  --plain-logs
```

Results:

- lesson plan generation: successful on the first run;
- two-scene script: returned JSON but omitted required `key_point_ids` on a
  segment;
- two bounded script attempts were made with schema-feedback;
- no script contract validation, no whiteboard plan, no media, no MP4.

Measured local usage:

| Attempt | Stage | Prompt tokens | Completion tokens | Total | Duration |
| --- | --- | ---: | ---: | ---: | ---: |
| planning run | LessonPlanDraft | 1,336 | 243 | 1,579 | 40.3 s |
| script v4 attempt 1 | SceneScript | 1,482 | 290 | 1,772 | 34.9 s |
| script v4 attempt 2 | SceneScript | 1,519 | 285 | 1,804 | 40.7 s |
| single-scene planner | LessonPlanDraft | 1,233 | 154 | 1,387 | 24.5 s |
| single-scene script 1 | SceneScript | 1,489 | 366 | 1,855 | 52.7 s |
| single-scene script 2 | SceneScript | 1,526 | 258 | 1,784 | 37.4 s |

No provider cost applies to local Ollama; energy/CPU cost was not measured.

### Qwen limitation

Qwen 2.5:3B is capable of valid JSON and a valid lesson plan, but it does not
reliably satisfy the Script Agent's required cross-field contract:

- required `key_point_ids` omitted from segments;
- repeated omission after schema-feedback retry;
- no complete scene plan or MP4.

The validator and contract were not weakened. The Ollama adapter remains
selectable and useful for smaller/local model experiments, but it is not yet a
verified production planning model for this workflow.

## 5. Comparison

| Metric | Gemini | Qwen 2.5:3B |
| --- | --- | --- |
| Provider connection | Blocked: no API key | Verified: local Ollama |
| Configured model | `gemini-3.8-flash` | `qwen2.5:3b` |
| Free-tier confirmation | Not possible | Local, no API fee |
| Structured JSON smoke | Not run | Passed |
| Smoke latency | Not measured | 2.675 s |
| Smoke token usage | Not available | 123 total |
| Lesson plan validity | Not run | Passed |
| Script contract validity | Not run | Failed: missing `key_point_ids` |
| Semantic whiteboard validity | Not run | Not reached |
| Full pipeline completion | No | No |
| Final MP4 | No | No |
| Critical failures | Blocked before run | Script contract failure |
| Warnings | Not available | Retry feedback did not repair |
| Cost | Unknown, no paid request made | Local only |

## 6. Existing offline baseline

The existing offline authored-plan benchmark remains valid and separate from
these live/local provider results:

```text
artifacts/wh_rel/semantic-check/
  0 critical failures
  0 failed checks
  3 verified MP4s
```

The semantic whiteboard compiler and renderer are unchanged by this provider
work. Offline videos are not evidence of Gemini or Qwen quality.

## 7. Tests

Added tests for:

- Ollama structured response and token usage capture;
- bounded schema failure behavior;
- deferred schema validation for semantic/local contracts;
- settings/provider factory selection of Ollama;
- existing provider/semantic/legacy tests.

Final test run:

```text
pytest -q
555 passed, 3 dependency-deprecation warnings
```

If the count changes before commit, this report will be updated.

## 8. Artifact paths

- Ollama smoke: `/tmp/opencode/ollama-smoke2.json` (local transient)
- Successful Qwen lesson planning:
  `artifacts/provider_validation/ollama-fractions/`
- Script-failure diagnostics:
  `artifacts/provider_validation/ollama-fractions-v4/diagnostics/`
- Single-scene attempt:
  `artifacts/provider_validation/ollama-single/`
- Existing offline MP4s:
  `artifacts/wh_rel/semantic-check/*/artifacts/jobs/*/final/final.mp4`

All generated artifacts remain under ignored `artifacts/`.

## 9. Remaining blockers and recommendations

1. Add a valid Gemini key and explicitly confirm free-tier/billing status before
   any Gemini live call.
2. Do not use Qwen 2.5:3B as the default planning model until it can satisfy the
   Script Agent contract; it may be useful for read-only/local experiments.
3. Keep the current deterministic offline path as the verified baseline.
4. After Gemini is configured, run one fractions PDF-to-MP4 case with new IDs,
   inspect diagnostics, and verify FFprobe/frames/quality before attempting
   geometry.
5. No learner study or human review was performed.
6. No full MP4 was produced by either Gemini or Qwen in this milestone.

## 10. Recommended default provider

Based on measured evidence:

- **Gemini:** unavailable; cannot be recommended until key/free-tier verification.
- **Qwen 2.5:3B:** connection and smoke valid, but script reliability fails.
- **Groq:** previously validated for planning but daily TPD quota is exhausted.
- **Offline deterministic renderer:** remains the only verified end-to-end
  baseline.

Do not silently switch providers for a production run. Use the explicit
`AIVG_LLM_PROVIDER` setting and record the actual provider/model in every job
report.
