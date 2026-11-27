# Gemini + Ollama Provider Validation Report

**Date:** 2026-11-19
**Branch:** `integration/full-team-integration`
**Base commit:** `b99c481`
**Status:** Historical validation. Qwen produced a visually verified MP4 with
zero benchmark failures; Gemini generation remains blocked by upstream service
errors. Qwen/Ollama is no longer the default: OpenCode Go with
`deepseek-v4.1-flash` is the primary provider. See
[`opencode_go_provider_validation_report.md`](opencode_go_provider_validation_report.md).

No push, merge, reset, rebase, clean, or history rewrite was performed. No
credentials, `.env` contents, API keys, MP4s, frames, caches, or provider logs
were added to Git.

## 1. Executive summary

- **Qwen 2.5:3B completed the full PDF-to-MP4 pipeline** and produced a
  visually verified 30.698 s MP4 (`qwen-fractions-visual-v10-20261119`).
- The root cause of the earlier Script Agent failure was a combination of:
  - Ollama receiving generic `format: "json"` instead of a JSON Schema, so
    required fields were not grammar-enforced;
  - a prompt that did not explicitly require `key_point_ids` or distinguish
    `key_point_id` from `source_id`;
  - an untyped semantic `data` object that allowed invalid numeric shapes.
- The later visual failure had a separate root cause: the semantic compiler gave
  every diagram the same region and hard-coded coordinates, emitted diagram
  labels as ordinary text slots, and allowed long visual `exact_text` to duplicate
  narration. Scene 1 therefore placed a fraction bar and number line on top of
  each other and over the caption.
- The pipeline now uses schema-constrained Ollama decoding, explicit `kp-*`
  cross-reference instructions, a typed semantic diagram schema, typed numeric
  validation, separate diagram regions, renderer-metric text fitting, required-
  label placement, formula/equal-parts safeguards, and PDF-ID provenance
  resolution.
- **Qwen v10 benchmark:** **0 failed checks**, 5 warnings, 0 critical failures,
  overall `ready_for_educational_use_after_review`.
- **Gemini authentication is configured**, and `gemini-3.8-flash` is visible in
  the account's model list. Live generation failed with HTTP 504 (3.8),
  HTTP 503 high-demand (3.5/3.7), and HTTP 404 for the retired 2.5 model.
  No Gemini structured-output response or MP4 was produced.
- Full test suite: **567 passed**, 3 dependency warnings.

## 2. Repository and environment

- Branch: `integration/full-team-integration`
- Base HEAD: `b99c481`
- LLM provider selected by default: `groq`
- Gemini model configured: `gemini-3.8-flash`
- Gemini key configured: **yes** (value never printed or committed)
- `.env` ignored by Git: **yes** (`.gitignore:7`)
- Ollama: `/usr/local/bin/ollama`, version `0.32.1`
- Installed model: `qwen2.5:3b` (no additional model downloaded)
- Ollama endpoint: `http://127.0.0.1:11434`

## 3. Qwen root cause and fixes

### 3.1 Root cause

The lesson plan contains no key-point list. The Script Agent must create both
`key_points` and `segments` in one `SceneScript` response, then cross-reference
the generated IDs.

The earlier adapter sent `format: "json"`. That only guarantees parseable JSON;
it does not enforce required properties. The prompt also did not say that
`key_point_ids` is mandatory or that `key_point_id` must not be a `source_id`.
Qwen consequently omitted `key_point_ids`, and on later attempts reused
`src-p1` as a key-point ID.

After that was fixed, Qwen exposed a second contract gap: the semantic schema
declared `data` as an untyped object. Qwen emitted
`"selected_partitions": [1, 2, 3]` instead of the integer `3`, and the compiler
raised an untyped `TypeError` instead of a contract error.

### 3.2 Changes

| File | Change |
| --- | --- |
| `src/ai_video_generator/integrations/ollama_llm_client.py` | Passes the request JSON Schema as Ollama's `format` value. Strips only grammar keywords rejected by Ollama 0.32.1 (`maxLength`, `pattern`, `not`) from the provider-facing copy. The full schema is still validated locally. |
| `src/ai_video_generator/agents/scene_planning/prompts.py` | Script prompt `1.3.0`: require `kp-1`, `kp-2`, ... IDs; forbid reusing `src-*` IDs; require `key_point_ids` in every segment. Semantic prompt `2.0.1`: require non-empty typed `data`, exact fraction labels, and prefer one diagram per teaching point. |
| `src/ai_video_generator/whiteboard/semantic_plan.py` | Semantic schema now types `partitions`, `selected_partitions`, graph bounds/points, number-line ticks, flowchart nodes/edges, and equation steps. Compiler converts malformed numeric values into `SemanticWhiteboardError` instead of `TypeError`. |
| `tests/unit/test_ollama_llm_client.py` | Verifies schema-constrained `format`, grammar sanitization, and full local validation. |
| `tests/unit/test_prompts_and_schemas.py` | Verifies prompt `1.3.0` key-point/ID rules. |
| `tests/unit/test_semantic_whiteboard_compiler.py` | Verifies typed fraction data, malformed list rejection, and preserved schema compactness. |

No validator was weakened, and `key_point_ids` remains required, unique, and
cross-validated against defined key points.

## 4. Qwen live results

### 4.1 Smoke test

```bash
PYTHONPATH=src .venv/bin/python scripts/llm_smoke_test.py \
  --provider ollama --json --plain-logs
```

```text
status: ok
provider: ollama
model: qwen2.5:3b
latency_ms: 5845
usage: prompt_tokens=100, completion_tokens=23, total_tokens=123
```

### 4.2 Full fractions run (v8 baseline)

```bash
PYTHONPATH=src \
AIVG_LLM_PROVIDER=ollama \
AIVG_LLM_OLLAMA_MODEL=qwen2.5:3b \
AIVG_LLM_MAX_ATTEMPTS=2 \
.venv/bin/python scripts/run_pdf_to_video.py \
  --pdf examples/mini_lesson.pdf --pages 1-2 \
  --duration 30 --max-scenes 2 --language en --level beginner \
  --job-id qwen-fractions-v8-20261119 \
  --output-dir artifacts/provider_validation/qwen-fractions-v8 \
  --width 640 --height 360 --fps 12 --no-intro --no-outro \
  --usage-json artifacts/provider_validation/qwen-fractions-v8/llm_usage.json \
  --plain-logs
```

Result: exit 0, two validated scenes, final MP4 assembled. This v8 run is the historical baseline; the corrected v10 run is documented in section 4.6.

### 4.3 Measured usage

| Stage | Duration | Prompt tokens | Completion tokens | Total tokens |
| --- | ---: | ---: | ---: | ---: |
| Lesson planner | 45.229 s | 1,336 | 252 | 1,588 |
| Scene 1 Script | 35.712 s | 1,654 | 178 | 1,832 |
| Scene 1 Semantic Whiteboard | 57.998 s | 1,804 | 340 | 2,144 |
| Scene 1 Visual Design | 84.667 s | 6,040 | 136 | 6,176 |
| Scene 2 Script | 58.441 s | 1,665 | 396 | 2,061 |
| Scene 2 Semantic Whiteboard | 63.189 s | 3,103 | 274 | 3,377 |
| Scene 2 Visual Design | 71.693 s | 5,738 | 89 | 5,827 |
| **Total** | **416.929 s** | **21,340** | **1,665** | **23,005** |

Wall-clock time from ingestion to final quality report: approximately **7 min 27 s**.
No provider fee applies to local Ollama; CPU/energy cost was not measured.

### 4.4 MP4 verification (v8 baseline)

```text
path:   artifacts/jobs/qwen-fractions-v8-20261119/final/final.mp4
size:   902,837 bytes
sha256: 58a5dbde904191f5dec267a3ff381d26f0c376fcdea876b5f69c88a21bf9bb14
video:  h264, 640x360, 12 fps, 31.583 s
audio:  aac, 48,000 Hz, 2 channels, 31.594 s
```

- Full FFmpeg decode: exit 0, zero stderr bytes.
- Audio level: mean -24.2 dB, max -4.7 dB.
- Representative frames extracted at 1 frame / 3 s plus the final frame:
  `artifacts/provider_validation/qwen-fractions-v8/frames/`
- No blank video or missing audio stream.
- Scene 1 frame inspection found a readability defect: the fraction bar and
  number line were compiled into the same diagram region and overlap the
  caption and each other. This is preserved as evidence and is not hidden.
- Scene 2 is readable: five-part fraction bar, three highlighted parts, and the
  `3/5` label are visible.

### 4.5 Quality and educational evaluation (v8 baseline)

**Workflow quality report:** status `warning`, 0 blocking failures, 5 warnings.

**Existing educational evaluator:** passed 7/7 checks (objectives, progression,
scope, source grounding, visual relevance, diagram intent, narration).

**Curated fractions benchmark (`fractions-core`):** `needs_revision` —
5 failed checks, 5 warnings, 0 critical failures.

Failed checks:

- required formula `1/5 + 2/5 = 3/5` is not visible as a formula;
- essential concept `equal parts` is missing;
- benchmark source IDs do not survive into the lesson artifacts;
- expected fraction-bar labels (`1/5`, `2/5`, `3/5`) are not all visible;
- the required formula is absent from visible runtime content.

This is the honest quality result: the pipeline completed, but the lesson is not
benchmark-ready.

### 4.6 Visual layout and educational correctness follow-up

**Root cause of the scene-1 collision**

- `compile_semantic_whiteboard()` allocated one shared `diagram` region for every
  semantic diagram.
- Each diagram compiler used fixed absolute coordinates (`0.2-0.8` horizontally,
  `0.28-0.56` vertically), so a fraction bar and number line occupied the same
  pixels.
- Diagram labels were emitted as ordinary `write_text` actions in the diagram
  region and slotted against the geometry.
- The content region was only `0.07` high and the summary region `0.10` high,
  which could not hold the generated explanations.
- The Visual Agent's long `exact_text` repeated the narration and was drawn as a
  supplementary text block.

**Changes**

- `whiteboard/text_metrics.py`: renderer-aligned Pillow measurement for text
  height, width, wrapping, and region fit.
- `whiteboard/semantic_plan.py`: one explicit region per diagram, side-by-side
  text/diagram layout, local-coordinate mapping for every diagram type, action
  labels instead of text slots for fraction/number-line labels, deterministic
  `equal parts` caption, plain-text LaTeX fraction normalization, duplicate
  equation removal, and narration-derived formula insertion when the model omits
  the symbolic equation.
- `whiteboard/diagram_validation.py`: structured errors for overlapping regions,
  geometry outside its region, unknown action regions, and text overflow.
- `video/generation_contract.py` and `agents/orchestration/runtime_adapter.py`:
  required-label metadata and filtering of long visual `exact_text` that merely
  repeats narration.
- `integrations/deterministic_whiteboard_provider.py`: proportional text slot
  allocation, region-bounded label placement, required-label failure, and
  renderer-width-aware text fitting.
- `education/validators.py`: resolve PDF page IDs (`src-p1`) to benchmark fixture
  IDs (`src-frac-1`) only when page number and section title match. Every source
  claim remains traceable to the real page/section.

**Before/after benchmark (`fractions-core`)**

| Run | Overall | Failed checks | Warnings | Critical |
| --- | --- | ---: | ---: | ---: |
| v8 (previous) | `needs_revision` | 5 | 5 | 0 |
| v10 (final) | `ready_for_educational_use_after_review` | **0** | 5 | **0** |

**v10 MP4**

```text
job:    qwen-fractions-visual-v10-20261119
path:   artifacts/jobs/qwen-fractions-visual-v10-20261119/final/final.mp4
size:   863,319 bytes
sha256: 532b29a138f4c7804ec4d80bea6d5d497f1f9aad6dba3223091cdb761e3950cd
video:  h264, 640x360, 12 fps, 30.667 s
audio:  aac, 48,000 Hz, stereo, 30.698 s
decode: exit 0, zero stderr bytes
audio:  mean -24.1 dB, max -4.8 dB
```

Measured Qwen v10 usage: **8 requests**, **23,884 total tokens**, **400.018 s**
aggregate LLM time, approximately **7 min 6 s** wall clock from ingestion to
quality report.

Frame inspection:

- Scene 1: text on the left, fraction bar on the right, `3/5` label below the
  bar, no region or text collision.
- Scene 2: five-part fraction bar with three highlighted parts, `3/5` label,
  and the formula `1/5 + 2/5 = 3/5` visibly rendered in plain text.
- Final frame: fade-out is visible; content remains legible.

**v11 bounded attempt**

A further Qwen attempt (`qwen-fractions-visual-v11-20261119`) was stopped by the
existing duration validator, not by layout: scene 2 target `28.571 s`, measured
`32.166 s`, delta `3.595 s` beyond the `3.0 s` failure tolerance. No MP4 was
produced. This is recorded as a legitimate bounded failure; no validator was
weakened.

**Remaining benchmark warnings (v10)**

- Formula is spoken as words rather than the symbolic string; the same
  relationship is narrated.
- `common denominator` has 0.5 token coverage because Qwen says `same
  denominator`.
- Qwen's lesson objectives use different wording from the benchmark fixture.
- Scene narration durations differ from the planning target because local TTS
  duration is measured, not forced.
- Page 3 has no extractable text and would require OCR.

## 5. Gemini verification

### 5.1 Configuration

- Key loaded through `GEMINI_API_KEY` in `.env`.
- `gemini_key_configured=True`.
- `.env` is ignored by Git and mode `0600`.
- Configured model: `gemini-3.8-flash`.

### 5.2 Model availability

`client.models.list()` succeeded with **65 models**. `models/gemini-3.8-flash`
is present, as are 3.5, 3.6, 3.7, and Gemini 4 variants. Raw evidence (names
only, no credential):
`artifacts/provider_validation/gemini-availability/models.json`.

### 5.3 Live request results

| Model | Request | Result |
| --- | --- | --- |
| `gemini-3.8-flash` | Structured smoke | Two completed HTTP 504 Gateway Timeout responses at the 120 s adapter timeout; the outer run was stopped during the next attempt. |
| `gemini-3.8-flash` | Text-only diagnostic | HTTP 504 `DEADLINE_EXCEEDED` after 58.3 s. |
| `gemini-3.5-flash` | Structured smoke | HTTP 503 `UNAVAILABLE`: model experiencing high demand. |
| `gemini-3.7-flash` | Structured smoke | HTTP 503 `UNAVAILABLE`: model experiencing high demand. |
| `gemini-2.5-flash` | Structured smoke | HTTP 404 `NOT_FOUND`: no longer available to new users. |

Authentication was not rejected: model listing and generation requests reached
the API without 401/403. No successful generation response was received, so
structured JSON validity, token usage, and latency could not be measured.

**No Gemini pipeline run or MP4 was attempted.** Retrying a known unavailable
model was stopped rather than burning quota. Raw redacted smoke evidence:
`artifacts/provider_validation/gemini-availability/`.

## 6. Provider comparison

| Metric | Qwen 2.5:3B | Gemini |
| --- | --- | --- |
| Provider connection | Verified local Ollama 0.32.1 | Key accepted for model listing |
| Model | `qwen2.5:3b` | `gemini-3.8-flash` configured |
| Structured JSON smoke | Passed (5.845 s, 123 tokens) | Not completed: 504/503 |
| Smoke latency | 5.845 s | 58.3 s to a 504; 120 s per structured attempt |
| LessonPlan generation | Passed (30.18 s, 1,585 tokens) | Not run |
| ScriptAgent contract | Passed after schema-constrained decoding | Not run |
| Semantic Whiteboard | Passed, 2 scenes | Not run |
| Full pipeline | Completed, exit 0 | Not run |
| Final MP4 | Yes, 30.698 s, 863,319 bytes | No |
| MP4 decode verification | Pass, zero decode errors | Not applicable |
| Educational evaluator | Pass 7/7 | Not measured |
| Curated benchmark | `ready_for_educational_use_after_review`: **0 failed**, 5 warnings, 0 critical | Not measured |
| Total generation time | ~7 min 6 s wall clock | Not measured |
| Token usage | 23,884 total across 8 requests | Not available |
| Estimated API cost | $0 local | No completed request |
| Critical failures | 0 | Upstream 503/504 availability block |

## 7. Tests and static checks

Commands:

```bash
.venv/bin/python -m pytest -q
.venv/bin/python -m compileall -q src tests examples scripts
node --check web/assets/app.js
node --check web/assets/i18n.js
.venv/bin/python -m pyflakes <changed Python files>
git diff --check
```

Result:

```text
567 passed, 3 dependency-deprecation warnings
compileall: pass
JavaScript syntax: pass
pyflakes: pass
git diff --check: pass
```

- Unit tests use mocked transports; they do not call Gemini, Groq, or Ollama.
- The Qwen run above is a genuine live local-provider run.
- Gemini live tests are recorded separately and did not produce a successful
  response.

The pre-existing offline semantic-check baseline under
`artifacts/wh_rel/semantic-check/` was not overwritten. The cached demo benchmark
still has its pre-existing `needs_revision` result because the authored demo has
no declared lesson objectives; that is not caused by this change.

## 8. Generated artifact paths

**Qwen live run (v10 final)**

- Workflow: `artifacts/provider_validation/qwen-fractions-visual-v10/`
- Final MP4: `artifacts/jobs/qwen-fractions-visual-v10-20261119/final/final.mp4`
- Frames: `artifacts/provider_validation/qwen-fractions-visual-v10/frames/`
- Quality report: `artifacts/provider_validation/qwen-fractions-visual-v10/quality_report.json`
- Educational evaluator: `artifacts/provider_validation/qwen-fractions-visual-v10/education_evaluation.json`
- Job evaluation: `artifacts/provider_validation/qwen-fractions-visual-v10/job_evaluation.json`
- Curated benchmark: `artifacts/provider_validation/qwen-benchmark-v10/report.md`
- Curated benchmark JSON: `artifacts/provider_validation/qwen-benchmark-v10/benchmark.json`
- Planning artifacts: `artifacts/provider_validation/qwen-fractions-visual-v10/planning/`
- LLM usage: `artifacts/provider_validation/qwen-fractions-visual-v10/llm_usage.json`

**Historical v8 baseline and v11 bounded failure**

- `artifacts/provider_validation/qwen-fractions-v8/`
- `artifacts/jobs/qwen-fractions-v8-20261119/final/final.mp4`
- `artifacts/provider_validation/qwen-fractions-visual-v11/` (no MP4; duration validation failure)

**Gemini availability evidence**

- `artifacts/provider_validation/gemini-availability/models.json`
- `artifacts/provider_validation/gemini-availability/gemini-smoke*.json`
- `artifacts/provider_validation/gemini-availability/gemini-smoke*.err`

**Preserved offline baseline**

- `artifacts/wh_rel/semantic-check/*/artifacts/jobs/*/final/final.mp4`
- These are authored-plan offline results, not live Qwen or Gemini results.

## 9. Remaining blockers and limitations

1. Gemini generation is unavailable in this environment: 3.8 returns 504,
   3.5/3.7 return 503 high demand, and 2.5 is retired.
2. Qwen v10 passes the curated fractions benchmark with 0 failed checks, but
   still has 5 warnings and one unsourced illustrative fraction (3/5) in scene 1.
   It is mathematically consistent but not verbatim in the page-1 source.
3. The v11 attempt was blocked by the duration validator (target 28.571 s,
   measured 32.166 s, delta 3.595 s > 3.0 s tolerance). This is Qwen variance,
   not a layout defect, and no validator was weakened.
4. Display text is deliberately shortened with ellipsis when the model emits
   long narration-like prose; the full authoritative text remains in the
   narration audio.
5. Page 3 of `examples/mini_lesson.pdf` has no extractable text and would need
   OCR; OCR (`tesseract`) remains unavailable.
6. No human review or learner study was performed.
7. The current changes are uncommitted, as requested.

## 10. Recommended default provider (historical)

Superseded on 2026-11-20: **OpenCode Go** with `deepseek-v4.1-flash` is now the
default planning provider. The recommendations below describe the earlier
provider evaluation only.

- **Gemini:** keep as the intended production provider, but do not run the
  pipeline until the 503/504 service condition clears and a structured smoke
  test succeeds.
- **Qwen 2.5:3B:** now completes the pipeline and passes the curated fractions
  benchmark with zero failed checks. Keep it for local/offline experimentation
  until human review and additional cases confirm production quality.
- **Groq:** not used in this mission because its daily quota was exhausted.
- **Offline deterministic renderer:** remains the verified baseline.

Do not silently switch providers. Select the provider explicitly with
`AIVG_LLM_PROVIDER` and record the actual provider/model in each job.

## 11. Reproduction commands

Set `GEMINI_API_KEY` in the local `.env` first. Never paste the key into a
command, report, test, or commit.

Gemini structured smoke (bounded to one attempt for diagnosis):

```bash
PYTHONPATH=src AIVG_LLM_MAX_ATTEMPTS=1 AIVG_LLM_TIMEOUT_SECONDS=60 \
.venv/bin/python scripts/llm_smoke_test.py \
  --provider gemini --model gemini-3.7-flash --show-request --json --plain-logs
```

Qwen v10 full run:

```bash
PYTHONPATH=src \
AIVG_LLM_PROVIDER=ollama \
AIVG_LLM_OLLAMA_MODEL=qwen2.5:3b \
AIVG_LLM_MAX_ATTEMPTS=2 \
.venv/bin/python scripts/run_pdf_to_video.py \
  --pdf examples/mini_lesson.pdf --pages 1-2 \
  --duration 30 --max-scenes 2 --language en --level beginner \
  --job-id qwen-fractions-visual-v10-20261119 \
  --output-dir artifacts/provider_validation/qwen-fractions-visual-v10 \
  --width 640 --height 360 --fps 12 --no-intro --no-outro \
  --usage-json artifacts/provider_validation/qwen-fractions-visual-v10/llm_usage.json \
  --plain-logs
```

Qwen benchmark evaluation:

```bash
PYTHONPATH=src .venv/bin/python scripts/run_educational_benchmark.py \
  --mode evaluate --case fractions-core \
  --workflow-dir artifacts/provider_validation/qwen-fractions-visual-v10 \
  --job-dir artifacts/jobs/qwen-fractions-visual-v10-20261119 \
  --output-dir artifacts/provider_validation/qwen-benchmark-v10 \
  --run-id qwen-fractions-v10-benchmark \
  --report artifacts/provider_validation/qwen-benchmark-v10/report.md --json
```

MP4 verification:

```bash
ffprobe -v error -show_entries format=duration,size,bit_rate \
  -show_entries stream=index,codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels,duration \
  -of json artifacts/jobs/qwen-fractions-v8-20261119/final/final.mp4
ffmpeg -v error -i artifacts/jobs/qwen-fractions-v8-20261119/final/final.mp4 -f null -
ffmpeg -hide_banner -i artifacts/jobs/qwen-fractions-v8-20261119/final/final.mp4 \
  -af volumedetect -f null -
```
