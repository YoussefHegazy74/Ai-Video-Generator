# Long-Form Educational Video Architecture

**Date:** 2026-11-20
**Status:** Chapter orchestration, resumable state, local neural narration, and
long-form assembly are implemented and unit/integration tested. Real 5/10/30
minute evidence is recorded in `docs/long_form_validation_report.md`.

## 1. Design

Long-form generation wraps the existing short-form `PDFWorkflow`; it does not
duplicate the script, whiteboard, renderer, TTS, or assembly pipeline.

```text
PDF ingestion
  -> LongFormLessonPlan (chapters, pages, source excerpts, durations)
  -> for each chapter:
       PDFWorkflow (existing planner/script/whiteboard/visual/render/validate)
       -> chapter MP4 + chapter quality report
       -> persisted chapter state
  -> ordered FFmpeg concat
  -> EBU R128 loudness normalization
  -> final decode + FFprobe validation
  -> long-form manifest/quality report
```

Each chapter is a bounded short-form lesson (1-8 scenes). This respects the
existing scene/duration contracts and keeps a failure in chapter 7 from
invalidating chapters 1-6.

## 2. Data model

`src/ai_video_generator/long_form/models.py` defines versioned Pydantic models:

- `LongFormLessonPlan`: schema version, lesson/source identity, requested
  duration, ordered chapters, planner version, digest.
- `LongFormChapter`: stable chapter ID, sequence, title, page range, source
  pages and excerpt IDs, learning objectives, concepts, required examples,
  target duration, expected scene count, dependencies, completion criteria.
- `LongFormPlanValidation`: deterministic issue list (`objectives.missing`,
  `source.missing`, `duration.unbalanced`, `dependency.invalid`,
  `content.duplicate_pages`, etc.).

`validate_long_form_plan` checks duration sum, balance, missing objectives or
source references, duplicate titles/pages, invalid dependencies, empty
chapters, page bounds, and missing examples.

## 3. Planning

`long_form/planner.py` ingests the PDF with the existing document service and:

- Uses one page/section per chapter for the project-authored workbook.
- Chooses chapter count by milestone: 5 chapters for 300/600 s, 10 chapters for
  1800 s (or all available pages).
- Allocates duration proportionally to source word count, bounded to 20-600 s.
- Rejects a plan when a chapter lacks enough source words (40 words per minute)
  instead of padding the video.
- Stores generic chapter objectives for orchestration; the existing per-chapter
  lesson planner derives scene-specific objectives from the source.

## 4. Chapter generation and recovery

`long_form/orchestrator.py`:

- Persists `long_form_state.json`, `long_form_plan.json`, and
  `long_form_manifest.json` atomically.
- Stores each chapter's status, job ID, target/predicted/measured duration,
  final-video path, SHA-256, warnings, scenes, and error.
- Reuses a chapter only when its status is complete, its target and plan digest
  match, and its MP4 still probes successfully.
- Invalidates all derived chapters when the source hash, plan digest, provider,
  model, or requested duration changes.
- Preserves completed chapters when a later chapter fails.
- Stops on quota exhaustion without retrying; completed work remains reusable.
- Writes a media-job `job.json` and manifest so the existing web decorator can
  expose chapter progress and the final MP4.

Chapter job IDs use `<long-job-id>-chNN`; the final video lives at
`<storage>/jobs/<long-job-id>/final/final.mp4`.

## 5. Duration control

Long-form chapters use a real TTS preflight: after the Script Agent writes a
scene, `NarrationDurationProbe` synthesizes the normalized narration to a
temporary WAV, probes it with FFprobe, and distributes the measured duration
across segments. The runtime target therefore matches the actual voice instead
of a statistical estimate. The synthetic audio is discarded; the provider
regenerates it during scene rendering. If preflight synthesis fails, planning
fails clearly rather than substituting an estimate.

The statistical profiles remain for short-form jobs and as a fallback when
preflight is disabled. Voice-specific calibration profiles live in
`agents/scene_planning/pacing.py`:

| Profile | Source | Features |
| --- | --- | --- |
| `flite` | 13 measured flite narrations | syllables, sentences, commas, colons, numeric tokens |
| `kokoro` | 70 measured Kokoro narrations | syllables, sentences, commas |
| `piper` | Kokoro profile fallback until separately fitted | syllables, sentences, commas |

Calibration runs once for the whole scene and distributes the total across
segments. Per-segment estimation previously added the intercept and pause terms
once per segment and overpredicted long scenes.

The existing 3.0 s per-scene failure tolerance is unchanged. Long-form total
duration uses explicit limits:

- warning: > max(10 s, 2% of requested)
- failure: > max(30 s, 5% of requested)

The per-scene 3 s failure contract is unchanged. The aggregate long-form
tolerance is separate because chapter length depends on source content; it is
documented and reported with the measured delta.

The quality report records requested, predicted (per chapter), and measured
durations separately. No audio is slowed, repeated, or padded.

## 6. Narration

The existing `NarrationSynthesizer` protocol is preserved. New adapters:

- `KokoroNarrator` (primary): Kokoro-82M, `af_heart`, 24 kHz, Apache-2.0,
  sentence-aware chunks with 0.18 s inter-chunk silence.
- `PiperNarrator` (fallback): Piper `en_US-ljspeech-high` public-domain voice,
  22.05 kHz.
- Existing Windows SAPI and FFmpeg flite remain available.

`AIVG_TTS_NARRATOR` selects the English/global narrator (`auto`, `kokoro`,
`piper`, `windows_sapi`, or `ffmpeg_flite`). `AIVG_TTS_NARRATOR_AR` selects the
Arabic narrator and defaults to `gemini_tts` with the male `ar-eg-training-8`
voice. English `auto` prefers Kokoro then Piper then SAPI then flite. There is
no silent fallback when an explicitly selected provider fails.

Speech-only text normalization (`speech_text_v2`) converts fractions, roots,
powers, equations, coordinate pairs, percentages, and common units into spoken
English. Displayed narration and captions are unchanged. The normalize version
is part of the renderer cache identity.

Final assembly applies single-pass EBU R128 `loudnorm=I=-16:TP=-1.5:LRA=11`
and re-encodes audio only. The report includes mean/peak dB and fails silent
audio.

## 7. CLI

```bash
export OPENCODE_API_KEY=...

PYTHONPATH=src AIVG_LLM_PROVIDER=opencode_go \
AIVG_LLM_OPENCODE_MODEL=deepseek-v4.1-flash \
.venv/bin/python scripts/run_long_form_video.py \
  --pdf benchmarks/long_form/v1/source/foundations_math.pdf \
  --duration 1800 \
  --job-id longform-30min-v1-20261120 \
  --output-dir artifacts/long_form/longform-30min-v1-20261120 \
  --title "Foundations of Mathematics" \
  --width 640 --height 360 --fps 12 --plain-logs
```

The same command resumes an interrupted job. `--force-rebuild` rebuilds the
chapter plan and all chapters.

## 8. API and frontend

`POST /api/jobs` accepts `duration` 300, 600, or 1800. The web job manager:

- Launches `run_long_form_video.py` for duration >= 300.
- Keeps the short-form `run_pdf_to_video.py` path unchanged below 300 s.
- Exposes `duration_options` and `long_form_threshold_seconds` in `/api/config`.
- Reads `long_form_manifest.json` to return `chapters`,
  `completed_chapters`, `pending_chapters`, and progress.
- Resumes a long-form job through the same persisted record.

The static studio form offers 5/10/30 minute presets, hides the short-form scene
limit for long-form jobs, and renders a chapter table.

## 9. Tests

- `tests/unit/test_long_form_planner.py`: plan shape, duration allocation,
  insufficient source, duplicate pages/dependencies, empty/unbalanced chapters.
- `tests/unit/test_long_form_orchestrator.py`: assembly, resume reuse, partial
  failure preservation, quota fail-fast, cancellation, changed-plan
  invalidation, audio/decode checks.
- `tests/unit/test_narration_synthesizer.py`: adapter construction, missing
  models, chunking, cache identity.
- `tests/unit/test_speech_text.py`: math pronunciation normalization.
- `tests/unit/test_pacing.py`: flite/Kokoro profiles and scene-level
  distribution.
- `tests/integration/test_web_api.py`: long-form duration routing and presets.

## 10. Limitations

- Long-form chapter planning is deterministic page/section mapping; it does not
  merge short sections or split a single oversized section automatically.
- Kokoro/Piper are local CPU models; 30-minute narration takes several minutes
  and roughly 0.3-1.2 GB RAM while synthesizing.
- Loudness normalization is single-pass EBU R128, not a two-pass master.
- Human listening and pedagogical review are required; automated checks do not
  establish naturalness or learning outcomes.
