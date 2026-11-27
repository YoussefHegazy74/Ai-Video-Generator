# Phase 6 — Bilingual Production Integration Plan (V6)

**Date:** 2026-11-27  
**Repository:** `/mnt/data/AI-Video-Generation`  
**Branch:** `integration/full-team-integration`  
**HEAD:** `b99c4812ff0145d60cefba0456914246194715d7`  
**Status:** Design and evidence only. **No TTS, no render, no media edit, no source edit.** This report is the only file written.

**Inputs read:**

- `artifacts/production_final_v6/PHASE_1_ROOT_CAUSE_AUDIT.md`
- `artifacts/production_final_v6/PHASE_2_AUDIO_CONTINUITY_REPAIR.md`
- `artifacts/production_final_v6/PHASE_3_NARRATIVE_COHESION_PLAN.md`
- `artifacts/production_final_v6/PHASE_4_ARABIC_COHESION.md`
- `artifacts/production_final_v6/PHASE_5_ENGLISH_COHESION.md`
- `artifacts/production_final_v6/phase4/arabic/` and `phase5/english/` manifests, visual specs, scene specs, timelines, alignment and ASR files
- `scripts/build_arabic_phase4_audio.py`, `scripts/build_english_phase5_audio.py`
- `scripts/build_arabic_phase4_visual.py`, `scripts/build_english_phase5_visual.py`
- `scripts/production_readiness_v6_arabic_plan.py`, `scripts/production_readiness_v6_english_plan.py`
- `src/ai_video_generator/video/arabic_narrative.py`, `english_narrative.py`
- `tests/unit/test_phase4_arabic.py`, `tests/unit/test_phase5_english.py`
- The Phase 4 and Phase 5 review addenda, where they disagree with the main reports.

**Artifact snapshot note:** the Phase 4/5 visual specs and visual builders were regenerated during this review (08:51–08:52 local). This plan is pinned to the hashes in Appendix A. The frozen bundle must use those hashes, not prose descriptions. The existing Phase 4/5 audio manifests and masters did not change during this review.

**Scope rule:** Phase 6 integrates the two language paths. It does not merge their approved plans, rewrite their sentences, regenerate audio, or overwrite V5/V6. Where the current artifacts already fail a gate, the gate is marked FAIL; no source is changed in this phase.

---

## 1. Executive summary

The two language paths are now structurally aligned but not yet integration-ready.

Both lessons have the same **16 beats**, the same **14 concepts**, and the same **five sections plus opening and closing**:

```
FRAME → DATA 3 → MODEL 4 → TRAIN 3 → EVALUATE 3 → DEPLOY 1 → CLOSING
```

They do **not** share a schema, a timing model, a render profile, a dependency registry, or a validation harness. They were built as two independent paths with different join policies, different ASR counts, different visual regions, and different levels. That is acceptable as long as the integration layer treats them as two language records inside one bundle, not as two halves of one merged timeline.

**Current state:**

| Dimension | English | Arabic |
|---|---|---|
| Beats / concepts | 16 / 14 | 16 / 14 |
| Sentences / source runs | 89 / 40 | 95 / 33 |
| Master | 495.675 s (8:15.7), 24 kHz mono | 445.609 s (7:25.6), 24 kHz mono |
| Voice | Kokoro `af_heart` | Gemini TTS `ar-eg-training-8` |
| Master RMS / peak | −22.18 / −1.50 dBFS | −20.00 / −1.53 dBFS |
| Longest exact-zero run | 0.229 s | 1.79 ms |
| Natural pauses | 49; 0.39–1.53 s; median 0.54 s | 62; 0.35–0.885 s; median 0.55 s |
| Joins | 24 run + 15 beat; beat median 0.710 s | 32 joins; median 0.79 s |
| Unusual join finding | Run-join median 1.005 s **longer** than beat median 0.710 s | Two section jumps 0.32 / 0.335 s |
| ASR content | 89/89 resolve; 6 rows below 1.0; 2 review | 95/95 resolve; 92/95 or 91/95 depending on count; 36 manifest `reviewed_rows` |
| Visual plan | 799 actions; 14 story events; 6 handoffs; 224 ticks | 769 actions; 14 story events; 6 handoffs; 224 ticks |
| Visual readiness | Structural QA pass, **not renderable** | Structural QA pass, **not renderable** |
| New audio recorded | None | None |

**The five integration facts that drive this plan:**

1. **The visual specs are not renderable in premium mode.** A direct isolated `fit_text_block(..., premium=True)` check fails **24 English** and **77 Arabic** text actions at 1920×1080. The exact renderer dry run is worse: **317 English / 358 Arabic text-fit failure events**, because `_draw_actions` keeps expired text actions and 64 zero-duration overlays per language stack in their regions. At 1280×720 and 960×540, handoff still fails in both languages and rail/kicker fail in Arabic. This is a hard blocker: the premium renderer raises `ProviderOutputError` when the complete block does not fit.
2. **English classification geometry has a real collision.** Two titles occupy the same rectangle (`PREDICT A CATEGORY` and `PRICE → CATEGORY`; normalized overlap 0.0185), and the price-band stage is drawn over the task-card stage. The current spec has **14 nontrivial labelled-rectangle overlaps** in that beat. The `beat_cover` wipe was removed, which is correct, but the two stages were not separated.
3. **The whole-frame fade still erases the new continuity anchors.** `_apply_story_fade()` blends the entire frame toward the board colour at up to 0.92. It pre-rolls the fade, but it still washes out the rail, case card, and headline. It also derives boundaries from `story_events[1:]`, which is **13 boundaries**, not the required **15**; opening→data and deployment→closing have no fade boundary at all.
4. **Section handoff chips overlap the first spoken sentence.** All 12 handoffs (6 per language) run for 1.4 s from the beat start, while the first sentence starts 0.0–0.61 s later. Measured overlap is **0.79–1.4 s**. The handoff should expire at the first speech onset, or become a persistent section marker.
5. **The bilingual contract is incomplete.** A minimal Phase 6 bundle snapshot now exists (`artifacts/production_final_v6/phase6/bundle/bilingual_bundle.json`, schema `6.0-bilingual-integration`). It records the two language cuts and the shared 16-beat order, but it has no artifact hash lock, no gate registry, no callback/closing contract, no render profile, and no unified ASR count. `N5` is still listed as an English dependency even though the audio review says it is superseded. Arabic has 36 manifest `reviewed_rows`, 4 low-confidence rows, and 5 coverage rows below 0.50 depending on the cutoff; those are three different counts.

**Verdict:** the audio is ready for a **review render** with conditions; the visual plan is not. Do not render a final V6 video yet. Fix the text-fit/action-lifetime contract, the English classification geometry, and the whole-frame fade first. Document the linear-table re-authoring, Arabic classification geometry, level, and runtime as release blockers with named decisions. Then extend the minimal bundle into a real registry with gates and a hash lock.

### 1.1 Current Phase 6 bundle snapshot and its gaps

A parallel Phase 6 bundle has been generated:

- `artifacts/production_final_v6/phase6/bundle/bilingual_bundle.json`
- `artifacts/production_final_v6/phase6/bundle/bilingual_bundle.md`
- `scripts/build_phase6_bilingual_bundle.py`
- `src/ai_video_generator/video/bilingual_continuity.py`

It is a useful first release envelope, but it is not the schema in §3. Its current behavior is:

| Area | Current bundle | Gap |
|---|---|---|
| Language records | EN/AR paths, sentence/beat/run counts, duration, sections | No per-artifact SHA-256; no voice/provider/direction/render-profile record. |
| Shared contract | 16 beat IDs, 7 sections, 3-4-3-3-1 counts | No gate status per contract; no handoff/callback/closing evidence. |
| Validation | Plan/manifest text/order, beat cursor, sentence monotonicity, role counts, no `beat_cover`, 14 story events | Does **not** test text fit, action lifetime, geometry collisions, handoff overlap, fade boundaries, callbacks, closing, level, or runtime as gates. |
| ASR | Custom `matched_fraction ≥ 0.45` and `strong_matches ≥ 2` policy | Produces 92/95 Arabic; does not reconcile 36 `reviewed_rows` / 4 low / 5 below 0.50. |
| Readiness | `conditional_pass` when `errors` is empty | Level/runtime/text-fit/linear/whole-frame blockers are prose only; they do not change readiness. |
| Story events | Requires exactly 14 | This enshrines the opening/closing audit blind spot instead of requiring 16 beats. |

This plan treats the existing bundle as the **first adapter target**, not as the final schema. The implementation should extend it in place rather than create a competing bundle. The audit gates in §4 are the missing content.

### 1.2 The renderer contract is worse than the isolated fit counts

The isolated fit counts in this report (24 English / 77 Arabic failing actions) are a lower bound. The parallel independent Phase 6 review ran the renderer's own `audit_scene_text()` at 960×540 and 1920×1080 and found:

- **317 English / 358 Arabic text-fit failure events**;
- **141 English / 139 Arabic distinct failing strings**;
- **64 zero-duration text actions per language** (32 kickers, 16 case cards, 16 rails);
- at 90% progress, **169 English / 156 Arabic text actions** are still included even though their `end_fraction` has passed;
- `_draw_actions` filters text actions by `start_fraction` only, not `end_fraction`;
- the same region then divides its height among stacked actions, producing 20–40 px slots for 31 px text.

This is a **spec/renderer contract bug**, not only a region-size problem. Fixing the rail/handoff heights alone will not make the scene render. The implementation must enforce action expiry and explicit persistent-overlay lifetimes before the text-fit gate can pass. The exact renderer dry run is the authoritative check; the isolated `fit_text_block` check is a fast pre-check.

---

## 2. What has to be integrated, and what must not be

### 2.1 Shared structure that already exists

The two plans share a beat vocabulary and order. This is the integration seam:

| Order | Beat ID | Section | Concept tick | Role (EN) | Role (AR) |
|---:|---|---|---:|---|---|
| 0 | `opening` | frame | — | opening | opening |
| 1 | `dataset` | data | 1 | definition | definition |
| 2 | `data_collection` | data | 2 | workflow | workflow |
| 3 | `data_preprocessing` | data | 3 | rationale | procedure |
| 4 | `linear_regression` | model | 4 | definition | definition |
| 5 | `classification` | model | 5 | definition | definition |
| 6 | `clustering` | model | 6 | contrast | contrast |
| 7 | `neural_network` | model | 7 | model | model |
| 8 | `training` | train | 8 | mechanism | mechanism |
| 9 | `gradient_descent` | train | 9 | mechanism | mechanism |
| 10 | `overfitting` | train | 10 | resolution | resolution |
| 11 | `leakage` | evaluate | 11 | integrity | integrity |
| 12 | `precision_recall` | evaluate | 12 | metrics | metrics |
| 13 | `calibration` | evaluate | 13 | resolution | resolution |
| 14 | `deployment` | deploy | 14 | production | production |
| 15 | `closing` | closing | — | closing | closing |

The only role difference is intentional: English `data_preprocessing` is a **rationale** (quality/bias), Arabic is a **procedure** (missing values/outliers/inspection). The bundle must allow a per-language role override without treating it as a mismatch.

### 2.2 What must not be merged

- Do not merge the two plans into one 16-beat plan. The sentence lists differ (89 vs 95), the beat sentence counts differ, and the labels/titles are language-specific.
- Do not align sentences across languages. There is no one-to-one sentence mapping; Arabic has 95 sentences and English 89, and the per-beat counts differ (e.g., Arabic opening 5 vs English 3; English precision/recall 10 vs Arabic 8).
- Do not force a common duration. Arabic is 50.066 s shorter (11.2%). The section proportions differ substantially: Arabic evaluation is 96.4 s vs English 128.0 s; Arabic deployment is 25.3 s vs English 40.8 s.
- Do not force a common voice, provider, ASR policy, join count, or exact join timing. The bundle validates **contracts**, not identical media.
- Do not overwrite the V5 baseline or the V6 Phase 2 audio masters. The Phase 4/5 artifacts are separate recuts.

### 2.3 What must be shared

- One language registry with a stable language tag and direction.
- One beat/section registry with stable beat IDs and order.
- One bundle schema and hash lock.
- One render profile (resolution, fps, premium mode, codecs, loudness).
- One ASR reporting policy (threshold, count, review status).
- One dependency registry with `recorded`, `not_recorded`, and `superseded` statuses.
- One callback and closing contract.
- One set of gate definitions and one acceptance report.

---

## 3. Shared bundle schema and language registry

### 3.1 Design principle

The bundle is a **view over two approved language plans**, not a third plan. It imports the existing `load_plan()` functions and reads the existing manifests. It does not import `production_readiness_v3_plan.py`, does not mutate the Phase 4/5 plans, and does not rewrite the manifests.

Proposed modules:

| Path | Purpose |
|---|---|
| `src/ai_video_generator/video/lesson_bundle.py` | Pydantic models, adapters, hash/canonicalization, gate report types. |
| `src/ai_video_generator/video/language_registry.py` | Language records, visual profiles, ASR/caption/QA policies. |
| `scripts/build_lesson_bundle.py` | Reads the two manifests/plans, emits `bundle.json`, `languages.json`, `bundle.lock.json`. |
| `scripts/validate_lesson_bundle.py` | Runs per-language and bilingual gates; emits `bundle_validation.json`/`.md`. |
| `schemas/lesson_bundle.schema.json` | JSON Schema, `additionalProperties: false`. |
| `schemas/language_registry.schema.json` | JSON Schema for the registry. |

Planned outputs (the minimal `phase6/bundle/bilingual_bundle.json` already exists and should be extended, not replaced):

```
artifacts/production_final_v6/phase6/bundle/
  bundle.json              # normalized superset of the current bilingual_bundle.json
  languages.json           # registry
  bundle.lock.json         # per-artifact SHA-256 lock
  render_profile.json
  exceptions.json
  bundle_validation.json
  bundle_validation.md
  captions/
    en.json
    ar-EG.json
```

### 3.2 Language registry

`languages.json` is the single source of truth for per-language paths, hashes, voice, direction, layout, and policy. It must not contain sentence text or beat narration.

| Field | Type | Rule |
|---|---|---|
| `schema_version` | string | `language-registry/1.0` |
| `bundle_id` | string | Matches `bundle.json`. |
| `languages[]` | array | Exactly two records in this bundle: `en`, `ar-EG`. |
| `language_tag` | string | BCP-47: `en`, `ar-EG`. |
| `display_name` | string | `English`, `Arabic (Egyptian)`. |
| `direction` | enum | `ltr`, `rtl`. |
| `script` | enum | `Latn`, `Arab`. |
| `voice.provider` | string | `kokoro`, `gemini`. |
| `voice.id` | string | `af_heart`, `ar-eg-training-8`. |
| `voice.display` | string | Must equal the manifest `voice` exactly. |
| `source_scene_set.path` | path | Repo-relative; must exist. |
| `source_scene_set.sha256` | sha256 | Must equal the manifest `scene_set_sha256`. |
| `plan.module` | string | `scripts.production_readiness_v6_english_plan` / `_arabic_plan`. |
| `plan.sha256` | sha256 | Hash of the plan module. |
| `narrative.module` | string | `.../english_narrative.py` / `arabic_narrative.py`. |
| `narrative.sha256` | sha256 | Hash of the narrative module. |
| `sentence_splitter.version` | string | Must be the same splitter that produced the manifest. Record the regex/module hash. |
| `manifest.path` / `.sha256` / `.schema_version` | path/hash/string | Manifest must exist and hash-match. |
| `master.path` / `.sha256` / `.duration_seconds` | path/hash/float | Master must exist, hash-match, and be 24 kHz mono 16-bit. |
| `visual_spec.path` / `.sha256` / `.action_count` | path/hash/int | Visual spec must exist and hash-match. |
| `scene_spec.path` / `.sha256` | path/hash | Scene spec must exist and hash-match. |
| `timeline.path` / `.sha256` | path/hash | Timeline must exist and hash-match. |
| `asr.coverage_path` / `.model` / `.policy_id` | path/string/string | One policy per language, not prose counts. |
| `visual_profile.panel_side` | enum | `right` for English, `left` for Arabic. |
| `visual_profile.panel_bounds` | [x0,y0,x1,y1] | English `[0.50,0.18,0.96,0.84]`; Arabic `[0.045,0.18,0.505,0.84]`. |
| `visual_profile.text_bounds` | [x0,y0,x1,y1] | English `[0.045,0.035,0.475,0.80]`; Arabic `[0.525,0.035,0.955,0.80]`. |
| `visual_profile.rail_direction` | enum | `ltr` for English; `rtl` for Arabic. |
| `visual_profile.tick_anchor` | enum | `left` for English; `right` for Arabic. |
| `caption_policy.max_chars_per_line` | int | Per language; Arabic needs a smaller line budget. |
| `caption_policy.max_lines` | int | 2 for both; 3 only if the renderer can prove no drop. |
| `caption_policy.min_duration` / `.max_duration` | float | e.g., 1.2 s / 7.0 s. |
| `qa_policy.asr_thresholds` | object | Explicit matched-fraction and similarity cutoffs. |
| `qa_policy.allowed_exceptions` | array | Gate IDs with signed exception references. |
| `status` | object | Audio, visual, render, Arabic-listening statuses. |

**Registry rules:**

- No absolute paths.
- No timestamps in the content hash; `created_at` is outside the hash.
- The registry must be derived from the manifests and plans, not hand-copied. A hand edit that disagrees with the manifest fails the hash check.
- The registry must include the **render profile ID**, so a text-fit result is tied to a resolution/premium mode.

Minimal registry shape:

```json
{
  "schema_version": "language-registry/1.0",
  "bundle_id": "v6-bilingual-<hash12>",
  "languages": [
    {
      "language_tag": "en",
      "display_name": "English",
      "direction": "ltr",
      "script": "Latn",
      "voice": {"provider": "kokoro", "id": "af_heart", "display": "Kokoro af_heart"},
      "source_scene_set": {"path": "artifacts/final_videos/machine-learning-english-professional-v3/scene_set.json", "sha256": "ed20d1e11a31..."},
      "plan": {"module": "scripts.production_readiness_v6_english_plan", "sha256": "5b856dda..."},
      "manifest": {"path": "artifacts/production_final_v6/phase5/english/english_phase5_manifest.json", "sha256": "b0a28434...", "schema_version": "6.3-english-phase5"},
      "master": {"path": "artifacts/production_final_v6/phase5/english/english_phase5_master.wav", "sha256": "af52614b...", "duration_seconds": 495.675},
      "visual_profile": {"panel_side": "right", "panel_bounds": [0.50, 0.18, 0.96, 0.84], "text_bounds": [0.045, 0.035, 0.475, 0.80], "rail_direction": "ltr", "tick_anchor": "left"},
      "caption_policy": {"max_chars_per_line": 42, "max_lines": 2, "min_duration": 1.2, "max_duration": 7.0},
      "qa_policy": {"asr_thresholds": {"matched_fraction": 0.80, "mean_similarity": 0.70}, "allowed_exceptions": []},
      "render_profile_id": "review-1080p30-premium",
      "status": {"audio": "conditional_pass", "visual": "fail", "render": "not_run"}
    }
  ]
}
```

The Arabic record is the same shape with `ar-EG`, `rtl`, `Arab`, `gemini` / `ar-eg-training-8`, panel `left`, rail `rtl`, tick anchor `right`, and the Arabic ASR thresholds. The exact values are filled by the builder from the manifests; the sample is illustrative, not a hand-authored source of truth.

### 3.3 Bundle schema

`bundle.json` is the top-level manifest of manifests.

| Field | Type | Rule |
|---|---|---|
| `schema_version` | string | `lesson-bundle/1.0`. |
| `bundle_id` | string | `v6-bilingual-<12 hex>`; content-addressed. |
| `created_at` | ISO-8601 | Excluded from the ID. |
| `source.repo` / `.head` / `.v5_baseline` | string | Repo path, git HEAD, V5 baseline path. |
| `source.phase_reports[]` | array | Paths and hashes of Phases 1–5. |
| `render_profile_id` | string | Foreign key to `render_profile.json`. |
| `languages[]` | array | Exactly `["en", "ar-EG"]`, order fixed. |
| `registry.path` / `.sha256` | path/hash | `languages.json`. |
| `sections[]` | array | 7 sections, fixed order, beat IDs, per-language start/end/duration. |
| `beats[]` | array | 16 beats, fixed order, per-language labels/titles/sentence counts/start/end. |
| `artifacts.en` / `.ar-EG` | object | Paths and hashes for manifest, master, visual, scene, timeline, ASR, captions. |
| `dependencies[]` | array | Per-language new-audio dependencies with status and fallback. |
| `callbacks[]` | array | Cross-beat visual callbacks with referents. |
| `closing` | object | Per-language closing contract. |
| `captions` | object | Per-language path/hash/cue count/first/last. |
| `gate_policy` | object | Gate definitions and thresholds. |
| `gates` | object | Per-gate status/evidence. |
| `exceptions[]` | array | Signed exceptions with scope, reason, approver, expiry. |

**Bundle invariants:**

- `beats.length == 16`; `concept beats == 14`; `sections.length == 7`.
- `beat_id` sequence is identical in both languages.
- `sections` sequence is identical in both languages.
- Every artifact path exists and hash-matches.
- Every dependency ID is unique; every dependency has a status.
- Every callback target exists and is earlier in the same language.
- Every gate has a status and an evidence path.
- No `PASS` gate has an empty evidence field.
- No `FAIL` gate is hidden by a bilingual `PASS`.

### 3.4 Sample bundle skeleton

```json
{
  "schema_version": "lesson-bundle/1.0",
  "bundle_id": "v6-bilingual-<hash12>",
  "created_at": "2026-11-27T00:00:00Z",
  "source": {
    "repo": "/mnt/data/AI-Video-Generation",
    "head": "b99c4812ff0145d60cefba0456914246194715d7",
    "v5_baseline": "artifacts/production_final_v5/"
  },
  "render_profile_id": "review-1080p30-premium",
  "languages": ["en", "ar-EG"],
  "registry": {"path": "artifacts/production_final_v6/phase6/bundle/languages.json", "sha256": "..."},
  "sections": [
    {"section": "frame", "order": 0, "beats": ["opening"], "en": {"start": 0.0, "end": 19.76}, "ar-EG": {"start": 0.0, "end": 21.539}},
    {"section": "data", "order": 1, "beats": ["dataset", "data_collection", "data_preprocessing"], "en": {"start": 19.76, "end": 99.865}, "ar-EG": {"start": 21.539, "end": 94.229}}
  ],
  "beats": [
    {
      "beat_id": "opening",
      "order": 0,
      "section": "frame",
      "concept_index": null,
      "role": {"en": "opening", "ar-EG": "opening"},
      "en": {"label": "Opening", "title": "From examples to generalization", "sentences": 3, "start": 0.0, "end": 19.76},
      "ar-EG": {"label": "الإطار", "title": "هدف الدرس: من الأمثلة إلى التعميم", "sentences": 5, "start": 0.0, "end": 21.539}
    }
  ],
  "dependencies": [
    {"id": "EN-N2", "language": "en", "purpose": "Clustering → neural", "status": "not_recorded", "priority": "core", "fallback": "case switch + section rail", "blocks": ["definition_complete"]},
    {"id": "EN-N5", "language": "en", "purpose": "Calibration → deployment", "status": "superseded", "superseded_by": "scene-005/seg-6[0]", "priority": "p1", "fallback": "existing deployment definition", "blocks": []}
  ],
  "closing": {
    "en": {"last_beat": "closing", "last_sentence": "The goal is not a model that never changes; it is a system that detects change and responds safely.", "callback": "generalization", "callback_support": "visual", "final_hold_seconds": 0.30},
    "ar-EG": {"last_beat": "closing", "last_sentence": "شكراً لمتابعتكم.", "callback": "generalization", "callback_support": "spoken", "final_hold_seconds": 0.40}
  },
  "gates": {},
  "exceptions": []
}
```

### 3.5 ID and hash rules

- `bundle_id = "v6-bilingual-" + sha256(canonical_json({beats, sections, artifacts, dependencies, callbacks, closing}))[:12]`.
- Canonical JSON: sorted keys, UTF-8, no whitespace, no `created_at`.
- `bundle.lock.json` stores every artifact hash plus the registry hash and the schema hash.
- The lock is written once and never edited by hand. Any rebuild must produce a new lock and a new bundle ID.
- A validation run is pinned to the lock: if an artifact hash differs, the run fails before any gate is evaluated.
- This is necessary because the visual specs changed during this review. A prose report cannot be the source of truth.

### 3.6 Adapter API

The adapters should be small and boring:

```python
def load_language(language_tag: str) -> LanguageRecord: ...
def load_manifest(record: LanguageRecord) -> Manifest: ...
def load_plan(record: LanguageRecord) -> LessonPlan: ...
def load_beats(record: LanguageRecord) -> tuple[BundleBeat, ...]: ...
def build_bundle(records: Sequence[LanguageRecord]) -> LessonBundle: ...
def validate_language(record: LanguageRecord) -> GateReport: ...
def validate_bilingual(bundle: LessonBundle) -> GateReport: ...
```

The adapter must preserve the original manifest and plan objects in `raw` fields so evidence can be traced back. It must not normalize away differences that matter (sentence counts, roles, durations, join counts).

---

## 4. Continuity gates

### 4.1 Measurement conventions

Two measurement layers are used and must not be mixed:

- **Metadata layer:** manifest `master_start_seconds` / `master_end_seconds`; sentence and beat sums; plan/order/text equality. This is exact and deterministic.
- **Acoustic layer:** 20 ms RMS window, 5 ms hop, −38 dBFS speech threshold; speech-to-speech gaps. This is the layer used for joins and handoffs.

A gate must state which layer it uses. A manifest gap of 0.25 s is not the same as an acoustic gap of 0.46 s; the audio QA addenda measured the latter.

Status vocabulary: `PASS`, `PASS_WITH_EXCEPTION`, `FAIL`, `NOT_RUN`, `NOT_IMPLEMENTED`.

### 4.2 Sentence and beat boundaries

| Gate | Rule | Current status |
|---|---|---|
| **S1 Completeness** | Every plan sentence appears exactly once in the manifest, in plan order, with exact normalized text and a unique source reference. No extra sentence. | EN 89/89, AR 95/95: **PASS**. |
| **S2 Monotonicity** | `master_start < master_end`; sentence N+1 start ≥ sentence N end; every sentence inside its beat. | **PASS** both. |
| **S3 Audio edges** | First/last 20 ms of every run and sentence clip ≤ −38 dBFS; only 5 ms fades, only in verified silence; no fade on speech. | **PASS** both; all AR 33 and EN 40 run edges silent; 0 cut warnings. |
| **S4 ASR content** | One policy per language; every row has `strong`, `review`, or `fail`; every `review` has a listening disposition. | EN content **PASS**; AR content **PASS with review**, but the count is inconsistent (see A7). |
| **S5 Sentence gap** | A gap < 0.08 s is allowed only inside one continuous source run; any cross-run splice must have ≥ 0.15 s of verified silence. | AR opening s2→s3 is 0.0 s inside one segment: **PASS with `continuous_run` flag**. EN no <0.08 gaps: **PASS**. |
| **S6 Word boundary** | No sentence start/end inside a word; first/last matched word present; no prefix/suffix bleed. | **PASS** both, per Phase 2 and Phase 4/5 maps. |
| **S7 No duplicate/overlap/omission** | No source reference repeated; no sentence text duplicated; no omitted sentence inside a selected run. | **PASS** both. |
| **S8 Pause preservation** | No internal pause compression; source pauses preserved. | **PASS** both; AR 62 natural pauses, EN 49. |
| **S9 Edge fades** | No 12 ms fade on the first/last phoneme; 5 ms fade only at the outer beat edge. | **PASS** in the builders. |
| **B1 Beat registry** | 16 beats, fixed order, same IDs in both languages; 14 concept beats. | **PASS** both. |
| **B2 Section order** | `frame → data → model → train → evaluate → deploy → closing`; counts `1,3,4,3,3,1,1`. | **PASS** both. |
| **B3 Duration sum** | Sum of beat durations = master duration ± 0.02 s; no gaps/overlaps between beats. | **PASS** both (0.0 gap). |
| **B4 Beat joins** | Section jump ≥ 0.40 s acoustic, or a rendered section card. Within-section join ≥ 0.30 s. | AR **FAIL audio-only** at opening→dataset 0.32 s and overfitting→leakage 0.335 s; both have section handoff chips in the plan. EN all section jumps ≥ 0.46 s: **PASS**. |
| **B5 Join hierarchy** | Median run join ≤ median beat join + 0.05 s. | EN **FAIL**: 1.005 s run vs 0.710 s beat. AR aggregate median 0.79 s; split run/beat needs measurement: **NOT_RUN**. |
| **B6 No exact-zero hold** | No exact-zero run ≥ 0.05 s; no digital-zero tail at a join. | AR 1.79 ms: **PASS**. EN 0.229 s: **PASS**. |
| **B7 No clipping** | Peak ≤ −1.0 dBFS; no clipped samples. | EN −1.50, AR −1.53: **PASS**. |

**Notes:**

- The English run-join inversion is a real audible hierarchy problem: the lesson pauses longer inside a beat than between sections. It does not cut speech. Treat it as P1 audio polish, or sign an exception.
- The Arabic two short section jumps are source-limited. The audio cannot be stretched without including a neighbour or restoring a digital-zero tail. The only acceptable fix is a visual section card, not a synthetic hold.

### 4.3 Section handoffs

There are six section handoffs per language: `frame→data`, `data→model`, `model→train`, `train→evaluate`, `evaluate→deploy`, `deploy→closing`.

| Gate | Rule | Current status |
|---|---|---|
| **H1 Count** | Exactly 6 handoffs per language; section sequence matches B2. | **PASS** both. |
| **H2 Timing** | Handoff starts at the new beat start; ends at or before the first spoken sentence onset + 0.15 s. | **FAIL** both. AR overlap 0.79–1.145 s; EN overlap 1.10–1.40 s. |
| **H3 Region** | Handoff region is disjoint from the headline and does not obscure the panel. | **PASS** by geometry; AR handoff y 0.105–0.145 vs headline y 0.195; EN y 0.105–0.165 vs headline y 0.235. |
| **H4 Short section jumps** | If B4 fails audio-only, a visible section card must exist and be readable for ≥ 1.0 s, or the handoff must persist until the first sentence. | AR: cards in plan; render **NOT_RUN**. EN: no B4 failure. |
| **H5 Rail/kicker** | 14 ticks; tick 1 on the reading-start side; current tick filled; completed ticks checked; kicker `1/14`…`14/14`, never `15/14`. | **PASS** by spec/test; add an explicit tick-direction test. |
| **H6 Handoff semantics** | Handoff text names the completed and next section; no generic "now let's move on". | **PASS** (`FRAME ✓ → DATA`, etc.). |

**Decision:** a 1.4 s handoff chip is too long to sit over a new sentence. Choose one:

- **Short chip:** end at `first_sentence_start + 0.15 s`; keep it as a transient signpost.
- **Persistent marker:** move the handoff into the rail/carry tab and keep it visible for the whole section.
- **Do not** let a handoff chip compete with the sentence headline for 1.4 s.

### 4.4 Callbacks

The current artifacts have a **case library** but no explicit callback metadata. The case card changes value at section/beat boundaries, and the same objects are reused, but there is no `callback_of` link, no `introduced_in`, and no support record. A callback gate cannot pass on prose.

| Gate | Rule | Current status |
|---|---|---|
| **C1 Registry** | Every callback has an ID, language, source beat, target beat, referent object, and visual action ID. | **NOT_IMPLEMENTED**. |
| **C2 Order** | A callback may only reference an object introduced in an earlier beat. | **NOT_RUN**; no registry. |
| **C3 Support** | A callback is spoken in the current beat, or it is a persistent visual anchor already introduced and labeled. | **NOT_RUN**. |
| **C4 Persistence** | A callback object survives the boundary (carry tab/ghost) or is re-emitted with the same ID. | **PARTIAL**: case cards re-emitted per beat; no ghost. |
| **C5 Case parity** | The same beat uses the same case object in both languages, or a registry exception explains the difference. | **FAIL**: English `classification` uses `house_spam`; Arabic uses `house`. |

**Minimum callback set for this lesson:**

- House table: dataset → data collection → data quality → linear regression → classification.
- Customers: clustering.
- Model/network: neural network → training → gradient descent → overfitting.
- Clean split: leakage.
- Spam matrix: precision/recall → calibration.
- Service card: deployment → closing.

The callback gate should not require a new diagram for every call. It should require that a reused object is **the same object**, introduced earlier, and named in the current beat or in an approved glossary.

### 4.5 Closing

| Gate | Rule | Current status |
|---|---|---|
| **Z1 Last beat** | Last beat is `closing`; no content after it. | **PASS** both. |
| **Z2 Last sentence** | Last sentence is complete; ends within 0.4 s of the master end; no trailing cut. | AR ends 445.209 / 445.609 (0.400 s): **PASS**. EN ends 495.375 / 495.675 (0.300 s): **PASS**. |
| **Z3 Opening callback** | The closing returns to the opening thesis in speech or in a labeled visual callback. | AR **PASS** (generalization sentence + thanks). EN **FAIL/CONDITIONAL**: the two closing sentences are a larger-model caution and a production goal; no spoken “generalization/new house” return. The visual detail chip at s2 is not tagged as a callback. |
| **Z4 Completion state** | Final visual has all 14 ticks completed, the carry tab set to the final state, and no new object introduced in the final 1.0 s. | **NOT_IMPLEMENTED/NOT_RUN**. |
| **Z5 Final fade** | Final fade only after the last word; no whole-frame dip before it. | **PARTIAL**: final fade is 0.45 s; whole-frame fade still applies. |
| **Z6 Dependency** | No unresolved core dependency is required by the closing. | AR core N6/N7 have visual fallbacks; EN N6 optional. **PASS WITH EXCEPTION** if fallbacks are present and labeled. |

**English closing requirement:** add an explicit visual generalization callback at the closing (a completed rail plus a “new house / unseen data” card), or record EN-N6. Do not claim the spoken close returns to the opening when it does not.

### 4.6 No unspoken visuals

This is the gate that prevents a return to the V5 “visual says one thing, voice says another” failure. It has two layers: a machine-checkable support registry and a manual semantic review.

**Support taxonomy for every text/geometry action that makes a claim:**

| Support type | Allowed when | Example |
|---|---|---|
| `spoken` | The text is a normalized substring of a sentence in the same beat, or a direct label of a spoken object. | `Boundary` in the boundary sentence. |
| `glossary` | The term is in the approved glossary, first use is at or before this beat, and the glossary has a language-specific gloss. | `Ranking = ترتيب حسب الـ Score`. |
| `illustrative` | A number, axis label, currency, or example value that does not assert a procedure or a new term. Must be marked and must not contradict speech. | `$0`, `$150k`, `13k`. |
| `decorative` | No semantic claim; shapes, grid, arrows, backgrounds. | Panel border. |
| `unapproved` | Anything else. **Fail.** | `Cutoff = decision threshold` before EN-N3; `Group 1/2/3` before the analyst sentence. |

| Gate | Rule | Current status |
|---|---|---|
| **V0 Action lifetime** | Text actions are culled at `end_fraction`; persistent overlays have explicit lifetimes; zero-duration overlays do not stack. Exact `audit_scene_text()` passes at the pinned profile. | **FAIL**: 64 zero-duration text actions/language; 169 EN / 156 AR expired actions at 90%; 317/358 failure events. |
| **V1 Support registry** | Every `write_text` action has a `support` record; every labeled geometry action has one; unlabeled geometry is decorative. | **NOT_IMPLEMENTED**. |
| **V2 Text claims** | No `unapproved` text in `focus_statement`, `focus_kicker`, `case_detail`, `section_handoff`, or a teaching label. | **FAIL**: known unspoken claims remain (Appendix D). |
| **V3 Geometry claims** | Every labelled object is tied to a spoken sentence or an approved glossary. | **FAIL/PARTIAL**: many composition labels are illustrative but untagged. |
| **V4 Exact numbers** | Exact numbers/claims are either spoken in the beat or marked illustrative and non-contradictory. | **FAIL/PARTIAL**: `Train 80%`, `10.3k`, `$0–150k`, `w=0.8`, `6` cell. |
| **V5 Text fit** | Every text action passes `fit_text_block(..., premium=True)` at the pinned render profile. | **FAIL**: 24 EN / 77 AR at 1920×1080; handoff fails at 1280/960; Arabic rail/kicker fail. |
| **V6 Geometry collision** | No two labelled rectangles/objects with different meanings overlap by more than 0.001 normalized area. | **FAIL**: English classification 14 overlaps. |
| **V7 Frame audit** | Opening and closing are included in the semantic/professional audit. | **FAIL**: story events cover 14 concepts, not 16 beats. |
| **V8 Fade boundaries** | Fade boundary count = beat count − 1 = 15; opening→data and deploy→closing included. | **FAIL**: 13 boundaries. |
| **V9 No `beat_cover`** | No full-panel wipe inside a concept. | **PASS** both. |
| **V10 Sentence anchoring** | Composition labels are timed to the sentence that names them, not to beat progress. | **PARTIAL**: training labels one sentence early; precision cards lead formulas; deployment old chips lead. |

**Known unspoken/unsupported claims to resolve first:**

- English `Cutoff = decision threshold` (EN-N3 not recorded).
- English `Good fit`, `Validation error rises`, `Group 1/2/3`, `w=0.8`.
- English exact price bands and `$240k` / `10.3k` unless marked illustrative.
- English `Validation is the tuning set`.
- Arabic `Cutoff = حد القرار` (AR-N5b not recorded).
- Arabic `Ranking = ...` (AR-N6 not recorded; the chip is the fallback).
- Arabic precision/recall question chips (AR-N4/N5 not recorded; formulas are spoken).
- Arabic `Weights/Bias/Activation` glosses where “Activation” is not spoken.
- The stray green `6` cell in the English preprocessing panel.

### 4.7 Arabic-specific gates

| Gate | Rule | Current status |
|---|---|---|
| **A1 Macro RTL** | Panel on the left (`x ≤ 0.506`), text on the right (`x ≥ 0.5`), RTL/right-aligned; no global horizontal flip. | **PASS** by spec/test. |
| **A2 Tick direction** | Tick 1 is rightmost; tick 14 leftmost; rail text reads right-to-left; kickers `1/14`…`14/14`. | **PASS** by code; add an explicit test. |
| **A3 Arabic shaping** | No disconnected glyphs, no tofu, no mirrored Latin terms/numerals. Use Noto for pure Arabic, dual-script face for mixed. | **NOT_RUN**; requires render/font check. |
| **A4 Gloss first use** | Every Latin technical term has an Arabic gloss at first use, spoken or in an approved visual glossary. | **PARTIAL**: ranking/cutoff/precision/recall are visual-only; AR-N4/N5/N5b/N6 not recorded. |
| **A5 Short section cards** | opening→dataset (0.32 s) and overfitting→leakage (0.335 s) have a visible card. | **CONDITIONAL**; cards in plan, render not inspected. |
| **A6 ASR policy** | One threshold and one count; every review row adjudicated; code-switch rows not counted as “strong” by accident. | **FAIL**: 36 manifest `reviewed_rows`, 4 low, 5 coverage rows below 0.50, 91/95 vs 92/95. |
| **A7 Listening** | Native listening sign-off for `حدد`, `صحح`, `وسجل` shadda/gemination and the precision spam count. | **NOT_DONE**. |
| **A8 Register** | New lines, if recorded, are professional Egyptian, not MSA calques; no childish tone. | **NOT_APPLICABLE** (no new lines recorded). |
| **A9 `مكلّف` absent** | The unapproved `مكلّف` sentence must not appear in the Phase 4 cut. | **PASS**. |
| **A10 Level** | −20.0 ±0.5 dBFS RMS; peak ≤ −1.0 dBFS. | **PASS**: −20.00 / −1.53. |
| **A11 Text fit** | All Arabic text actions fit at the pinned profile. | **FAIL**: 77/180 at 1080p. |
| **A12 Classification order** | Definition-first is the policy, or the task-contrast-before-definition order is a signed exception. | **FAIL/EXCEPTION**: Arabic opens with task contrast before the definition. |

**Arabic layout bug:** the Arabic regions are tighter than the English ones: `_KICKER_R.height = 0.040` vs 0.060, `_HANDOFF.height = 0.040` vs 0.060, `_RAIL.height = 0.055` vs 0.070. Arabic glyphs need more vertical room, not less. This is why 32/32 kickers, 16/16 rails, and 6/6 handoffs fail the fit check. Fix the Arabic regions first; do not “fix” this by reducing the font below the readable minimum.

### 4.8 Bilingual bundle gates

| Gate | Rule | Current status |
|---|---|---|
| **X1 Beat/section parity** | Same 16 beat IDs, same order, same 7 sections, same 14 concept ticks. | **PASS**. |
| **X2 No sentence merge** | The bundle must not claim a sentence-level mapping across languages. | **PASS by design**; schema uses language-scoped sentence IDs. |
| **X3 Voice/provider pin** | Voice and provider match the registry and the manifest; no change. | **PASS**. |
| **X4 Loudness parity** | Both within −20.0 ±0.5 dBFS RMS, or a signed bilingual exception. | **FAIL**: EN −22.18; AR −20.00. 2.18 dB difference. |
| **X5 Runtime policy** | Both within the approved target/max, or a signed runtime exception. | **FAIL/EXCEPTION**: EN 8:15.7, AR 7:25.6; Phase 3 P0 targets were 7:35 / 7:05. |
| **X6 Dependency parity** | Every dependency has a status; no stale `superseded` entry; no core `not_recorded` without fallback evidence. | **FAIL**: EN-N5 still listed; AR core 6 not recorded. |
| **X7 Case/callback parity** | Same object per beat, or a signed language-specific exception. | **FAIL**: EN classification `house_spam` vs AR `house`; no callback registry. |
| **X8 Closing parity** | Both have a closing beat, a final hold, and an opening-thesis callback. | **FAIL/CONDITIONAL**: AR pass; EN no spoken generalization callback. |
| **X9 Render profile** | Same resolution, fps, premium mode, codecs, and loudness target; layout direction may differ. | **NOT_DECLARED**. |
| **X10 Captions** | Both have caption cues from absolute master times, with language-specific line rules. | **NOT_IMPLEMENTED**. |
| **X11 Hash lock** | All artifact hashes match `bundle.lock.json`; no drift. | **NOT_IMPLEMENTED**. |
| **X12 No cross-language masking** | A bilingual `PASS` cannot override a language `FAIL`. | **NOT_IMPLEMENTED**; validation order must enforce it. |

---

## 5. Independent and bilingual validation

### 5.1 Per-language validation order

Run this for English and Arabic separately, before any bilingual check:

1. **Plan/source resolution:** load the plan module; confirm all source refs resolve to the exact scene-set sentence; no duplicates; sections in order.
2. **Manifest identity:** beat count, sentence count, text order, source refs, `cut_warnings`, `reviewed_rows`, `new_audio_dependencies`.
3. **Master identity:** file exists; SHA-256 matches; 24 kHz mono 16-bit; duration; peak/RMS; longest exact-zero run; no clipping.
4. **Sentence timing:** absolute `master_start/end`; monotonic; inside beat; gaps; sentence sum vs master.
5. **Join analysis:** acoustic gaps at −38 dBFS; run joins; beat joins; section jumps; join hierarchy; digital-zero tails.
6. **ASR coverage:** one policy; strong/review/fail counts; every review row has a disposition; content resolution.
7. **Visual spec:** action count; role counts; all points/regions in `[0,1]`; text fit; geometry collisions; headline expiry; handoff expiry; rail/tick direction; fade boundaries; opening/closing audit coverage.
8. **Scene spec:** language, target duration, narration segments, story events, 16 beats vs 14 concept events.
9. **QA gates:** professional, pacing, diversity, semantic; plus the new gates in this plan.
10. **Status:** `PASS`, `PASS_WITH_EXCEPTION`, or `FAIL`, with evidence paths.

### 5.2 Bilingual validation order

Run only after both language reports exist:

1. **Registry parity:** same beat IDs, order, sections, concept count.
2. **Artifact parity:** both have manifest/master/visual/scene/timeline/ASR; hashes match the lock.
3. **Contract parity:** 6 handoffs, 14 ticks, opening, closing, callbacks, captions, render profile.
4. **Policy parity:** ASR threshold, caption policy, loudness target, runtime policy, exception policy.
5. **Dependency parity:** all dependencies have a status; `superseded` entries are removed from active blockers; core `not_recorded` has a fallback.
6. **Cross-language exceptions:** only the approved differences (sentence count, text, duration, per-beat sentence count, role override, voice, direction, layout).
7. **No-mask check:** if either language has a `FAIL`, the bundle cannot be `PASS`.
8. **Bundle report:** `bundle_validation.json` + human summary.

### 5.3 What must not be compared

- Sentence counts per beat (5 vs 3 opening; 10 vs 8 precision/recall).
- Sentence text or translation equivalence.
- Exact beat durations or total runtime.
- Exact join counts or join times.
- Per-beat sentence indices.
- ASR model scores across languages.
- Voice timbre or pronunciation.

The bundle compares **structure, contracts, and policies**, not content identity.

### 5.4 Validation output

`bundle_validation.json`:

```json
{
  "bundle_id": "v6-bilingual-...",
  "lock_sha256": "...",
  "render_profile_id": "review-1080p30-premium",
  "languages": {
    "en": {"status": "FAIL", "gates": {"S1": {"status": "PASS", "evidence": "..."}, "V5": {"status": "FAIL", "evidence": "..."}}},
    "ar-EG": {"status": "FAIL", "gates": {}}
  },
  "bilingual": {"status": "FAIL", "gates": {"X4": {"status": "FAIL", "evidence": "..."}}},
  "exceptions": [],
  "exit_code": 1
}
```

Exit codes:

- `0`: all gates pass or have signed exceptions.
- `1`: one or more gates fail.
- `2`: schema/hash/lock error; no gate evaluation.
- `3`: missing artifact or unreadable media.

The validator must never write a `PASS` for a gate it did not run. `NOT_RUN` is a distinct status.

### 5.5 Current baseline failures

A validator run on the current artifacts should fail, at minimum, on:

- `V0` action lifetime/overlay stacking and exact `audit_scene_text()` (both).
- `V5` text fit (both).
- `V6` English classification geometry.
- `V8` fade boundaries (13 vs 15).
- `H2` handoff overlap (both).
- `C1–C3` callbacks not implemented.
- `Z3` English closing callback.
- `A6` Arabic ASR count reconciliation.
- `A11` Arabic text fit.
- `X4` loudness parity.
- `X5` runtime policy.
- `X6` dependency status (EN-N5).
- `X9` render profile.
- `X10` captions.
- `X11` hash lock.

This is expected. The first validator run is a **baseline**, not an acceptance run.

---

## 6. What to fix now vs document as render blockers

“Fix now” means **before any review render**, in the integration implementation, using visual-builder, renderer, and schema changes. It does not mean audio or TTS changes. “Document” means the review render may proceed with a signed exception, but the item blocks final acceptance.

### 6.1 Decision table

| Item | Current evidence | Disposition | Acceptance test |
|---|---|---|---|
| **Action lifetime / overlay stacking (additional blocker)** | `_draw_actions` filters by `start_fraction`, not `end_fraction`; 64 zero-duration text actions/language; 169 EN / 156 AR expired actions still included at 90%; exact renderer finds 317/358 failure events. | **Fix now** | Expired actions culled; persistent overlays have explicit lifetimes; exact `audit_scene_text()` passes at the pinned profile. |
| **Text fit (additional blocker)** | 24 EN / 77 AR isolated premium failures at 1920×1080; handoff fails at 1280/960; Arabic rail/kicker fail. | **Fix now** | 0 failures at the pinned profile; renderer does not raise. |
| **English classification geometry** | Duplicate title overlap 0.0185; 14 labelled-rect overlaps; price stage over task cards; boundary line not tied to a boundary object. | **Fix now** | 0 nontrivial overlaps; four sentence states; boundary object visible at s4; no `beat_cover`. |
| **Whole-frame fade** | `_apply_story_fade` blends whole frame to 0.92; 13 boundaries, not 15; rail/case/headline wash out. | **Fix now** | 15/15 boundaries; panel-only fade; overlay pixel delta 0 at boundary; pre-roll ends before first word. |
| **Section handoff timing** | 0.79–1.4 s overlap with the first sentence. | **Fix now** | Handoff end ≤ first speech + 0.15 s, or persistent section marker. |
| **Linear table** | Both `_pro_regression` panels are chart-first; no table/row/feature/label object; old `Train 80%`/`10.3k` labels lead the spoken split/MAE by 9–14 s. | **Document as render blocker** | Re-author table → split → line → MAE; remove/retime old labels; block final acceptance until done. |
| **Arabic classification geometry** | The 6-sentence plan is correct, but the panel still shows the old regression axes/points/line/noise/new-house and boundary objects without sentence-level state separation; the composition is not anchored to bridge/definition/contrast. | **Document as render blocker** | Sentence-anchored states for bridge/definition/contrast; no old labels; final review passes. |
| **Level** | EN −22.18 dBFS vs −20.0 target; AR −20.00. | **Document as release blocker** | Remaster EN with true-peak limiter to −20.0 ±0.5, or sign `level_exception`; no clipping. |
| **Runtime** | EN 495.675 s (8:15.7) vs 8:00 cap; AR 445.609 s (7:25.6) vs 7:05 P0 target. | **Document as release blocker** | Signed runtime policy; no silent cuts; captions/timeline match. |
| **Carry ghost / skeleton** | No carry ghost; panel starts near-empty at first sentence. | **Document (P1)** | Carry ghost 2.5 s + skeleton at −0.3 s, or signed exception. |
| **English run-join inversion** | Run median 1.005 s vs beat median 0.710 s. | **Document (P1 audio)** | Median run join ≤ median beat join + 0.05 s, or signed exception. |
| **Callbacks** | No callback metadata; case card switches, no ghost. | **Fix now (schema)** | Registry + `callback_of` + earlier-referent test. |
| **Captions** | No caption artifacts. | **Fix now (bundle-level)** | Absolute-time cues; no overlap; RTL; line rules. |

### 6.2 Linear table — document as a render blocker

**Evidence:** `_pro_regression()` emits a title, axes, train/test chips, points, fit line, residual lines, a prediction marker, and MAE boxes. It does not emit a table, row, feature, or label object. The only table/feature/label support is in `case_detail` chips. The English visual QA measures `Train 80%` at 102.51 s (inside s1, ~14 s before the split at s5) and `10.3k` at 119.59 s (inside s5, ~9 s before the MAE sentence at s7). Arabic uses the same composition with Arabic labels.

**Why document rather than fix now:** the audio and sentence order are correct; the panel is a chart, not a broken chart. Re-authoring it as table → split → line → MAE is a design task that needs frame iteration, not a region tweak. It should block final acceptance, but it should not block a review render whose purpose is to inspect the rest of the visual system.

**Required fix before final:** two-stage panel: house table for s1–s4, split chips for s5, scatter/line for s6, MAE for s7. Remove or retime `Train 80%`/`10.3k`; keep the detail chips. Apply the same structure to Arabic, with RTL row/column order.

### 6.3 English classification geometry — fix now

**Evidence:**

- `cl-ex-title` `PREDICT A CATEGORY` at 0.515–0.945 × 0.225–0.268.
- `cl-price-title-staged` `PRICE → CATEGORY` at 0.515–0.945 × 0.225–0.275.
- Overlap area 0.0185 (normalized); both are visible for most of the beat.
- Price bands and ticks overlap the task-card row; 14 nontrivial labelled-rect overlaps, including `cl-task-head` vs band 2, `cl-task-spam` vs tick 0, `cl-task-animal` vs `$240k`.
- The boundary line at y 0.55 crosses the task-card row; `boundary-spam` and `boundary-ordinary` overlap the price note/label.
- The `beat_cover` was removed, so the two stages coexist instead of one replacing the other.

**Fix:** choose one stage per sentence:

1. s1 categories: three task cards.
2. s2 same dataset/label: keep the same table, change only the label column.
3. s3 price band: clear/ghost the task cards, show the price axis and bands.
4. s4 boundary: clear/ghost the price ticks, show spam/ordinary points and the boundary line.

Remove the duplicate title. The `Boundary` object must be a real line/points object, not only a detail chip. Add a `beat_cover`-free transition.

### 6.4 Whole-frame fade — fix now

**Evidence:** `_apply_story_fade()` creates a full-size background layer and blends the whole image at up to 0.92. The new rail, case card, and headline are part of the image, so they wash out at the exact boundary where they are supposed to provide continuity. The fade boundary list is derived from `scene.visual.story_events[1:]`; there are 14 events (concepts only), so there are 13 boundaries. Opening→data and deployment→closing are missing.

**Fix:**

- Render the panel and the frame overlays in separate layers, or mask the blend to the panel rectangle. English panel `[0.50,0.18,0.96,0.84]`; Arabic `[0.045,0.18,0.505,0.84]`.
- Keep title, rail, case card, kicker, headline, and handoff at full opacity through the boundary.
- Pre-roll the panel fade so it ends at the boundary; do not start the new sentence on a white frame.
- Add opening and closing story events, or derive fade boundaries from `timeline.beats` (15 boundaries).
- Add a pixel test: at `boundary - 0.1 s` and `boundary`, sample the overlay regions and assert no significant change; sample the panel and assert the intended blend.

This is a small, bounded renderer change and a direct continuity requirement. Fix it now.

### 6.5 Level — document as a release blocker

**Evidence:** English master RMS −22.18 dBFS against a −20.0 target; peak −1.50. Arabic master −20.00; peak −1.53. The English builder computes a −20 dB gain, then reduces it to keep the peak at −1.50, leaving the master 2.18 dB low. The per-beat range is narrow (0.93 dB), so this is a global gain/limiter issue, not a per-beat mix issue.

**Options:**

- **A (preferred if the two languages will be played back-to-back):** remaster English with a true-peak limiter to −20.0 ±0.5 dBFS RMS, peak ≤ −1.0 dBFS; re-hash; re-run the audio gates.
- **B (acceptable if separate deliverables):** approve −22.18 as the English delivery level and record a `level_exception`; keep Arabic at −20.0; note the 2.18 dB difference in the bundle.

Do not normalize per beat. Do not clip. Do not silently lower Arabic to match English without approval.

### 6.6 Runtime — document as a release blocker

**Evidence:** English 495.675 s (8:15.7); Arabic 445.609 s (7:25.6). Phase 3 P0 targets were 455 s (7:35) English and 425 s (7:05) Arabic. English is 40.7 s over its target and 15.7 s over 8:00; Arabic is 20.6 s over its target.

**Options:**

- **A:** accept the current runtimes and update the runtime policy. The extra time carries restored P0 content: English false-negative/capacity, Arabic definitions, training loop, leakage contract, deployment lifecycle.
- **B:** trim optional rows to hit 8:00/7:05. This is an editorial change and requires a recut, re-ASR, and re-hash. Do not cut the restored P0 content. Candidate optional trims are listed in Phase 5 §12 and Phase 4 §12; none is approved.

Recommend A unless there is a contractual 8:00 cap. Either way, the bundle must record the decision; a silent overrun is not acceptable.

### 6.7 Text fit and action lifetime — fix now

This was not in the original four-item list, but it is the strongest render blocker in the current artifacts.

**Evidence from the current specs (isolated replica check, role-specific base sizes, premium mode):**

| Profile | English failures | Arabic failures |
|---|---:|---:|
| 1920×1080, body 51, scale 1.5 | 24 of 190: 16 rail, 6 handoff, 2 headline | 77 of 180: 32 kicker, 16 rail, 15 detail, 8 headline, 6 handoff |
| 1280×720, body 34, scale 1.0 | 16 rail, 6 handoff | 32 kicker, 16 rail, 6 handoff |
| 960×540, body 25, scale 0.75 | 6 handoff | 32 kicker, 16 rail, 6 handoff |

The isolated check is a lower bound. The exact renderer dry run reports **317 English / 358 Arabic text-fit failure events**, **141 / 139 distinct failing strings**, **64 zero-duration text actions per language**, and **169 English / 156 Arabic expired actions still included at 90% progress**. The root cause is not only the region height:

- `_draw_actions` includes text actions by `start_fraction` only; `end_fraction` is not enforced for text.
- The 32 kickers, 16 case cards, and 16 rails per language are zero-duration (`start == end`), so they persist in the region and stack with later actions.
- The same region then divides its height among many actions, producing 20–40 px slots for 31 px text.
- The four structural QA gates do not test this path.

**Fix:**

1. Enforce `end_fraction` in `_draw_actions` for text actions; cull expired actions before slot allocation.
2. Give persistent overlays (rail, case card, kicker, title) explicit lifetimes or a singleton/persistent role that does not stack.
3. Raise the Arabic kicker/handoff/rail regions to at least the English heights; Arabic glyph metrics need more vertical room, not less.
4. Raise the English rail/handoff regions or reduce the role-specific font/padding within the readable minimum.
5. Add the exact `audit_scene_text()` dry run to CI at the pinned render profile; fail the build before writing the spec if any text action does not fit.
6. Do not solve this by truncating text or lowering below the readable minimum.

The Phase 5 visual addendum reported 22 English rail/handoff failures; the Phase 5 report later claimed 0 approximate failures after region enlargement. The current on-disk rail/handoff regions are unchanged (`EN rail 0.070`, `EN handoff 0.060`; `AR rail 0.055`, `AR handoff 0.040`), and the exact renderer still fails. The discrepancy must be resolved by a pinned-profile gate, not by prose.

---

## 7. Implementation sequence

### Phase 6A — Freeze, registry, and bundle (no media)

1. Snapshot the current artifact hashes into `bundle.lock.json`.
2. Write `languages.json` from the manifests/plans; no hand-copied text.
3. Write `bundle.json` with 16 beats, 7 sections, 2 languages, dependency matrix, closing/callback placeholders.
4. Write the JSON Schemas and the adapter module.
5. Add `scripts/build_lesson_bundle.py`.
6. Tests: schema, registry parity, hash drift, missing artifact.

**Gate 6A:** the bundle builds from the current artifacts; 16/16 beats; 14/14 concepts; 2/2 languages; all hashes match; no source changes to Phases 4/5.

### Phase 6B — Validators and baseline report (no media)

1. Implement S1–S9, B1–B7, H1–H6, C1–C5, Z1–Z6, V1–V10, A1–A12, X1–X12.
2. Implement the acoustic join analyzer (reuse `find_silences`; no new dependency).
3. Implement the visual claim registry and the exact renderer `audit_scene_text()` dry run.
4. Implement the action-lifetime gate: expired text actions must be culled; persistent overlays must have explicit lifetimes; zero-duration overlays must not stack.
5. Implement the text-fit, geometry-collision, and fade-boundary checks.
6. Implement the bilingual validator with no-mask semantics.
7. Run the baseline and publish `bundle_validation.json`/`.md`.
8. Tests: positive and negative fixtures for each gate family.

**Gate 6B:** the baseline report is reproducible from the lock; every FAIL has evidence; no gate is `PASS` without a run; the exact renderer dry run is part of the baseline.

### Phase 6C — Pre-render source fixes (visual/builder/renderer only)

1. Enforce `end_fraction` in `_draw_actions`; stop expired text actions from stacking.
2. Give persistent overlays explicit lifetimes; fix the Arabic/English text-fit regions and role sizing.
3. Fix the English classification geometry.
4. Replace the whole-frame fade with a panel-only fade; add the two missing boundaries.
5. Shorten or persist the section handoffs.
6. Add the English closing generalization callback.
7. Add callback/support metadata to the visual spec.
8. Add Arabic short section cards and the ranking/cutoff visual glosses as approved glossary entries.
9. Rebuild the visual specs, scene specs, and timelines; update the lock; do not touch the audio masters.
10. Run the exact renderer dry run and all visual/text-fit/geometry/fade/callback/closing gates.

**Gate 6C:** all “fix now” items pass; exact `audit_scene_text()` passes at the pinned profile; no audio master changed; no new TTS; the only changed artifacts are visual plans, renderer culling, and metadata. Document the linear-table/carry/Arabic-classification/level/runtime items as open blockers.

### Phase 6D — Release decisions and new audio

1. **Level:** remaster English or sign `level_exception`.
2. **Runtime:** accept or trim; sign the policy.
3. **New audio:** record EN-N2/N3 and the Arabic core set (N3, N4, N5, N5b, N6, N7), or approve the visual fallbacks and mark the cut as a guided overview, not a definition-complete lesson.
4. **Dependency cleanup:** mark EN-N5 `superseded`; reconcile the Arabic ASR count; update the bundle dependency registry.
5. **Arabic listening:** native sign-off for the review rows, shadda/gemination, and the precision spam count.
6. **Captions:** generate from absolute master times; validate.

**Gate 6D:** every dependency has a final status; every exception is signed; no stale count; captions and runtime policy recorded.

### Phase 6E — Review render and inspection

1. Render both languages at the pinned profile.
2. Inspect 16/16 beats, 15/15 boundaries, 6/6 handoffs, opening and closing, callbacks, and the final hold.
3. Verify A/V sync within one frame; captions within one frame; RTL; text fit on frames; panel-only fade; no unspoken visual.
4. Run the complete bundle validator on the rendered artifacts.
5. Publish the review report.

**Gate 6E:** review masters exist; all “fix now” gates pass; all remaining blockers are documented and signed; no claim of final acceptance.

### Phase 6F — Final acceptance

1. Fix the documented linear-table/carry/level/runtime items or sign final exceptions.
2. Re-render only the affected language(s).
3. Re-run the full bundle validator and the V5/V6 preservation check.
4. Publish the final bundle report.

**Gate 6F:** all gates `PASS` or `PASS_WITH_EXCEPTION`; V5/V6 hashes unchanged; final render inspected; Arabic listening signed; bundle lock final.

---

## 8. Tests

### 8.1 New test files

| File | Focus |
|---|---|
| `tests/unit/test_phase6_bundle_schema.py` | Schema validity, unknown fields, missing languages, duplicate beats, hash drift. |
| `tests/unit/test_phase6_language_registry.py` | Registry matches manifests/plans; voice/provider/direction; render profile. |
| `tests/unit/test_phase6_continuity_gates.py` | S1–S9, B1–B7, H1–H6, acoustic joins, handoff timing. |
| `tests/unit/test_phase6_visual_claims.py` | Support taxonomy; unspoken claims; exact numbers; `Cutoff`/`Group 1/2/3`; text fit; collisions. |
| `tests/unit/test_phase6_renderer_contract.py` | Exact `audit_scene_text()` dry run; action expiry; zero-duration overlay stacking; region slot allocation. |
| `tests/unit/test_phase6_arabic_gates.py` | RTL macro, tick direction, gloss first use, short section cards, ASR count. |
| `tests/unit/test_phase6_closing_callbacks.py` | Callback order/referent/support; closing callback; final hold; completion state. |
| `tests/unit/test_phase6_bilingual_bundle.py` | X1–X12; no-mask; level/runtime policy; dependency statuses; captions. |
| `tests/unit/test_phase6_captions.py` | Absolute times, monotonic, no overlap, line rules, RTL. |
| `tests/unit/test_phase6_render_profile.py` | Text fit at the pinned profile; negative fixture with a reduced region. |
| `tests/integration/test_phase6_bundle_cli.py` | Build/validate CLI; exit codes 0/1/2/3; lock behavior. |

### 8.2 Specific cases

1. `test_bundle_has_16_beats_and_14_concepts` — both languages.
2. `test_bundle_rejects_unknown_top_level_field` — `additionalProperties: false`.
3. `test_bundle_id_changes_when_a_hash_changes`.
4. `test_language_manifest_matches_plan_exactly` — extend the existing Phase 4/5 tests.
5. `test_sentence_times_are_absolute_and_monotonic` — catches the Phase 5 cumulative-caption bug.
6. `test_sentence_gap_policy_allows_continuous_run_only` — AR opening 0.0 s.
7. `test_run_join_hierarchy` — EN fails with 1.005 vs 0.710; AR split pending.
8. `test_section_join_requires_card_or_040s` — AR 0.32/0.335.
9. `test_handoff_ends_before_first_speech` — current 12/12 fail.
10. `test_callback_targets_earlier_beat` — no callback before introduction.
11. `test_closing_has_generalization_callback` — EN fails until fixed.
12. `test_visual_claim_support_required` — every text action.
13. `test_unspoken_cutoff_fails` — EN `Cutoff` with no EN-N3.
14. `test_group_names_before_analyst_fail` — EN `Group 1/2/3`.
15. `test_text_fit_at_1080p_premium` — 0 failures; current 24/77 isolated.
16. `test_renderer_action_expiry` — expired text actions are culled; 64 zero-duration overlays do not stack.
17. `test_exact_audit_scene_text_passes` — 0 failure events; current 317/358.
18. `test_classification_has_no_labelled_overlap` — current 14 overlaps.
19. `test_fade_boundaries_cover_all_15` — current 13.
20. `test_panel_only_fade_preserves_overlay_pixels` — pixel test.
21. `test_arabic_tick_one_is_rightmost` — explicit direction test.
22. `test_arabic_short_section_cards_are_visible` — render/action test.
23. `test_arabic_asr_reports_one_count` — no 36/5/4 contradiction.
24. `test_bilingual_loudness_policy` — −20 ±0.5 or exception.
25. `test_bilingual_runtime_policy` — signed target/max.
26. `test_en_n5_is_superseded` — no stale dependency.
27. `test_captions_use_absolute_master_times` — last cue ends at master.
28. `test_v5_v6_hashes_unchanged` — preservation.
29. `test_phase4_phase5_regression` — the existing 18 tests must still pass.

### 8.3 Test policy

- No test may call TTS, a paid API, or a renderer.
- Media tests read WAV/JSON only.
- Pixel tests use a small synthetic frame or a rendered still, not a full video.
- Negative fixtures are required for every gate; a gate that cannot fail is not a gate.
- The full unit suite must pass before and after each phase; the Phase 4/5 targeted tests currently pass (18/18).

---

## 9. Acceptance gates

| ID | Gate | Pass criterion | Current status |
|---|---|---|---|
| **A0** | Preservation | V5/V6 hashes unchanged; no source edits outside the approved integration set; bundle lock. | **PASS** so far; no V5/V6 edits in this phase. |
| **A1** | Schema/registry | Valid schemas; 16 beats; 14 concepts; 2 languages; all hashes match. | **NOT_IMPLEMENTED**. |
| **A2** | Language audio | 89/89 EN and 95/95 AR content; no missing/duplicate; edge silence; ASR policy; level. | EN content pass, level fail; AR content pass with count reconciliation; **CONDITIONAL**. |
| **A3** | Language visual | 16/16 beats audited; exact `audit_scene_text()` passes; action expiry enforced; text fit 0; geometry 0; fade 15/15; handoffs bounded; callbacks; closing. | **FAIL**. |
| **A4** | Arabic | RTL; tick direction; gloss; short cards; ASR count; listening; level. | **CONDITIONAL/FAIL** (text fit, count, listening). |
| **A5** | Bilingual | Beat/section parity; level/runtime exceptions; dependency statuses; captions; no-mask. | **FAIL**. |
| **A6** | Review render | Review masters; 16 beats/15 boundaries inspected; A/V and caption sync; all “fix now” gates pass. | **NOT_RUN**. |
| **A7** | Final | All gates pass or signed exceptions; linear table/carry fixed; Arabic listening signed; final render inspected. | **NOT_RUN**. |

**Release rule:** a bilingual bundle is not accepted because both language reports say “conditional pass.” The bundle is accepted only when every gate is `PASS` or has a signed exception and the final render has been inspected.

---

## 10. Risks and open decisions

1. **Artifact drift.** The visual specs changed during this review. Without a lock, any report can be stale within minutes. The lock is mandatory.
2. **Render-profile ambiguity.** The text-fit result depends on resolution, premium mode, font fallback, padding, and role base size. The bundle must pin all of them. Do not publish a text-fit claim without the profile.
3. **Action lifetime.** The exact renderer includes text actions after their `end_fraction` and stacks zero-duration overlays. Fixing regions without fixing action expiry will still fail. The exact `audit_scene_text()` is the authority.
4. **Arabic font metrics.** Arabic line height is much larger than Latin at the same point size. Regions that fit English will not fit Arabic. Fix Arabic regions separately; do not shrink the font below readability.
5. **Minimal bundle drift.** The existing `6.0-bilingual-integration` bundle is a release envelope, not a gate. It must be extended with hashes, render profile, gate statuses, and artifact lock. Do not let its `conditional_pass` label substitute for the gates in this plan.
6. **Linear table.** The panel is a chart, not the table the narration describes. This is a P0 pedagogy gap for the first model and the running example. Document it as a render blocker; fix before final acceptance.
7. **English classification.** Two stages coexist because the `beat_cover` was removed without separating the stages. Fix now.
8. **Whole-frame fade.** Pre-rolling the fade fixed the timing but not the scope. The frame anchors still wash out. Fix now.
9. **Level.** English is 2.18 dB low. Decide remaster vs exception before the review render, or the bilingual comparison will be biased by loudness.
10. **Runtime.** English is over 8:00. Decide accept vs trim. Do not cut restored P0 content silently.
11. **New audio.** The cut is a guided overview, not a definition-complete lesson. If the product claim is “definition-complete,” record the core dependencies or change the claim evidence.
12. **Arabic listening.** ASR cannot validate shadda/gemination or register. The listening sign-off is a release condition, not a nice-to-have.
13. **Callbacks.** The case card is not a callback. Add explicit metadata; otherwise the “persistent visual thread” claim is unsupported.
14. **Legacy reproducibility.** The Phase 4/5 paths are separate from V6. The bundle must not modify the V3/V6 legacy path or the 42-row verified map.

---

## 11. Final recommendation

Build the bundle and run the gates before touching the renderer. The current artifacts are good enough to plan from but not good enough to render:

- **Fix now:** action lifetime/overlay stacking, text-fit regions, English classification geometry, whole-frame fade, handoff timing.
- **Document with a signed blocker:** linear table, carry/skeleton, English run-join inversion, Arabic classification geometry, level, runtime.
- **Decide before the review render:** level remaster vs exception; runtime accept vs trim; new-audio record vs visual fallback; Arabic listening sign-off.
- **Render only after:** 16/16 beats and 15/15 boundaries are audited; the exact `audit_scene_text()` passes at the pinned profile; the English classification has no labelled overlap; the fade preserves the frame overlays; the bundle lock is stable.

No V6 video has been rendered. No V6 video is accepted.

---

## Appendix A — Artifact hashes (pinned snapshot)

| Artifact | SHA-256 |
|---|---|
| Arabic manifest | `d13a27d08e381040c8e0504db6d3c603494261b4c5b29dc077865b58ed1e21d5` |
| English manifest | `b0a284348a10bc36e8f49469a8aabfc9636e117fe42183ab091765cc4b22aa91` |
| Arabic master | `0e69fd6df30bcd9197ae6af27dddf102d260d19648f0c51097aa8a05390d2c54` |
| English master | `af52614bae2be0dc2e8f85d94663af99cd0dc7e8b94046588a80d63ebdf9c84f` |
| Arabic visual spec | `47e6a77d21a74a1e59669ba59f7a2f9d48d4b49173e900a4df5cce522edb4d88` |
| English visual spec | `594736d91318b1779fbfd7953bf000685d6765efd61e93620396c707ccdce6db` |
| Arabic scene spec | `6d2f28ba0a13966ed346e5bf9eb360287241d7ad1bd280686fde8498b609e672` |
| English scene spec | `74ac9bb8ac2df3f6f783c37a796ae544b102ba2dca09c76c8372d0d817bbc034` |
| Arabic timeline | `a95c084c2775f5c6e77fe67097198b6f96778b4ae3cc6b025ea7dd90bdd8d694` |
| English timeline | `51fb7c6e30c9262d9841c243a34ac6bcbfe160c94a6420a518c20dc093bc629b` |
| Arabic audio builder | `7485ee909d9cdee90ceb6b8fa956f0a5a21d31f50973067bc5bfaac84be643a8` |
| English audio builder | `8668fac546b3862d82f5d39e22b70de2d52e6cd19f638af697e42d30e97c38fb` |
| Arabic visual builder | `247d4e06afced303f275b61026fbf4e7baa32a175c6d38e03d3a0fd58b81b79d` |
| English visual builder | `9e1f0c29eda11b49c18ec0ec03f538528fbfbbcee5997a5d308d1a90185cada0` |
| Arabic plan module | `563db749ca5bb3dad798dbf468166a6dd0361eb7992c68bca10bafc0211ff638` |
| English plan module | `5b856dda30179a4f873685012af159eae3a6b66a4015e72ad97b056dacc7abcc` |
| Arabic narrative module | `b696eaebf668cc4731e55b1b7fdf2800e5cd0ed9fc980817982a90fd679c5608` |
| English narrative module | `1d52744b675a7fafde778fbc57d6d0e6867ef8589869ebc650a548226d4afd6c` |
| Phase 4 tests | `3e9434da7ace0ac3270566e911adaaf62a9b22d13170007bb8cdaf77b6d8e7dc` |
| Phase 5 tests | `c72319909e4c2d6f92097c62ba2564f5603f8895644a72aed08687257704d171` |

---

## Appendix B — Beat and section timing (current manifests)

### B.1 English

| Section | Start–End (s) | Duration (s) | Beats |
|---|---:|---:|---|
| frame | 0.000–19.760 | 19.760 | opening |
| data | 19.760–99.865 | 80.105 | dataset, data_collection, data_preprocessing |
| model | 99.865–212.225 | 112.360 | linear_regression, classification, clustering, neural_network |
| train | 212.225–312.625 | 100.400 | training, gradient_descent, overfitting |
| evaluate | 312.625–440.595 | 127.970 | leakage, precision_recall, calibration |
| deploy | 440.595–481.440 | 40.845 | deployment |
| closing | 481.440–495.675 | 14.235 | closing |

### B.2 Arabic

| Section | Start–End (s) | Duration (s) | Beats |
|---|---:|---:|---|
| frame | 0.000–21.539 | 21.539 | opening |
| data | 21.539–94.229 | 72.690 | dataset, data_collection, data_preprocessing |
| model | 94.229–216.829 | 122.600 | linear_regression, classification, clustering, neural_network |
| train | 216.829–309.599 | 92.770 | training, gradient_descent, overfitting |
| evaluate | 309.599–405.999 | 96.400 | leakage, precision_recall, calibration |
| deploy | 405.999–431.274 | 25.275 | deployment |
| closing | 431.274–445.609 | 14.335 | closing |

### B.3 Beat sentence counts

| Beat | English | Arabic |
|---|---:|---:|
| opening | 3 | 5 |
| dataset | 5 | 5 |
| data_collection | 6 | 6 |
| data_preprocessing | 5 | 4 |
| linear_regression | 7 | 8 |
| classification | 4 | 6 |
| clustering | 5 | 5 |
| neural_network | 6 | 7 |
| training | 8 | 8 |
| gradient_descent | 5 | 6 |
| overfitting | 6 | 7 |
| leakage | 7 | 6 |
| precision_recall | 10 | 8 |
| calibration | 3 | 5 |
| deployment | 7 | 5 |
| closing | 2 | 4 |
| **Total** | **89** | **95** |

---

## Appendix C — Measured QA summary

| Measure | English | Arabic |
|---|---:|---:|
| Master duration | 495.675 s | 445.609 s |
| RMS / peak | −22.18 / −1.50 dBFS | −20.00 / −1.53 dBFS |
| Longest exact-zero run | 0.229 s | 1.79 ms |
| Natural pauses | 49; 0.39–1.53 s; median 0.54 | 62; 0.35–0.885 s; median 0.55 |
| Beat joins | 15; 0.460–0.810; median 0.710; 7 < 0.60 | Included in 32 joins; 4/6 section jumps 0.875–1.185; 2 short at 0.32/0.335 |
| Run joins | 24; 0.515–1.115; median 1.005 | 32 total joins; median 0.79; 26/32 ≥ 0.60 |
| ASR content | 89/89 resolve; 6 < 1.0; 2 medium review | 95/95 resolve; 92/95 or 91/95; 36 `reviewed_rows`; 5 below 0.50 |
| Focus statements | 89 | 95 |
| Detail chips | 31 | 15 |
| Section handoffs | 6 | 6 |
| Concept ticks | 224 (14 × 16) | 224 (14 × 16) |
| Story events | 14 | 14 |
| Visual actions | 799 | 769 |
| Exact renderer text-fit failures | 317 events / 141 strings | 358 events / 139 strings |
| Isolated premium fit failures (1080p) | 24 / 190 | 77 / 180 |
| New-audio dependencies | 6 (N2/N3 hard; N5 superseded) | 8 (N3/N4/N5/N5b/N6/N7 core; N1/N2 optional) |

**Count reconciliation required:** the Arabic report says 92/95 strong and 3 review; the audio QA addendum says 91/95 strong and 4 review; the manifest has 36 `reviewed_rows`; the coverage file has 5 rows below 0.50. These are different definitions, not different audio. Publish one `asr_policy` and one `asr_summary` before acceptance.

**Join/pause reconciliation required:** the Phase 5 report §4.2 reports 20 joins and 53 natural pauses; the audio QA addendum reports 15 beat + 24 run = 39 transitions and 49 pauses. The gate uses the audio QA definition (speech-to-speech at −38 dBFS) and must publish one table. The 20-join figure is a run-level insertion count, not all transitions.

---

## Appendix D — Known unspoken or unsupported visual claims

| Language | Claim | Where | Support now | Required action |
|---|---|---|---|---|
| EN | `Cutoff = decision threshold` | Precision detail chip | Unspoken; EN-N3 not recorded | Remove chip or record EN-N3; if kept, mark `glossary` with approval. |
| EN | `Good fit` / `Validation error rises` | Overfitting curve | Not in the spoken sentences | Remove or relabel to a spoken state. |
| EN | `Group 1/2/3` | Clustering | Contradicts “algorithm does not know the names” | Use unnamed groups until the analyst sentence. |
| EN | `w=0.8` / `w→0.7` | Neural network | Illustrative only, but looks exact | Remove or label as illustrative. |
| EN | `Train 80%` / `10.3k` | Regression | Exact values, unspoken | Remove or retime; mark illustrative if kept. |
| EN | `$0/$150k/$300k/$500k/$240k` | Classification price stage | Illustrative; some overlap | Keep only in the price-band sentence; mark illustrative. |
| EN | `Validation is the tuning set` | Linear detail chip | Not spoken in that beat | Shorten to `Train / Test` or add a glossary entry. |
| EN | Stray `6` cell | Preprocessing | Unexplained | Remove. |
| AR | `Cutoff = حد القرار` | Precision detail chip | Unspoken; AR-N5b not recorded | Remove or approve the glossary/record AR-N5b. |
| AR | `Ranking = ترتيب حسب الـ Score` | Calibration detail chip | Ranking is named but not defined in audio | Approve as glossary or record AR-N6. |
| AR | Precision/Recall question chips | Precision detail chips | Formulas are spoken; definitions are not | Approve as glossary or record AR-N4/N5. |
| AR | `Weights/Bias/Activation` | Neural detail chip | Weights/bias spoken; activation may not be | Remove `Activation` or add a glossary entry. |
| AR | `Structured / Unstructured` | Preprocessing detail chip | Not a spoken distinction | Mark illustrative or remove. |

---

## Appendix E — New-audio dependency matrix

| ID | Language | Purpose | Status | Priority | Fallback / blocker |
|---|---|---|---|---|---|
| EN-N1 | EN | Exact thesis | `not_recorded` | optional | Existing “does not memorize one house” hook |
| EN-N2 | EN | Clustering → neural | `not_recorded` | **core** | Customers→Model case switch + rail; blocks “definition-complete” |
| EN-N3 | EN | Threshold | `not_recorded` | **core** | `Cutoff` chip; blocks “definition-complete” |
| EN-N4 | EN | Precision → calibration | `not_recorded` | P1 | Calibration definition + section card |
| EN-N5 | EN | Calibration → deployment | **`superseded`** | P1 | Existing “Deployment is where the lesson becomes operational” |
| EN-N6 | EN | Closing return | `not_recorded` | P1 | Visual generalization callback; currently not tagged |
| AR-N1 | AR | Opening thesis | `not_recorded` | optional | Existing hook + title card |
| AR-N2 | AR | Classification → clustering | `not_recorded` | optional | Existing unsupervised lead-in + join |
| AR-N3 | AR | Clustering → neural | `not_recorded` | **core** | Section card; 0.79 s join |
| AR-N4 | AR | Precision definition | `not_recorded` | **core** | Visual question chip |
| AR-N5 | AR | Recall definition | `not_recorded` | **core** | Visual question chip |
| AR-N5b | AR | Threshold gloss | `not_recorded` | **core** | `Cutoff = حد القرار` chip |
| AR-N6 | AR | Ranking + calibration bridge | `not_recorded` | **core** | Restored calibration opener + ranking gloss |
| AR-N7 | AR | Calibration → deployment | `not_recorded` | **core/P1** | Section/service card; 1.045 s join |

**Rules:**

- No dependency may be listed twice.
- `superseded` dependencies are not active blockers; they must name the replacing source sentence.
- A `core` dependency that is `not_recorded` requires a named fallback and a product claim that matches the fallback (guided overview vs definition-complete lesson).
- No new line may be added to a plan as if it were approved source audio. This was the central V5 failure; the bundle must make it impossible.
