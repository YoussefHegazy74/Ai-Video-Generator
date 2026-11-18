# Educational Intelligence & Video Quality Benchmark Report

**Date:** 2026-11-18  
**Branch:** `integration/full-team-integration`  
**Base HEAD at mission start:** `6707f99`  
**Benchmark version:** `1.0.0`  
**Implementation:** committed with this report on the same branch.

No push, merge, reset, rebase, clean, or history rewrite was performed. `.env`
and credentials were not read or committed. Generated benchmark videos, caches,
frames, and evaluation artifacts remain outside Git.

## 1. Executive summary

The project can now answer a narrower, evidence-backed question than “did the
pipeline render a video?”:

> Which educational requirements does this generated lesson actually satisfy,
> which fail, and which still require a human?

Implemented:

- a versioned 12-case, source-grounded educational benchmark;
- deterministic math, source-claim, objective-coverage, worked-example,
  narration, agent-consistency, visual, and video-integrity validators;
- exact objective-to-scene coverage metadata in the planning contract;
- stronger planner/script/whiteboard/visual prompt requirements and new prompt
  versions;
- actual final-MP4 frame extraction and inspection;
- separate per-dimension results and a publication gate without an opaque
  single score;
- quality-gate reporting in the existing PDF workflow quality report;
- reproducible JSON and Markdown benchmark reports.

Nine representative authored-plan cases were rendered end to end with the real
deterministic renderer, real local flite TTS, validation, assembly, and final
MP4 frame inspection:

```text
9 cases
0 critical failures
0 failed checks
19 warnings
9 ready for educational use after review
```

A cached authored demo case was also evaluated separately and correctly failed
its objective gate because the cached lesson plan declares no learning
objectives. A real PDF dry run extracted `src-p1` and `src-p2` from
`examples/mini_lesson.pdf` and preserved the page-3 OCR warning.

No live LLM planning call was made. Groq quota remains known-exhausted, so no
quota retry was attempted. Offline authored renders and cached artifacts are
labelled separately from live planning.

## 2. Educational quality framework

The framework evaluates seven independent dimensions plus video integrity. A
high visual result cannot compensate for an incorrect or unsupported claim.

| Dimension | Main deterministic checks |
| --- | --- |
| `subject_accuracy` | math checks, required facts, forbidden claims, false arithmetic equalities, formula presence |
| `source_fidelity` | essential concepts, expected source-ID survival, source PDF existence, forbidden unsupported claims |
| `objective_coverage` | declared objectives, objective-to-scene mapping, taught evidence, extra plan objectives |
| `explanation_quality` | worked-example steps/final answers, repeated narration, short narration, overload, symbol context, summary |
| `visual_pedagogy` | expected diagram kind/labels/relationships, source figures, visual relevance, runtime visual validation |
| `narration_quality` | presence, length, duplicates, pacing, target/measured duration |
| `agent_consistency` | lesson/runtime scene identity, planning completeness, key-point provenance, formula consistency |
| `video_integrity` | probe, streams, codecs, duration, audio non-silence, black frames, scene order, sampled frames, edge clipping, source-figure presence |

Status values are:

- `pass`
- `warning`
- `fail`
- `needs_review`
- `not_applicable`

There is deliberately **no aggregate numeric score**. Each dimension reports
its checks, evidence, and summary. The overall gate is:

| Overall result | Condition |
| --- | --- |
| `rejected` | Any critical failure (wrong answer, forbidden claim, corrupt/missing required video, etc.) |
| `needs_revision` | Any non-critical failure |
| `needs_human_review` | No failures but at least one item cannot be verified automatically |
| `ready_for_educational_use_after_review` | Warnings only |
| `ready_for_review` | All automated checks pass |

“Ready” does not mean proven learning effectiveness. A learner study is still
required for that claim.

## 3. Deterministic mathematics

`education/mathcheck.py` supports explicit, bounded problem types:

- rational arithmetic and fraction equivalence;
- one-variable linear equations, including variables on both sides;
- expression substitution;
- rectangle area/perimeter, triangle area, circle area/circumference;
- coordinate distance;
- triangle angle sums;
- percentages;
- common metric unit conversions;
- equation chains with checked intermediate transformations.

Unsupported theorem proving, ambiguous notation, or unsupported problem kinds
return `needs_review`. They are never labelled correct by model agreement.

False standalone arithmetic equalities in narration or visible text are hard
failures. The detector avoids treating the `3 = 11` fragment of `2*x + 3 = 11`
as a standalone equation and skips percentage notation such as `0.5 = 50%`.

## 4. Benchmark dataset

Location: `benchmarks/educational/v1/cases.json` + `README.md`.

Version `1.0.0`, suite `core`, 12 cases:

1. `fractions-core` — fraction parts and addition with like denominators.
2. `algebra-linear` — two-step linear equation and substitution check.
3. `geometry-area` — rectangle and triangle area.
4. `coordinate-graph` — ordered pairs and coordinate distance.
5. `cs-loop` — accumulator initialization and loop trace.
6. `physics-speed` — speed/distance/time and units.
7. `source-figure-circle` — source figure divided into four equal parts.
8. `worked-example-equation` — fractional coefficient with checked steps.
9. `multi-concept-fraction-decimal-percent` — equivalent representations.
10. `pdf-mini-lesson` — real text PDF from `examples/mini_lesson.pdf`.
11. `ocr-mixed` — OCR-dependent source case; not run when OCR is unavailable.
12. `cached-demo-fractions` — cached authored demo baseline with known missing
    objective declarations.

Each case records source excerpts, expected objectives, essential concepts,
required facts and source evidence, formulas, deterministic math checks, worked
examples, diagrams/labels, progression, provenance, acceptable additions, known
failure cases, and forbidden claims. Runnable cases also contain an authored
media scene specification.

The dataset is not “whatever the model generated.” Expected answers were written
from the supplied sources and checked with deterministic math.

## 5. Agent and contract improvements

### Planning contract

`SceneBrief` now supports `covered_objectives`, an optional tuple of exact
learning-objective texts taught by that scene. Existing plans remain valid with
an empty tuple.

`LessonPlan` rejects a scene that claims an objective not declared by the lesson.
The planner schema exposes an optional `covered_objectives` array. Planner
validation:

- rejects unknown objective text;
- warns when a declared objective is not explicitly mapped to any scene;
- warns when supplied source excerpts are unused.

This provides real objective-to-scene evidence instead of inferring coverage
only from vocabulary.

### Prompt versions

| Agent | Version | Added emphasis |
| --- | --- | --- |
| Lesson Planner | `1.1.0` | explicit objective mapping, define terms before use, distinguish source facts/derived explanations/examples |
| Script | `1.2.0` | define symbols, show reasoning steps, avoid filler/repetition, keep narration and formulas consistent |
| Whiteboard Director | `1.5.0` | educational purpose, labels, consistency, no decoration/overcrowding |
| Visual Design | `1.1.0` | semantic correctness/legibility over decoration, no irrelevant labels/highlights |

### Renderer completion hold

Frame inspection showed progressive formulas/text completing too close to the
final frame. Renderer version `deterministic-whiteboard-4` completes progressive
content at 88% of the scene and holds it for the final 12%. This improves
readability without claiming word-level synchronization.

## 6. Video-level evaluation

`education/video_eval.py` inspects the actual final MP4, not only JSON plans:

- FFprobe duration, codecs, resolution, FPS, streams;
- assembly-manifest duration and scene order;
- black-frame coverage;
- three reproducible frames per scene: 10%, 50%, 88%;
- blank/near-blank frame detection;
- left/right/top edge-ink ratio, excluding the reserved bottom band;
- source-figure region comparison against the original asset using normalized
  renderer coordinates and mean absolute pixel difference;
- saved frames under `jobs/<id>/quality/evaluation/<run_id>/frames/`.

Frames are reproducible and remain under ignored `artifacts/` or disposable
benchmark output roots.

## 7. Quality gates and existing quality reports

The benchmark runner exits according to:

- `--fail-on critical` (default): block on wrong answers, forbidden claims, or
  corrupt/missing required video;
- `--fail-on failure`: block on any failed check;
- `--fail-on none`: report only.

The existing PDF quality report now includes `education.*` dimensions in its
checks and coverage. It adds `coverage["education"]` and
`coverage["quality_gate"]` (`blocked`, `review_required`, `passed`), preserving
the existing report schema while making educational failures visible.

Subjective or fuzzy judgements are warnings or `needs_review`, not silent hard
blockers.

## 8. Offline rendered benchmark results

Command:

```bash
PYTHONPATH=src python scripts/run_educational_benchmark.py \
  --mode render --output-dir /tmp/opencode/benchmark-final --run-id final-core
```

Mode is recorded as `offline_render_authored_plan`: authored plans, real local
deterministic rendering, real flite TTS, real validation/assembly, and real MP4
inspection. It is **not** a fresh live LLM planning run. Every case record also
contains provider/model, prompt/schema versions, cache status, input hash, mode,
and start/end timestamps so offline, cached, and future live results remain
distinguishable.

| Case | Overall | Failed | Warnings | Video |
| --- | --- | ---: | ---: | --- |
| fractions-core | ready after review | 0 | 1 | pass |
| algebra-linear | ready after review | 0 | 3 | pass |
| geometry-area | ready after review | 0 | 2 | pass |
| coordinate-graph | ready after review | 0 | 2 | pass |
| cs-loop | ready after review | 0 | 2 | pass |
| physics-speed | ready after review | 0 | 4 | pass |
| source-figure-circle | ready after review | 0 | 1 | pass |
| worked-example-equation | ready after review | 0 | 2 | pass |
| multi-concept-fraction-decimal-percent | ready after review | 0 | 2 | pass |

Totals: **0 critical failures, 0 failed checks, 19 warnings, 9/9 ready for
educational use after review.**

Warning examples are intentionally visible:

- narration describes a formula in words rather than speaking the symbolic form
  verbatim;
- an essential concept is only partially matched by vocabulary;
- final-scene summary wording is weak.

These warnings do not hide hard failures. During development the benchmark
caught and corrected real issues:

- narration overran target durations;
- source excerpts did not explicitly introduce declared concepts;
- geometry labels did not match what was actually drawn;
- source figure assets were not copied into the media job;
- formulas completed too late in the scene to be readable at the sampled end.

## 9. Cached and PDF evidence

### Cached authored demo

```bash
python scripts/run_educational_benchmark.py \
  --mode cached --case cached-demo-fractions --no-video
```

Result: `needs_revision`, 0 critical, 1 failed check, 2 warnings.

Hard failure:

- `objective.declared`: the cached lesson plan declares no learning objectives.

This is the intended baseline: cached artifacts are not automatically promoted
to high quality.

### Real PDF extraction

```bash
python scripts/run_pdf_to_video.py \
  --pdf examples/mini_lesson.pdf --pages 1-2 --dry-run
```

Result: `dry_run`, document `mini_lesson`, pages `1-2`, excerpts `src-p1` and
`src-p2`, warning:

> Page 3 has no extractable text; it may be scanned or image-only and require OCR.

## 10. Actual frame inspection

Frames were opened and inspected directly, not only summarized from JSON.

- Geometry end frame showed the complete rectangle and `Area = 6 * 4 = 24`
  after the completion-hold fix.
- Source-figure frame showed the original circle graphic beside the explanation,
  with caption and provenance retained.
- Algebra and other frames showed complete equations, readable titles, and no
  black/blank sampled frames.
- Final videos had H.264 video, AAC audio, valid duration, and no black-frame
  intervals above the warning threshold.

## 11. Performance and cost

Measured on this local host for the final core run (640×360, 12 fps, real flite
TTS, no network/paid calls):

| Case | Render seconds | Evaluation seconds | MP4 seconds | Scenes |
| --- | ---: | ---: | ---: | ---: |
| fractions-core | 11.96 | 0.78 | 21.70 | 2 |
| algebra-linear | 12.74 | 0.79 | 22.85 | 2 |
| geometry-area | 9.71 | 0.74 | 17.02 | 2 |
| coordinate-graph | 9.75 | 0.74 | 17.51 | 2 |
| cs-loop | 10.59 | 0.75 | 18.52 | 2 |
| physics-speed | 9.93 | 0.76 | 16.19 | 2 |
| source-figure-circle | 5.98 | 0.44 | 8.43 | 1 |
| worked-example-equation | 12.48 | 0.81 | 22.59 | 2 |
| multi-concept-fraction-decimal-percent | 14.03 | 0.77 | 26.69 | 2 |

Total rendered media time: about 171.5 seconds. Evaluation is under 1 second per
case on this host and makes no model calls. Per-case `stage_seconds` is
recorded from timestamped progress transitions; TTS is included inside scene
generation and is not separately instrumented, and the final stage may lack a
closing transition. Frame extraction is the main
evaluation cost; deterministic validators are negligible.

No paid provider call was made, so token cost is zero for this run. No memory
profiling was added; peak memory was not measured.

## 12. Test results

```text
pytest -q
529 passed, 3 dependency-deprecation warnings
```

New benchmark tests cover:

- dataset version/subject/case integrity;
- deterministic math pass/fail/needs-review behavior;
- false-equality detection and percentage exclusion;
- case compilation into lesson/scene contracts and source figures;
- dimension evaluation and missing-artifact honesty;
- missing/duplicate narration, duration overflow, objective failure;
- forbidden/source-claim failures;
- final MP4 probe, frame extraction, and streams.

Static checks:

```text
python -m compileall -q src tests examples scripts
node --check web/assets/app.js
node --check web/assets/i18n.js
git diff --check
```

The web UI was not changed by this milestone beyond existing behavior, but JS
syntax was rechecked because the full suite includes web tests.

## 13. Live provider status

Not attempted in this milestone.

Reasons:

- prior Groq daily quota was already exhausted;
- the mission explicitly prohibits repeatedly retrying known quota failures;
- offline/cached/deterministic work is complete and distinguishable.

Results are therefore labelled:

- `offline_render_authored_plan`;
- `cached_artifacts`;
- `dry_run` for PDF extraction;
- no `live_planning` result.

A future live run must record provider, model, prompt versions, input hash,
timestamps, token usage/cost, and repeat at least two independent generations
for selected cases.

## 14. Known limitations

- Deterministic math covers only explicitly supported problem types.
- Source-claim checking is keyword/keyword-group based against curated facts; it
  does not prove every sentence in a lesson.
- Objective coverage combines explicit `covered_objectives` with lexical
  fallback; paraphrase-heavy objectives may require review.
- Visual checks are deterministic layout/label/pixel signals, not semantic
  diagram understanding.
- Final-video source-figure matching uses a mean-absolute-pixel threshold; a
  drastic compression or overlay change can require human review.
- Narration timing is measured at scene level. No word-level timestamps exist.
- Live LLM consistency and live generation cost are not measured in this run.
- OCR-dependent benchmark coverage exists as a case but was not run because local
  OCR is not installed in the current environment.
- No learner study was conducted. Automated scores are artifact-quality gates,
  not evidence of learning effectiveness.

## 15. How to run

```bash
# List cases
python scripts/run_educational_benchmark.py --list

# Render all authored offline media cases
python scripts/run_educational_benchmark.py --mode render --json

# Evaluate supplied planning/media artifacts
python scripts/run_educational_benchmark.py \
  --mode evaluate --case fractions-core \
  --workflow-dir artifacts/pdf_runs/<run> \
  --job-dir artifacts/jobs/<job>

# Evaluate cached authored artifacts
python scripts/run_educational_benchmark.py \
  --mode cached --case cached-demo-fractions --no-video

# Block on any critical failure (default), any failure, or never
python scripts/run_educational_benchmark.py --fail-on failure
python scripts/run_educational_benchmark.py --fail-on none
```

Outputs:

- `<output>/<run_id>/benchmark_summary.json`
- `<output>/<run_id>/report.md`
- per-case `evaluation.json`
- frames under the job evaluation directory.

## 16. How to add a benchmark case

See `benchmarks/educational/v1/README.md`. At minimum:

1. Add grounded source excerpts.
2. Write expected objectives/concepts/facts from the source.
3. Add supported deterministic math checks.
4. Add forbidden/known-failure cases.
5. Add `media` only if the case should be rendered offline.
6. Run `--list` and the individual case.
7. Do not derive expected answers from generated output.

## 17. Final verification checklist

| Requirement | Status |
| --- | --- |
| Versioned benchmark exists | `1.0.0`, 12 cases |
| Source-grounded cases | all cases have excerpts and expected evidence |
| Deterministic math | supported families + needs-review fallback |
| Objectives map to scenes/evidence | explicit contract + evaluator fallback |
| Agent consistency checked | scene identity, provenance, formula consistency |
| Narration and visuals evaluated together | formula/fact/visual checks + final frames |
| Final MP4 inspected | probe, black/blank, frames, source figure, edge |
| Reports explain failure with evidence | per-check messages/evidence + Markdown report |
| Critical errors cannot silently pass | rejected gate on critical failures |
| Cached/offline/live distinguished | explicit mode labels; live not run |
| Actual end-to-end cases executed | 9 offline authored renders, real TTS/assembly/MP4 |
| Full tests pass | 529 passed |
| Documentation complete | this report + README/architecture/agent/CLI updates |

## Whiteboard reliability follow-up

The semantic whiteboard plan 2.0 and deterministic compiler are documented in
`docs/whiteboard_reliability_milestone_report.md`. Offline benchmark cases
continue to consume the compiled `WhiteboardPlan` contract.
