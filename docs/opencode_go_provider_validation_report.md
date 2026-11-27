# OpenCode Go Provider Validation Report

**Date:** 2026-11-20
**Branch:** `integration/full-team-integration`
**Base commit:** `b99c481`
**Status:** OpenCode Go is the default cloud planning provider. All three
real-world benchmark lessons (fractions, geometry, coordinate graph) generated
complete MP4s and passed the educational evaluator with **0 failures**.

No push, merge, reset, rebase, clean, commit, or history rewrite was performed.
The API key is read only from `OPENCODE_API_KEY`; it is not stored in the
repository, reports, artifacts, or logs.

## 1. Provider facts

| Item | Value |
| --- | --- |
| Provider ID | `opencode_go` |
| Endpoint | `https://opencode.ai/inference/go/v1` |
| Chat path | `POST /chat/completions` |
| Model | `deepseek-v4.1-flash` (“DeepSeek V4.1 Flash 1017”) |
| Authentication | `Authorization: Bearer $OPENCODE_API_KEY` |
| API family | OpenAI Chat Completions |
| Structured output | JSON Schema via `response_format` |
| Session header | `x-opencode-session` (one stable ID per job) |
| User agent | `ai-video-generator/0.1` |
| Billing source observed | `go` |
| Charged cost observed | `0` (within the Go allowance) |

The model list and a live completion both returned HTTP 200. The live smoke
response reported `billing_source=go`, `list_cost`, and `allowance`, confirming
the request was routed through OpenCode Go rather than Console pay-as-you-go.

The general Console endpoint (`/inference/openai/v1`) returned HTTP 402 even
with the same key; Go requests must use the `/inference/go/v1` base URL.

## 2. Adapter behavior

`integrations/opencode_go_llm_client.py` implements the existing `LLMClient`
protocol:

- Sends the system/user prompts, temperature, output budget, and a
  compatibility-filtered JSON Schema, while validating the response against the
  original, stricter local schema.
- Records `usage`, `cost`, `opencode.list_cost`, allowance, billing source,
  reasoning tokens, and `finish_reason` when supplied.
- Classifies authentication, model access, invalid request, rate limit, quota
  exhaustion, timeout, connection, and transient server failures separately.
- Retries only timeouts, connection failures, rate limits, transient 5xx/408/409
  responses, and malformed/schema-invalid output, within the configured bound.
- Fails fast on HTTP 402 and quota/allowance messages. It never enables extra
  paid usage automatically.
- Enforces a per-job list-cost ceiling (`llm.max_job_cost_usd`, default 2.00 USD)
  and blocks further calls once it is reached.
- Redacts the API key from provider messages and error details.

### Reasoning budget

DeepSeek counts hidden reasoning tokens against the request output budget. The
first two fractions attempts returned incomplete JSON because planning agents
cap output at 2,800-4,096 tokens while hidden reasoning consumed most of it.
The adapter now sends `thinking: {"type": "disabled"}` by default
(`llm.opencode_reasoning=disabled`). `low`, `high`, and `max` remain selectable.
All final benchmark runs used zero reasoning tokens and completed JSON.

## 3. Configuration

| Setting | Default | Environment override |
| --- | --- | --- |
| `llm.provider` | `opencode_go` | `AIVG_LLM_PROVIDER` |
| `llm.opencode_model` | `deepseek-v4.1-flash` | `AIVG_LLM_OPENCODE_MODEL` |
| `llm.opencode_base_url` | `https://opencode.ai/inference/go/v1` | `AIVG_LLM_OPENCODE_BASE_URL` |
| `llm.opencode_reasoning` | `disabled` | `AIVG_LLM_OPENCODE_REASONING` |
| `llm.max_job_cost_usd` | `2.0` | `AIVG_LLM_MAX_JOB_COST_USD` |
| Credential | none | `OPENCODE_API_KEY` |

Groq, Gemini, and Ollama adapters remain selectable for compatibility. Qwen is
no longer the default and is not required for normal generation.

## 4. Code and deterministic fixes

- New provider adapter and factory wiring.
- Settings, environment overrides, secret handling, and `httpx` dependency.
- Number-word normalization for facts and formulas (`six` ↔ `6`,
  `twenty-four` ↔ `24`).
- Operator normalization for contradiction checks (`×`, `÷`).
- Axis-tick provenance exclusion for number lines and coordinate graphs while
  retaining plotted points, labels, equations, and authored values.
- Square-root and superscript normalization (`\sqrt{25}` → `sqrt(25)`,
  `3²` → `3^2`).
- Diagonal label slots so origin labels can sit clear of both axes.
- Split-equation merge when two consecutive equation steps are mathematically
  equivalent (`3^2 + 4^2` + `9 + 16 = 25` → `3^2 + 4^2 = 25`).
- Collision-safe action IDs for two diagrams of the same type in one scene.
- Calibrated pacing `flite_calibrated_v2`: syllable, sentence, comma, colon, and
  numeric-token features refit on 13 measured flite narrations (RMSE 0.60 s).
- Semantic prompt `2.0.4` with compact-board, comparison-diagram, and complete
  worked-equation rules.

## 5. Final benchmark results

All results were produced with the real OpenCode Go provider, not authored
plans.

| Case | Final job | Benchmark | Failures | Warnings | MP4 duration | Requested |
| --- | --- | --- | --- | --- | --- | --- |
| Fractions | `opencode-fractions-v5-20261120` | ready after review | 0 | 4 | 26.773 s | 30 s |
| Geometry | `opencode-geometry-v3-20261120` | ready after review | 0 | 3 | 25.600 s | 24 s |
| Coordinate | `opencode-coordinate-v6-20261120` | ready after review | 0 | 7 | 31.274 s | 24 s |

### Provenance

| Case | source_supported | derived | illustrative | unsupported | source-ID errors |
| --- | --- | --- | --- | --- | --- |
| Fractions | 7 | 3 | 2 | 0 | 0 |
| Geometry | 8 | 0 | 0 | 0 | 0 |
| Coordinate | 8 | 6 | 0 | 0 | 0 |

### MP4 metadata

| Case | Path | Bytes | SHA-256 |
| --- | --- | --- | --- |
| Fractions | `artifacts/jobs/opencode-fractions-v5-20261120/final/final.mp4` | 745,181 | `1540ec8224015234e540fc37c154d73696b1095f425a93a86948dce63f2aa576` |
| Geometry | `artifacts/jobs/opencode-geometry-v3-20261120/final/final.mp4` | 695,542 | `e03cbe4aa434bd9f295a369b40730e139b312335e86c09b133be37f71627ccb4` |
| Coordinate | `artifacts/jobs/opencode-coordinate-v6-20261120/final/final.mp4` | 842,297 | `9c1e5759fd7c796e9b9ee78fd3defc187cf90195085465d823c9936f0e29620f` |

All three are H.264 640×360 at 12 fps with AAC 48 kHz stereo, and all decoded
with FFmpeg with zero errors.

### Duration reporting

Fractions (v5): plan targets 15 + 15 = 30 s; predicted 10.986 + 11.525 s;
measured 12.750 + 14.000 s.

Geometry (v3): target 24 s; predicted 23.789 s; measured 25.583 s (delta
+1.794 s, within the 3.0 s failure tolerance and a warning by the 1.5 s band).

Coordinate (v6): plan targets 12 + 12 = 24 s; predicted 10.760 + 18.228 s;
measured 11.917 + 19.333 s. Predicted/measured deltas are +1.157 s and
+1.105 s.

## 6. Failure history and what fixed it

| Attempt | Failure | Fix |
| --- | --- | --- |
| fractions v1 | incomplete JSON at scene planning | detect `finish_reason=length`; reason budget |
| fractions v2 | lesson-plan JSON hit the output limit | disable hidden reasoning |
| fractions v4 | duplicate action IDs for two fraction bars | collision-safe diagram IDs |
| coordinate v1 | origin label `(0,0)` could not be placed | diagonal label slots |
| coordinate v2 | target-duration validation blocked scene 2 | pacing model v2 |
| coordinate v3-v5 | split distance formula | complete-equation prompt + compiler merge |
| geometry v1 (Qwen) | number line instead of triangle | provider replaced; prompt comparison rule |
| geometry v2 (OpenCode) | exact formula labels missing | named worked-equation prompt |
| geometry v3 (OpenCode) | passed | — |

Earlier Qwen/Ollama runs remain preserved under
`artifacts/provider_validation/qwen-*` and are not overwritten.

## 7. Tests and static checks

```text
621 passed, 3 dependency-deprecation warnings
compileall: pass
node --check web/assets/app.js: pass
node --check web/assets/i18n.js: pass
git diff --check: pass
```

New regression coverage includes the OpenCode Go adapter (success, schema
mismatch, truncation, retry bounds, quota fail-fast, key redaction, budget),
number-word and operator normalization, axis ticks, square-root/superscript
normalization, split-equation merge, duplicate diagram IDs, diagonal label
placement, and math-dense pacing.

## 8. Cost and usage

Final three runs:

- 18 requests, 45,890 total tokens, 0 reasoning tokens.
- `$0.00929` total list-price usage; charged cost `$0` within the Go allowance.
- Wall-clock: roughly 2-4 minutes per lesson on this machine, dominated by
  image rendering and TTS rather than the API.

All OpenCode development runs (including rejected attempts): 193,227 tokens and
`$0.03893` list-price usage.

## 9. Remaining limitations

- Geometry draws a rectangle diagram but no triangle shape; the triangle area
  formula is shown as a correct equation. The educational benchmark passes, but
  a triangle visual would improve the lesson.
- Fractions and coordinate lessons overrun or underrun the requested total
  duration in some scenes. Runtime predicted-vs-measured timing is within the
  3.0 s failure tolerance; the evaluator still warns on requested-target deltas.
- Persisted provenance counts can differ from the evaluator recomputation
  because runtime visual text adds values after planning. The evaluator treats
  the recomputed classification as authoritative and warns; it does not pass
  silently.
- Page 3 of `examples/mini_lesson.pdf` is image-only. OCR is unavailable, so the
  extraction warning is preserved and page 3 is not used for claims.
- No human pedagogical review or learner study was performed.
- Frontend has no bundler/build step; it is static JavaScript checked with
  `node --check`.

## 10. Reproduction

Never paste the key into a command, report, or file tracked by Git.

```bash
export OPENCODE_API_KEY=...

PYTHONPATH=src \
AIVG_LLM_PROVIDER=opencode_go \
AIVG_LLM_OPENCODE_MODEL=deepseek-v4.1-flash \
AIVG_LLM_MAX_ATTEMPTS=2 \
.venv/bin/python scripts/run_pdf_to_video.py \
  --pdf examples/mini_lesson.pdf --pages 1-2 \
  --duration 30 --max-scenes 2 --language en --level beginner \
  --job-id opencode-fractions-v5-20261120 \
  --output-dir artifacts/provider_validation/opencode-fractions-v5 \
  --width 640 --height 360 --fps 12 --no-intro --no-outro \
  --usage-json artifacts/provider_validation/opencode-fractions-v5/llm_usage.json \
  --plain-logs
```

Evaluate:

```bash
PYTHONPATH=src .venv/bin/python scripts/run_educational_benchmark.py \
  --mode evaluate --case fractions-core \
  --workflow-dir artifacts/provider_validation/opencode-fractions-v5 \
  --job-dir artifacts/jobs/opencode-fractions-v5-20261120 \
  --output-dir artifacts/benchmarks --run-id opencode-fractions-v5 \
  --json --report artifacts/benchmarks/opencode-fractions-v5/report.md
```

## 11. Git status

Changes remain uncommitted. Generated MP4s, frames, caches, and provider logs
are under ignored artifact paths and were not added to Git. No commit or push
was performed.
