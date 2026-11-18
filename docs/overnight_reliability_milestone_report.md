# Overnight Reliability Milestone Report

**Date:** 2026-11-18
**Branch:** `integration/full-team-integration`
**Base commits:** `ee6a323` (semantic quality policies), `1e35e4c`
**Final commit:** `67a6679effef935e868ffbf23a1d0b7bc7e60ec6` (source changes) plus this documentation update.

## 1. Executive summary

The pipeline now has a verified **cross-job per-scene render cache**, corruption
detection, safe cache invalidation, a `--force-rebuild` override, fail-fast Groq
daily-quota classification, and deterministic multi-scene/resume tests.

Verified result on the authored two-scene lesson:

- first job: 20.6 s wall, 2 scene renders;
- second job with the same planning: **2 cache hits, 11.6 s**, identical
  31.916667 s MP4;
- forced rebuild: 19.9 s, 0 cache hits.

The full suite passes at **463 tests**.

## 2. Architecture and reliability map

| Stage | Inputs | Persisted artifacts | Validation | Failure/retry | Cache/resume |
| --- | --- | --- | --- | --- | --- |
| PDF ingestion | PDF + page ranges | `ingestion.json` in PDF workflow dir | PDF signature, page range, extractable text, OCR warnings | Typed `PdfParseError`/`PageSelectionError`; no retry | PDF workflow writes manifest; planning cache fingerprints source hash/pages |
| Lesson planning | selected excerpts | `lesson_plan.json`, `lesson_plan.meta.json` | source IDs, pages, objectives, duration, source integrity | provider bounded retry; semantic failure terminal | fingerprint includes PDF hash, request, model, prompt; `--reuse-planning` |
| Script/Whiteboard/Visual | LessonPlan | `planning/<scene>.scene_planning.json`, `visual_planning.json`, `planning_manifest.json` | semantic/diagram/layout validation; whiteboard feedback retry | malformed/schema retry; semantic whiteboard bounded retry | manifest hashes + provider/model/prompt fingerprint; stale artifacts regenerated |
| Scene packaging/adaptation | planning artifacts | in-memory `ScenePackage`/`SceneSet` | duration/source/scene identity | typed errors | rebuild is cheap/deterministic |
| Scene rendering/TTS | runtime scene | scene clip, manifest, scene record per job; **cross-job cache entry** | provider readiness, probe, audio presence, validation later | provider retry; TTS/FFmpeg typed errors | content+provider fingerprint; SHA/size integrity; `--force-rebuild` |
| Scene validation | scene clip | validation report in scene record | streams, codec, duration, audio, blank frames, exact text | retry generation when validation recommends | cached clip still revalidated in new job |
| Assembly | validated clips | `final.mp4`, `assembly_manifest.json` | FFprobe verification, decode, audio non-silent | FFmpeg failures typed; no silent retry | assembly re-runs; scene clips reused |
| Quality report | job/workflow artifacts | `quality_report.json` | job/scene/media/semantic/source/provenance coverage | read-only | reports `scene_cache_hits` |

## 3. Reliability issues discovered

1. Completed scene clips were only reused inside the same in-memory `SceneSpec`;
   a rerun or a later failed stage re-rendered every clip.
2. The same-run generated-artifact check verified existence but not SHA/size, so
   a corrupted clip could be accepted as complete.
3. There was no CLI switch to force a full media rebuild.
4. Groq daily-quota 429 responses were classified as retryable rate limits,
   causing repeated pointless calls after the daily cap was already exhausted.
5. Scene cache hits were invisible in the quality report.
6. Multi-scene resume had no deterministic regression fixture.
7. Planning caches already existed and were safe, but media resume was absent.

## 4. Implemented improvements

### Cross-job scene cache

`SceneGenerationService` now supports an optional verified cache:

- key = SHA-256 of scene content (title, objective, section, narration hash,
  target duration, visual spec), provider identity, renderer/narrator settings,
  and selected duration;
- cache location: `artifacts/cache/scenes/<key>/`;
- cached video, manifest, and optional separate audio;
- cache metadata records provider/model/renderer/selection and file SHA/size;
- cache entry is used only after SHA/size verification;
- cached files are copied into the new job's temporary directory, probed, and
  finalized through the normal path, so validation/assembly remain authoritative.

Provider identity includes deterministic renderer version, dimensions, fps,
preset, CRF, narrator/rate/selection. Generic providers include capabilities plus
available width/height/fps/preset/crf/model attributes.

### Corrupt artifact detection

- cached video SHA/size mismatch → cache ignored, scene regenerated;
- cached metadata unreadable/invalid → ignored with a warning;
- existing same-run generated scene now verifies stored video SHA/size and raises
  `generated_artifact_corrupt` instead of accepting it.

### Cache controls

- deterministic whiteboard provider enables the cache by default;
- non-deterministic providers default to no cache unless explicitly enabled;
- `--force-rebuild` is available on `run_pipeline.py`,
  `run_lesson_pipeline.py`, and `run_pdf_to_video.py`;
- quality report coverage includes `scene_cache_hits`.

### Provider quota recovery

Groq 429 responses containing `per day`, `TPD`, `daily quota`, or
`requests per day` are now classified as `quota_exhausted`, **not retryable**.
Authentication, invalid request, and model errors remain terminal. Transient
429/5xx/timeout/connection errors retain bounded retry/backoff.

### Storage integrity

Cached and job artifacts use the existing atomic `LocalFileStorage` write path
(`put_file`/`put_bytes` temp file + `os.replace`). Cache write failures are logged
and do not invalidate a successfully generated scene.

## 5. Cache and resume behavior

Supported resume scopes:

- **Planning**: `--reuse-planning` reuses matching LessonPlan and scene-planning
  artifacts; stale/tampered artifacts regenerate.
- **Media**: rerun any CLI with the same scene content and provider settings;
  verified clips are reused across job IDs.
- **Partial multi-scene failure**: completed scenes remain in the cache; rerun
  generates only missing/failed scenes.
- **Full rebuild**: `--force-rebuild`.

Not implemented:

- loading an existing `job.json` and continuing the same job object;
- resuming assembly/encoding mid-file;
- distributed cache or cache eviction/GC;
- cross-machine cache.

The job directory is overwritten deterministically by a new run with the same
`job_id`; use a new job ID for experiments.

## 6. Failure recovery behavior

- Provider transient failures: bounded retry/backoff, typed diagnostics.
- Provider daily quota: fail fast with `quota_exhausted`.
- Auth/invalid request/model: no retry.
- TTS/FFmpeg/probe failures: typed provider/output errors; cache not written.
- Corrupt cache: ignored with warning; safe regeneration.
- Corrupt same-run scene artifact: explicit `generated_artifact_corrupt`.
- Cache write failure: logged; generated job continues.
- Planning stale/tampered: fingerprint/hash rejection; regeneration or explicit
  cache error.
- Missing final video/assembly manifest: quality report failure.

## 7. Multi-scene test results

New deterministic tests:

- orchestrator 3-scene job then expanded 5-scene job:
  - first run 3 provider calls;
  - expanded run 3 cache hits + 2 new renders;
  - final assembly order `scene-0..scene-4`, 5 scenes;
- partial failure: scene 2 fails in first job; resumed job reuses scene 1 and
  generates only scene 2 (provider requests = 1), completes both;
- 1-scene and 2-scene orchestrator fixtures remain green;
- scene order, IDs, durations, final manifest, and audio non-silent assertions
  remain covered.

## 8. Audio/video validation

Authored two-scene regression:

- `rel-cache-1`: 31.916667 s, 733,985 bytes;
- `rel-cache-2`: identical 31.916667 s, 733,985 bytes, 2 cache hits;
- both preserve H.264 640x360@12 and AAC 48 kHz stereo;
- both decode cleanly with `ffmpeg -v error -i ... -f null -`;
- quality report `passed`, `scene_cache_hits=2`.

PDF-generated planning regression:

- `pdf-cache-rel-1`: 16.97 s first render, 0 cache hits;
- `pdf-cache-rel-2`: 7.61 s, 1 cache hit;
- final MP4 26.218 s, 626,198 bytes, H.264 640x360@12, AAC 48 kHz
  stereo, clean decode;
- quality report `warning` only because the historical semantic plan predates
  policy 1.1 label/highlight declarations. Media reuse itself passed.

Existing validation continues to enforce audio presence, non-silence, stream
codecs, duration tolerance, blank frames, and exact-text manifest coverage.
No word-level timestamp claims are made.

## 9. Performance measurements

| Case | Measurement |
| --- | --- |
| PDF inspect pages 1-2 | 0.19 s, ~42 MB peak RSS |
| Authored 2-scene first render | 20.6 s |
| Authored 2-scene cached rerun | 11.6 s |
| Authored cached rerun with `/usr/bin/time` | 10.48 s, ~212 MB peak RSS |
| Authored forced rebuild | 19.9 s |
| PDF-derived planning first render | 16.97 s |
| PDF-derived planning cached rerun | 7.61 s |
| Scene cache disk | 724 KB for 3 cached scene entries |
| Job artifact disk | 1.6 MB for 2-scene job |
| Full test suite | 26.99 s for 463 tests |

The cache primarily avoids renderer/TTS work; final assembly still takes about
half the cached-run time. No concurrency was introduced.

## 10. Live provider usage

No new live Groq calls were made. The previous mission exhausted the daily quota
(192,590/200,000 tokens), then hit TPD and `json_validate_failed` with the
fallback model. Per policy, known quota failures were not retried.

The daily-quota fail-fast path is covered offline with a synthetic 429 response
asserting one call and no sleeps.

## 11. Implemented vs partial vs blocked

**Implemented and verified:** scene cache, cache invalidation, SHA/size checks,
cross-job reuse, partial-scene resume, force rebuild, daily-quota fail-fast,
quality cache-hit metric, multi-scene tests, authored workflow regression.

**Partially verified:** media resume relies on rerunning a job/CLI, not loading a
persisted job state object; assembly still re-encodes.

**Not implemented:** job-level checkpoint restore, cache GC, distributed cache,
word-level TTS alignment, concurrent workers, live semantic-policy verification.

**Blocked:** live Groq probes until daily quota resets.

## 12. Commands

```bash
# inspect PDF without LLM calls
python scripts/inspect_pdf.py examples/mini_lesson.pdf --pages 1-2 --excerpts --json

# planning-only PDF workflow, reusing matching planning
python scripts/run_pdf_to_video.py --pdf examples/mini_lesson.pdf --pages 1-2 \
  --duration 20 --max-scenes 1 --planning-only --reuse-planning

# full PDF workflow (scene cache enabled for deterministic renderer)
python scripts/run_pdf_to_video.py --pdf examples/mini_lesson.pdf --pages 1-2 \
  --duration 20 --max-scenes 1 --job-id pdf-demo

# rerun/resume media with a new job ID; verified scene clips are reused
python scripts/run_pdf_to_video.py --pdf examples/mini_lesson.pdf --pages 1-2 \
  --duration 20 --max-scenes 1 --job-id pdf-demo-resume --reuse-planning

# force a full media rebuild
python scripts/run_pdf_to_video.py --pdf examples/mini_lesson.pdf --pages 1-2 \
  --duration 20 --max-scenes 1 --job-id pdf-demo-rebuild --force-rebuild

# authored LessonPlan workflow
python scripts/run_lesson_pipeline.py --lesson-plan examples/demo_lesson/lesson_plan.json \
  --planning-dir examples/demo_lesson/planning --job-id demo-cached

# evaluate
python scripts/evaluate_job.py --job-dir artifacts/jobs/demo-cached --json
# or with PDF workflow provenance
python scripts/evaluate_job.py --workflow-dir artifacts/pdf_runs/<run> \
  --job-dir artifacts/jobs/<job> --json
```

## 13. Git status and commit information

Source changes are committed separately from the preceding semantic-policy work.
`.env` remains ignored and unchanged; generated videos and cache artifacts remain
untracked/ignored. The exact final hash and working-tree status are reported in
the final response.
