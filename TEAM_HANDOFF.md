# TEAM HANDOFF — AI Educational Video Generator

**Repository:** `/mnt/data/AI-Video-Generation`  
**GitHub:** `YoussefHegazy74/Ai-Video-Generator`  
**Current development branch:** `integration/full-team-integration`  
**Baseline HEAD before this handover commit:** `b99c4812ff0145d60cefba0456914246194715d7`  
**V6 output root:** `artifacts/production_final_v6/`  
**V6 final decision:** **FAIL — final videos not delivered**  
**Overall `/goal`:** **OPEN**

This document is the starting point for any new developer. Read it fully, then read `NEXT_STEPS_FOR_TEAM.md`, the V6 acceptance report, and the Phase 7 pre-render blocker report before changing code or media.

---

## 1. What this project is

The project turns selected pages from a book or PDF into a personalized educational whiteboard video. A narrated instructor explains the material while handwriting, diagrams, equations, code, highlights, and pointer motion appear progressively. No instructor face or body is shown.

The intended final product is a complete, coherent educational lesson — not a collection of disconnected slides and not merely a visual guided overview. The project supports English and Egyptian Arabic.

Primary capabilities implemented in the repository:

- PDF ingestion, page selection, source excerpts, and source-figure handling.
- Lesson planning, scripting, whiteboard direction, visual planning, scene packaging, and runtime adaptation.
- Deterministic whiteboard rendering with Pillow and FFmpeg.
- Local English narration through Kokoro/Piper and hosted Arabic narration options.
- Lesson assembly, validation, captions, and final MP4 verification.
- Local web studio/API, accounts, ownership, job queue, resume, and backup/restore.
- Long-form lesson support and an educational benchmark suite.

The repository is a working engineering platform, but the V6 lesson production work is **not delivered**.

---

## 2. Read these first

### Authoritative current status

1. `artifacts/production_final_v6/FINAL_PRODUCTION_ACCEPTANCE_REPORT.md` — **the source of truth for V6 acceptance**.
2. `artifacts/production_final_v6/audit/PHASE_8_ACCEPTANCE_GATE.json` — structured V6 acceptance gate.
3. `artifacts/production_final_v6/PHASE_7_RENDER_REPORT.md` — exact pre-render blockers and missing spoken lines.
4. `artifacts/production_final_v6/audit/PHASE_7_PRERENDER_GATE.json` — structured pre-render gate.
5. `artifacts/production_final_v6/PHASE_6_INTEGRATION_REPORT.md` — source/audio/visual integration state.

### Execution history

- `artifacts/production_final_v6/PHASE_1_ROOT_CAUSE_AUDIT.md`
- `artifacts/production_final_v6/PHASE_2_AUDIO_CONTINUITY_REPAIR.md`
- `artifacts/production_final_v6/PHASE_3_NARRATIVE_COHESION_PLAN.md`
- `artifacts/production_final_v6/PHASE_4_ARABIC_COHESION.md`
- `artifacts/production_final_v6/PHASE_5_ENGLISH_COHESION.md`
- `artifacts/production_final_v6/phase6/reviews/` and `phase8/reviews/` — independent reviews.

### Prior production baselines

- V5: `artifacts/production_final_v5/PRODUCTION_FINAL_REPORT.md`
- V4: `artifacts/production_final_v4/PRODUCTION_FINAL_REPORT.md`
- V3: `artifacts/production_readiness_v3/final_report.md`

These are historical baselines. Do not treat V5 as the V6 deliverable.

---

## 3. Repository state at handover

The handover was prepared from branch `integration/full-team-integration` at baseline HEAD `b99c4812ff0145d60cefba0456914246194715d7`.

At inspection time:

- The local branch was **28 commits ahead** of `origin/integration/full-team-integration`.
- The worktree contained extensive source/documentation changes and untracked implementation files from the V3–V6 work.
- Production artifacts and local models are intentionally ignored by `.gitignore`.
- No V5 production file was modified.
- No final V6 MP4 exists.
- The handover publication commit and push result are recorded in `artifacts/team_handover/TEAM_HANDOVER_PUBLICATION_REPORT.md`.

**Never reset, clean, stash, rebase, or force-push to “make the tree clean.”** The working tree contains the project’s implementation history. Preserve it.

---

## 4. Architecture

### Top-level layout

```text
src/ai_video_generator/
  agents/          planning, scripting, whiteboard, visual design, packaging, orchestration
  api/             FastAPI web/API surface
  core/            settings, constants, errors, logging
  ingestion/       PDF text, pages, source excerpts, figures
  integrations/    LLM, TTS, deterministic renderer, Gemini Omni, providers
  models/          domain and runtime contracts
  services/        workflows, auth, jobs, storage, backup, retention
  video/           scene contracts, timing, validation, assembly, captions, continuity
  whiteboard/      layout, semantic plans, drawing instructions, validation
scripts/           production pipelines, audits, builders, benchmarks
tests/             unit and integration coverage
web/               web studio frontend
config/            YAML defaults; no real secrets
docs/              architecture, contracts, runbooks, historical reports
artifacts/         generated outputs (ignored by Git; local-only)
models/            local TTS weights (ignored by Git; local-only)
```

### Main pipeline

```text
PDF + page range
  -> PDF ingestion / SourceExcerpts
  -> LessonPlannerAgent -> validated LessonPlan
  -> ScriptAgent -> SceneScript
  -> WhiteboardDirectorAgent -> WhiteboardPlan
  -> VisualDesignAgent -> VisualPlanningResult
  -> ScenePackager -> ScenePackage
  -> SceneRuntimeAdapter -> SceneSet / SceneSpec
  -> WorkflowOrchestrator
       generate -> probe -> validate -> retry/reject -> assemble -> verify
  -> final MP4 + manifest
```

Two contracts intentionally coexist:

- `ScenePackage` — provider-neutral planning package.
- `SceneSpec` / `SceneSet` — runtime media contract.
- `SceneRuntimeAdapter` is the only bridge and never rewrites narration.

### Lesson-specific V6 source

The bilingual V6 work lives primarily in:

- `scripts/production_readiness_v6_english_plan.py`
- `scripts/production_readiness_v6_arabic_plan.py`
- `scripts/build_english_phase5_audio.py`
- `scripts/build_arabic_phase4_audio.py`
- `scripts/build_english_phase5_visual.py`
- `scripts/build_arabic_phase4_visual.py`
- `scripts/build_phase6_bilingual_bundle.py`
- `scripts/build_phase6_captions.py`
- `src/ai_video_generator/video/english_narrative.py`
- `src/ai_video_generator/video/arabic_narrative.py`
- `src/ai_video_generator/video/bilingual_continuity.py`
- `src/ai_video_generator/video/captions.py`
- `src/ai_video_generator/integrations/deterministic_whiteboard_provider.py`
- `src/ai_video_generator/integrations/visual_storytelling.py`
- `tests/unit/test_phase4_arabic.py`
- `tests/unit/test_phase5_english.py`
- `tests/unit/test_phase6_bilingual.py`

---

## 5. Version status

### V3 — production-readiness pilots

Completed source-level production-readiness work and pilot renders:

- English pilot: `artifacts/production_readiness_v3/en/pilot.mp4`
- Arabic pilot: `artifacts/production_readiness_v3/ar-EG/pilot.mp4`
- Audio-integrity repair fixed overlapping independent sentence cuts.
- Report: `artifacts/production_readiness_v3/final_report.md`
- V3 pilots are historical; they are not the final lesson.

### V4 — visual repair and 1080p30 re-render

Completed a broad visual repair and native 1080p30 render:

- English: 295.633 s.
- Arabic: 263.800 s.
- Fixed geometry, chart, label, RTL, caption, and composition issues.
- Report: `artifacts/production_final_v4/PRODUCTION_FINAL_REPORT.md`
- V4 media is local-only under `artifacts/production_final_v4/`.

### V5 — rendered bilingual lesson baseline

Completed and inspected actual MP4s:

- English clean master: 270.700 s, 1920×1080, 30 fps, H.264/AAC.
- Arabic clean master: 239.033 s, 1920×1080, 30 fps, H.264/AAC.
- Captioned variants carry selectable `mov_text` subtitle streams.
- V5 decision: **CONDITIONAL PASS**, with a perceptual Arabic pronunciation check still unverified.
- Report: `artifacts/production_final_v5/PRODUCTION_FINAL_REPORT.md`
- Media: `artifacts/production_final_v5/{english,arabic,audio,subtitles}/`
- V5 is preserved as a baseline. Do not overwrite it.

### V6 — sentence-integrity/cohesion rebuild

V6 rebuilt the lesson scripts from approved source audio and added source-level continuity, visuals, captions, and tests.

Current V6 source cut:

- English: 89 sentences, 16 beats, 40 runs, **495.675 s**, Kokoro `af_heart`.
- Arabic: 95 sentences, 16 beats, 33 runs, **445.235 s**, Gemini TTS `ar-eg-training-8`.
- Arabic duplicate opening-tail defect removed; acoustic run joins 0.52–0.86 s.
- Both source masters: 0 cut warnings.
- Captions: 121 English / 130 Arabic cues, absolute master timing.
- Source bundle: `conditional_pass`, 0 validation errors, 9 documented blockers.

**But V6 has no final MP4s and failed final acceptance.**

---

## 6. Why V6 received FAIL

The V6 acceptance report is authoritative. Summary:

1. **No final V6 MP4s exist.**
   The planned `english/`, `arabic/`, `subtitles/`, and `inspection/` output directories are absent.
2. **Core spoken definitions are missing.**
   - English: `EN-N2` clustering→neural, `EN-N3` threshold; `EN-N6` closing return is P1.
   - Arabic: `AR-N3`, `AR-N4`, `AR-N5`, `AR-N5b`, `AR-N6`, `AR-N7`.
3. **Arabic missing lines cannot be generated under the current constraints.**
   They require the approved Gemini TTS voice `ar-eg-training-8`. No local Arabic voice matches it. Paid API calls and voice changes were forbidden. A local substitute would be an audible speaker change, not a localized repair.
4. **Required visual work remains open.**
   English/Arabic linear-regression tables are chart-first; the shared renderer still uses a whole-frame fade without carry ghost/skeleton; English classification price/task leakage; Arabic classification s1 blank; old-object staging; English closing panel recap.
5. **Audio delivery conditions remain.**
   English RMS −22.18 dBFS vs −20.0 ±0.5 target; English runtime 8:15.7 vs 8:00 cap; English run-join hierarchy; Arabic 0.340 s overfitting→leakage jump; Arabic ASR threshold/provenance mismatch.
6. **No perceptual or final-file acceptance.**
   No one has watched/listened to a final V6 video because none exists. Decode, FFprobe, packet-gap, A/V sync, codec, caption-stream, and frame inspections were not possible.

The V6 source package is a **conditional-pass guided overview**, not the definition-complete final lesson the project intends.

---

## 7. What exists and what does not

### Exists (local source/evidence)

- V6 English and Arabic source audio masters.
- V6 plans, manifests, visual specs, scene specs, timelines, captions, and bundle.
- V6 Phase 1–8 reports and review evidence.
- V6 source tests and renderer/visual/caption regression tests.
- V5 rendered videos, audio, and subtitles.
- V4/V3 historical artifacts.
- Local model weights under `models/` (ignored; not committed).

### Does not exist

- `artifacts/production_final_v6/english/english_clean_master.mp4`
- `artifacts/production_final_v6/english/english_captioned_master.mp4`
- `artifacts/production_final_v6/arabic/arabic_clean_master.mp4`
- `artifacts/production_final_v6/arabic/arabic_captioned_master.mp4`
- Final V6 subtitle copies under `artifacts/production_final_v6/subtitles/`
- V6 render manifest
- V6 post-render technical audit
- V6 inspection frames

Do not fabricate any of these.

---

## 8. Approved voices and audio constraints

| Language | Approved voice | Provider | Constraints |
|---|---|---|---|
| English | `af_heart` | Kokoro (local) | Keep voice and provider; local model files are in `models/kokoro/`; no downloads in a locked task. |
| Arabic (Egyptian) | `ar-eg-training-8` | Gemini TTS (hosted) | Keep voice/provider; requires explicit authorization for paid calls; no local matching voice; do not substitute Piper/Edge. |

Hard rules carried through V6:

- Do not regenerate full narration.
- Do not change voice, provider, or model.
- Do not make paid API calls without explicit approval.
- Do not download models in an offline/locked task.
- Do not replace Arabic with a different speaker to avoid the paid dependency.
- Preserve the approved source audio and exact sentence text.

English missing lines are technically producible with the local Kokoro model. Arabic missing lines are not producible without the approved hosted voice or an explicit product waiver.

---

## 9. Testing: what passes and what it does not prove

Verified at the V6 source/spec level:

- Phase 6 integration tests: **19 passed** at the V6 acceptance snapshot.
- V6 acceptance snapshot full suite: **1032 passed**, 2 unrelated pypdf deprecation warnings.
- At this handover, the current full suite is **1074 passed**, 3 third-party deprecation warnings.
- Visual structural gates pass.
- Renderer text-fit audit passes at event ends, sentence midpoints, and per action.
- Captions validate at file level.

What the tests do **not** prove:

- That a final video exists.
- That narration is perceptually complete, natural, or correctly pronounced.
- That scene transitions are visually correct in motion.
- That text is not clipped or wrongly shaped in actual frames.
- That Arabic RTL/mixed-script typography renders correctly.
- That A/V sync, packet continuity, codecs, and caption streams are valid in a final mux.
- That the lesson is definition-complete.

Never present a passing test suite as final-video acceptance.

---

## 10. Setup and environment

Verified from the repository README and project metadata:

- Python **3.11+** required; this environment used Python 3.14.4.
- FFmpeg and FFprobe on `PATH`; verified FFmpeg 8.0.1 with libx264/AAC support.
- No real `.env` is committed. `.env.example` documents variables; `.env` is ignored.
- Local model weights are not committed; see `models/README.md`.
- Artifacts are not committed by default; see `.gitignore`.

Suggested setup:

```bash
cd /mnt/data/AI-Video-Generation
python -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"
python scripts/check_environment.py
python -m pytest -q
```

Optional extras:

```bash
python -m pip install -e ".[web]"       # FastAPI web studio
python -m pip install -e ".[tts]"       # Piper/Kokoro/Edge dependencies
python -m pip install -e ".[google]"    # Gemini SDK
python -m pip install -e ".[groq]"      # Groq SDK
```

On Python 3.14, `kokoro-onnx` may require `--ignore-requires-python` as documented in `models/README.md`.

Provider credentials are read from environment variables; never commit them. The default planning provider is OpenCode Go; Groq, Gemini, and Ollama remain selectable. Do not make paid calls merely to inspect the repository.

The README is broad and partly historical. For production status and blockers, the V6 acceptance report overrides older claims.

---

## 11. Authoritative vs historical files

### Authoritative for current V6 status

- `artifacts/production_final_v6/FINAL_PRODUCTION_ACCEPTANCE_REPORT.md`
- `artifacts/production_final_v6/audit/PHASE_8_ACCEPTANCE_GATE.json`
- `artifacts/production_final_v6/PHASE_7_RENDER_REPORT.md`
- `artifacts/production_final_v6/audit/PHASE_7_PRERENDER_GATE.json`
- `artifacts/production_final_v6/PHASE_6_INTEGRATION_REPORT.md`
- `TEAM_HANDOFF.md`
- `NEXT_STEPS_FOR_TEAM.md`

### Historical/contextual

- V3/V4/V5 reports and media.
- Phase 1–5 V6 reports and review addenda.
- Older docs under `docs/` that describe earlier milestones or limitations.
- The README’s broad feature list and older “current limitations” section.

When documents disagree, use the latest V6 acceptance/Phase 7 evidence and the current manifests/specs.

---

## 12. Preservation rules

- V5 files are read-only references. Do not overwrite or delete them.
- V6 evidence under `artifacts/` is preserved locally; media is large and ignored by Git.
- `.env`, `.venv`, `.playwright-mcp/`, `models/` weights, caches, and generated media must not be committed.
- Do not drop unrelated pre-existing changes to make a clean commit.
- Do not force-push, rewrite history, delete branches/tags, or reset the worktree.
- Do not claim that V6 videos were delivered unless the four final MP4s exist and have passed full technical/perceptual review.

---

## 13. Recommended continuation

Use `NEXT_STEPS_FOR_TEAM.md`. The shortest honest path is:

1. Decide whether the product is definition-complete or explicitly a guided overview.
2. If definition-complete, obtain authorization and record the missing approved-voice lines.
3. Rebuild audio masters and downstream artifacts.
4. Close the visual and audio delivery conditions.
5. Render both languages at 1920×1080, 30 fps, H.264/AAC.
6. Run the full post-render audit and independent acceptance review.
7. Only then mark `/goal` complete.

Do not skip the missing spoken content and do not substitute a different Arabic voice.

---

## 14. Contact/ownership

The GitHub repository is `YoussefHegazy74/Ai-Video-Generator`. Team members need explicit repository access from the owner; publication does not grant access. See `artifacts/team_handover/TEAM_HANDOVER_PUBLICATION_REPORT.md` for the verified publication state.
