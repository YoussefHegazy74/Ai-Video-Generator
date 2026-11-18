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

- No live semantic MP4 exists yet; quota remains the blocker.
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