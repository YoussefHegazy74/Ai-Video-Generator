# AI Educational Video Generator

> **Status:** the engine is now operable through a real local web studio:
> upload a PDF, create a job, follow actual pipeline status, play/download the
> MP4, inspect quality, resume, and rebuild. Text-PDF pages become an
> LLM-generated, validated `LessonPlan` and then a verified narrated MP4 through
> the existing scene planning and local media pipeline. Both the PDF workflow and the authored
> `LessonPlan` JSON workflow are implemented. A persistent queued worker,
> owned-process cancellation, job recovery, backup/restore, optional OCR,
> embedded-figure provenance, real authenticated accounts with enforced job and
> artifact ownership, source-figure review/rendering, and the FastAPI/web studio
> are implemented. Personalization agents remain placeholders.
>
> The default renderer is a **local deterministic whiteboard renderer**, not an
> AI video model. **OpenCode Go** with `deepseek-v4.1-flash` is the default
> cloud structured-output planning provider; it has been live-verified across
> fractions, geometry, and coordinate-graph lessons. No local GPU or Ollama
> server is required for normal generation. Groq and Gemini remain selectable
> compatibility providers. Local Ollama/Qwen support is retained but is not the
> default and is not required.

## Web studio

![Lecture landing page](docs/assets/studio-landing.jpg)

```bash
python -m pip install -e ".[web]"
python scripts/run_web_studio.py --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/`. The studio supports PDF upload and inspection, a
project wizard, real job progress, persistent history, MP4 playback/download,
quality reports, source-figure review, resume/rebuild, and a cached real-engine
demo. Accounts are optional in local mode; when enabled, registration, login,
logout, CSRF, session expiry, and per-user project isolation are enforced. See
[`docs/web_api.md`](docs/web_api.md) and
[`docs/multi_user_and_source_figure_rendering_report.md`](docs/multi_user_and_source_figure_rendering_report.md).

| Workspace | Results |
| --- | --- |
| ![Workspace](docs/assets/studio-workspace.jpg) | ![Results](docs/assets/studio-results.jpg) |

## Vision

Turn selected pages from a book or PDF into a personalized, long-form educational
video presented as a screen-shared digital whiteboard lesson. An instructor's
voice explains the material while handwriting, diagrams, equations, code,
highlights, and pointer motion appear progressively. No instructor face or body
is shown.

The primary workflow accepts a text-based PDF, a page range, audience level,
language, target duration, and teaching style, then generates the lesson plan,
script, whiteboard direction, visual plan, narration, and final video. Scanned
pages are reported as requiring OCR. OCR is optional: native text is never
silently replaced, and OCR-derived pages are marked explicitly.

## What is implemented

| Area | Status | Location |
| --- | --- | --- |
| Domain contracts (source, lesson plan, script, whiteboard, visual, timing) | Implemented, dependency-free dataclasses | `src/ai_video_generator/models/`, `whiteboard/`, `video/` |
| Script Agent | Implemented, injected structured LLM boundary | `agents/scripting/` |
| Whiteboard Director Agent | Implemented: layout, primitives, handwriting, highlights, continuity, optional semantic diagram intent | `agents/whiteboard/` |
| Example & Visual Agent | Implemented: pedagogical visual plan and required text | `agents/visual_design/` |
| Planning timeline and duration limits | Implemented, planning estimates only | `video/scene_timing.py` |
| Scene Packager | Implemented, deterministic `ScenePackage` composition | `agents/scene_packaging/` |
| Production LLM adapters | OpenCode Go (default), Groq, and Gemini: structured output, retries, schema validation, usage/cost tracking | `integrations/opencode_go_llm_client.py`, `integrations/groq_llm_client.py`, `integrations/gemini_llm_client.py` |
| Planning-to-runtime adapter | Implemented: `ScenePackage` to `SceneSpec`/`SceneSet` | `agents/orchestration/runtime_adapter.py` |
| Lesson pipeline (planning to video) | Implemented orchestration with injected components | `agents/orchestration/lesson_pipeline.py` |
| Generation service | Implemented: provider capabilities, retries, locks, measured probing | `services/scene_generation_service.py` |
| Deterministic whiteboard renderer | Implemented: geometry, labels, highlights, Pillow frames, local TTS, FFmpeg mux | `integrations/deterministic_whiteboard_provider.py` |
| Gemini Omni adapter (optional) | Contract-tested only; no live call; paid; no duration control | `integrations/gemini_omni_provider.py` |
| Semantic whiteboard compiler | Implemented: compact plan 2.0, deterministic fraction bar/geometry/graph/number-line/flowchart primitives, legacy compatibility | `whiteboard/semantic_plan.py` |
| Scene validation | Implemented: streams, codecs, duration, audio, black/blank frames, exact-text manifest, source-figure provenance/layout/caption checks, semantic diagram checks | `video/audio_video_validation.py`, `whiteboard/diagram_validation.py` |
| Educational benchmark | Implemented: 12 grounded cases, deterministic math/claim/objective/consistency checks, final-MP4 evaluation, JSON/Markdown reports, quality gates | `education/`, `benchmarks/educational/v1/`, `scripts/run_educational_benchmark.py` |
| Final assembly | Implemented: normalization, title cards, overlays, cuts/fades, FFprobe verification | `video/assembly.py` |
| Storage | Implemented: atomic local storage, artifact registry, locks, job temp dirs | `storage/`, `services/storage_service.py` |
| Configuration | Implemented: YAML + `AIVG_*` overrides, typed settings | `core/settings.py`, `config/` |
| PDF ingestion and figures | Implemented: native text, page ranges, excerpts, headings, empty-page warnings, optional OCR, embedded-figure extraction, grounded associations, reviewed render decisions | `ingestion/`, `video/figure_integration.py` |
| Web studio + API | Implemented: accounts/login/CSRF, per-user projects, upload wizard, real progress, MP4 playback/download, quality, figure review/render decisions, cancel/resume/rebuild, complete Arabic UI | `api/`, `web/`, `services/auth.py`, `services/web_jobs.py` |
| Authentication and ownership | Implemented: SQLite accounts, PBKDF2-SHA256, opaque hashed sessions, CSRF, login throttling, owner-scoped jobs/uploads/artifacts, legacy migration | `services/auth.py`, `services/ownership_migration.py`, `api/app.py` |
| Persistent worker | Implemented: FIFO queue, concurrency limit, restart recovery, owned-process cancellation, duplicate protection | `services/web_jobs.py` |
| Job recovery | Implemented: persisted job/scene validation, corrupt-media reset, validated-scene reuse, assembly continuation | `services/job_recovery.py` |
| Backup/restore | Implemented: SHA manifest, verification, dry-run restore, conflict checks | `services/backup.py` |
| Cache management | Implemented: scene/assembly inspection, invalid detection, safe cleanup, upload retention | `services/cache_admin.py`, `services/retention.py` |
| PDF → LessonPlan planner | Implemented: source-grounded structured LLM output, deterministic source/reference/duration validation | `agents/planning/` |
| PDF → MP4 workflow | Implemented: ingestion, planning cache/reuse, existing pipeline, quality report | `services/pdf_workflow.py`, `scripts/run_pdf_to_video.py` |
| Personalization agents | Not implemented (placeholders) | `agents/personalization/` |
| Live LLM provider adapters | OpenCode Go live-verified; Groq live-verified earlier; Gemini implemented but not live-verified here | `integrations/opencode_go_llm_client.py`, `integrations/groq_llm_client.py`, `integrations/gemini_llm_client.py` |
| HTTP API | Implemented in `api/app.py`; see `docs/web_api.md` | `api/` |
| Distributed workers / database | Not implemented (local SQLite auth store only) | — |

## Integrated pipeline

```text
PDF + page range                                  authored LessonPlan JSON
        |                                                   |
        v                                                   |
PDF ingestion -> SourceExcerpts                             |
        |                                                   |
        v                                                   |
LessonPlannerAgent -> validated LessonPlan -----------------+
        |
        v
ScriptAgent -> SceneScript
        |
        v
WhiteboardDirectorAgent (+ previous plan) -> WhiteboardPlan
        |
        v
VisualDesignAgent -> VisualPlanningResult
        |
        v
ScenePackager -> ScenePackage  (script + whiteboard + visual + timeline + sources)
        |
        v
SceneRuntimeAdapter -> SceneSet (runtime SceneSpec per scene, contiguous indices)
        |
        v
WorkflowOrchestrator
   generate (provider) -> probe -> validate -> retry/reject -> assemble -> verify
        |
        v
artifacts/jobs/<job_id>/final/final.mp4 + assembly_manifest.json
```

Two contracts intentionally coexist:

- `ScenePackage` (`video/scene_contract.py`) is the provider-neutral planning
  package. It preserves segment IDs, key points, whiteboard anchors, source
  excerpts, and the planning timeline.
- `SceneSpec`/`SceneSet` (`video/generation_contract.py`) is the runtime media
  contract. It carries authoritative narration text, target duration, lifecycle
  state, media references, validation, and failure metadata.

`SceneRuntimeAdapter` is the only bridge between them. It never rewrites
narration, and it copies every source excerpt into runtime source references.

## Installation

Requirements:

- Python 3.11+ (verified here on Python 3.14.4)
- FFmpeg and FFprobe on `PATH` (verified with FFmpeg 8.0.1) with `libx264`,
  AAC, `concat`, `overlay`, `fade`, `silencedetect`, `blackdetect`, `drawtext`,
  and preferably the `flite` audio source
- A local TTS path: Windows SAPI or FFmpeg `flite`
- For real planning with OpenCode Go (default): `OPENCODE_API_KEY`. No extra
  SDK is required; the adapter uses the declared `httpx` dependency.
- For real planning with Groq instead: `AIVG_LLM_PROVIDER=groq`,
  `GROQ_API_KEY`, and the optional `groq` package
  (`python -m pip install -e ".[groq]"`).
- For real planning with Gemini instead: `AIVG_LLM_PROVIDER=gemini`,
  `GEMINI_API_KEY`, and `python -m pip install -e ".[google]"`.
- Without a provider credential, artifact mode and all tests still run.

```bash
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python scripts/check_environment.py
```

The scripts also insert `src/` on `sys.path`, so a source checkout works without
installation. Use `python -m pytest` when `pytest` is not on `PATH`.

## Accounts, ownership, and source figures

Local single-user mode remains the default: no credentials are required and
legacy records without an owner resolve to `"local"`. To enable real accounts:

```bash
AIVG_WEB_AUTH_MODE=accounts \
AIVG_WEB_REGISTRATION_ENABLED=false \
python scripts/run_web_studio.py --host 127.0.0.1 --port 8000

# Create accounts while public registration is disabled
python scripts/create_user.py --email teacher@example.org
```

Passwords use PBKDF2-HMAC-SHA256 with per-user salts; sessions are opaque tokens
hashed at rest, expire by default after 12 hours, and use CSRF double-submit
cookies. Every job, upload, video, log, figure, quality report, and control is
owner-scoped on the server. Another user's identifiers return a generic 404.

Legacy single-user data can be assigned safely with a dry run first:

```bash
python scripts/migrate_ownership.py --owner local
python scripts/migrate_ownership.py --owner local --apply
```

Embedded PDF figures are extracted with page/figure hashes and associated to
lesson sections. Confirmed associations may render automatically; probable and
unmapped associations are preserved for review and are not rendered until a user
approves them. A scene can render the original source figure with a caption,
full-width, side-by-side with generated whiteboard explanation, or with a
reviewed highlight region. See
`docs/multi_user_and_source_figure_rendering_report.md` for the architecture,
validation checks, quality dimensions, and migration details.

## Educational benchmark

The benchmark evaluates the whole chain, not just whether an MP4 exists:

```bash
# List the curated core suite
python scripts/run_educational_benchmark.py --list

# Render authored offline cases with real local TTS, validation, assembly, and
# final-MP4 frame inspection
python scripts/run_educational_benchmark.py --mode render --json

# Evaluate existing PDF-workflow and media-job artifacts
python scripts/run_educational_benchmark.py \
  --mode evaluate --case fractions-core \
  --workflow-dir artifacts/pdf_runs/<run> \
  --job-dir artifacts/jobs/<job>
```

The benchmark reports separate dimensions for subject accuracy, source fidelity,
objective coverage, explanation quality, visual pedagogy, narration quality,
agent consistency, and video integrity. It blocks critical factual/forbidden
claims and corrupt or missing required video; warnings and `needs_review` remain
visible rather than being averaged away. See
[`docs/educational_intelligence_benchmark_report.md`](docs/educational_intelligence_benchmark_report.md)
and [`benchmarks/educational/v1/README.md`](benchmarks/educational/v1/README.md).

## Real-world validation and live-provider status

OpenCode Go (`deepseek-v4.1-flash`) produced three complete real PDF-to-MP4
lessons: fractions, geometry/area, and coordinate distance. All three passed the
curated educational benchmark with **0 failures** and were verified with
FFprobe, full FFmpeg decode, and representative frame inspection. Fraction
provenance had zero unsupported statements; geometry and coordinate lessons had
zero source-ID errors.

Earlier Groq and Qwen validations remain documented under
`docs/groq_provider.md` and
`docs/gemini_ollama_provider_validation_report.md`. The current provider report
is
[`docs/opencode_go_provider_validation_report.md`](docs/opencode_go_provider_validation_report.md).

## Whiteboard reliability

Production planning now requests a compact semantic whiteboard plan rather than
low-level drawing coordinates. A deterministic compiler converts semantic
steps and diagrams into the existing validated `WhiteboardPlan` primitives.
Legacy low-level plans remain accepted. See
[`docs/whiteboard_reliability_milestone_report.md`](docs/whiteboard_reliability_milestone_report.md).

## Long-form lessons (5, 10, 30 minutes)

The long-form path wraps the existing short-form `PDFWorkflow` in resumable
chapters. Each chapter is generated, validated, and cached independently; the
final MP4 is the ordered concatenation of the chapter videos.

```bash
export OPENCODE_API_KEY=...

PYTHONPATH=src AIVG_LLM_PROVIDER=opencode_go \
AIVG_LLM_OPENCODE_MODEL=deepseek-v4.1-flash \
.venv/bin/python scripts/run_long_form_video.py \
  --pdf benchmarks/long_form/v1/source/foundations_math.pdf \
  --duration 300 \
  --job-id longform-5min-demo \
  --output-dir artifacts/long_form/longform-5min-demo \
  --width 640 --height 360 --fps 12 --plain-logs
```

Supported milestones are 300, 600, and 1800 seconds. Re-run the same command to
resume; completed chapters are reused unless the source, plan, provider, model,
or duration changed. `--force-rebuild` invalidates the plan and chapters.

Verified results: 5-minute lesson **284.5 s**, 10-minute lesson **570.2 s**, and
30-minute lesson **1661.4 s** (27:41). The 30-minute build is 7.7% short because
the authored source supports about 27–28 minutes at the measured voice pace;
it is not padded or repeated. See
[`docs/long_form_validation_report.md`](docs/long_form_validation_report.md).

Chapter state, manifests, duration checks, and provider usage are written under
the output directory. The final MP4 is stored at
`artifacts/jobs/<job-id>/final/final.mp4`. The web studio exposes 5/10/30 minute
presets and chapter-level progress. See
[`docs/long_form_architecture.md`](docs/long_form_architecture.md).

## Bilingual lessons (`en` / `ar-EG`)

The studio offers exactly two narration languages:

- English (`en`, LTR)
- Egyptian Arabic (`ar-EG`, `العربية المصرية`, RTL)

The language is validated at the API, persisted in the job record, passed
through lesson/script/whiteboard planning, and included in planning, scene, and
long-form cache identities. English uses Kokoro/Piper through `narrator: auto`
and is unchanged. Egyptian Arabic defaults to Gemini 3.8 Flash TTS with the
selected male voice `ar-eg-training-8` through `narrator_ar: gemini_tts`; Edge,
Azure, and the hosted Spaces remain explicitly selectable. There is no silent
fallback between them.
Arabic board text uses Noto Naskh Arabic with RTL shaping; equations and code
keep standard notation. Mixed Arabic/English elements use a dual-script face so
English technical terms embedded in Arabic lines do not render as tofu boxes.
Per-element `language`, `direction`, `alignment`, `semantic_role`, and optional
`explanation` metadata are supported, with automatic inference when omitted.
Both languages expose the same 30 s, 1, 2, 5, 10, and 30 minute presets; 5/10/30
minute jobs use the same chapter architecture. Arabic narration uses a
structured speech plan: canonical text, visible text, and a speech-only
terminology form are separate. For Gemini, standard English technical terms
remain in the canonical mixed script and are explained in Egyptian Arabic; for
Edge, the versioned Arabic glossary still speaks established terms in Arabic
while the whiteboard keeps the English canonical terms. A separate
`egyptian_lexicon_v1` applies confirmed/reference-verified Egyptian speech forms
such as `النهارده` → `إنَّهَارْدَة`; suspected forms stay opt-in for listening
evaluation. The default is a single consistent voice with no mid-sentence
speaker switching; the historical segmented Salma+Aria experiment remains
available but is not the default. Dedicated Egyptian models can be selected with
`narrator_ar: namaa_space`, `narrator_ar: voicetut_space`, or
`narrator_ar: edge_tts`; these adapters never fall back to each other. Narration
defaults to a 0.95 speech-rate factor (5% slower) with independent
Arabic/English overrides. Same-voice pronunciation strategies are under human
evaluation in
`artifacts/audio_quality/natural-narration-redesign-v1/`, and the dedicated
pronunciation benchmark is
`artifacts/audio_quality/egyptian-pronunciation-v2/`; the earlier benchmarks
remain at `artifacts/audio_quality/natural-egyptian-single-voice-v1/` and
`artifacts/audio_quality/egyptian-pronunciation-v1/`. See
[`docs/mixed_script_rendering.md`](docs/mixed_script_rendering.md) and
[`docs/audio_quality_report.md`](docs/audio_quality_report.md) and
[`docs/natural_egyptian_narration_report.md`](docs/natural_egyptian_narration_report.md).

```bash
PYTHONPATH=src AIVG_LLM_PROVIDER=opencode_go \
.venv/bin/python scripts/run_pdf_to_video.py \
  --pdf examples/mini_lesson.pdf --pages 1 \
  --duration 30 --max-scenes 1 --language ar-EG \
  --job-id arabic-demo --output-dir artifacts/pdf_runs/arabic-demo \
  --width 640 --height 360 --fps 12 --no-intro --no-outro --plain-logs
```

## Local neural narration

The default `auto` narrator prefers Kokoro-82M (`af_heart`), then Piper
(`en_US-ljspeech-high`), then Windows SAPI, then FFmpeg flite. Kokoro and Piper
are local, CPU-only, and require no account or API key; model files are
downloaded separately under `models/` (ignored by Git). Speech-only
normalization converts fractions, powers, roots, coordinate pairs, and units
into natural English. See
[`docs/tts_provider_report.md`](docs/tts_provider_report.md).

## OpenCode Go provider (default)

OpenCode Go is an OpenAI-compatible cloud gateway. The adapter calls
`https://opencode.ai/inference/go/v1/chat/completions` with
`deepseek-v4.1-flash`, requests a JSON Schema, validates the full response
locally, and records tokens plus `opencode.list_cost`. Hidden reasoning is
disabled by default for structured planning so reasoning tokens cannot consume
the agent's JSON budget.

```bash
export OPENCODE_API_KEY=...
python scripts/llm_smoke_test.py --provider opencode_go --json
```

Configuration:

| Setting | Default | Environment override |
| --- | --- | --- |
| Provider | `opencode_go` | `AIVG_LLM_PROVIDER` |
| Model | `deepseek-v4.1-flash` | `AIVG_LLM_OPENCODE_MODEL` |
| Base URL | `https://opencode.ai/inference/go/v1` | `AIVG_LLM_OPENCODE_BASE_URL` |
| Reasoning | `disabled` (`low`, `high`, `max` optional) | `AIVG_LLM_OPENCODE_REASONING` |
| Per-job list-cost ceiling | `2.00` USD | `AIVG_LLM_MAX_JOB_COST_USD` |

Authentication, quota exhaustion, rate limits, and transient server errors are
classified separately. Quota exhaustion and HTTP 402 fail fast; no extra paid
usage is enabled automatically. See
[`docs/opencode_go_provider_validation_report.md`](docs/opencode_go_provider_validation_report.md).

## Local Ollama provider (legacy compatibility)

The LLM abstraction still supports a local Ollama model without changing the
pipeline. This is not the default and is not required for normal generation:

```bash
AIVG_LLM_PROVIDER=ollama AIVG_LLM_OLLAMA_MODEL=qwen2.5:3b python scripts/llm_smoke_test.py --provider ollama --json
```

The adapter passes each request's JSON Schema to Ollama's structured-output
`format` field, then validates the response locally against the full schema and
the existing agent contracts. See
[`docs/gemini_ollama_provider_validation_report.md`](docs/gemini_ollama_provider_validation_report.md)
for measured Gemini/Qwen results. No live Gemini call is possible without a
configured key.

## Configuration

Precedence, lowest to highest:

1. Pydantic defaults in `core/settings.py`.
2. `config/settings.yaml`.
3. `config/video_generation.yaml` (validation and assembly).
4. `AIVG_*` environment variables (see `.env.example`).

Relative paths resolve against the repository root. The only credential read is
`GEMINI_API_KEY`; it is stored as a `SecretStr` and excluded from dumps and logs.
Copy `.env.example` to `.env` for local use and never commit a real `.env`.

Important defaults:

| Area | Default |
| --- | --- |
| Provider | `deterministic_whiteboard` (local, no credentials) |
| Arabic narrator | `gemini_tts` / `gemini-3.8-flash-tts` / `ar-eg-training-8` |
| English narrator | `auto` (Kokoro → Piper → SAPI → flite) |
| Planning LLM | `groq` / `openai/gpt-oss-120b` (default); `gemini` / `gemini-3.8-flash` alternative; 3 bounded retries |
| Planning scene duration | 5-120 s per scene |
| Validation scene duration | 5-120 s per scene; 1.5 s warning / 3 s failure drift |
| Validation minimums | 640x360, 8 fps, audio required |
| Assembly | 1280x720, 24 fps, H.264/AAC MP4, `fade_black`, intro/outro on |
| Generation retries | 3 attempts, 1 s base, 8 s cap, 0.25 s jitter |
| Validation retries | 2 attempts |

`config/agents.yaml` documents agent responsibilities and transitions; it is not
a runtime switch.

## Running

### PDF → LessonPlan → MP4

```bash
# Inspect extraction and source provenance without any LLM call
python scripts/run_pdf_to_video.py --pdf examples/mini_lesson.pdf --pages 1-2 --dry-run

# Generate and validate the LessonPlan and scene-planning artifacts only
python scripts/run_pdf_to_video.py --pdf examples/mini_lesson.pdf --pages 1-2 \
  --duration 30 --max-scenes 2 --planning-only

# Full live run
python scripts/run_pdf_to_video.py --pdf examples/mini_lesson.pdf --pages 1-2 \
  --duration 30 --max-scenes 2 --job-id pdf-demo

# Reuse a matching cached LessonPlan and planning artifacts (no LLM calls)
python scripts/run_pdf_to_video.py --pdf examples/mini_lesson.pdf --pages 1-2 \
  --duration 30 --max-scenes 2 --job-id pdf-demo-r2 --reuse-planning

# Apply reviewed source-figure decisions
export AIVG_WEB_AUTH_MODE=accounts
python scripts/run_pdf_to_video.py --pdf examples/mini_lesson.pdf --pages 1-2 \
  --duration 30 --max-scenes 2 --owner-id usr_example \
  --figure-decisions artifacts/pdf_runs/pdf-demo/figures/figure_decisions.json
```

`--output-dir` controls the workflow cache (`ingestion.json`, `lesson_plan.json`,
`planning/`, `quality_report.json`). Media jobs still go to
`artifacts/jobs/<job_id>/`. The quality report records selected pages, source
excerpt usage, plan validation, planning artifacts, final media, and provenance.
Stale or tampered caches are not reused. The lower-level
`scripts/inspect_pdf.py` remains available for extraction-only inspection.

### Full lesson pipeline with live planning

OpenCode Go is the default provider:

```bash
export OPENCODE_API_KEY=...
python scripts/run_lesson_pipeline.py \
  --lesson-plan examples/demo_lesson/lesson_plan.json \
  --save-planning-dir artifacts/planning/demo \
  --job-id demo-live
```

To use Gemini instead, set the provider before running:

```bash
export AIVG_LLM_PROVIDER=gemini
export GEMINI_API_KEY=...
python -m pip install -e ".[google]"
```

Without `--planning-dir`, the Script, Whiteboard Director, and Example & Visual
agents call the configured model. Planning artifacts are persisted when
`--save-planning-dir` is set, so later runs can use the credential-free path
below.

### Scene cache and resume

Deterministic whiteboard runs enable a verified cross-job scene cache under
`artifacts/cache/scenes/`. A rerun with the same scene content and provider
settings reuses valid clips instead of re-rendering them. Cache entries are
invalidated by canonical narration, speech-only narration, segment delivery
metadata, visual plan, duration, provider/renderer, narrator, terminology,
speech-normalizer, or configuration changes, and corrupted entries are
ignored. Use `--force-rebuild`
on any pipeline CLI for a full media rebuild. Planning reuse remains separate via
`--reuse-planning` / `--planning-dir`.

### Full lesson pipeline from planning artifacts

```bash
python scripts/run_lesson_pipeline.py \
  --lesson-plan examples/demo_lesson/lesson_plan.json \
  --planning-dir examples/demo_lesson/planning \
  --job-id demo
```

Use `--plan-only` to package and adapt scenes without touching media tools. The
default provider renders locally; the final video lands under
`artifacts/jobs/<job_id>/final/`.

`examples/demo_lesson/` was produced by `examples/build_demo_lesson.py`, which
drives the **real** planning agents and packager with a fixed fake LLM response
queue. It is a deterministic integration fixture, not a lesson planner. Regenerate
it with:

```bash
python examples/build_demo_lesson.py
```

### Media pipeline from a ready `SceneSet`

```bash
python scripts/run_pipeline.py \
  --scene-set examples/scene_set.sample.json \
  --job-id smoke
```

Useful options for both scripts: `--provider`, `--width`, `--height`, `--fps`,
`--no-intro`, `--no-outro`, `--cancel-file <path>` (cooperative cancellation
between work units), `--plain-logs`, and `--log-level`.

### LLM smoke test (one paid request)

```bash
export GROQ_API_KEY=...
python scripts/llm_smoke_test.py --show-request --json

# Gemini alternative
AIVG_LLM_PROVIDER=gemini python scripts/llm_smoke_test.py --show-request --json
```

This sends one minimal structured-output request through the configured adapter
and validates the response. It does not plan a lesson, render video, or run in
the test suite.

### Optional paid video provider

```bash
export GEMINI_API_KEY=...
python scripts/run_pipeline.py --provider gemini_omni --job-id gemini-demo
```

Gemini Omni exposes no documented duration control, so validation measures the
returned clip and may reject it for duration drift. No live Gemini call has been
verified in this repository.

## Storage layout

```text
artifacts/
  artifact_registry.json
  .work/                                  # job-scoped temporary render directories
  jobs/<job_id>/
    job.json
    scene_set.json
    scenes/<index>-<scene_id>/
      video.mp4
      manifest.json
      validation.json
      scene.json                          # runtime scene incl. source references
    final/
      final.mp4
      assembly_manifest.json
```

Artifact references are storage keys, never absolute paths. The final video is
stored only after FFprobe/FFmpeg verification.

## Testing

```bash
python -m pytest -q
python -m compileall -q src tests examples scripts
python examples/scene_planning_integration.py
```

The suite uses a deterministic fake LLM, synthetic media, and a fake provider.
It makes no network or paid calls. FFmpeg-dependent tests skip when the tools are
absent. The integrated test suite covers planning contracts, agent validation,
packaging, runtime adaptation, configuration, media generation/validation with
synthetic clips, and a full lesson-pipeline run through real FFmpeg assembly.

## Current limitations

- OCR requires a local Tesseract engine. The adapter and no-sudo setup path are
  implemented; this environment does not have system Tesseract installed.
- Embedded PDF figures are extracted and associated conservatively with pages,
  captions, sections, and scenes. They are not yet rendered into the final video
  or used as automatic replacements for generated diagrams.
- Arabic product UI copy is translated, but model-generated lesson content and
  backend diagnostics remain in the lesson language/English.
- Automatic personalization is not implemented.
- PDF-to-video live verification used a one-scene, two-page lesson because Groq's
  free tier enforces 8,000 TPM. Multi-scene runs may require a higher completion
  budget/backoff or a paid tier. `AIVG_LLM_MAX_OUTPUT_TOKENS`,
  `AIVG_LLM_MAX_ATTEMPTS`, and the backoff settings are the relevant controls.
- Lesson-plan, scene, and assembly caches are verified by input/model/prompt/
  provider fingerprints. Assembly normalization segments are persisted and
  reused only after probe/duration verification; `--force-rebuild` bypasses
  caches.
- Groq Structured Outputs are used in best-effort (`strict: false`) mode because
  strict mode requires every field to be required and `additionalProperties:
  false`, which the existing contracts intentionally do not do. Local Draft
  2020-12 and agent semantic validation remain authoritative; malformed or
  mismatched responses fail rather than being repaired.
- Groq reasoning tokens count toward `max_completion_tokens`; very large plans
  may need a higher `AIVG_LLM_MAX_OUTPUT_TOKENS`.
- The Gemini planning adapter remains implemented but unverified live in this
  environment. Gemini 3.6+/4 temperature handling and schema subset limits still
  apply as documented above.
- Provider-specific model IDs and schema subsets may need updating as Groq and
  Gemini APIs evolve; both are configurable.
- LLM provider retries are per-call only. Completed lesson-plan and scene-planning
  artifacts can be reused across runs, but a failed scene-planning run does not
  persist earlier scenes incrementally. No token/cost budget is implemented.
- The planning-to-runtime adapter intentionally flattens narration into one
  runtime string. Per-segment audio timing (`segment_id` anchors) is not carried
  into provider generation, so progressive whiteboard cues cannot yet be
  synchronized to real narration segments.
- The deterministic renderer now draws text, equations, circles/ellipses, lines,
  arrows, rectangles, paths, labels, and marker/underline/circle/box highlights
  with progressive reveal. It does not implement stroke-level handwriting,
  dashed/dotted lines, arcs as a separate action, filled shapes, or cross-scene
  carried actions; those are documented in `docs/whiteboard_renderer_upgrade.md`.
- `SceneSpec.source_references` preserves document/page/excerpt provenance but not
  `SourceKind`, capture references, captions, or on-screen citation display.
- Gemini Omni has no duration control and has only been contract-tested with a
  fake client.
- Semantic narration-to-visual alignment, source-accuracy scoring, and factual
  review remain unavailable unless represented by explicit deterministic checks.
- The worker is a local single-process FIFO queue with file locks; there is no
  distributed queue or database.
- No multi-user accounts/ownership. Network deployment requires an authenticated
  reverse proxy or the explicit token-auth mode; see `docs/deployment.md`.
- No server-side retention scheduler; cleanup commands are operator-invoked.
- No human-review workflow.
- Runtime scene IDs are stricter than planning IDs (64 chars, no `:`); the
  adapter rejects incompatible IDs with a clear error.
- Job resume restores persisted job/scene manifests, reuses valid scenes, and
  continues assembly. Interrupted assembly encoding restarts from verified
  normalized segments; arbitrary byte-offset encode resume is not claimed.
- Scene titles, equations, diagrams, and labels now share a deterministic layout
  contract: titles fit above geometry, geometry is shifted below same-region text,
  circle diameters follow the visible screen circle, and labels avoid occupied
  boxes. New plans can opt into `layout_contract` 1.1 safe-area and quality-policy
  validation; semantic `diagrams` declare objects, partitions, labels, and
  highlights. Legacy plans keep their previous behavior with explicit warnings.
  Bottom-band content in legacy plans can still be lifted over a diagram; add a
  layout contract and keep content above y=0.84.

## Repository layout

```text
config/                 Runtime YAML defaults (no secrets)
docs/                   Contracts, architecture, workflow, handoff, integration report
examples/               Sample scene set, deterministic demo lesson, planning example
scripts/                Environment check, media CLI, lesson CLI, PDF workflow CLI
src/ai_video_generator/
  agents/               Planning agents, packaging, validation, assembly, orchestration
  api/                  HTTP interface placeholders
  core/                 Settings, constants, exceptions, logging
  ingestion/            Text PDF parsing, page selection, normalization, source excerpts
  integrations/         LLM boundary, audiovisual providers, narration, storage protocol
  models/               Source, lesson, script, visual, planning, and job models
  personalization/      Style catalog placeholders
  services/             Use-case services and pipeline factories
  storage/              Local storage and artifact registry
  utils/                Identifiers and safe path helpers
  video/                Planning package, runtime scene contract, timing, probe, validation, assembly
  whiteboard/           Board layout, drawing, handwriting, highlighting, continuity
tests/                  Unit and integration tests
artifacts/              Generated outputs (ignored by Git)
data/                   Reserved runtime data directories
```

## Documentation

- `docs/groq_provider.md` - Groq model choice, structured-output mode, switching, and live verification.
- `docs/live_pipeline_run_report.md` - full pipeline audit, first live Groq run, MP4 validation, and blockers.
- `docs/whiteboard_renderer_upgrade.md` - geometry/action matrix, performance, and live geometry verification.
- `docs/autonomous_engineering_mission_report.md` - earlier geometry/pacing/ingestion milestone.
- `docs/pdf_to_video_milestone_report.md` - PDF→LessonPlan→MP4 architecture, validation, live run, frames, and remaining work.
- `docs/semantic_diagram_layout_milestone_report.md` - semantic diagram contracts, safe-area layout, label placement, validation, and live probes.
- `docs/semantic_diagram_quality_policy_report.md` - highlight/label/fraction quality policies, stronger flow/graph/geometry checks, and policy-1.0/1.1 compatibility.
- `docs/overnight_reliability_milestone_report.md` - scene cache, resume, failure recovery, multi-scene reliability, and performance measurements.
- `docs/master_product_completion_report.md` - complete engine, checkpoint/resume, cache, API, website, and verification report.
- `docs/web_api.md` - web studio startup, auth modes, API contract, ownership, and security model.
- `docs/deployment.md` - local/LAN deployment guard, accounts/proxy/token modes, and security limits.
- `docs/multi_user_and_source_figure_rendering_report.md` - accounts, sessions, CSRF, ownership migration, source-figure review/rendering, validation, quality, tests, and limitations.
- `docs/educational_intelligence_benchmark_report.md` - educational benchmark framework, dataset, deterministic validators, agent changes, MP4 inspection, scoring gates, offline results, and limitations.
- `docs/real_world_educational_validation_report.md` - Groq live execution status, source dataset, partial live results, offline comparison, OCR status, human-review package, release gates, and pilot-study design.
- `docs/whiteboard_reliability_milestone_report.md` - semantic whiteboard contract, deterministic compiler, compatibility, token reduction, tests, offline MP4s, and live readiness.
- `docs/opencode_go_provider_validation_report.md` - OpenCode Go endpoint, model, reasoning/cost policy, deterministic fixes, three live benchmark MP4s, and limitations.
- `docs/long_form_architecture.md` - chapter planning, resumable orchestration, duration profiles, TTS, assembly, API, and limitations.
- `docs/long_form_validation_report.md` - real 5/10/30-minute MP4 metadata, durations, decode/loudness, recovery evidence, and limitations.
- `docs/bilingual_validation_report.md` - English/Egyptian Arabic language architecture, TTS, RTL rendering, real Arabic samples, provenance, and limitations.
- `docs/tts_provider_report.md` - Kokoro/Piper evaluation, licenses, measured speed/levels, pronunciation normalization, and configuration.
- `docs/gemini_ollama_provider_validation_report.md` - historical Gemini availability blocker, Ollama/Qwen verification, measured token/latency results, comparison, and remaining provider blockers.
- `docs/backup_restore.md` - hash-verified backup, restore, and recovery.
- `docs/production_readiness_milestone_report.md` - durable worker, assembly
  checkpoints, OCR, figure mapping, localization, security, backup, and acceptance.
- `docs/ocr_setup.md` - system/local Tesseract setup and verification.
- `docs/llm_adapter_integration_report.md` - Gemini adapter decisions, tests, and limits.
- `docs/full_team_integration_report.md` - what was integrated, tested, and left open.
- `docs/system_architecture.md` - layers, dependency direction, storage, configuration.
- `docs/video_generation_pipeline.md` - planning-to-media stages and checks.
- `docs/scene_contract.md` - planning `ScenePackage` contract.
- `docs/generation_scene_contract.md` - runtime `SceneSpec`/`SceneSet` contract.
- `docs/team_component_contracts.md` - Script/Whiteboard component boundary.
- `docs/scene_planning_handoff.md` - handoff checklist and open decisions.
- `docs/agent_workflows.md` - agent roles and orchestration boundaries.
- `docs/implementation_plan_parts_5_7.md` - original generation/validation/assembly plan.
