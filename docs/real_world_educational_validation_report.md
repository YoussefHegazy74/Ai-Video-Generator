# Real-World Educational Validation & Live Generation Report

**Date:** 2026-11-18  
**Branch:** `integration/full-team-integration`  
**Base HEAD:** `e89cb0c`  
**Provider:** Groq  
**Model:** `openai/gpt-oss-120b`  
**Prompt versions:** planner `1.1.0`, script `1.2.0`, whiteboard `1.5.0`, visual `1.1.0`

No push, merge, reset, rebase, clean, or history rewrite was performed. No
credentials, `.env` content, generated videos, frames, or benchmark artifacts
are committed.

## 1. Executive summary

Groq was reachable and produced a successful structured-output smoke response.
Two real PDF lessons started through the actual workflow:

1. fractions from `examples/mini_lesson.pdf` produced a validated two-scene
   lesson plan, then failed during whiteboard semantic validation;
2. geometry produced a validated one-scene lesson plan, then stopped on Groq's
   tokens-per-minute rate limit before scene planning completed.

Live calls were stopped immediately after the TPM limit. No live MP4 exists.
The partial live plans were inspected and evaluated, but full live video quality
is **not** validated.

Offline deterministic comparison remained successful:

- 3 authored-plan cases rendered through the real renderer, local flite TTS,
  validation, assembly, and final-MP4 frame inspection;
- 0 critical failures, 0 failed checks, 5 warnings;
- all 3 passed technical video integrity and were marked ready for educational
  use after human review.

The human-review package is at
`artifacts/real_world_validation/review_package/` and is explicitly marked
**awaiting human review**. No expert review or learner study has occurred.

## 2. Scope and methodology

Work performed:

1. inspected the benchmark evaluators, PDF workflow, Groq adapter, and prior
   reports;
2. verified Groq configuration and ran one smoke request;
3. created a small traceable source set with two project-authored CC0 PDFs;
4. attempted live PDF→lesson→scene→video generation;
5. stopped live calls on rate limiting;
6. evaluated all produced live planning artifacts;
7. ran three offline end-to-end comparison cases;
8. inspected actual MP4s and selected frames;
9. assembled a human-review package with rubric;
10. defined technical and educational release gates.

Categories remain separate:

- **Live Groq generation** — real provider calls, partial only.
- **Offline deterministic rendering** — authored plans through real media stack.
- **Cached/authored baseline** — not used as evidence of live model quality.

## 3. Source dataset and licensing

Dataset: `benchmarks/real_world/v1/`

| Source ID | Subject | Level | File | Pages | Text | OCR |
| --- | --- | --- | --- | ---: | --- | --- |
| `source-fractions-mini` | Fractions | Beginner | `examples/mini_lesson.pdf` | 1-2 of 3 | extractable | not required |
| `source-geometry-area` | Geometry: area | Beginner | `sources/geometry_area.pdf` | 1 | extractable | not required |
| `source-coordinate-distance` | Coordinate plane | Intermediate | `sources/coordinate_distance.pdf` | 1 | extractable | not required |

- `examples/mini_lesson.pdf` is a repository-authored integration fixture.
- The geometry and coordinate PDFs were generated from adjacent project-authored
  `.txt` files.
- License: CC0-1.0 dedication for the authored text in
  `benchmarks/real_world/v1/sources/`.
- No copyrighted textbook content was copied.
- Per-source objectives, essential facts, and forbidden claims are recorded in
  `benchmarks/real_world/v1/sources.json`.

## 4. Groq live execution

### Configuration and smoke test

- Provider: `groq`
- Model: `openai/gpt-oss-120b`
- API key was present through the ignored local environment; it was never
  printed or logged.
- The optional `groq` package was installed from the declared `[groq]` extra.
- One structured-output smoke request succeeded:

```text
status: ok
provider: groq
model: openai/gpt-oss-120b
latency_ms: 1670
message: Structured output works.
```

### Live case A — fractions

- Job: `live-fractions-20261118`
- Workflow: `artifacts/real_world_validation/live-fractions/`
- Source: `examples/mini_lesson.pdf`, pages 1-2
- Request: 30 seconds, maximum 2 scenes, beginner English
- Produced: `ingestion.json`, `lesson_plan.json`, `lesson_plan.meta.json`
- Generated plan:
  - title: “Understanding Fractions and Adding Like Fractions”
  - objectives:
    - Identify the numerator and denominator of a fraction.
    - Add fractions with the same denominator.
  - two 15-second scenes, each mapped to `src-p1` or `src-p2`.
- Failure: `whiteboard_director_agent: whiteboard plan failed semantic validation`
  during scene planning. No scene-planning artifacts, scene set, narration, or
  MP4 were produced.
- The whiteboard step also encountered transient 429s and retried before later
  failing validation.

### Live case B — geometry

- Job: `live-geometry-20261118`
- Workflow: `artifacts/real_world_validation/live-geometry/`
- Source: `benchmarks/real_world/v1/sources/geometry_area.pdf`, page 1
- Request: 20 seconds, one scene, beginner English
- Produced: ingestion and a validated one-scene lesson plan covering rectangle
  area, triangle area, and area versus perimeter.
- Failure: Groq rate limit before scene planning completed:

```text
Rate limit reached for model openai/gpt-oss-120b
on tokens per minute (TPM): Limit 8000, Used 7627, Requested 6606
Reason: rate_limit_exceeded
```

Live calls were stopped immediately after this error. The coordinate-graph live
case was not attempted.

### Live token usage and cost

Token usage and cost are **not reported** for these live runs. The original
failed runs predated the new usage-capture path, and no further calls were made
after the rate limit. No numbers were estimated or invented.

The adapter now records provider usage when exposed:

- `LLMResponse.usage`
- `GroqLLMClient.usage_history`
- `scripts/run_pdf_to_video.py --usage-json <path>`

A unit test covers prompt/completion/total token capture.

## 5. Per-case live evaluation

Plan-only educational evaluation:

| Live case | Plan status | Objectives | Progression | Scenes |
| --- | --- | --- | --- | ---: |
| fractions | pass | pass | pass | 2 |
| geometry | pass | pass | pass | 1 |

Full benchmark evaluation of the partial artifacts:

| Live case | Overall | Critical | Failed | Warnings | Meaning |
| --- | --- | ---: | ---: | ---: | --- |
| `pdf-mini-lesson` | rejected | 2 | 8 | 4 | scene planning, narration, visuals, and MP4 absent |
| `geometry-area` | rejected | 1 | 17 | 6 | scene planning and downstream artifacts absent |

These rejections are caused by incomplete pipeline artifacts, not proof of
incorrect mathematics. The generated lesson plans themselves passed plan-level
objective/progression checks. No live case reached full video evaluation.

Evaluation artifacts:

- `artifacts/real_world_validation/evaluations/live-fractions-partial-pdf/`
- `artifacts/real_world_validation/evaluations/live-geometry-partial/`

## 6. Offline comparison results

Command:

```bash
python scripts/run_educational_benchmark.py \
  --mode render --case fractions-core --case geometry-area \
  --case coordinate-graph \
  --output-dir artifacts/real_world_validation/offline \
  --run-id offline-comparison
```

These are authored benchmark plans, not live LLM output.

| Case | Overall | Failed | Warnings | Render s | Eval s | MP4 s | Video |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| fractions-core | ready after review | 0 | 1 | 15.54 | 0.95 | 21.70 | pass |
| geometry-area | ready after review | 0 | 2 | 12.58 | 0.99 | 17.02 | pass |
| coordinate-graph | ready after review | 0 | 2 | 13.81 | 0.80 | 17.51 | pass |

Totals: **0 critical failures, 0 failed checks, 5 warnings.**

Actual final MP4s:

- `artifacts/real_world_validation/offline/offline-comparison/fractions-core/artifacts/jobs/bench-fractions-core/final/final.mp4`
- `artifacts/real_world_validation/offline/offline-comparison/geometry-area/artifacts/jobs/bench-geometry-area/final/final.mp4`
- `artifacts/real_world_validation/offline/offline-comparison/coordinate-graph/artifacts/jobs/bench-coordinate-graph/final/final.mp4`

FFprobe/frame checks:

- H.264 video and AAC audio present;
- valid non-zero duration and no black-frame intervals above threshold;
- six frames extracted per two-scene case;
- geometry frames showed a completed rectangle/triangle and correct final area
  formulas;
- no blank sampled scene frames.

This verifies the deterministic media and evaluation path only. It does not
validate live LLM output quality.

## 7. OCR status

Resolved as **unavailable** in this environment:

- `tesseract` executable: absent from `PATH`;
- Tesseract language packs: unavailable;
- PDF rendering dependency `pdftoppm`: present (`/usr/bin/pdftoppm`);
- OCR adapter status:
  `missing local executable/data: tesseract`.

No system packages were modified or installed. The OCR-dependent benchmark case
remains blocked/needs review. No OCR validation is claimed.

## 8. Human-review package

Location:

`artifacts/real_world_validation/review_package/`

Contents:

- `review_package.md` — reviewer instructions and evidence categories;
- `review_manifest.json` and `review_hashes.json`;
- live fractions and geometry lesson plans, ingestion manifests, and partial
  evaluation reports;
- source PDFs/texts;
- 12 selected offline frames (mid/end per scene);
- offline benchmark report;
- references to the three offline final MP4s.

Rubric (1-5 with notes):

1. Factual correctness
2. Educational clarity
3. Completeness of learning objectives
4. Quality of worked examples
5. Visual explanation
6. Narration clarity
7. Source faithfulness

Status: **awaiting human review**. Reviewer questions include whether the live
fractions plan is source-faithful, whether the geometry plan's single scene is
too compressed for three objectives, and whether the whiteboard failure is a
model or validator/constraint issue.

No reviewer has completed the rubric. No expert approval is claimed.

## 9. Technical release gates

A release candidate must satisfy all of the following:

- [ ] Live pipeline reaches `completed`, including scene planning, rendering,
      validation, and assembly.
- [ ] Final MP4 is probed successfully with H.264 video and AAC audio.
- [ ] No black, blank, or missing-scene frame failures.
- [ ] No critical deterministic math error.
- [ ] No forbidden/unsupported source claim.
- [ ] No missing essential learning objective.
- [ ] All required source IDs survive into planning and scenes.
- [ ] No invalid scene geometry, caption overflow, or source-figure mismatch.
- [ ] No unknown provider/configuration error.
- [ ] Token usage and provider latency recorded when exposed.

Current status: **live gate failed** because no live case reached scene planning
and MP4 generation. Offline technical comparison passes 3/3, but is not a
substitute for live evidence.

## 10. Educational release gates

A lesson may be used only after:

- [ ] a qualified human reviewer completes the seven-dimension rubric;
- [ ] factual correctness and source faithfulness score at least 4/5;
- [ ] objectives, clarity, and worked examples score at least 4/5;
- [ ] visual explanation and narration clarity score at least 3/5;
- [ ] no dimension is rated 1/5;
- [ ] all reviewer corrections are applied and rechecked;
- [ ] an educator/guardian approves use for the intended age group;
- [ ] a learner study is completed separately if learning improvement is claimed.

Current status: **awaiting human review**.

Automated benchmark passes are artifact-quality gates, not proof of learning.

## 11. Future pilot-study design (not executed)

Small, voluntary, anonymous design:

- 12-20 learners in the intended age range, with teacher/guardian consent and
  learner assent.
- Two short lessons on comparable objectives: one generated lesson and one
  conventional explanation, order randomized.
- Anonymous pre/post five-item comprehension check aligned to objectives.
- Four Likert items: clarity, confidence, visual helpfulness, pace.
- Optional two open-ended questions; no names, emails, birth dates, or video.
- Aggregate only; no individual identifiers stored.
- Stop or withdraw at any time without penalty.
- Teacher observes engagement and flags confusion.
- Report descriptive results, not causal learning claims unless the design is
  upgraded to a controlled study with adequate sample size.

No learner study was conducted in this milestone.

## 12. Performance and cost

- Groq smoke latency: 1.67 s.
- Live fractions attempt: approximately 73 s before whiteboard validation
  failure, including transient 429 retries.
- Live geometry attempt: rate-limited before scene planning; stopped.
- Offline render times: 12.58-15.54 s per two-scene case.
- Offline evaluation: 0.80-0.99 s per case.
- Offline MP4 durations: 17.0-21.7 s.
- Token usage/cost: unavailable for the failed live runs; not invented.
- No paid calls were made in the offline comparison.

## 13. Tests and verification

Final results:

```text
pytest -q
540 passed, 3 dependency-deprecation warnings

python -m compileall -q src tests examples scripts   # pass
node --check web/assets/app.js                       # pass
node --check web/assets/i18n.js                      # pass
pyflakes on changed Python modules                   # pass
git diff --check                                     # pass
```

Implemented/tested in this milestone:

- provider token-usage capture (`LLMResponse.usage`,
  `GroqLLMClient.usage_history`);
- CLI `--usage-json`;
- real-world source dataset and licensing metadata;
- no changes that weaken validators or gates.

## 14. Known limitations and blockers

- Live Groq TPM limit (8000 tokens/min) blocked scene planning after two real
  plans.
- No live MP4, live narration, live visual plan, or live assembly exists.
- Whiteboard semantic validation failed for the fractions plan; root cause
  requires inspecting the rejected model plan or adding safe diagnostic capture
  of rejected attempts.
- Token usage/cost for failed live attempts was not captured.
- OCR is unavailable; OCR cases remain blocked.
- The review package is awaiting a human reviewer.
- No learner study was performed.
- Offline authored-plan success must not be reported as live model success.

## 15. Recommended next steps

1. Add safe capture of rejected whiteboard attempts (without secrets) to diagnose
   the live fractions failure.
2. Respect Groq TPM proactively: estimate prompt tokens, schedule one stage at a
   time, and pause before the remaining-token budget is exhausted.
3. When quota resets, rerun the same two cases and one coordinate case with new
   IDs and usage capture; do not reuse partial artifacts as fresh evidence.
4. Have an educator complete the review rubric.
5. Install OCR only with explicit permission and rerun the OCR case.
6. Run the anonymous pilot study after technical and human-review gates pass.

## 16. Artifact locations

- Live partial runs: `artifacts/real_world_validation/live-fractions/`,
  `artifacts/real_world_validation/live-geometry/`
- Live evaluations:
  `artifacts/real_world_validation/evaluations/`
- Offline comparison:
  `artifacts/real_world_validation/offline/offline-comparison/`
- Human-review package:
  `artifacts/real_world_validation/review_package/`
- Source dataset: `benchmarks/real_world/v1/`

All generated artifacts remain under ignored `artifacts/`.

## 17. Follow-up: Live Pipeline Completion & Groq Efficiency

**Follow-up date:** 2026-11-18
**Starting HEAD:** `d7e1585`
**Follow-up commits:** committed with this report update on the same branch.

### 17.1 Fractions failure root cause

The original v1 rejection message did not preserve the model output or validator
details. The follow-up added safe rejected-output diagnostics and reproduced the
failure with new live runs. Multiple distinct model-output failures were found:

1. **Invalid fraction-bar diagram (v6).** Groq returned a parsed
   `WhiteboardPlan` whose fraction-bar `bar` object referenced a `draw_line`
   rather than a `draw_rectangle`; its segment objects referenced text actions;
   and its partition declaration was absent. Deterministic validation correctly
   rejected it:
   - `diagram.rectangle_object_invalid`
   - `diagram.segment_object_invalid`
   - `diagram.partition_missing`

   This was incorrect model output, not an overly strict validator. The raw
   rejected payload is retained under
   `artifacts/real_world_validation/live-fractions-v6/diagnostics/`.

2. **Omitted optional-empty sections (v8/v9).** Later samples were otherwise
   valid but omitted `continuity` or `handwriting`. These are safe presentation
   defaults, so the agent now normalizes missing `continuity`, `handwriting`,
   and `highlights` to empty/fresh-board structures before local contract
   validation.

3. **Presentation-only extra fields (v12).** A highlight cue contained
   `instructional` and `priority`, fields outside the `HighlightSpec` contract.
   These carry no geometry or educational meaning and are now stripped at the
   agent boundary. Required fields and all semantic rules remain enforced.

4. **Invalid diagram fallback.** After bounded model attempts, a semantically
   invalid diagram is not approved. The agent may remove non-writing geometry
   and diagram declarations, retain only validated text/equation actions, and
   run the same semantic validator on the fallback. This avoids silently
   passing invalid geometry while preserving the authoritative narration. The
   fallback note is recorded in the plan and visible in review artifacts.

5. **Script unused key point (v7).** One live script included an unused key
   point, correctly rejected by the script contract. The Script Agent now
   performs one bounded correction retry with the exact validator feedback
   before failing. The narration is never rewritten or filled in by the
   validator.

### 17.2 Rejected-output diagnostics

`PDFWorkflow` now writes rejected planning diagnostics to:

```text
<workflow>/diagnostics/planning_rejection_<timestamp>.json
```

The file includes:

- stage and error type;
- actionable validation details;
- raw-output length and SHA-256;
- redacted raw output, truncated to 80,000 characters;
- source-excerpt redaction;
- credential-like key/value redaction.

Diagnostics are never included in job manifests and remain under ignored
artifact directories.

### 17.3 Token-efficiency changes

Measured prompt sizes before the follow-up (using the preserved live fractions
plan and a representative script):

| Stage | Prompt chars | Schema chars | Approx. prompt tokens |
| --- | ---: | ---: | ---: |
| Lesson planner | 3,997 | 948 | 1,236 |
| Script | 3,716 | 1,011 | 1,181 |
| Whiteboard | 7,131 | 6,617 | 3,437 |
| Visual | 5,113 | 875 | 1,497 |

Final measured whiteboard prompt after the changes: 6,835 prompt chars + 6,577 schema chars (~3,353 approximate prompt tokens) without a previous plan; 7,794 prompt chars (~3,592 tokens) with a compact previous-plan summary. Replacing the full previous plan JSON (3,051 chars in the sampled plan) removed about 0.5k prompt tokens from the second scene. The per-stage output budgets also prevent the provider from reserving the old 8,192-token completion allowance on every call.

The whiteboard request was the dominant stage. The follow-up:

- removed duplicate layout-contract text from the whiteboard user prompt;
- replaced the full previous whiteboard plan JSON with a compact continuity
  summary (region IDs/kinds, action IDs/types/regions/text, continuity), rather
  than resending all geometry and metadata;
- added per-stage output budgets:
  - planner `2,800`
  - script `2,400`
  - whiteboard `4,096`
  - visual `1,800`
- kept the global provider cap at `8,192` but applies `min(request_budget, cap)`;
- added sliding-window TPM pacing before every attempt, including retries;
- stopped on TPM/daily-quota failures instead of retrying.

Measured live usage after the changes (v13/v14, successful requests only):

| Live run | Script tokens | Whiteboard tokens | Visual tokens | Scene-2 script tokens |
| --- | ---: | ---: | ---: | ---: |
| v13 | 2,744 | 7,266 | 3,309 | 3,213 |
| v14 | 2,314 | 7,806 | 3,851 | 2,441 |
| v15 | 2,408 | — | — | — |

The whiteboard response budget was hit at 3,600 in v13 and 4,096 in v14,
confirming that output truncation/size is a real constraint. The compact prompt
reduced repeated context but a second scene still approached the provider limit.

### 17.4 Rate-limit handling

- TPM (`tokens per minute`) now maps to `rate_limit_tpm` and is non-retryable
  within a run.
- Daily quota (`TPD`/per-day) remains `quota_exhausted` and non-retryable.
- Generic non-TPM 429s retain bounded retry behavior.
- TPM pacing waits for the sliding 60-second window before a request and before
  retries; it does not bypass the provider limit.
- The final live attempt stopped on:

```text
Rate limit ... tokens per day (TPD): Limit 200000, Used 195004,
Requested 7762, Reason: rate_limit_exceeded
```

No further live calls were made.

### 17.5 New tests

Added regression coverage for:

- the actual invalid fraction-bar pattern and validated text-only fallback;
- missing optional continuity normalization;
- presentation-only highlight metadata filtering;
- provider schema relaxation of only optional-empty sections;
- script correction retry with validator feedback;
- TPM fail-fast classification;
- request-level output budgets;
- TPM pacing;
- diagnostics redaction and raw-output metadata;
- LLM response token usage capture.

Full suite: **540 passed, 3 dependency-deprecation warnings**.

### 17.6 Live completion status

Genuine Groq calls were made again. The pipeline advanced further than the
original milestone:

- live lesson plan reused (no duplicate planner spend);
- scene 1 Script: success;
- scene 1 Whiteboard: success with validated text-only fallback;
- scene 1 Visual: success;
- scene 2 Script: success;
- scene 2 Whiteboard/Visual: blocked by model-schema/visual response failures
  and then daily quota exhaustion.

**No complete live MP4 was produced.** Therefore no live video is claimed to
pass the technical or educational release gates.

Offline follow-up render after the fixes:

```text
2 cases (fractions, geometry)
0 critical failures
0 failed checks
3 warnings
```

Artifacts:

- live attempts: `artifacts/real_world_validation/live-fractions-v2` through
  `live-fractions-v15`
- live diagnostics:
  `artifacts/real_world_validation/live-fractions-v6/diagnostics/`,
  `live-fractions-v8/...`, `live-fractions-v9/...`, `live-fractions-v12/...`
- offline follow-up:
  `artifacts/real_world_validation/offline-followup/followup/`
- human-review package remains at
  `artifacts/real_world_validation/review_package/` and is awaiting review.

### 17.7 Remaining blockers

1. Groq daily quota exhausted at 195,004/200,000 tokens.
2. The complex whiteboard schema still causes intermittent model omissions and
   invalid diagram declarations; the safe fallback prevents invalid geometry
   but loses the intended diagram.
3. Scene-2 visual planning is not yet reliably completing within provider
   limits.
4. No live MP4 exists; live media/TTS/assembly remain unverified.
5. Human review and learner study remain pending.
6. OCR remains unavailable.
