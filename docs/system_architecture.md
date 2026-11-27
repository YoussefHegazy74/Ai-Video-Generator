# System Architecture

**Status:** scene planning, deterministic packaging, the runtime adapter, media
generation/validation, and assembly are integrated as one synchronous local
pipeline. Document ingestion, lesson planning, personalization, a live LLM
adapter, the API server, database, worker queue, authentication, and container
deployment are not implemented.

## Layers and dependency direction

```text
scripts / future API
        |
agents (planning agents, packaging, orchestration, generation, validation, assembly)
        |
services (pipeline factories, generation, validation, assembly, storage)
        |
models + video/whiteboard contracts + integrations contracts/adapters
        |
core (settings, constants, exceptions, logging) + storage + utils
```

Two scene contracts sit at the centre of the graph:

- `video/scene_contract.py` (`ScenePackage`) is the provider-neutral planning
  package produced by `ScenePackager`.
- `video/generation_contract.py` (`SceneSpec`/`SceneSet`) is the runtime media
  contract consumed by generation, validation, and assembly.
- `agents/orchestration/runtime_adapter.py` is the only bridge between them and
  is deliberately deterministic.

Dependencies point downward. Domain models do not import services or adapters.
Provider adapters depend on the provider contract, not on the orchestrator.
Storage consumers use artifact keys through `ArtifactStorageService`; they do not
construct absolute paths.

### Ingestion

- `ingestion/pdf_parser.py`: pypdf extraction, page provenance, empty-page warnings.
- `ingestion/page_extractor.py`: page-range selection, heading inference, and planning excerpts.
- `agents/planning/`: structured LessonPlan generation, deterministic source/duration validation.
- `agents/planning/lesson_planner_agent.py`: injected-LLM planner used by the PDF workflow.
- `whiteboard/diagram_intent.py`: optional semantic diagram objects, relationships, partitions, labels, highlights, and invariants.
- `whiteboard/diagram_validation.py`: deterministic diagram completeness and safe-area validation.
- `whiteboard/layout_contract.py`: shared normalized safe area, title/caption bands, and reserved bottom overlay.
- `services/pdf_workflow.py`: PDF→LessonPlan→existing pipeline coordination and cache reuse.
- `services/job_recovery.py`: persisted job/scene reconstruction and corrupt-media reset for resume.
- `services/web_jobs.py`: persistent web-job manifests and subprocess orchestration.
- `services/cache_admin.py`: scene/assembly cache inspection and safe cleanup.
- `api/app.py`: FastAPI API plus static studio frontend.
- `web/`: responsive HTML/CSS/JavaScript studio.
- `ingestion/ocr.py`: optional local pdftoppm+tesseract adapter/detection.
- `ingestion/figure_extractor.py`: embedded PDF figure extraction with page provenance.
- `scripts/run_pdf_to_video.py`: dry-run, planning-only, full, and reuse CLI.
- `ingestion/document_loader.py`, `content_normalizer.py`: safe loading and conservative text normalization.
- `services/document_service.py`, `scripts/inspect_pdf.py`: ingestion use case and CLI.

### Core

- `core/constants.py`: scene/job enums, legal transitions, severity rules, and
  schema/policy versions.
- `core/exceptions.py`: typed exception hierarchy with stable codes, retryability,
  structured details, and optional causes.
- `core/logging.py`: structured JSON or plain logging with safe fields.
- `core/settings.py`: typed YAML + `AIVG_*` environment settings, path resolution,
  and secret handling.
- `utils/identifiers.py`, `utils/paths.py`: safe identifiers and storage keys.

### Contracts and media

- `models/lesson_plan.py`, `models/source.py`, `models/scene.py`,
  `models/visual_plan.py`, `models/scene_planning.py`: planning contracts.
- `whiteboard/*`: board layout, drawing primitives, handwriting, highlights,
  continuity, and the combined `WhiteboardPlan`.
- `video/scene_contract.py`: planning `ScenePackage`.
- `video/generation_contract.py`: runtime scene/job-adjacent models.
- `video/scene_timing.py`: planning timeline plus provider duration helpers.
- `video/media_probe.py`: argument-list FFmpeg/FFprobe wrappers with timeouts,
  captured diagnostics, frame extraction, audio-level measurement, and black
  detection.
- `video/audio_video_validation.py`: policy and measurable validation checks.
- `video/continuity.py`: scene-set uniqueness/order/style checks.
- `video/assembly.py`: assembly options/plan/manifest and deterministic renderer.

### Integrations

- `audiovisual_generation_provider.py`: provider Protocol, capabilities, duration
  selection, request/result models.
- `deterministic_whiteboard_provider.py`: default local renderer; text/equation layout, geometric primitives, labels, highlights, progressive action timing, legacy fallback.
- `gemini_omni_provider.py`: optional real AI adapter.
- `narration_synthesizer.py`: local Windows SAPI and FFmpeg `flite` adapters.
- `opencode_go_llm_client.py`: default production structured-output LLM adapter
  using OpenCode Go's OpenAI-compatible Chat Completions endpoint; JSON Schema
  mode, Draft 2020-12 validation, bounded retries, quota-aware fail-fast,
  usage/cost tracking, credential redaction.
- `groq_llm_client.py`: compatibility structured-output LLM adapter using Groq
  Chat Completions JSON Schema mode; lazy SDK import, Draft 2020-12 validation,
  bounded retries, credential redaction.
- `gemini_llm_client.py`: alternative structured-output LLM adapter implementing
  the same ``LLMClient`` protocol; lazy SDK import, JSON Schema validation,
  bounded retries, credential redaction.
- `llm_provider.py`: stable re-export of the LLM boundary and adapter.
- `provider_factory.py`: configuration-driven construction of video providers,
  narrators, and the LLM client.
- `storage_provider.py`: storage Protocol.

### Planning agents

- `agents/scripting/script_agent.py`: `SceneScript` generation.
- `agents/whiteboard/whiteboard_director_agent.py`: `WhiteboardPlan` direction
  with cross-scene continuity.
- `agents/visual_design/visual_design_agent.py`: `VisualPlanningResult`.
- `agents/scene_packaging/`: deterministic `ScenePackage` composition and
  provider-neutral prompt data.
- `agents/orchestration/lesson_pipeline.py`: planning-agent ordering and the
  planning-to-runtime handoff.
- `agents/orchestration/runtime_adapter.py`: planning package to runtime scene
  translation, including provenance and whiteboard text.

### Services and agents

- `services/pipeline_factory.py`: central wiring of settings into planning and
  media components.
- `services/scene_generation_service.py`: capability checks, locking, retries,
  probing, storage, measured metadata, scene persistence.
- `services/video_assembly_service.py`: assembly input gate, temporary lifecycle,
  final verification, manifest storage.
- `services/storage_service.py`: artifact-level storage and provenance.
- `agents/validation/scene_validation_agent.py`: validation gate and report/state
  persistence.
- `agents/orchestration/workflow_orchestrator.py`: synchronous job state machine,
  progress, cancellation, retry/reject, and assembly integration.

## Authentication and ownership

`services/auth.py` provides an optional local account layer: SQLite users,
PBKDF2-HMAC-SHA256 password hashes with per-user salts, opaque session tokens
stored only as SHA-256 hashes, expiry, CSRF tokens, and login throttling.
`api/app.py` supports four explicit modes (`local`, `accounts`, `token`,
`proxy`). In accounts mode, the session cookie is HttpOnly and the CSRF cookie is
a double-submit value required on non-GET API calls.

Every persisted web job and upload sidecar contains an immutable `owner_id`; new
media job and scene-set records also persist it. `WebJobManager` filters and
checks owner IDs for lists, details, logs, quality, figures, video, uploads,
cancellation, resume, and rebuild. Cross-user access raises the same
`WebJobNotFound` as a missing record and is returned as HTTP 404. Legacy records
without an owner resolve to `local`; `services/ownership_migration.py` provides
a dry-run, conflict-detecting, backup-before-apply migration.

## Source-figure rendering

Extracted PDF figures retain page number, figure SHA-256, source PDF SHA-256,
caption, extraction method, association confidence, section/source excerpt, and
original/extracted/generated distinctions. `ingestion/figure_usage.py` turns
associations into explicit usage decisions. Only confirmed or explicitly
reviewed figures are attached by `video/figure_integration.py` to
`SceneSpec.visual.source_figures`; probable/unmapped figures stay in the review
artifact.

The existing deterministic renderer reserves a pane and renders the source
image with aspect preservation, a caption band, safe-area bounds, optional
reviewed highlight, and a side-by-side generated explanation. There is no second
video pipeline. Validation checks provenance, asset hash, layout overflow,
caption collision, aspect ratio, highlight containment, and narration/figure
vocabulary. Quality reports expose separate figure dimensions.

## Semantic whiteboard compilation

Production whiteboard planning requests `SemanticWhiteboardPlan` 2.0: scene
objective, ordered teaching steps, text/expressions, semantic diagram type,
values, labels, points, and highlights. The model does not calculate drawing
coordinates. `whiteboard/semantic_plan.py` deterministically compiles semantic
diagrams into the existing `WhiteboardPlan` drawing actions, diagram intents,
handwriting cues, highlights, and safe regions. Legacy low-level plans remain
accepted by the existing contract. The renderer and runtime scene contract are
unchanged.

## Educational intelligence layer

`education/` adds a deterministic evaluation layer over the existing planning and
media artifacts:

- versioned benchmark cases (`benchmarks/educational/v1/cases.json`);
- evidence loading from lesson plans, scene planning, visual planning, runtime
  scene sets, assembly manifests, and final MP4s;
- bounded deterministic math checks;
- source-claim, objective-coverage, worked-example, narration, visual, and
  cross-agent consistency validators;
- actual final-video frame inspection and reproducible frame artifacts;
- JSON/Markdown benchmark reports and publication gates.

The layer does not replace the production validators. It consumes their
persisted output and adds educational expectations. Unsupported or ambiguous
claims return `needs_review`; they are not promoted to correctness by another
model's opinion. `evaluate_pdf_workflow` now includes the `education.*`
dimensions and a `quality_gate` value in its coverage report.

## OpenCode Go provider

`OpenCodeGoLLMClient` implements the existing `LLMClient` boundary against
`https://opencode.ai/inference/go/v1/chat/completions` with
`deepseek-v4.1-flash`. It sends a compatibility-filtered JSON Schema, validates
the response against the full local schema, records token usage plus
`opencode.list_cost`, and enforces a per-job list-cost ceiling. DeepSeek hidden
reasoning is disabled by default for structured planning so reasoning tokens do
not consume the agent's JSON output budget; `llm.opencode_reasoning` can select
`low`, `high`, or `max`. Authentication, quota exhaustion (HTTP 402 or quota
messages), rate limits, invalid requests, unknown models, and transient server
errors are classified separately. Quota exhaustion fails fast and never enables
extra paid usage.

## Local Ollama provider (legacy)

`OllamaLLMClient` implements the existing `LLMClient` boundary against the local
Ollama `/api/chat` endpoint. It passes the request JSON Schema to Ollama's
structured-output `format` field, strips only grammar keywords that Ollama
0.32.1 rejects (`maxLength`, `pattern`, `not`), validates the response against
the full local schema, records usage when returned, uses bounded retries, and is
selected only through `llm.provider=ollama`. It is retained for compatibility
and is not the default. Qwen is not required for normal generation.

## Configuration and secrets

Precedence: model defaults < `config/settings.yaml` <
`config/video_generation.yaml` < `AIVG_*` environment variables. Relative paths
resolve against the repository root, not the current working directory.

`OPENCODE_API_KEY`, `GEMINI_API_KEY`, and `GROQ_API_KEY` are the credentials
read. OpenCode Go is the default planning provider; Gemini is shared by the paid
video provider and the Gemini planning adapter; Groq is a compatibility adapter.
Each is stored in a Pydantic `SecretStr` with
`exclude=True` and `repr=False`, is absent from `model_dump()` and
`public_dict()`, and is never logged. Provider metadata and failure details also
redact secret-like keys. LLM selection, model, temperature, timeout, output
budget, and retry policy live under `llm.*` and `AIVG_LLM_*`.

## Persistence and artifacts

`LocalFileStorage` validates keys, resolves them inside the storage root, writes
atomically with `os.replace`, and keeps temporary work directories under the
configured temp root. `ArtifactRegistry` is an atomic JSON provenance log for
single-process use. Job/scene manifests are written as JSON artifacts.

```text
artifacts/
  artifact_registry.json
  .work/
  jobs/<job_id>/
    job.json
    scene_set.json
    scenes/<index>-<scene_id>/{video,manifest,validation,scene}.json/mp4
    final/{final.mp4,assembly_manifest.json}
```

The artifact registry is not a distributed database. Concurrent writers from
multiple processes are not supported.

## Job execution and progress

The orchestrator owns a `GenerationJob` with explicit stages (`preparing`,
`generating`, `validating`, `assembling`, `verifying`, `completed`, `failed`,
`cancelled`). Progress percentages come from completed work units, not fabricated
timers. Stage history is persisted. Cancellation is cooperative and checked
between scenes and around assembly.

There is no background execution. A future API/worker can call
`WorkflowOrchestrator.run()` and persist/stream the same job model, but that
integration does not exist yet.

`LessonPipeline` runs planning first, then the media orchestrator. Planning
failures happen before a job exists and propagate as typed agent/packaging
errors; media failures are recorded on the job. Planning results are not cached
or resumable.

## Failure handling and idempotency

- Expected failures use typed exceptions with stable codes and sanitized details.
- Planning LLM calls retry only timeouts, connection failures, rate limits, and
  transient 5xx statuses, up to `llm.max_attempts`. Authentication and invalid
  requests are never retried, and the SDK retry loop is disabled.
- Gemini 3.6+/4 reject or ignore sampling parameters; the Gemini adapter omits
  temperature for those models.
- Both LLM adapters preserve sanitized provider 4xx/5xx details (message,
  reason, invalid field, request parameter names) without logging prompts or
  keys. Groq errors are categorized as authentication, model_not_found,
  invalid_request, rate_limit, timeout, connection, provider_unavailable, or
  malformed_response.
- Provider failures are retried only when marked retryable, with bounded
  exponential backoff and jitter.
- Validation can request regeneration only through explicitly retryable blocking
  checks, bounded by `max_validation_attempts`.
- Local generation locks prevent duplicate work on one host. Locks are released
  in `finally`; a crashed process can leave a stale lock that must be removed
  manually after verifying no generation is running.
- Scene state transitions are legal-transition checked; illegal transitions raise
  `SceneStateError`.
- Assembly verifies the final media before storing it, so a failed render does not
  become a completed job.

## Observability and cost control

- Structured logs include job/scene IDs, stage, provider, attempt counts, measured
  durations, and error codes; secrets are not logged.
- The environment check reports installed tools/capabilities and whether the
  Gemini key is configured, without making a paid call.
- The default provider is local and free. The Gemini provider is opt-in and paid;
  it is never selected by default, and automated tests use a fake client.
