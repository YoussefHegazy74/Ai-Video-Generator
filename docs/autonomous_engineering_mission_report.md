# Autonomous Engineering Mission Report

**Date:** 2026-11-17
**Branch:** `integration/full-team-integration`
**Starting commit:** `6647ee8fdf35b5950a4f79633f0c2a19e7c67f18`
**Status:** substantial implementation, tests, and live E2E completed locally;
nothing pushed.

## 1. Initial repository state

- Working tree clean at the renderer-upgrade commit.
- Full test suite: **360 passed**.
- Live geometry MP4 existed at
  `artifacts/jobs/live-groq-geometry-2/final/final.mp4`.
- Known gaps: no PDF ingestion, LLM duration estimates disagreed with flite,
  geometry had no deterministic completeness checks, malformed provider output
  was not retried, and there was no post-run quality evaluator.

## 2. Problems discovered

1. **Narration/visual timing mismatch.** Observed flite speech was 2.67–3.07
   words/second, while LLM segment estimates varied substantially. Scenes with an
   8 s or 11 s target were rejected by `duration.target_delta` after real
   narration.
2. **Malformed LLM JSON was permanent.** The four-sector live run failed after a
   provider returned a non-object JSON response; the adapter raised immediately.
3. **PDF ingestion was entirely placeholder.**
4. **No deterministic geometry completeness validation.** Degenerate shapes were
   only rejected at rendering time or silently skipped; a live four-sector plan
   was an ellipse with two dividing lines.
5. **Circle aspect bug.** A normalized square circle became an ellipse on a 16:9
   canvas.
6. **Text could hide under the assembly overlay**, and labels on text actions
   cluttered the top of the board.
7. **No persisted-job quality evaluator.**

## 3. Root causes

- The Script Agent’s duration estimates were not tied to a measured local speech
  rate; validation correctly compared measured audio to an inaccurate target.
- Provider malformed-output failures were classified as terminal even though a
  second model attempt can succeed.
- Ingestion modules were docstring-only placeholders.
- The whiteboard contract does not carry explicit diagram intent; deterministic
  checks therefore validate individual geometry and warn about incomplete
  fraction structures rather than invent missing sectors.
- Normalized coordinates map to unequal pixel dimensions on a 16:9 canvas.
- Text layout used region coordinates without reserving the assembly overlay’s
  bottom band.

## 4. Implemented changes

### Narration pacing calibration

- New `agents/scene_planning/pacing.py`: word-count pacing at a configurable
  words/second rate (default **2.8**), minimum 0.5 s per segment.
- `PlanningSettings.calibrate_script_durations` and
  `speech_words_per_second`, with `AIVG_PLANNING_*` overrides.
- `LessonPlanningPipeline` calibrates the validated script after the Script
  Agent and before whiteboard/visual planning; direct callers can opt out.
- Text, IDs, key points, and source references are unchanged. Measured audio
  remains validation truth.

### PDF source ingestion

- `ingestion/pdf_parser.py`: pypdf extraction, one-based pages, metadata,
  encrypted/corrupt/non-PDF errors, empty-page OCR warnings.
- `ingestion/page_extractor.py`: CLI page ranges (`1-3,5`), deduplicated selection,
  planning-compatible `SourceExcerpt` provenance (`src-pN`).
- `ingestion/document_loader.py`, `content_normalizer.py`, and
  `services/document_service.py`.
- `scripts/inspect_pdf.py` CLI; `examples/mini_lesson.pdf` fixture.
- `pypdf>=5,<7` added as a runtime dependency.
- Full PDF→lesson planning remains intentionally out of scope; the ingestion
  boundary is explicit.

### Whiteboard planning and validation

- Prompt versions bumped to 1.1: ~2.8 words/s pacing guidance; geometric
  completeness rules for circles, radial lines, partitions, labels, and
  non-zero regions.
- Deterministic checks for zero-length lines, zero-area rectangles, identical
  circle points, zero-length paths, points outside regions, lines extending
  beyond a circle radius, non-square circle boxes, and incomplete fraction
  diagrams when narration explicitly says halves/quarters/thirds.
- Existing warnings/errors are preserved; new incomplete-diagram findings are
  warnings, not false hard failures.

### Renderer and layout fixes

- Normalized-square circles render as true screen circles; intentionally unequal
  boxes remain ellipses.
- Bottom-safe content band and per-region vertical slots prevent text from
  entering the assembly overlay or overlapping.
- Labels on `write_text`/`write_equation` actions are suppressed; geometric
  labels remain.
- Existing geometry, labels, highlights, progressive action timing, legacy
  fallback, and 2x/native supersampling behavior preserved.

### Provider reliability

- Malformed JSON/schema-mismatch responses are now bounded-retryable in both
  Groq and Gemini adapters; invalid requests/auth/model errors remain terminal.
- Retry logging records `error_category=malformed_output`; no prompts or keys.
- Groq malformed-generation (`json_validate_failed`) remains bounded-retryable.

### Quality evaluation

- `video/quality_report.py` and `scripts/evaluate_job.py` check job status,
  scene validation, final video presence, assembly verification, and
  text/drawing/highlight coverage from persisted artifacts.
- No semantic score is fabricated; unavailable evidence is not treated as a
  pass.

## 5. Architectural changes

- Planning timing now has a deterministic pacing-calibration boundary.
- Ingestion is a concrete module/service/CLI layer with page-level provenance.
- Validation now separates structural geometry defects from semantically
  incomplete but valid diagrams.
- Quality evaluation is a deterministic read-only layer over persisted job
  artifacts.

## 6. Contract/schema changes

- `PlanningSettings`: `calibrate_script_durations`, `speech_words_per_second`.
- PDF ingestion dataclasses/service result; no existing source/lesson contracts
  were changed.
- No agent output schema was changed. Prompt versions moved to 1.1.0.
- Existing `VisualSpec` drawing/highlight fields remain backward-compatible.

## 7. New validation rules

- `whiteboard.degenerate_line`
- `whiteboard.degenerate_rectangle`
- `whiteboard.degenerate_circle`
- `whiteboard.degenerate_path`
- `whiteboard.point_outside_region`
- `whiteboard.line_outside_circle` (warning)
- `whiteboard.circle_nonuniform_box` (warning)
- `whiteboard.incomplete_fraction_diagram` (warning)

## 8. New tests

- `tests/unit/test_pacing.py` (4)
- `tests/unit/test_pdf_ingestion.py` (10)
- `tests/unit/test_whiteboard_geometry_validation.py` (6)
- `tests/unit/test_quality_report.py` (3)
- Additional renderer/adapter/provider retry tests.
- Existing 360 tests retained.

## 9. Full test results

```text
python -m pytest -q                 386 passed in 14.10s
python -m compileall -q ...         passed
import walk                         passed (115 modules)
git diff --check                    passed
```

## 10. Live LLM results

### Calibrated 8 s lesson

- Groq `openai/gpt-oss-120b`; **3 successful structured calls**, 1 transient
  retry.
- Script calibrated target: **7.857 s**; measured narration: **7.667 s**;
  `duration.target_delta` passed with 0.19 s delta.
- Final video produced.

### Four-sector planning probe

- **3 successful calls**, 1 transient retry.
- Target 14.643 s, measured 13.833 s, validated.
- The plan still drew a non-square ellipse and only a horizontal diameter plus
  one vertical radius. The new validator correctly reports
  `whiteboard.circle_nonuniform_box` and
  `whiteboard.incomplete_fraction_diagram`.
- This is a planning-quality limitation, not a renderer failure.

### Planning artifact reuse

The final rich media run (`live-groq-geometry-3`) reused live planning artifacts
from the 15 s geometry lesson with **0 additional LLM calls**.

## 11. Live pipeline results

Primary final job (geometry + labels + equation + highlight):
`artifacts/jobs/live-groq-geometry-3/`

```text
status=completed, 1/1 scene validated, quality report=passed
```

Calibration proof job (8 s target):
`artifacts/jobs/live-groq-calibrated-8s-r2/`

```text
status=completed, target 7.857 s, measured 7.667 s, delta 0.19 s, quality passed
```

The `live-groq-quarters-2` job also completed but is retained as evidence of the
incomplete-diagram planning issue, not as a quality exemplar.

## 12. Video technical specifications

Primary: `artifacts/jobs/live-groq-geometry-3/final/final.mp4`

- Size: **428,826 bytes**
- Duration: **20.373 s**
- Video: H.264, **640x360**, **12 fps**, 20.3333 s
- Audio: AAC, **48 kHz**, stereo, 20.373 s
- Decode: clean (`ffmpeg -f null -`)
- Volume: mean **-25.6 dB**, max **-5.2 dB**
- Scene: 15.333 s, validated, 0 blocking failures
- Quality report: **passed** (3 text elements, 6 drawing actions, 1 highlight)

Calibration proof: `artifacts/jobs/live-groq-calibrated-8s-r2/final/final.mp4`

- 233,430 bytes, 12.714 s, H.264 640x360@12, AAC 48 kHz stereo
- Scene 7.667 s against calibrated 7.857 s target (0.19 s delta)
- Decode clean, mean -26.0 dB / max -5.0 dB, quality passed

## 13. Visual inspection findings

`live-groq-geometry-3` frames at 0.8, 7, 10, 14, and 18 s:

- Real screen circle, two radius lines, numerator/denominator labels, `2/8`
  equation, title, underline highlight, cursor, progress bar, intro/outro.
- No duplicate title; text and equation above the assembly overlay; no clipping.
- The live plan’s radius lines extend beyond the small circle; this is plan
  geometry, not a renderer defect. It is not a four-sector fraction diagram.
- `live-groq-calibrated-8s-r2` shows a cleaner circle + one radius + labels +
  box highlight.
- The four-sector probe shows an ellipse and two lines; the new validator reports
  `whiteboard.circle_nonuniform_box` and
  `whiteboard.incomplete_fraction_diagram`, correctly identifying planning gaps.

## 14. Performance benchmarks

| Case | Measurement |
| --- | --- |
| Text-only 640x360 (before geometry) | ~1.3 ms/frame |
| Geometry 640x360, 2x supersample | ~24 ms/frame |
| Geometry 1280x720, native | ~7.9 ms/frame |
| 12.7 s video render + encode + assembly | ~8.2 s wall |

The renderer keeps one frame and one highlight overlay in memory; no GPU.

## 15. Remaining limitations

1. Automatic lesson planning from extracted PDF content is not implemented;
   PDF ingestion stops at source excerpts.
2. OCR for scanned PDFs is not implemented (warned explicitly).
3. Segment-level TTS timestamps are not available; calibration is a planning
   estimate, not alignment truth.
4. Whiteboard planning can still produce incomplete diagrams (e.g., not all
   equal sectors); deterministic warnings now surface this.
5. No dash/dot patterns, separate arcs/polygons, filled shapes, stroke-level
   handwriting, or cross-scene carried actions.
6. Groq free-tier TPM limits constrain multi-scene live generation.
7. No token/cost accounting or per-job budget.
8. No automated semantic/factual grading; quality reports are structural and
   measurable only.

## 16. Recommended next engineering milestone

Implement a deterministic **PDF-page → LessonPlan planner** (or a reviewed
plan-builder UI/service) that converts selected extracted pages into a
schema-valid lesson plan with source excerpts, then run the full PDF→MP4 journey.
This closes the largest remaining product gap; segment-level TTS alignment and
diagram-intent metadata should follow.
