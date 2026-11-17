# Live Lesson-to-Video Pipeline Audit and First Run

**Date:** 2026-11-17
**Follow-up:** the geometry renderer was upgraded after this run; see
[`whiteboard_renderer_upgrade.md`](whiteboard_renderer_upgrade.md).
**Branch:** `integration/full-team-integration`
**Base commit:** `936f78881e1809e8097c989e043ed1e03170f023`
**Provider:** Groq, `openai/gpt-oss-120b`
**Final completed job:** `live-groq-minimal-15s-r2`

## 1. Execution path actually wired

Entry point: `scripts/run_lesson_pipeline.py`.

```text
LessonPlan JSON (hand-authored)
  -> load_settings + provider config (Groq by default)
  -> build_planning_pipeline(settings)
       -> GroqLLMClient (real API)
       -> ScriptAgent            (one call)
       -> WhiteboardDirectorAgent (one call, previous-plan continuity)
       -> VisualDesignAgent      (one call)
       -> ScenePackager          (deterministic)
  -> SceneRuntimeAdapter.adapt_lesson -> SceneSet
  -> build_runtime_pipeline(settings)
       -> DeterministicWhiteboardProvider (Pillow + local flite TTS + FFmpeg)
       -> SceneGenerationService (probe, store, measured metadata)
       -> SceneValidationAgent / SceneValidator
       -> VideoAssemblyService (intro/outro, normalize, concat, verify)
  -> artifacts/jobs/<job_id>/final/final.mp4
```

Live path is selected when `--planning-dir` is omitted. A `--planning-dir`
argument loads previously saved `ScenePlanningResult`/`VisualPlanningResult`
artifacts and skips the LLM.

## 2. Stage status

| Stage | Status | Notes |
| --- | --- | --- |
| PDF/document ingestion | **Missing** | `ingestion/*.py` are 10-line placeholders |
| Text extraction/page selection | **Missing** | `PageRange` contract exists, no extractor |
| Lesson planning | **Missing** | `agents/planning/planning_agent.py` placeholder; input is an authored `LessonPlan` JSON |
| ScriptAgent | **Implemented and connected** | Live Groq calls verified |
| WhiteboardDirectorAgent | **Implemented and connected** | Live Groq calls verified; strict contract/semantic validation |
| VisualDesignAgent | **Implemented and connected** | Live Groq call verified in final run |
| ScenePackager | **Implemented and connected** | Deterministic; no LLM |
| SceneRuntimeAdapter | **Implemented and connected** | Source provenance and text mapping; fixed title dedupe |
| Visual/scene generation | **Partially implemented** | Deterministic text/equation renderer only; geometric primitives not drawn |
| Narration/TTS | **Implemented and connected** | Local FFmpeg flite; no cloud TTS; Windows SAPI alternative |
| Timing/sync | **Partially implemented** | Track timing measured; segment-level TTS alignment and re-planning missing |
| Video assembly | **Implemented and connected** | Intro/outro, fade, normalization, overlays, verification |
| Final MP4 validation | **Implemented and connected** | FFprobe, decode, audio level, manifest verification |

**Mocked/simulated:** none in the final live run. Unit and integration tests use
fake LLMs/providers; those are not the result reported below.

**Required environment for the live path:** `GROQ_API_KEY`, optional
`AIVG_LLM_PROVIDER=groq`, `AIVG_LLM_GROQ_MODEL=openai/gpt-oss-120b`, Python
`groq` package, FFmpeg/FFprobe with flite, Pillow. `.env` is Git-ignored.

## 3. Smallest valid input used

PDF ingestion does not exist, so the run started at the supported `LessonPlan`
JSON contract. The final input was
`artifacts/live-groq-e2e-1/lesson_plan.15s.json`: one scene, one 19-word source
excerpt, target 15 s, beginner English, cooking analogy. It was created only for
this live run and is not a tracked fixture.

## 4. Live run results

**Final command (key supplied only through ignored `.env`):**

```bash
python scripts/run_lesson_pipeline.py \
  --lesson-plan artifacts/live-groq-e2e-1/lesson_plan.15s.json \
  --save-planning-dir artifacts/live-groq-e2e-1/planning-15s-r2 \
  --job-id live-groq-minimal-15s-r2 \
  --width 640 --height 360 --fps 12 \
  --plain-logs
```

**Actual LLM activity:** 3 successful structured responses (Script, Whiteboard,
Visual) plus 1 transient retry = 4 HTTP attempts for the final job.

**Final job:** completed, 1/1 scene validated.

**Final MP4:** `artifacts/jobs/live-groq-minimal-15s-r2/final/final.mp4`

| Property | Verified value |
| --- | --- |
| Size | 456,777 bytes |
| Container | MP4 |
| Video | H.264, 640x360, 12 fps, 21.9167 s |
| Audio | AAC, 48 kHz, stereo, 21.952 s |
| Container duration | 21.952 s |
| Scene duration | 16.9167 s |
| Expected total (scene + 2.5 s intro + 2.5 s outro) | 21.9167 s |
| Audio/video duration delta | ~35 ms |
| Mean / max volume | -25.4 dB / -5.2 dB |
| Decode test | `ffmpeg -f null -` clean |
| Assembly manifest | `final/assembly_manifest.json`; sha256 recorded |
| Scene order | `["fraction-15s"]` |

**Frames inspected:** intro at 0.8 s, scene at 8 s and 12 s, outro at 20.5 s.
Intro/outro render correctly. The scene shows the title and a `2/4` equation box
with progress overlay. Text is legible after the highlight fix. No presenter.

## 5. Failures found and fixes

1. **Two-scene demo hit Groq free-tier TPM.** After 3 successful calls, the
   next scene request exceeded 8,000 tokens/minute. This is an external quota
   limit. Retry tuning in the ignored `.env` (20–30 s backoff, 4 attempts) and a
   one-scene run were used; no validation was weakened.
2. **Groq `json_validate_failed` HTTP 400** occurred once at the Whiteboard
   Agent. This is a model-output failure, not an invalid request schema. The
   Groq adapter now treats it as bounded-retryable (`malformed_generation`) and
   has regression tests; invalid-request 400s remain non-retryable.
3. **Duration estimate vs local TTS mismatch (remaining blocker).** The Script
   Agent produced 41–52 words and estimated 3.7–6 words/s, while flite speaks
   ~2.7 words/s. Targets of 8, 11, and 12 s were rejected by the existing
   `duration.target_delta` check (deltas 4.0–6.4 s). The final 15 s target
   produced a 1.92 s warning and passed; the check was not relaxed.
4. **Active body highlight rendered near-black.** The renderer used the color
   index instead of the background channel in the active highlight fill. Fixed
   in `deterministic_whiteboard_provider.py`; pixel regression test added.
5. **Scene title duplicated as body text.** Live whiteboard plans sometimes
   repeat the title as a `write_text` action. `SceneRuntimeAdapter` now suppresses
   title-equal body text when the title is shown; regression test added.

## 6. Visual quality

- Corrected video: title, `2/4` equation, cursor, progress bar, intro/outro.
- Duplicate title removed; active highlight is legible.
- **Missing content:** the plan contained `draw_circle`/`draw_line` diagram steps
  for a pizza illustration, but the deterministic renderer does not implement
  geometric primitives. The whiteboard is therefore sparse (title + equation).
- No clipped content or empty scene observed; black-frame and blank-frame checks
  pass.
- Semantic narration-to-visual alignment is explicitly unavailable; only track
  timing was measured.

## 7. Remaining blockers for a complete product demonstration

1. PDF ingestion, text extraction, page selection, and lesson planning are
   missing. Everything before `LessonPlan` is authored input today.
2. The Script Agent's duration estimates do not match the local narrator. Normal
   8–12 s scenes fail the existing validation; the 15 s target only passes with
   a warning.
3. At the time of this run, the deterministic renderer ignored whiteboard
   geometry. This has since been fixed; see the renderer upgrade report.
4. Segment-level TTS timing/alignment and re-planning are not implemented.
5. Groq free-tier TPM limits prevent multi-scene live runs without pacing or a
   higher tier.
6. Live verification covers one scene. Multi-scene live planning/video and the
   full PDF-to-video journey remain untested.
7. No token/cost accounting or per-job budget.

## 8. Test and validation commands

```text
python -m pytest -q                 347 passed at the time of this run
python -m compileall -q ...         passed
import walk                         passed (113 modules)
git diff --check                    passed
ffprobe / ffmpeg decode / volume    passed (see table)
```

## 9. Artifacts and Git

- Run workspace: `artifacts/live-groq-e2e-1/` (lesson inputs, logs, planning JSON,
  frames). Git-ignored.
- Final job: `artifacts/jobs/live-groq-minimal-15s-r2/`. Git-ignored.
- Earlier failed jobs retained for debugging under `artifacts/jobs/`.
- `.env` is Git-ignored and contains the Groq key; it is not tracked.
- Branch: `integration/full-team-integration`; no push and no merge to `main`.
