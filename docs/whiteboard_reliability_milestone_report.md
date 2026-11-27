# Whiteboard Reliability & Live Video Completion Report

**Date:** 2026-11-18
**Branch:** `integration/full-team-integration`
**Base HEAD:** `969c8d5`
**Semantic contract version:** `2.0`

No push, merge, reset, rebase, clean, or history rewrite was performed. Live
Groq calls were not made in this milestone because the previous actual provider
response exhausted the daily token quota.

## 1. Executive summary

The previous whiteboard contract asked the model to produce low-level geometry:
regions, action IDs, points, partitions, diagram object/action links, label
targets, handwriting cues, highlights, and continuity all in one JSON object.
Live Groq runs failed on schema omissions, invalid diagram object types,
presentation metadata leaking into semantic structures, and token size.

This milestone adds a compact **semantic whiteboard plan 2.0** and a
deterministic compiler that produces the existing `WhiteboardPlan` primitives.
The renderer, runtime scene contract, source provenance, and educational
validators are unchanged. Legacy plans remain accepted.

Key outcomes:

- semantic whiteboard prompt/schema is about **1,110 estimated tokens** versus
  about **3,437** for the previous low-level request;
- supported semantic diagram types compile to validated deterministic geometry;
- invalid partitions, bounds, types, and diagram values are rejected;
- optional presentation omissions are normalized;
- invalid diagrams can fall back to validated text-only content after bounded
  attempts;
- offline benchmark: 3/3 videos, 0 failed checks;
- no live Groq MP4 was attempted because quota is exhausted.

## 2. Previous contract problems

The old schema required the model to calculate and cross-link:

- board regions and safe-area coordinates;
- drawing action IDs, order, points, colors, stroke widths;
- handwriting cues per write action;
- highlight targets and segment anchoring;
- diagram object roles and object-to-action references;
- partition boundaries, expected counts, selected segments, labels, invariants;
- continuity modes and carry-over action IDs.

Observed failures from actual diagnostics:

| Run | Failure | Classification |
| --- | --- | --- |
| v6 | fraction bar `bar` referenced `draw_line`; segments referenced text; no partition | invalid diagram structure |
| v8 | missing `continuity` | optional presentation omission |
| v9 | missing `handwriting` | optional presentation omission |
| v12 | highlight cue contained `instructional`/`priority` | presentation metadata in semantic structure |
| v13/v14 | invalid diagram and TPM/output-size limits | model capacity + excessive low-level output |
| v15 | daily TPD quota exhausted | provider capacity |

The old validator was correct in rejecting v6: the geometry did not represent a
valid fraction bar. The problem was asking the model to design both pedagogy and
low-level geometry.

## 3. Semantic contract

New module: `src/ai_video_generator/whiteboard/semantic_plan.py`

`SemanticWhiteboardPlan` contains:

- `scene_id`, `objective`, `key_point`;
- ordered `steps` with `segment_id`, text or expression, and optional diagram
  reference/highlight;
- semantic diagrams with a type, purpose, labels, and type-specific `data`.

Supported types:

- `fraction_bar` — partitions and selected partitions;
- `rectangle` — width and height;
- `circle` — optional radius/labels;
- `coordinate_graph` — bounds, points, labels;
- `number_line` — range and ticks;
- `equation_steps` — ordered equations;
- `flowchart` — nodes and directed edges.

The model no longer sends drawing coordinates or renderer instructions.

## 4. Deterministic compiler

`compile_semantic_whiteboard()`:

- validates step and diagram references;
- generates safe fixed regions within the existing layout contract;
- compiles fraction bars into a rectangle, equal partition lines, segment
  rectangles, labels, partition metadata, and runtime highlight cues;
- compiles rectangles, circles, coordinate graphs, number lines, equation
  steps, and flowcharts into existing `DrawingAction`/`DiagramIntent` schemas;
- calculates graph point positions from semantic bounds;
- preserves labels and deterministic action ordering;
- produces identical output for identical input;
- fails safely on unknown types, bad counts, missing values, or out-of-bounds
  points;
- passes the existing `validate_whiteboard` semantic and geometry checks.

The existing renderer remains unchanged and independent of Groq.

### Compatibility

- Existing low-level `WhiteboardPlan` payloads remain valid.
- The Whiteboard Director uses semantic schema in the production planning
  pipeline.
- A compatibility adapter accepts a validated legacy low-level payload when a
  legacy client/test supplies one.
- Existing authored planning fixtures and offline workflows remain compatible.

## 5. Agent responsibilities

- **Whiteboard Director:** chooses teaching steps/content and semantic visual
  type; no coordinate calculation.
- **Semantic compiler:** derives layout, primitives, partitions, labels, and
  highlights.
- **Visual Design Agent:** selects visual emphasis from the compiled plan.
- **Renderer:** draws validated primitives deterministically.

The previous full-plan JSON is not resent; continuity context is supplied as a
compact summary.

## 6. Token measurements

Representative fractions scene:

| Stage/version | Prompt chars | Schema chars | Approx. prompt tokens |
| --- | ---: | ---: | ---: |
| Old whiteboard | 7,131 | 6,617 | 3,437 |
| Semantic whiteboard | 3,428 | 1,013 | 1,110 |
| Reduction | — | — | **~68%** |

Additional controls retained/added:

- per-stage completion budgets (planner 2,800, script 2,400, whiteboard 4,096
  legacy / 1,800 semantic, visual 1,800);
- compact previous whiteboard summary instead of full plan JSON;
- TPM sliding-window pacing before requests/retries;
- TPM and daily quota failures stop the run without repeated retries;
- usage capture exposed through `--usage-json`.

## 7. Validation and fallback behavior

Strict validation remains for:

- unknown diagram types;
- invalid partition/selected counts;
- out-of-bounds graph points;
- missing labels/relationships;
- malformed geometry;
- unsafe regions/overlaps;
- unknown narration segments;
- invalid mathematical content.

Optional presentation fields (`continuity`, `handwriting`, `highlights`) may be
normalized to empty/fresh-board defaults. Presentation-only unknown keys are
stripped only where they cannot change teaching content.

If a model produces a parsed plan with invalid diagram semantics, the Whiteboard
Director may remove non-writing geometry and compile only validated text/equation
actions. The fallback must pass the same validator; it is not a bypass. The
fallback is noted in the plan presentation notes.

## 8. Regression tests

Added:

- semantic compiler tests for all supported diagram types;
- deterministic fraction-bar partition count and positions;
- invalid partition/selected-count rejection;
- coordinate graph bounds rejection;
- unknown diagram type rejection;
- legacy low-level plan compatibility;
- semantic schema compactness/no low-level geometry;
- semantic Whiteboard Director end-to-end compile;
- actual invalid fraction-bar live fixture and validated text-only fallback;
- missing continuity normalization;
- presentation-only metadata filtering;
- script correction retry.

Final suite:

```text
pytest -q
551 passed, 3 dependency-deprecation warnings
```

(If the count changes before commit, this report will be updated.)

## 9. Offline video verification

Command:

```bash
python scripts/run_educational_benchmark.py \
  --mode render --case fractions-core --case geometry-area \
  --case coordinate-graph \
  --output-dir artifacts/wh_rel --run-id semantic-check
```

Results:

```text
3 cases
0 critical failures
0 failed checks
5 warnings
ready_for_educational_use_after_review: 3
```

MP4s:

- `artifacts/wh_rel/semantic-check/fractions-core/artifacts/jobs/bench-fractions-core/final/final.mp4`
- `artifacts/wh_rel/semantic-check/geometry-area/artifacts/jobs/bench-geometry-area/final/final.mp4`
- `artifacts/wh_rel/semantic-check/coordinate-graph/artifacts/jobs/bench-coordinate-graph/final/final.mp4`

These are authored-plan offline renders with real local TTS, validation,
assembly, FFprobe/decoding checks, and frame inspection. They are **not** live
Groq evidence.

## 10. Groq status and readiness

No live call was made in this milestone. The last actual provider evidence was:

```text
TPD Limit 200000, Used 195004, Requested 7762
Reason: rate_limit_exceeded
```

Therefore a live PDF-to-MP4 attempt was **not currently possible**. No
credentials were printed, no provider was switched, and no retry was attempted.

When quota resets, the next live attempt should:

1. use the semantic Whiteboard Director path already enabled in the pipeline;
2. use a fresh job/output ID;
3. set `AIVG_GROQ_TPM_BUDGET=7000` and `AIVG_LLM_MAX_ATTEMPTS=2` (or 1 if the
   model is stable);
4. run fractions first, one scene if necessary, then geometry only if capacity
   permits;
5. inspect diagnostics if the model returns invalid semantic data;
6. verify final MP4 with FFprobe, decoding, frames, and the educational
   benchmark;
7. record token usage/cost and provider/model/prompt versions.

## 11. Remaining limitations

- The original milestone had no live semantic MP4; section 13 records the later
  live Qwen v10 MP4 and its curated benchmark result.
- Semantic coordinate/number-line/flowchart layouts are deterministic but have
  not been visually reviewed by a teacher.
- Fraction-bar labels and selected-part highlighting are compiler-derived and
  still need human visual review.
- Unknown semantic diagram types intentionally fail rather than degrade.
- Human review and learner study remain pending.
- OCR remains unavailable.

## 12. Files changed

- `src/ai_video_generator/whiteboard/semantic_plan.py`
- `src/ai_video_generator/agents/whiteboard/whiteboard_director_agent.py`
- `src/ai_video_generator/agents/scene_planning/prompts.py`
- `src/ai_video_generator/whiteboard/diagram_intent.py`
- `src/ai_video_generator/services/pipeline_factory.py`
- tests listed above and `docs/whiteboard_reliability_milestone_report.md`
EOF
## 13. Visual reliability follow-up (2026-11-19)

The live Qwen v8 run exposed a compiler-level layout collision even though the
technical pipeline completed. The follow-up work is documented here because it
changes the semantic compiler and validation layer.

### 13.1 Root cause

- Every semantic diagram was compiled into the same `diagram` region.
- Each diagram compiler used fixed absolute coordinates, so a fraction bar and
  number line occupied the same pixels.
- Diagram labels were emitted as ordinary `write_text` actions and slotted
  against geometry.
- The content region was only `0.07` high and the summary region `0.10` high,
  which could not hold the generated explanations.
- Long Visual Agent `exact_text` duplicated narration into a supplementary text
  block.
- Raw LaTeX from the model (`\frac{1}{5}`) was rendered literally.

### 13.2 Deterministic safeguards

- `whiteboard/text_metrics.py` measures text with the renderer's reference
  canvas, fonts, indentation, and line spacing.
- `compile_semantic_whiteboard()` allocates one explicit region per diagram and
  maps each diagram's local coordinates into its own area.
- Fraction and number-line labels are action labels placed by the renderer's
  collision-aware label placer, not text slots.
- `layout.text_overflow`, `layout.region_collision`,
  `layout.action_outside_region`, and `diagram.region_collision` are structured
  validation errors for strict plans.
- Required diagram labels that cannot be placed cause a provider error instead
  of disappearing silently.
- Simple LaTeX fractions are normalized to plain text; duplicate equation steps
  are removed.
- A fraction-addition formula stated in narration is rendered as a plain equation
  when the model omits the symbolic form.
- A fraction bar adds the deterministic caption `N equal parts` when the
  narration does not already state it.
- PDF page IDs (`src-p1`) resolve to authored benchmark IDs (`src-frac-1`) only
  when page number and section title match.

### 13.3 Regression evidence

- `tests/fixtures/semantic_fraction_collision.json` reproduces the previous
  scene-1 collision.
- The fixture compiles to `diagram-1` and `diagram-2`, non-overlapping, and
  renders at 640x360 without a required-label failure.
- New tests cover text overflow, overlapping diagram regions, LaTeX
  normalization and deduplication, equation derivation, equal-parts captions,
  and PDF-ID provenance aliases.
- Full suite: **567 passed**, 3 dependency warnings.

### 13.4 Live Qwen v10 result

- Job: `qwen-fractions-visual-v10-20261119`
- MP4: `artifacts/jobs/qwen-fractions-visual-v10-20261119/final/final.mp4`
- 640x360, 12 fps, H.264/AAC, 30.698 s, 863,319 bytes
- FFmpeg full decode: zero errors
- Curated `fractions-core` benchmark: `ready_for_educational_use_after_review`,
  **0 failed checks**, 5 warnings, 0 critical failures
- Frame inspection: no text/region collision; formula `1/5 + 2/5 = 3/5` is
  visibly rendered as plain text; fraction bar has five equal parts and three
  highlighted parts with a `3/5` label.

### 13.5 Bounded failure

A later Qwen attempt (`qwen-fractions-visual-v11-20261119`) was rejected by the
existing duration validator: scene 2 target `28.571 s`, measured `32.166 s`,
delta `3.595 s` beyond the `3.0 s` failure tolerance. No MP4 was produced. This
is recorded as model variance; the validator was not weakened.

### 13.6 Remaining limitations

- Qwen v10 introduced a `3/5` illustrative fraction in scene 1 that is not
  verbatim in the page-1 source. It is mathematically consistent but should be
  reviewed for source fidelity.
- Display text is shortened with ellipsis when the model emits long
  narration-like prose; the full text remains in the narration audio.
- The curated benchmark warnings remain: symbolic formula narration, partial
  `common denominator` wording, objective wording, TTS duration variance, and
  OCR-unavailable page 3.
- Human visual and pedagogical review remains required.

## 14. OpenCode Go reliability follow-up (2026-11-20)

OpenCode Go (`deepseek-v4.1-flash`) replaced local Qwen as the default planning
provider. The renderer, compiler, provenance, and pacing fixes below were
validated with three real cloud-generated lessons.

### 14.1 Compiler and renderer fixes

- Nested LaTeX text wrappers and square roots are normalized before rendering:
  `\frac{\text{a}}{\text{b}}` becomes `a/b` and `\sqrt{25}` becomes `sqrt(25)`.
- Superscript characters are normalized to caret notation (`3²` → `3^2`).
- Point labels use diagonal fallback slots, so an origin label `(0,0)` can sit
  clear of both axes instead of failing required-label placement.
- Consecutive equivalent equation steps are merged deterministically, for
  example `3^2 + 4^2` plus `9 + 16 = 25` becomes `3^2 + 4^2 = 25`.
- Diagram action IDs are collision-safe when a scene contains two diagrams of
  the same type (two fraction bars previously produced duplicate `bar1`,
  `segment1`, ... IDs).
- Generated axis ticks are excluded from provenance claims; plotted points,
  labels, equations, and authored values remain classified.

### 14.2 Evaluator and pacing fixes

- Number words and digits compare equivalently (`six`/`6`, `twenty-four`/`24`).
- Operator prefixes normalize `×` and `÷`, avoiding false contradictions such
  as reading `÷ 2 = 12` as `2 = 12`.
- The pacing model (`flite_calibrated_v2`) adds a numeric-token feature and was
  refit on 13 measured flite narrations; RMSE is 0.60 s. The 3.0 s duration
  failure tolerance was not changed.
- Provenance counts are recomputed by the evaluator when runtime visible text
  differs from the planning artifact; the mismatch is reported as a warning.

### 14.3 Final live results

| Case | Job | Result | Failures | MP4 |
| --- | --- | --- | --- | --- |
| Fractions | `opencode-fractions-v5-20261120` | ready after review | 0 | 26.773 s |
| Geometry | `opencode-geometry-v3-20261120` | ready after review | 0 | 25.600 s |
| Coordinate | `opencode-coordinate-v6-20261120` | ready after review | 0 | 31.274 s |

All three MP4s decoded with zero FFmpeg errors. Final-run provenance had zero
unsupported statements and zero source-ID errors.

### 14.4 Remaining limitations

- Geometry uses a rectangle diagram but still has no triangle shape; the
  triangle area formula is rendered correctly as an equation.
- Requested-target duration deltas remain warnings in some scenes even when
  predicted-vs-measured runtime deltas pass the failure tolerance.
- The persisted provenance report can lag runtime visible text; the evaluator
  recomputes and warns instead of silently accepting the stale counts.
- Page 3 OCR remains unavailable, and no human pedagogical review was done.
