# Tests

**Status:** implemented for the integrated planning + media pipeline. Tests use
pytest, a deterministic fake LLM, synthetic local media, fake providers, and a
fake Gemini client. They make no network calls and no paid API calls.

## Run

From the repository root:

```powershell
python -m pytest -q
```

`pytest` may not be on `PATH` in this environment; `python -m pytest` is the
supported command. The last verified run on Linux (Python 3.14.4, FFmpeg 8.0.1)
was **494 passed** in about 38 seconds. FFmpeg/FFprobe must be available for media
tests; when they are absent, those tests skip with an explicit prerequisite
message.

## Layout

- `unit/`
  - Planning contracts, agents, prompts, schemas, packaging, timing, and
    cross-component flows (`test_contracts.py`, `test_script_agent.py`,
    `test_whiteboard_director_agent.py`, `test_visual_design_agent.py`,
    `test_visual_plan_contract.py`, `test_scene_*`, `test_prompts_and_schemas.py`,
    `test_hardening_regressions.py`).
  - `test_runtime_adapter.py`: planning-to-runtime narration, provenance, text,
    ordering, and ID rejection.
  - `test_lesson_pipeline.py`: agent ordering, previous-plan continuity, runtime
    handoff, and failure propagation.
  - `test_config_integration.py`: shipped config, environment overrides, factory
    wiring, invalid bounds, and missing Gemini credentials.
  - `test_gemini_llm_client.py`: structured-output success, malformed/schema
    failures, retry and no-retry paths, credential redaction, missing SDK/key,
    schema sanitization, and both agents through the Gemini adapter.
  - `test_groq_llm_client.py`: Groq JSON-Schema request construction, malformed
    and schema-invalid output, auth/model/rate-limit/timeout/5xx handling,
    retry bounds, secret redaction, schema sanitization, and both agents through
    the Groq adapter.
  - `test_deterministic_whiteboard_renderer.py`: active-body highlight contrast
    regression for the deterministic renderer.
  - `test_whiteboard_geometry_renderer.py`: circle/ellipse, live center-radius
    circles, line/arrow, rectangle/polygon, fraction sector highlight, labels,
    all highlight styles, draw order, clipping, deterministic repeats, legacy
    fallback, and unsupported-action errors.
  - `test_whiteboard_geometry_validation.py`: degenerate shapes, region bounds,
    circle/line consistency, and incomplete fraction-diagram warnings.
  - `test_pdf_ingestion.py`: PDF extraction, page ranges, provenance, OCR warnings,
    corrupt files, and the ingestion CLI.
  - `test_pacing.py`: word-count duration calibration.
  - `test_quality_report.py`: persisted-job quality and assembly evidence.
  - `test_lesson_planner.py`: source-grounded lesson-plan parsing, provenance,
    duration normalization, validation, and provider output failures.
  - `test_pdf_workflow.py`: PDF→LessonPlan→planning, cache reuse/staleness,
    dry-run/planning-only modes, CLI errors, and quality reports.
  - `test_semantic_diagram_validation.py`: circle partitions, fraction bars,
    flowcharts, graphs, geometry relationships, strict safe-area layout, and
    legacy compatibility.
  - `test_web_api.py`: frontend serving, PDF upload, job creation, duplicate
    protection, completed video/quality, demo, and resume API.
  - `test_job_recovery` coverage in `test_orchestrator.py`: interrupted job
    resume, validated-scene reuse, corrupt media reset.
  - `test_cache_admin.py`, `test_ocr_adapter.py`, `test_pdf_figures.py`,
    `test_figure_mapping.py`: cache cleanup, OCR detection/languages, embedded
    figure provenance, and grounded figure associations.
  - `test_backup_restore.py`, `test_retention.py`, `test_educational_quality.py`:
    backup integrity/restore, upload retention, and separate educational
    quality dimensions.
  - `test_scene_contract.py`: schema invariants, transitions, artifact-key
    validation, secret redaction, ordering.
  - `test_settings.py`: YAML/env precedence, path resolution, secret exclusion,
    invalid configuration handling.
  - `test_storage.py`: traversal rejection, atomic round trips, lock exclusivity,
    temporary-directory containment, registry provenance/redaction.
  - `test_validation.py`: passing measurable checks, duration/audio/text/style
    failures, unavailable checks, validation-agent rejection persistence.
  - `test_generation_service.py`: measured metadata, retry/backoff, non-retryable
    failure, duplicate lock, reuse, cancellation.
  - `test_gemini_provider.py`: capability honesty, fake-client output handling,
    prompt construction, retryable error mapping, non-HTTPS URI rejection.
- `integration/`
  - `test_lesson_pipeline_integration.py`: real planning-to-video flow with a fake
    LLM and fake provider through FFmpeg generation, validation, and assembly.
  - `test_cli_lesson_pipeline.py`: documented full-pipeline CLI in plan-only mode.
  - `test_assembly.py`: scene-index ordering, normalization, intro/outro cards,
    final verification, assembly gate.
  - `test_orchestrator.py`: complete generate -> validate -> assemble flow,
    retryable rejection -> regeneration, unsatisfiable rejection, cancellation.

## Test media and fakes

`tests/helpers.py` provides:

- `FakeNarrator`: deterministic local WAV writer.
- `FakeProvider`: deterministic 320x180 clip + text manifest, configurable
  failures and silent attempts.
- clip/scene/scene-set factories and `make_generated_scene`,
  `make_validated_scene`.
- `require_ffmpeg`: skips with a prerequisite message when tools are missing.

No real TTS voice, real Gemini credential, or external service is required by the
suite.

## Conventions

- Tests must not contain real credentials.
- Tests must not require paid calls or network access.
- Prefer typed exceptions and observable artifact/state assertions.
- Keep synthetic clips small (320x180, low fps, 1-2 seconds) to bound runtime.
