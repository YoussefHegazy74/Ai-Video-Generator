# Semantic Diagram Quality Policy Report

**Date:** 2026-11-18
**Branch:** `integration/full-team-integration`
**Starting commit:** `1e35e4c`
**Status:** highlight/label/fraction policies, stronger flowchart/graph/geometry
checks, deterministic fixtures, and quality-report categorization implemented.
No new live Groq calls were made because the daily quota was exhausted.

## 1. Architecture changes

The semantic layer now has two policy levels:

- **Layout contract 1.0** — safe-area and structural checks; quality-policy
  findings that would be blocking under 1.1 are reported as warnings. Existing
  historical plans remain loadable.
- **Layout contract 1.1** — quality policy active: construction-line highlights,
  redundant circle outlines, duplicate highlights/labels, and missing required
  circle labels are blocking semantic errors.

New Whiteboard Director prompt: **1.4.0**. It requests contract 1.1, explicit
diagram intent, labels, fraction numerator/denominator/segments, highlight
purpose, and safe layout regions.

## 2. New/changed contracts

### Highlight policy

`DiagramHighlight` now supports:

- `target_object_id`;
- `target_role`;
- `purpose`;
- `instructional`;
- `allow_construction` (explicit override);
- `allow_redundant_style` (explicit override for circle-on-circle);
- `priority`;
- existing `style`.

Deterministic rules:

1. Diameters, partition boundaries, axes, and circle-partition `line` objects
   are construction elements. Circle-partition and fraction-bar line objects are
   also treated as construction.
2. A construction highlight is an error under policy 1.1 unless
   `allow_construction=true`; policy 1.0 gets a warning.
3. A circle-style highlight on a `draw_circle` object is a redundant double-ring
   error under 1.1 unless `allow_redundant_style=true`; policy 1.0 warns.
4. Duplicate declared highlights on the same object are errors under 1.1.
5. Duplicate runtime cues with the same action/style are errors under 1.1.
6. A highlight that may cover an `inside` label produces a warning.
7. Unknown targets, target-role mismatches, and missing cues remain errors.

No valid highlight is removed silently. Explicit override flags preserve
deliberate user/planner choices.

### Label policy

`DiagramLabel` now supports `purpose` in addition to required/optional,
target object, preferred position, and priority.

Rules:

- Missing required labels are blocking.
- Missing optional labels are warnings.
- Unknown targets, wrong-object labels, and duplicate label text/target pairs are
  errors under 1.1; duplicates warn under 1.0.
- Circle-partition labels are blocking under 1.1 and warnings under 1.0, which
  preserves historical artifacts while rolling out the requirement.
- Labels remain renderer-side collision aware; the renderer skips an impossible
  placement rather than placing arbitrarily.
- Labels attached to semantic targets remain inside the target action's safe
  region; strict layout validation checks that region.

### Fraction semantics

`DiagramPartition` now supports:

- `numerator`;
- `denominator`;
- `highlighted_segment_object_ids`.

For a fraction bar:

- denominator must equal the declared part count;
- numerator must not exceed denominator;
- highlighted segment objects must equal the numerator count;
- every segment must use role `segment` and a rectangle/path action;
- segments must stay inside the bar;
- segment widths must match one equal cell;
- segment cell indices must be unique;
- every segment must have a runtime highlight cue;
- the diagram must declare the exact numeric label, e.g. `2/5`.

The `2/5` fixture has five equal parts, four boundaries, two segment objects, two
marker cues, and the `2/5` label.

### Flowcharts

Added optional `start_object_id` and `terminal_object_ids` to `DiagramIntent`.
Validation now checks:

- start/terminal objects exist and are nodes;
- dangling edge objects not used by a directed relationship;
- terminal reachability from the start node through declared directed edges.

Existing node/edge/directed-relationship checks remain.

### Coordinate graphs

`DiagramObject` now supports normalized `plot_x`/`plot_y` for points.
Validation checks:

- each point's drawn center matches its declared plot coordinates within `0.04`;
- missing point coordinates produce a warning;
- `axis_labels` invariant requires declared labels for at least two axes;
- graph objects remain in the declared region.

Axis scales are not inferred; no mathematical correctness is claimed where the
contract does not declare it.

### Geometry

Existing perpendicular/parallel/shared-endpoint validation remains. It validates
only explicitly declared relationships and reports the actual object IDs and
failure reason.

## 3. Backward compatibility

- Legacy plans without semantic metadata remain valid with warnings.
- Semantic plans with layout contract 1.0 keep structural validation and receive
  quality-policy warnings for construction/redundant highlights and missing
  circle labels.
- Plans with layout contract 1.1 receive blocking quality-policy errors.
- The provider schema accepts both contract versions; the prompt asks for 1.1.
- Existing planning artifacts are still readable; no schema field was made
  required in `WhiteboardPlan.from_dict`.

## 4. Offline fixtures and tests

New/expanded deterministic fixtures cover:

1. four-sector circle;
2. fraction bar `2/5`;
3. valid and invalid fraction numerator/denominator/partition/highlight cases;
4. flowchart valid/invalid directed edges, terminals, and dangling edges;
5. coordinate graph points/axis labels and coordinate mismatch;
6. geometry perpendicular relationships;
7. construction and redundant circle highlights;
8. duplicate labels/highlights;
9. strict safe-area caption and legacy unsafe caption;
10. existing text/equation/label/dense renderer regressions.

Test results:

```text
python -m pytest -q                 454 passed in 16.30s
python -m compileall -q ...         passed
import walk                         passed (126 modules)
pyflakes                            passed
git diff --check                    passed
```

## 5. Quality reporting

The PDF quality report now categorizes semantic failures as:

- `planning.highlight_policy`;
- `planning.label_policy`;
- `planning.geometry_semantics`;
- `planning.semantic_structure`;
- `planning.semantic_diagrams`;
- `planning.semantic_warnings`.

Blocking semantic errors are never downgraded to warnings merely to make a report
pass. Policy 1.0 compatibility warnings are explicitly labeled as warnings.

## 6. Live verification

No new live Groq calls were made in this mission. The previous mission recorded a
daily token quota of 192,590/200,000 used; subsequent fraction-bar attempts hit
TPD and `json_validate_failed` with the fallback model. Per operating rules, the
known quota failure was not retried.

Existing live artifacts reused for inspection:

- Primary PDF lesson: `artifacts/jobs/live-pdf-mini-9/final/final.mp4`;
- four-sector semantic probe:
  `artifacts/jobs/live-four-sectors-v2-1/final/final.mp4`.

The four-sector probe remains a **1.0-contract** plan. Under the new policy it is
still valid but reports warning-level construction/redundant highlight findings:

- circle-style highlight on the circle (potential double ring);
- box highlights on both diameter construction lines;
- no declared circle label.

These are exactly the quality issues policy 1.1 blocks. A new live 1.1 probe is
pending quota availability.

## 7. Known limitations

- No live policy-1.1 artifact yet; quota blocked.
- Highlight policy is deterministic but semantic purpose is model-declared; it
  cannot prove a highlight is pedagogically ideal.
- Label collision handling is renderer-side; planning validation only checks
  declarations, targets, and safe regions.
- Fraction segment geometry is planar rectangle/path based; curved or radial
  sector segments are not yet modeled.
- Graph scales are not inferred; only declared normalized point positions and
  labels are checked.
- Flowchart decision-node semantics are not a separate role; terminals/start are
  validated when declared.
- Cross-scene rendering remains scene-local.

## 8. Commands

```bash
python -m pytest -q
python -m compileall -q src tests examples scripts
python examples/scene_planning_integration.py
python scripts/evaluate_job.py \
  --workflow-dir artifacts/pdf_runs/live-four-sectors \
  --job-dir artifacts/jobs/live-four-sectors-v2-1 --json
python scripts/run_pdf_to_video.py --pdf examples/mini_lesson.pdf \
  --pages 1-2 --duration 20 --max-scenes 1 --planning-only --reuse-planning
```

## 9. Git status at report creation

Changes are source-level and uncommitted at the time of writing; the final
commit is reported in the conversation after verification. `.env` remains
ignored and no generated media is tracked.
