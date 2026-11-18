# Educational Benchmark v1

Version: **1.0.0**  
Suite: **core**

This directory contains curated, source-grounded expectations for the
educational benchmark. Expected answers are authored from the supplied source
material, not copied from model output.

## Files

- `cases.json` — versioned benchmark schema, suite metadata, and 12 cases.

## Case fields

| Field | Meaning |
| --- | --- |
| `case_id` | Stable benchmark identifier. |
| `subject` / `difficulty` | Subject area and intended learner level. |
| `source` | Source text or PDF path, document ID, and grounded excerpts. |
| `expected_objectives` | Objectives the lesson must teach. |
| `essential_concepts` | Concepts that must survive into the lesson. |
| `required_facts` | Source-backed facts with evidence keywords. |
| `required_formulas` | Exact formulas/labels expected in narration and/or visuals. |
| `math_checks` | Deterministic arithmetic, algebra, geometry, coordinate, percentage, or unit checks. |
| `worked_examples` | Required intermediate steps and final answers. |
| `expected_diagrams` | Diagram kind, required labels, and relationships. |
| `expected_scene_progression` | Expected teaching order. |
| `expected_source_ids` | Provenance that must survive into planning/scenes. |
| `acceptable_generated_additions` | Additions allowed if they do not change facts. |
| `known_failure_cases` | Known wrong answers or pedagogical failure modes. |
| `forbidden_claims` | Exact/lexical claims that trigger a hard failure. |
| `media` | Optional authored scene specification for offline media rendering. |
| `default_workflow` | Optional cached artifact directory for cached evaluation. |

## Add a case

1. Copy one object from `cases.json`.
2. Give it a unique `case_id`.
3. Add at least one grounded source excerpt.
4. Write expected objectives, concepts, facts, and formulas from the source.
5. Add deterministic math checks only for supported problem kinds.
6. Add forbidden claims / known failure cases that should be caught.
7. If the case should render media, add a `media` block using the existing
   runtime scene fields (`narration`, `text_elements`, `drawing_actions`,
   optional `figure`).
8. Run:

```bash
python scripts/run_educational_benchmark.py --list
python scripts/run_educational_benchmark.py \
  --mode render --case <case_id> --json
```

Unsupported problem kinds return `needs_review`; they are never marked correct
by guesswork.

## Explicit non-claims

- Automated passing does not prove student learning.
- The benchmark does not cover every possible fact in a source PDF.
- Word-level narration timing is not available.
- A live LLM planning run is not implied by an offline authored render.
