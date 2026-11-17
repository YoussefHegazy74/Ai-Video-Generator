# PDF-to-Video Milestone Report

**Date:** 2026-11-18
**Branch:** `integration/full-team-integration`
**Base commit:** `91d91d27bbc9ee70a64ea4620ba3c38a63070f8a`
**Status:** implemented and live-verified with the configured Groq provider.

## 1. Architecture before and after

Before this milestone, the repository could ingest text PDFs and produce source
excerpts, but the only supported lesson input was a manually authored
`LessonPlan` JSON. There was no path from PDF pages to planning agents.

After this milestone:

```text
PDF + page range
  -> PDF validation / page selection / text extraction
  -> SourceExcerpt provenance (document, page, section heading, source_id)
  -> LessonPlannerAgent (structured LLM output)
  -> deterministic parse, source-reference validation, duration normalization
  -> validated LessonPlan
  -> existing LessonPlanningPipeline
       -> ScriptAgent
       -> WhiteboardDirectorAgent
       -> VisualDesignAgent
       -> ScenePackager
  -> SceneRuntimeAdapter
  -> WorkflowOrchestrator (renderer, flite, FFmpeg)
  -> final.mp4 + assembly manifest
  -> PDF workflow quality report
```

The authored `LessonPlan` JSON workflow remains available and unchanged at the
`LessonPlan` pipeline boundary. The PDF workflow is a new input path, not a
parallel implementation of the video pipeline.

## 2. New modules

| Module | Responsibility |
| --- | --- |
| `agents/planning/contracts.py` | `LessonPlannerRequest`, `LessonPlanningResult`, provenance accessors |
| `agents/planning/prompts.py` | Versioned source-grounded lesson-planning prompt |
| `agents/planning/schemas.py` | Provider-facing JSON Schema for lesson drafts |
| `agents/planning/durations.py` | Deterministic proportional duration allocation with limits |
| `agents/planning/validation.py` | Strict draft parsing, source/reference/objective/duration validation, `LessonPlan` construction |
| `agents/planning/lesson_planner_agent.py` | Injected-`LLMClient` planner with typed output failures |
| `services/planning_artifacts.py` | Shared planning artifact writer/loader, hashes, manifests, fingerprints |
| `services/pdf_workflow.py` | End-to-end PDF ingestion → planning → media coordination and cache reuse |
| `scripts/run_pdf_to_video.py` | Dry-run, planning-only, full, and reuse CLI |
| `tests/unit/test_lesson_planner.py` | Planner and duration regression tests |
| `tests/unit/test_pdf_workflow.py` | Workflow, cache, CLI, and quality tests |

## 3. Integration points

- The planner uses the same `LLMClient`, `LLMRequest`, `LLMResponse`, and
  `parse_json_object` boundary as the existing agents. It contains no direct Groq
  or Gemini SDK calls.
- The PDF planner produces the existing strict `LessonPlan`; `LessonPlanningPipeline`
  and all downstream agents are reused without modification to their contracts.
- Planning artifacts use the same scene JSON format consumed by
  `scripts/run_lesson_pipeline.py --planning-dir`, plus a manifest for verified
  reuse.
- Runtime and assembly reuse `build_runtime_pipeline`, `SceneRuntimeAdapter`,
  `WorkflowOrchestrator`, and the existing deterministic provider.
- `evaluate_pdf_workflow` extends the existing quality-report module rather than
  creating a separate evaluator stack.

## 4. LessonPlan generation approach

1. Ingestion creates one `SourceExcerpt` per non-empty selected page, with a
   stable `src-pN` ID and document/page/section provenance.
2. The planner prompt receives the full excerpt text, selected pages, language,
   audience level, teaching style, requested duration, and scene-duration limits.
3. The model returns one JSON object: title, description, learning objectives,
   prerequisites, and ordered scenes with title, objective, topics, suggested
   duration, and exact `source_ids`.
4. The model never chooses scene IDs or sequence numbers. The planner assigns
   `scene-001...` deterministically.
5. Suggested durations are normalized proportionally to the requested total
   while respecting configured per-scene minimums and maximums. The model's
   content is not rewritten.
6. User-supplied title and objectives take precedence; generated objectives are
   merged without duplicates.

### Validation rules

- Unknown, duplicate, or non-selected source IDs are blocking errors.
- Every scene must contain a non-empty title, objective, topics, and at least one
  source excerpt.
- Scene titles and objectives must be meaningful and distinct; duplicate topics
  are rejected.
- Lesson description and at least one learning objective are required.
- Requested duration must be feasible for the scene count and duration limits;
  normalized total must match the request within 0.05 s.
- Source page references must match the ingestion manifest.
- Unused excerpts/pages and large raw-duration deviations are non-blocking
  warnings.
- Malformed JSON and schema/contract failures raise typed `AgentOutputError`
  values; the planner never silently repairs educational content.

## 5. Provenance design

Provenance is carried through the existing contracts:

- `SourceReference(document_id, page_number, section_title)`.
- `SourceExcerpt(source_id, reference, text, kind)`.
- `SceneBrief.source_excerpts` in `LessonPlan`.
- `SceneScript.key_points[].source_ids` in planning artifacts.
- `ScenePackage.source_excerpts` into packaging and runtime adaptation.
- Quality report coverage includes selected pages, used/unused source IDs, used
  pages, and planning-time source-reference checks.

The extraction layer infers a conservative section title from a short first line
without rewriting text. Figures are not extracted or mapped; no rendered visual
is claimed to represent a source figure.

## 6. CLI examples

```bash
# Offline extraction/provenance preview; no LLM calls
python scripts/run_pdf_to_video.py --pdf examples/mini_lesson.pdf --pages 1-2 \
  --dry-run --output-dir artifacts/pdf_runs/demo

# LessonPlan + scene planning only
python scripts/run_pdf_to_video.py --pdf examples/mini_lesson.pdf --pages 1-2 \
  --duration 20 --max-scenes 1 --planning-only

# Full run
python scripts/run_pdf_to_video.py --pdf examples/mini_lesson.pdf --pages 1-2 \
  --duration 20 --max-scenes 1 --job-id pdf-demo

# Verified cache reuse; no LLM calls
python scripts/run_pdf_to_video.py --pdf examples/mini_lesson.pdf --pages 1-2 \
  --duration 20 --max-scenes 1 --job-id pdf-demo-r2 --reuse-planning
```

Additional flags include `--title`, `--document-title`, `--document-id`,
`--lesson-id`, `--language`, `--level`, `--style`, `--style-guidance`,
`--objective`, `--config-dir`, media provider/width/height/fps overrides, and
`--plain-logs`.

## 7. Cache and reuse behavior

- `ingestion.json` records source path/hash, metadata, warnings, selected pages,
  and excerpts.
- `lesson_plan.json` + `lesson_plan.meta.json` record the lesson and a SHA-256
  fingerprint of the PDF hash, page selection, request fields, provider, model,
  temperature, and planner prompt version.
- `planning/planning_manifest.json` records the lesson-plan hash, planning
  fingerprint, per-scene file hashes, prompt versions, provider/model, and
  speech rate.
- `--reuse-planning` requires a matching cached LessonPlan. Scene-planning
  artifacts are reused only when their hashes and fingerprint match; missing,
  stale, or tampered artifacts are regenerated and the reason is reported.
- Planning artifact reuse avoids all scene-planning LLM calls.
- Media generation is not incrementally resumable across separate jobs.

## 8. Tests

```text
python -m pytest -q                 417 passed in 15.91s
python -m compileall -q ...         passed
import walk                         passed
git diff --check                    passed
```

No existing test was removed or weakened. New coverage includes planner success,
malformed output, invalid source references, duplicate/meaningless scenes,
duration feasibility/normalization, user title/objective precedence, provenance,
PDF ingestion/heading inference, planning-only mode, dry-run, stale/tampered
caches, planning reuse, quality reports, CLI failures, bounded whiteboard
validation retries, and long-title/label layout regression.

## 9. Live Groq results

Provider: **Groq**, model: **`openai/gpt-oss-120b`**. No mocks were used for the
live path.

- Live `LessonPlanDraft` generation succeeded from `examples/mini_lesson.pdf`
  pages 1-2, citing both `src-p1` and `src-p2`.
- Live scene planning produced real `SceneScript`, `WhiteboardPlan`, and
  `VisualPlan` artifacts: **3 successful structured responses** for the final
  run, with bounded retries for malformed model output and Groq 429/TPM limits.
- One earlier whiteboard response placed an action point outside its declared
  region. A bounded validation-feedback retry was added; the agent includes the
  exact validator findings in the retry prompt.
- A live planning-only cache run reused the LessonPlan and produced all scene
  artifacts.
- A second live planning probe on a one-page "four equal sectors" PDF produced a
  circle plus two perpendicular diameters (**4 successful calls, 5 bounded
  retries**). The deterministic validator initially reported
  `whiteboard.incomplete_fraction_diagram` because it counted only one endpoint
  per diameter. The counting bug was fixed and the live plan now validates with
  **zero warnings**. The probe was rendered from verified cached planning with
  **0 LLM calls**.
- The final media runs reused the live PDF-derived LessonPlan and planning
  artifacts with **0 LLM calls**, verified by the manifest fingerprint.
- Groq free-tier constraints required `AIVG_LLM_MAX_OUTPUT_TOKENS=3072` and
  longer bounded backoff for the live run. This is a resource limitation, not a
  model or schema failure.

## 10. Generated MP4 specifications

Final visually corrected primary artifact:
`artifacts/jobs/live-pdf-mini-9/final/final.mp4`

- Size: **626,198 bytes**
- Container: MP4 / `mov,mp4,m4a,3gp,3g2,mj2`
- Duration: **26.218 s**
- Video: H.264, **640x360**, **12 fps**, 26.1667 s
- Audio: AAC, **48 kHz**, **stereo**, 26.218 s
- Full FFmpeg decode: clean
- Volume: mean **-25.0 dB**, max **-5.1 dB**
- Intro + one 21.166 s educational scene + outro
- Quality report: **warning** (no blocking failures)
  - Scene target warning: measured 21.166 s vs 19.285 s script-timeline target
    (1.881 s delta; below the 3 s blocking tolerance).
  - Page 3 has no extractable text and is outside the selected 1-2 range; the
    OCR warning is preserved.

Four-sector probe artifact:
`artifacts/jobs/live-four-sectors-3/final/final.mp4`

- Size: **554,235 bytes**
- Duration: **24.704 s**
- Video: H.264, 640x360, 12 fps
- Audio: AAC, 48 kHz, stereo
- Scene: 19.666 s, validated, zero blocking failures
- Quality report: **passed**, **zero warnings**
- Rendered from live-generated planning artifacts with **0 LLM calls**

## 11. Visual inspection

Frames inspected: intro (1.2 s), early/mid lesson (4, 9, 14 s), diagram and
equation (19, 20.5, 22.5 s), and outro (25.8 s).

Fixed during this milestone:

- Long scene titles wrapped into content and diagram regions. Titles now fit a
  deterministic title band above the topmost geometry, with ellipsis only when
  required.
- Text slots could start at the plan's region top and overlap the title. Slots
  now start below the fitted title.
- An equation and a same-region rectangle overlapped. Geometry groups are shifted
  below same-region text by a common offset, preserving line/rectangle
  relationships.
- Shape labels ("whole", "partition1") overlapped the equation. Labels now try
  above/below/right/left positions and skip candidates that collide with text,
  geometry, or already placed labels.

Final frames for the primary PDF lesson show a readable title, three body
statements, the equation `1/5 + 2/5 = 3/5` above a rectangle divided into five
equal parts by four partition lines, a "whole" label, a visible underline
highlight, cursor, progress bar, and clean intro/outro. Redundant partition
labels are de-cluttered rather than overlapped. The title is necessarily compact
for this 76-character title at 640x360; it remains readable and does not touch
the content.

The primary live plan is mathematically consistent with the selected source:
one fifth plus two fifths equals three fifths, represented by a five-part bar.

The four-sector probe rendered as a true circle with a horizontal and vertical
diameter meeting at the center, a round translucent highlight, and exactly four
equal sectors. Diameter endpoints now stop on the visible screen circle after the
renderer's normalized-square aspect correction. The probe's caption region starts
at 0.9, below the renderer's 16% bottom-safe area; the renderer lifts the caption
above the assembly overlay, so the caption partially overlaps the lower part of
the circle. This is a plan-region layout limitation, not incorrect sector
geometry.

## 12. Performance

Measured wall-clock times on this environment:

| Case | Measurement |
| --- | --- |
| Full PDF live planning + 26.2 s video (`live-pdf-mini-5`) | ~118 s including LLM retries/backoff |
| Verified planning reuse + render (`live-pdf-mini-9`) | ~16 s |
| Four-sector live planning-only probe | ~81 s including 5 retries |
| Four-sector verified reuse + 24.7 s render | ~15 s |
| 1-scene, 9-action render + flite + assembly | included above |
| Renderer unit suite | ~0.6 s for 12 geometry/layout tests |
| Full test suite | 15.91 s for 417 tests |

No GPU is used. The renderer keeps one frame plus one highlight overlay in
memory.

## 13. Remaining limitations

1. **OCR**: scanned/image-only pages are reported, not read.
2. **Figures**: source figures/diagrams are not extracted or mapped to visuals.
3. **Personalization**: audience/style are passed to prompts, but there is no
   separate personalization agent.
4. **LLM label quality**: the live director emitted redundant "partitionN" labels.
   The renderer safely de-clutters them; the planner prompt still needs stronger
   label semantics.
5. **Long titles at 360p**: fitting into the geometry-safe band reduces the title
   font for very long scene titles. A shorter-title constraint or a larger canvas
   would improve readability.
6. **TPM**: Groq free-tier limits still constrain multi-scene live runs. The
   adapter retries bounded 429s, but cross-call token budgeting is not implemented.
7. **Resumability**: planning is cached; scene media and assembly are regenerated
   for each new job.
8. **Segment-level TTS alignment**: pacing is calibrated from words/second, not
   measured per-segment timestamps.
9. **Semantic grading**: the quality report is deterministic and structural; it
   does not claim factual correctness beyond source IDs and plan validation.
10. **Diagram completeness**: two perpendicular diameters now validate and
    render correctly, but more complex diagrams still rely on prompt guidance.
    Deterministic warnings catch incomplete fraction structures; the renderer
    never fabricates missing geometry.
11. **Bottom-region captions**: whiteboard plans can place content regions at
    0.9, inside the renderer's reserved bottom band. Text is lifted above the
    assembly overlay, which can overlap a diagram that extends to 0.85. Plans
    should keep content regions above 0.84 or use the summary band deliberately.

## 14. Recommended next milestone

Implement **diagram-intent metadata plus deterministic completeness validation**
for whiteboard plans: explicit shape/partition/relationship declarations that
validation can check before rendering, followed by segment-level TTS alignment.
This is the highest-value step toward consistently complete mathematical diagrams
rather than relying on prompt guidance and post-hoc warnings.
