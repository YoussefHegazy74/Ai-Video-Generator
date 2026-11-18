# Semantic Diagram Planning & Whiteboard Layout Milestone Report

**Follow-up:** highlight/label/fraction quality policies are implemented in
`docs/semantic_diagram_quality_policy_report.md`. Policy-1.0 behavior described
here remains backward-compatible.

**Date:** 2026-11-18
**Branch:** `integration/full-team-integration`
**Starting commit:** `f8a516a`
**Status:** semantic diagram contracts, deterministic validation, safe-area
layout, label-position plumbing, tests, and two inspected rendered artifacts
completed. Fraction-bar/flowchart/graph live probes were blocked by the Groq
daily token quota; their contracts and validation are covered offline.

## 1. Root causes found

1. **Caption overlap was a three-layer mismatch.**
   - The Whiteboard Director could declare a `content` or `caption` region at
     `y=0.9`.
   - Validation had no knowledge of the renderer's reserved bottom 16%.
   - The renderer lifted bottom-band text slots to its internal safe bottom with
     no shared region contract, which could place the lifted text over a diagram.
2. **Diagram correctness was inferred from narration.** The previous validator
   counted radial endpoints and used phrase matching such as "quarter"; it did
   not know which drawing action represented which object, label, partition, or
   highlight.
3. **Labels were attached only to actions.** There was no declaration of which
   object a label belongs to or its preferred placement.
4. **The renderer had no semantic metadata.** It could validate individual
   primitives but not that a diagram represented the intended concept.
5. The four-sector live probe generated correct geometry, but the planner had no
   explicit contract to verify that both diameters crossed the center, both
   endpoints reached the boundary, and the diameters were perpendicular.

## 2. New contracts

### Semantic diagram intent

`whiteboard/diagram_intent.py` adds a small, composable, optional contract:

- `DiagramIntent`: id, type, purpose, region, narration segment, source concept,
  objects, relationships, partitions, labels, highlights, invariants.
- `DiagramObject`: object id, role, exact drawing `action_ids`.
- `DiagramRelationship`: connects, directed edge, perpendicular, parallel,
  shared endpoint, contains, partitioned-by, axis; optional `via_object_id`.
- `DiagramPartition`: container object, expected resulting part count, boundary
  object ids, equal-partition flag.
- `DiagramLabel`: text, target object, preferred position, required flag,
  priority.
- `DiagramHighlight`: target object and optional style.
- Invariants: equal partitions, endpoints on boundary, perpendicular diameters,
  shared center, connected nodes, axis labels, closed shape.

`WhiteboardPlan` now carries optional `diagrams` and `layout_contract` fields.
Legacy plans without either field remain valid.

### Shared layout contract

`whiteboard/layout_contract.py` defines one source of truth:

- horizontal safe area `[0.03, 0.97]`;
- vertical safe area `[0.02, 0.84]`;
- reserved bottom overlay band `(0.84, 1.0]`;
- title band `[0, 0.15]`;
- caption band `[0.72, 0.84]`.

`BoardRegionKind` adds `caption`. The planner prompt, semantic validation, and
renderer now use the same values. `LayoutContract` is the opt-in marker for
strict plans; legacy authored plans retain previous behavior with warnings.

## 3. Deterministic validation

`whiteboard/diagram_validation.py` checks actual drawing actions, not just action
counts:

### Circle partitions
- exactly one circle object and one `draw_circle`;
- square normalized bounding box;
- every boundary object resolves to a line action;
- both endpoints lie on the circle boundary;
- each boundary passes through the center;
- expected diameter count equals `expected_count / 2`;
- equal-partition angle spacing;
- perpendicular-diameter invariant;
- required labels and declared highlights resolve to the correct objects.

### Fraction bars
- one bar rectangle;
- expected boundary count (`parts - 1`);
- each boundary spans the bar and stays inside it;
- equal spacing at expected positions;
- required labels resolve to the bar;
- declared highlights resolve.

### Flowcharts
- at least two nodes and one edge object;
- edge objects use `draw_arrow`;
- declared `directed_edge` relationships connect source/target nodes;
- the arrow starts in the source node and ends in the target node.

### Graphs
- at least two axes and a point/curve;
- axis/point labels are optional warnings when absent;
- declared labels and highlights must resolve.

### Geometry
- declared perpendicular, parallel, and shared-endpoint relationships are checked
  from actual line vectors/endpoints.

### Layout
- strict plans reject regions and geometry in the reserved bottom band, outside
  horizontal safe bounds, or above the safe top;
- caption regions are checked against `[0.72, 0.84]`;
- legacy plans receive explicit warnings instead of silent rendering-time
  movement.

All findings are typed with `error` or `warning` severity and actionable paths.
The renderer never fabricates missing actions or geometry.

## 4. Label placement

- Labels remain attached to drawing actions, but semantic declarations identify
  the target object and preferred position (`above`, `below`, `left`, `right`,
  `inside`).
- The runtime adapter maps the highest-priority declared label to the target
  action as `DrawingActionSpec.label_position`.
- The renderer tries the preferred position first, then deterministic fallback
  candidates, rejecting boxes that collide with text, geometry, existing labels,
  the title band, or the bottom overlay.
- If no safe candidate exists, the label is skipped rather than placed
  arbitrarily.
- Legacy actions without label metadata keep the previous fallback order.

## 5. Cross-scene continuity

The existing `ContinuityPlan` supports:

- `fresh_board`;
- `continue_board` with validated carry-over action ids;
- `clear_regions` with validated region ids.

Validation rejects unknown carry-over/clear ids, carried erase actions, and
actions from cleared regions. The deterministic renderer is still scene-local:
carry-over is a planning/validation contract, not a persistent whiteboard state
renderer. Object-level update/removal states remain future work.

## 6. Bottom-safe behavior

New plans include `layout_contract` and must keep content/diagram regions above
`y=0.84`. Captions use the `caption` region kind inside `[0.72, 0.84]`.
The live semantic four-sector plan used:

- title `y=0.02..0.14`;
- diagram `y=0.16..0.66`;
- caption `y=0.74..0.82`.

The resulting frame has no caption/diagram overlap. Legacy plans without the
contract receive `layout.legacy_region_in_reserved_band` warnings, and the
renderer reports the unsafe text region in generation warnings instead of
silently moving it.

## 7. Testing

```text
python -m pytest -q                 438 passed in 16.40s
python -m compileall -q ...         passed
import walk                         passed (126 modules)
pyflakes                            passed
git diff --check                    passed
```

New tests cover:

- semantic contract round-trip and schema acceptance;
- four-sector missing diameter, off-circle endpoints, non-perpendicular
  diameters, missing labels, missing highlights;
- fraction-bar correct fifths, wrong boundary count, uneven spacing, missing
  labels;
- flowchart directed-edge requirements;
- coordinate graph axis/point requirements;
- geometry perpendicular relationships;
- strict caption placement and legacy compatibility;
- runtime label-position mapping;
- existing long-title, circle-diameter, round-highlight, and label-collision
  renderer regressions.

## 8. Live Groq results

Provider: Groq, model `openai/gpt-oss-120b`.

### Four-sector semantic plan

`artifacts/pdf_runs/live-four-sectors/`

- 3 successful structured responses (Script, Whiteboard, Visual);
- 9 bounded retries (malformed output and TPM/429 limits);
- LessonPlan reused from the verified PDF cache;
- Whiteboard output included `layout_contract` version 1.0 and a
  `circle_partition` diagram;
- declared circle, two diameters, perpendicular/shared-center invariants,
  expected 4 sectors, and 3 highlights;
- validation: valid; one non-blocking warning that the model did not declare a
  circle label.

### Primary PDF lesson

The previously verified PDF lesson was re-rendered from cached planning with
0 LLM calls and inspected again after the layout changes.

### Blocked live probes

Fraction-bar live planning was attempted with the correct semantic prompt:

- first attempt: 3 successful earlier calls but the daily quota was nearly
  exhausted (192,590/200,000 tokens);
- fallback `gpt-oss-20b`: provider `json_validate_failed` after bounded retries;
- no fraction-bar artifact was produced or claimed.

Flowchart, coordinate-graph, and geometry live probes were not run because the
daily quota was exhausted. Their contracts and validation are covered by
deterministic tests.

## 9. Rendered artifacts inspected

### Primary PDF lesson

`artifacts/jobs/live-pdf-mini-9/final/final.mp4`

- 626,198 bytes; 26.218 s; H.264 640x360@12; AAC 48 kHz stereo;
- decode clean; mean volume -25.0 dB, max -5.1 dB;
- quality report warning (duration target delta and page-3 OCR warning);
- frames show clean title, body, equation above a five-part fraction bar, labels
  below geometry, marker highlight, no caption overlap.

### Four-sector semantic diagram

`artifacts/jobs/live-four-sectors-v2-1/final/final.mp4`

- 548,658 bytes; 25.045 s; H.264 640x360@12; AAC 48 kHz stereo;
- scene 20.0 s, validated;
- quality report warning only for the undeclared circle label;
- frames show a true circle, two perpendicular diameters, exactly four equal
  sectors, and a caption safely above the overlay.

Visual defects remaining in this probe:

- the model declared highlights on the circle and both diameters; the renderer
  correctly honors them, producing a double-ring/circle plus boxes around the
  diameters. Highlight selection is a planning-quality issue, not geometry.
- no semantic label was declared; the caption text still says `1/4`, but it is
  not declared as an object label. This is a non-blocking warning under the
  current policy.

## 10. Performance

| Case | Measurement |
| --- | --- |
| Full test suite | 16.40 s for 438 tests |
| Four-sector semantic planning-only run | ~117 s including 9 retries |
| Four-sector cached render + assembly | ~15 s |
| Primary PDF cached render + assembly | ~16 s |

Semantic validation is pure Python and runs in microseconds per plan; it adds no
media/network cost.

## 11. Remaining limitations

1. **Live provider quota** blocked fraction-bar/flowchart/graph/geometry live
   probes. Offline validation is complete; live evidence is limited to the
   primary PDF lesson and four-sector probe.
2. **Circle labels** are currently a warning when absent, not a blocking error.
   The contract supports required labels and fraction bars require them.
3. **Highlight selection quality**: the model can over-highlight construction
   geometry. Add a highlight-policy validation rule or prompt refinement.
4. **Cross-scene rendering**: continuity is validated as carry-over/clear
   metadata but the renderer remains scene-local.
5. **Flowchart/graph completeness** is structural, not a full semantic proof of
   mathematical correctness.
6. **Legacy layout** can still produce caption-over-diagram behavior; it now
   emits validation and generation warnings instead of being silent.
7. **Label priority** selects the declared label mapped to an action, but does
   not globally reorder all label rendering by priority.

## 12. Recommended next milestone

Add a **diagram/highlight policy layer** and **live multi-scene semantic
verification**:

- reject or down-rank highlights on construction lines unless explicitly
  requested;
- require declared labels for circle partitions in a staged rollout;
- run the offline fraction-bar, flowchart, graph, and geometry fixtures through
  the live provider when quota is available;
- add persisted cross-scene whiteboard object state only after the scene-local
  contract is stable.
