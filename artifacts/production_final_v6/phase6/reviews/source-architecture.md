# Phase 6 — Bilingual Continuity Source Trace and Integration Architecture

**Date:** 2026-11-27  
**Repository:** `/mnt/data/AI-Video-Generation`  
**Baseline:** Phase 1–5 reports under `/mnt/data/AI-Video-Generation/artifacts/production_final_v6/`  
**Scope:** Read-only source, artifact, schema, and manifest inspection. The only file written is this report.  
**Render status:** No final V6 video exists. No source, audio, V5/V6, Arabic Phase 4, or English Phase 5 artifact was edited.

**Snapshot warning:** the Phase 4/5 visual specs and builders were rebuilt repeatedly at 09:09–09:12 EET while this report was being prepared. Text-fit status changed during that window: at 09:11 the Arabic audit failed on `Training · Validation · Test`; at 09:12 both `audit_scene_text()` calls returned 73 records with 0 fit failures. The hashes in §7 are volatile; re-pin and re-run every gate immediately before render.

---

## 0. Bottom line

The Phase 6 bundle is **architecturally on the right path**: it loads two language-specific plans and keeps their sentence lists separate. It is **not yet a complete continuity gate**:

1. The serialized bundle still carries a derived, cross-language `shared.beat_ids` vector. It must be a validation-only view, never a merged plan.
2. Its `validation.errors == []` is a **structural** pass, not a renderability or delivery pass. Two categories of hard defect are outside its checks:
   - **Renderability is unproven and volatile.** At 09:11 EET the Arabic text-fit audit failed on `Training · Validation · Test` (48 px > 22 px); at 09:12 EET both `audit_scene_text()` calls returned 73 records with 0 fit failures. This is in-memory, not video evidence, and the fact that it changed during inspection means the gate must be re-run against a pinned revision. No Phase 6 test calls `audit_scene_text()`.
   - `captions.py` is still on a cumulative sentence clock. Against the current manifests it ends **37.743 s early (Arabic)** and **43.025 s early (English)**. The bundle tests do not exercise actual caption cues.
3. The current Arabic classification geometry is anchored correctly in the current spec (axes at 136.17 s, boundary at 148.86 s), so the older Phase 4 visual-qa P0 is historical, not current. The English classification still has task-card/price-band leakage and the shared linear-regression composition is still chart-first.
4. The bundle generated at 09:03 EET has a real Markdown table-generation bug: it pairs `data → dataset`, `model → data_collection`, `train → data_preprocessing`, etc. The JSON section map is correct; the report is wrong.

**Phase 6 readiness should be split into three statuses**, not one `conditional_pass`:

| Dimension | Current verdict | Why |
|---|---|---|
| Content | Conditional pass | Both lessons are sentence-complete; known spoken-definition gaps remain (English EN-N2/N3; Arabic AR-N4–N7). |
| Render | **Blocked** | No rendered frames; whole-frame fade and panel reset remain; English classification/linear visuals remain P0; text-fit audit last observed pass but is volatile and not pixel evidence. |
| Delivery | **Blocked** | Caption clock drift; English runtime 495.675 s vs 480 s cap; English RMS −22.18 dBFS vs −20 dBFS target. |

---

## 1. Inherited Phase 1–5 state

| Phase | Established fact | Consequence for Phase 6 |
|---|---|---|
| Phase 1 | V5's real defect was sentence-content misalignment, not container continuity. 7 English / 9 Arabic sentences missing, 4 Arabic truncated; captions/visuals followed manifest labels, not audio. | Any Phase 6 check that counts slots or trusts manifest labels is insufficient. Sentence text and absolute timing must be validated independently. |
| Phase 2 | Rebuilt 84/84 verified source spans; 42/42 per language; V6 masters 274.660 s English / 237.030 s Arabic; no TTS. | V6 is the preservation baseline, not a delivery candidate. Do not rebuild it through Phase 4/5/6. |
| Phase 3 | Five sections, 16 beats, leakage at 11, clustering at 6; explicit new-audio dependencies; no 14×3 architecture. | Phase 6 is a 16-beat, multi-run, N-sentence problem. The 14×3 V6 validators must not be reused as the Phase 6 validator. |
| Phase 4 Arabic | 95 sentences / 16 beats / 33 runs / 445.609 s; 0 cut warnings; 92/95 ASR strong; two short section joins (opening→dataset 0.32 s, overfitting→leakage 0.335 s); spoken precision/recall/calibration/threshold/deployment bridges remain dependencies. | Arabic structural continuity is good; audio-only section jumps and visual-only definitions remain conditions. |
| Phase 5 English | 89 sentences / 16 beats / 40 runs / 495.675 s; 0 cut warnings; 89/89 ASR strong; 7 beat joins <0.6 s; run-join median 1.005 s > beat-join median 0.710 s; RMS −22.18 dBFS; closing has no spoken generalization callback; linear regression and classification visual P0s remain. | English is the delivery-risk language: runtime, level, caption clock, closing callback, and visual semantics all need gates. |

Current Phase 6 files inspected:

- `/mnt/data/AI-Video-Generation/src/ai_video_generator/video/bilingual_continuity.py`
- `/mnt/data/AI-Video-Generation/scripts/build_phase6_bilingual_bundle.py`
- `/mnt/data/AI-Video-Generation/tests/unit/test_phase6_bilingual.py`
- `/mnt/data/AI-Video-Generation/artifacts/production_final_v6/phase6/bundle/bilingual_bundle.json`
- `/mnt/data/AI-Video-Generation/artifacts/production_final_v6/phase6/bundle/bilingual_bundle.md`

---

## 2. Question 1 — Minimal shared bundle/workflow schema that loads both languages without merging plans

### 2.1 What the current implementation does right

`bilingual_continuity.LanguageCut` is a per-language record containing:

- `language`
- `plan` (resolved by importing the language-specific plan module)
- `manifest`
- `visual`
- `scene`
- `timeline`
- `manifest_path`, `master_path`, `visual_path`, `scene_path`, `timeline_path`, `coverage_path`
- `config` (direction, alignment, rail side, labels)

`BilingualBundle.cuts` is a map keyed by `"en"` and `"ar-EG"`. Sentences are not concatenated. `validate_cut()` validates each language independently; `validate_bundle()` compares shared section shape and baseline hashes. This is the correct separation.

### 2.2 Recommended minimal schema (`6.1-bilingual-bundle`)

The bundle should be a **catalog plus contract**, not a third lesson plan. The minimal JSON shape is:

```json
{
  "schema_version": "6.1-bilingual-bundle",
  "languages": {
    "en": {
      "label": "English",
      "direction": "ltr",
      "plan": {
        "module": "scripts.production_readiness_v6_english_plan",
        "entrypoint": "load_plan",
        "sha256": "<sha256 of plan module>"
      },
      "artifacts": {
        "manifest": {"path": "...", "sha256": "..."},
        "master":   {"path": "...", "sha256": "..."},
        "visual":   {"path": "...", "sha256": "..."},
        "scene":    {"path": "...", "sha256": "..."},
        "timeline": {"path": "...", "sha256": "..."},
        "coverage": {"path": "...", "sha256": "..."},
        "captions": {"path": "...", "sha256": "..."}
      },
      "counts": {"sentences": 89, "beats": 16, "runs": 40},
      "sections": [
        {"section": "frame", "beats": ["opening"]},
        {"section": "data", "beats": ["dataset", "data_collection", "data_preprocessing"]}
      ]
    },
    "ar-EG": {
      "label": "Arabic (Egyptian)",
      "direction": "rtl",
      "plan": {
        "module": "scripts.production_readiness_v6_arabic_plan",
        "entrypoint": "load_plan",
        "sha256": "<sha256 of plan module>"
      },
      "artifacts": {
        "manifest": {"path": "...", "sha256": "..."},
        "master":   {"path": "...", "sha256": "..."},
        "visual":   {"path": "...", "sha256": "..."},
        "scene":    {"path": "...", "sha256": "..."},
        "timeline": {"path": "...", "sha256": "..."},
        "coverage": {"path": "...", "sha256": "..."},
        "captions": {"path": "...", "sha256": "..."}
      },
      "counts": {"sentences": 95, "beats": 16, "runs": 33},
      "sections": [
        {"section": "frame", "beats": ["opening"]},
        {"section": "data", "beats": ["dataset", "data_collection", "data_preprocessing"]}
      ]
    }
  },
  "contract": {
    "section_order": ["frame", "data", "model", "train", "evaluate", "deploy", "closing"],
    "rail_sections": ["data", "model", "train", "evaluate", "deploy"],
    "section_counts": {"data": 3, "model": 4, "train": 3, "evaluate": 3, "deploy": 1},
    "clock": {
      "origin": "master",
      "sentence_start": "master_start_seconds",
      "sentence_end": "master_end_seconds",
      "beat_start": "start_seconds",
      "beat_end": "end_seconds"
    },
    "tolerances": {
      "beat_join_seconds": 0.02,
      "sentence_boundary_seconds": 0.05,
      "coverage_min": 0.90,
      "one_frame_seconds": 0.067
    },
    "persistent_roles": ["section_rail", "case_card", "concept_tick", "section_handoff"],
    "teaching_roles": ["focus_statement", "focus_kicker", "case_detail"],
    "caption": {
      "mode": "absolute_sentence_spans",
      "max_lines": 2,
      "max_line_chars": {"en": 42, "ar-EG": 38},
      "preserve_tokens": ["الـ", "Training Set", "Validation Set", "Forward Pass", "Distance Measure", "Reliability Diagram", "Calibration Error"]
    }
  },
  "workflow": {
    "stages": [
      {"id": "freeze_inputs", "languages": ["en", "ar-EG"], "gates": ["hash_match", "no_tts"], "blocking": true},
      {"id": "validate_plan", "languages": ["en", "ar-EG"], "gates": ["plan_shape", "source_refs"], "blocking": true},
      {"id": "validate_manifest", "languages": ["en", "ar-EG"], "gates": ["sentence_bounds", "beat_joins"], "blocking": true},
      {"id": "validate_visual", "languages": ["en", "ar-EG"], "gates": ["headlines", "handoffs", "overlays"], "blocking": true},
      {"id": "validate_captions", "languages": ["en", "ar-EG"], "gates": ["absolute_clock", "line_breaks"], "blocking": true},
      {"id": "renderability_smoke", "languages": ["en", "ar-EG"], "gates": ["text_fit", "culling"], "blocking": true},
      {"id": "render_review", "languages": ["en", "ar-EG"], "gates": ["frames", "av_sync"], "blocking": true},
      {"id": "preservation_audit", "languages": ["en", "ar-EG"], "gates": ["baseline_hashes"], "blocking": true}
    ],
    "preservation": {
      "forbidden_paths": [
        "artifacts/production_final_v5",
        "artifacts/production_final_v6/audio",
        "artifacts/production_final_v6/phase2",
        "artifacts/production_final_v6/phase3",
        "artifacts/production_final_v6/phase4",
        "artifacts/production_final_v6/phase5"
      ],
      "baseline_hashes": {"...": "..."}
    }
  }
}
```

**Why this is minimal and non-merging:**

- There is **no top-level `beats` or `sentences` array**.
- `beat_id` and sentence order are owned by each `languages[lang]` entry and its plan module.
- `contract.section_order` and `section_counts` describe the shared pedagogy, not the language content.
- The loader should expose only:

```python
load_language(lang) -> LanguageBundle
iter_languages() -> Iterator[LanguageBundle]
validate_language(bundle) -> list[GateResult]
validate_bundle(bundle) -> list[GateResult]
```

- There must be no `all_beats()`, no merged `global_index`, and no cross-language sentence sort.
- If the product requires parallel beat IDs, model that as an explicit policy flag (`require_parallel_beats: true`), not as a shared plan array.

### 2.3 Current schema deviations / defects

| Issue | Evidence | Severity | Fix |
|---|---|---|---|
| `shared.beat_ids` is a derived global plan vector | `BilingualBundle.beat_ids` in `bilingual_continuity.py:139-142`; serialized at `:163-172` | Medium | Remove it from the persisted schema, or rename `beat_ids_validation_only` and load it from a per-language comparison. |
| `validate_bundle()` requires identical beat IDs (`beat_ids[0] == beat_ids[1]`) | `bilingual_continuity.py:434-444` | Medium | Keep for current bilingual parity as an explicit policy; do not make it a schema invariant if a future language has a different beat count. |
| No artifact hashes for Phase 4/5 manifests, masters, visual/scene/timeline | `BASELINE_HASHES` only covers V6 manifest, V6 masters, and the V5 report (`:38-51`) | High for preservation | Add every Phase 4/5 artifact and every V5/V6 file that must not change. |
| No caption/clock section | Bundle has no `captions` or `clock` concept | High | Add `contract.clock` and `languages[lang].artifacts.captions`; validate actual cues. |
| `readiness` is one string | `readiness: "conditional_pass"` (`:175`) while captions are a hard blocker and text-fit/renderability is a volatile gate | High | Split `content_status`, `render_status`, `delivery_status`. |
| Plan is only a module string | `languages[*].plan` is `"scripts...."`, no hash | Medium | Add `plan.sha256` and `entrypoint`; freeze the plan revision used to build the manifest. |
| Markdown section table is wrong | `build_phase6_bilingual_bundle.py:120-123` zips seven sections with sixteen beat IDs | **High for review integrity** | Iterate `payload["languages"]["en"]["sections"]`, not `zip(shared.sections, shared.beat_ids)`. Current output says `data → dataset`, `model → data_collection`, `train → data_preprocessing`, etc. |
| Bundle is a report container | `languages_detail` and `qa` are embedded in the same 10 KB JSON as the contract | Low | Keep `bundle.json` as catalog/contract; move heavy QA tables to `phase6/reviews/qa/*.json`. |
| Bundle QA is stale relative to the visual rebuild | Bundle JSON/MD mtime ~09:03; Phase 4/5 visual specs rebuilt 09:09–09:12 | **High** | Rebuild the bundle after the visual freeze; never trust embedded QA from an earlier revision. |

---

## 3. Question 2 — Continuity checks enforceable from manifests/specs without rendering

The following checks can be implemented entirely from:

- the plan module (`load_plan()`),
- `*_manifest.json`,
- `*_visual_spec.json`,
- `*_visual_timeline.json`,
- `*_scene_spec.json`,
- optional `alignment_all_sentences.json` / `asr_coverage.json`.

They do not require a video frame or an audio render. Audio waveform checks are separate; the manifest carries only aggregate edge data, so a few checks need the Phase 2 source map or new manifest fields.

### 3.1 Check catalog

| ID | Check | Inputs | Pass criterion | Current result |
|---|---|---|---|---|
| **P1** | Plan/manifest identity | plan + manifest | Beat IDs/order/text/order exactly match; sentence counts equal; no placeholder sentence | PASS both |
| **P2** | Section shape | manifest `sections` | `frame` → `data` → `model` → `train` → `evaluate` → `deploy` → `closing`; counts 3/4/3/3/1; one opening, one closing | PASS both |
| **S1** | Sentence boundaries | manifest sentences | `0 <= start < end <= beat.audio.duration`; monotonic; no overlap; first start ≤ lead tolerance; last end ≥ beat duration − trail tolerance | PASS monotonic/bounds; 0 overlaps |
| **S2** | Sentence coverage | manifest | `sum(duration_seconds) / beat.audio.duration_seconds >= 0.90`; if `lead/trail/gap` fields exist, sum including gaps == beat duration ±0.02 | PARTIAL: Arabic 407.866 / 445.609 = **91.53%**; English 452.650 / 495.675 = **91.32%**; no gap fields, so exactness cannot be tested |
| **S3** | Source-run integrity | manifest `runs` + plan | Every run is one source segment, consecutive indices; no duplicate source ref; every run `edge_silent`; start/end dBFS below guard; no `cut_warnings` | PASS both; 0 cut warnings; 33/40 runs; all reported edge-silent |
| **B1** | Beat joins | manifest beats | `next.start_seconds == prev.end_seconds` ±0.02; first start 0; last end == master duration ±0.05 | PASS both; all deltas 0.000 |
| **B2** | Join rhythm / zero hold | optional `joins` fields or waveform | No exact-zero run >0.35 s; join seconds within policy range; section jumps distinguishable; if no fields, cannot enforce from manifest alone | PARTIAL: audio measurements pass zero; Arabic two section jumps 0.32/0.335 s; English seven beat joins <0.60 s; manifest has no join field |
| **H1** | Section handoffs | timeline `handoffs` | Exactly one for each section change; `(from,to,beat_id)` matches manifest; same shape both languages; `end > start` | PASS count/shape (6 each); placement is first 18% of new beat, not the previous hold (P2 policy question) |
| **C1** | Opening/closing callback | plan/manifest text | Closing contains at least one spoken callback token from the opening thesis (`generalization`, `unseen data`, `new house` / `التعميم`, `بيتعمم`, `Data جديدة`, `ما شفهاش`) | Arabic PASS; **English FAIL spoken**; only the visual detail chip `Generalization: performance on data it has not seen` carries it |
| **C2** | Closing exists and is terminal | manifest | Last beat section `closing`; at least 2 sentences (or 3 for Arabic policy); last sentence is a thesis/thanks; no content after | Structural PASS; final rail-tick completion is P1 (tick 14 is current/blue, not completed/green) |
| **T1** | No stale headline | visual spec + manifest | Exactly one `focus_statement` per sentence; start/end at `master_start/end` ±0.05; no action overlaps another; no action crosses a beat boundary; text is a verbatim prefix or declared override; no `…` | PASS current: 95/95 Arabic, 89/89 English; no ellipsis; no overlap; all prefixes match |
| **T2** | No headline gap | visual spec | Next headline starts at previous sentence end ± one frame; no blank dominant line while speech is active | **FAIL/P1**: sentence gaps 0.275–0.8 s; 29 English gaps >0.5 s, 15 Arabic >0.5 s |
| **T3** | No repeated transition template | plan/manifest + optional `transition` records | At each adjacent beat boundary, the carrier pair (last sentence of previous + first sentence of next) is unique; no banned generic phrase repeated; visual handoff template excluded | Currently PASS by inspection (carriers are content-specific); no explicit `transition`/`carrier` field, so the check needs a schema field or a derived implementation |
| **V1** | No unspoken visual steps | visual spec + manifest | For each teaching text/label, its content tokens intersect the active sentence/beat narration, or it is an approved glossary/visual fallback; procedure claims are errors, glosses are warnings; exact numbers/illustrations must be marked `illustrative` | **FAIL/PARTIAL**: `Cutoff`, opening scores `0.95/0.72`, `Good fit`, `Validation error rises`, `Group 1/2/3`, `Train 80%`, `10.3k`, `w=0.8`; Arabic `Cutoff`, old Drift chip, overfitting `good fit`; see §3.8 |
| **V2** | No visual contradiction | visual spec + manifest | No visual label contradicts the active sentence (e.g. named groups while audio says names unknown; validation-as-tuning while audio says validation set) | **PARTIAL**: English `Group 1/2/3` contradicts “does not know group names”; `Validation is the tuning set` is not spoken; `Cutoff` is unspoken |
| **K1** | Caption absolute clock | manifest + captions builder | Cues use `master_start_seconds`/`master_end_seconds`; last cue ends at last sentence/master speech end; no cumulative drift | **FAIL**: `build_caption_cues` uses cumulative `duration_seconds` + holds; current drift 37.743 s Arabic / 43.025 s English |
| **K2** | Caption wrapping | manifest + captions builder | ≤2 lines; ≤46 chars/line; no text loss; no Arabic proclitic/article split; no split technical term; max chars 38 Arabic / 42 English | **FAIL**: one English chunk loses its third line; 12 Arabic suspicious splits (examples below) |
| **L1** | Level | master + manifest | RMS target ±0.5 dBFS; peak ≤−1.0 dBFS; no clipping; documented if outside | Arabic PASS (−20.0 dBFS); **English FAIL** (−22.18 dBFS vs −20.0 target) |
| **R1** | Runtime | manifest master duration | ≤ approved cap (480 s for 8:00; 455 s for Phase 3 7:35 target); document any exception | Arabic PASS 445.609 s; **English FAIL** 495.675 s (8:15.7) |
| **R2** | Event coverage | visual spec | Opening and closing are either first-class StoryEvents or explicitly excluded from semantic/pacing/professional audit by policy | **FAIL/POLICY GAP**: both specs have 14 events, not 16; opening/closing are outside the gates |
| **R3** | Text-fit audit | scene spec | `audit_scene_text()` no `ProviderOutputError`; no `fits=false`; no out-of-canvas | Last observed 09:12 EET: **both PASS** (73 records each, 0 fit failures); 09:11 Arabic failed on `Training · Validation · Test`; volatile, re-run at gate |

### 3.2 Sentence-boundary check (S1/S2)

Required fields already present:

- `master_start_seconds`, `master_end_seconds`
- `start_seconds_in_beat`, `end_seconds_in_beat`
- `duration_seconds`
- source refs and `alignment_*` evidence

Algorithm:

```python
for beat in manifest["beats"]:
    assert beat["audio"]["duration_seconds"] > 0
    prev = None
    for sentence in sorted(beat["sentences"], key=lambda s: s["start_seconds_in_beat"]):
        assert 0 <= s["master_start_seconds"] < s["master_end_seconds"] <= beat["end_seconds"] + 0.02
        assert s["master_start_seconds"] >= beat["start_seconds"] - 0.02
        if prev:
            assert s["master_start_seconds"] >= prev["master_end_seconds"] - 0.02
        prev = s
    coverage = sum(s["duration_seconds"] for s in beat["sentences"]) / beat["audio"]["duration_seconds"]
    assert coverage >= 0.90
```

The current manifest does **not** contain `lead_seconds`, `trail_seconds`, `run_gap_seconds`, or `caption_start/end`. That is why exact coverage is 91.3–91.5% rather than 100%, and why captions cannot reconstruct the master clock from sentence durations alone. A minimal fix is to add these fields or a `caption` block per sentence; a cheaper fix is to make the caption builder read absolute master fields (see K1).

### 3.3 Beat joins (B1/B2)

The manifest already gives exact beat `start_seconds` and `end_seconds`; B1 is directly enforceable and passes both languages. B2 is not, because the manifest has no `join_seconds` / `join_dbfs` / `hold_seconds` fields. The bundle should either:

- add per-boundary records:

```json
"joins": [
  {"after_beat": "opening", "before_beat": "dataset",
   "seconds": 0.32, "kind": "source_silence", "rms_dbfs": -52.1}
]
```

- or run the acoustic join check in the audio gate, not the manifest gate.

Current known limits: Arabic opening→dataset (0.32 s) and overfitting→leakage (0.335 s) are below the natural minimum; English has seven beat joins below 0.60 s and a run-join median (1.005 s) longer than its beat-join median (0.710 s). These are P1/P2 audio-flow conditions, not structural gaps.

### 3.4 Section handoffs (H1)

Current timelines both have exactly six handoffs:

```
frame → data (dataset)
data → model (linear_regression)
model → train (training)
train → evaluate (leakage)
evaluate → deploy (deployment)
deploy → closing (closing)
```

The check should compare the timeline records to a handoff list derived from the manifest sections, not to a hardcoded list. It should also record placement policy:

- `handoff_policy: "first_sentence_window"` (current: starts at new beat start; ends ≤ first sentence start + 1.4 s), or
- `handoff_policy: "previous_hold"` (requires explicit hold fields).

The current bundle checks only count, uniqueness, and changed section; it does not check placement or expiry against the first sentence. Add that.

### 3.5 Callbacks and closing (C1/C2)

A mechanically enforceable callback check:

1. Extract normalized content tokens from the opening focus + opening sentences, excluding stopwords.
2. Extract the same from the closing sentences.
3. Require at least one of the language-specific callback terms to appear in the closing **spoken** text, not only a visual chip.

Current evidence:

- Arabic closing sentence 2: `التقييم على Data جديدة بيقولنا إذا كان الـ Model بيتعمم ولا بيحفظ.` — contains `بيتعمم`, callback PASS.
- English closing sentences: `A larger model is not automatically better...` and `The goal is not a model that never changes; it is a system that detects change and responds safely.` — no `generalization`, `unseen`, `new house`, or equivalent. Only the visual detail chip says `Generalization: performance on data it has not seen`. C1 **fails as a spoken callback**; it passes only as a visual fallback.

Closing structural check should also assert:

- `beats[-1].section == "closing"` and no later beats;
- closing has at least the agreed sentence count;
- the last sentence is a closing form (thanks, thesis, or system goal);
- final rail/case state is complete (`all 14 ticks completed`, `case == service`). Current final tick is current/blue, not completed/green; this is a P1 completion-state defect.

### 3.6 No stale headline (T1) and no headline gap (T2)

Current visual specs already satisfy the important stale-headline fix:

- Arabic 95 `focus_statement` actions for 95 sentences.
- English 89 for 89.
- No headline ends in `…`; current `_headline()` deliberately keeps the complete sentence.
- Every headline's midpoint lies inside its sentence window; all texts are prefixes of the sentence.
- No two headline time spans overlap.

But current manifests have inter-sentence gaps of 0.275–0.800 s (29 English gaps >0.5 s; 15 Arabic >0.5 s). Since the headline expires at `sentence_end`, the dominant line disappears for up to 0.8 s while there is no speech. That is not stale text, but it is a blank-dominant-line gap. Recommended policy:

- extend the headline until the next sentence starts (or until the next visual event), but never into the next sentence's speech; or
- allow at most one frame of blank gap.

Also, the full-sentence headline can exceed the region height. The current 179-character English leakage sentence and 170-character calibration sentence are now rendered as complete text, not truncated. This makes the text-fit audit more important, not less.

### 3.7 No repeated transition template (T3)

Define the spoken transition carrier at boundary `i` as:

```
carrier_i = last_sentence(beat_i) + first_sentence(beat_{i+1})
```

Normalize whitespace, case, punctuation, and stopwords; require:

- no two adjacent carriers are identical;
- no carrier matches a banned generic template (`now let's move on`, `next we will`, `دلوقتي هنروح لـ`, etc.) more than once per language;
- visual handoff text (`DATA ✓ → MODEL`) is excluded because it is navigation furniture, not a spoken transition.

Current plans have content-specific first/last sentences; no repeated generic carrier is visible. The missing piece is schema: no `transition` record exists, so this check must derive carriers or the plan must add `transition` metadata. If the check is applied to visual handoff text, the six `SECTION ✓ → SECTION` labels will "fail" by design; scope it to spoken carriers.

### 3.8 No unspoken visual steps (V1/V2)

A practical non-rendering algorithm:

1. Build a vocabulary from the active sentence window and the beat narration.
2. For each action with role `case_detail`, `focus_statement`, `focus_kicker`, or an unlabeled but text-bearing composition label:
   - tokenize `text` + `label`;
   - require at least one content-token overlap with the active sentence/beat, **or** an explicit glossary mapping in `contract.glossary`, **or** a declared visual fallback in `NEW_AUDIO_DEPENDENCIES`.
3. Treat a label that asserts a procedure or a new exact number as an error if ungrounded; treat a short gloss as a warning.
4. Exclude `section_rail`, `case_card`, `concept_tick`, and `section_handoff` as navigation; validate those against the section/case contract instead.
5. Check contradiction pairs (e.g., `Group 1/2/3` while the sentence says the algorithm does not know group names).

Current unspoken/weakly grounded items found in the specs:

| Language | Item | Why it is unspoken or weak | Class |
|---|---|---|---|
| English | `Cutoff = decision threshold` | Audio never says cutoff/threshold; EN-N3 unrecorded | Error for a spoken-threshold product; warning for a visual-gloss product |
| English | `Train 80%`, `10.3k`, `$0–150k`, `w=0.8` | Exact illustrative numbers not in narration | Warning; mark illustrative |
| English | `Good fit`, `Validation error rises` | Visual claims not spoken | Warning/error depending on interpretation |
| English | `Group 1/2/3` | Contradicts “algorithm does not know group names” | Error |
| English | `Validation is the tuning set` | Not spoken; may conflict with validation/test distinction | Warning |
| Arabic | `Cutoff = حد القرار` | Audio never says cutoff/threshold | Error for a spoken-threshold product; warning for visual gloss |
| Arabic | Opening scores `0.95/0.72`, “generalization gap” | Not in opening audio | Warning |
| Arabic | Old deployment `Drift` chip | Spoken sentence says “sudden change … changes the data,” not `Drift` | Warning |
| Arabic | Overfitting `good fit` label | Not spoken | Warning |

These checks are current-code-ready because the visual spec exposes `semantic_role`, `segment_id`, `start_fraction`, `end_fraction`, `text`, and `label`.

### 3.9 Captions (K1/K2) — currently the largest non-rendering failure

`captions.py:build_caption_cues()` computes its cursor from:

```
sentence["duration_seconds"] + sentence_gap_seconds + hold_seconds
```

It never reads `master_start_seconds` / `master_end_seconds`. Phase 4/5 manifests have no holds and no `sentence_gap_seconds`; beat audio includes run-edge silence and room tone. Result:

| Language | Sum of sentence durations | Beat/master duration | Caption end | Drift |
|---|---:|---:|---:|---:|
| Arabic | 407.866 s | 445.609 s | 407.866 s | **37.743 s early** |
| English | 452.650 s | 495.675 s | 452.650 s | **43.025 s early** |

`validate_cues()` does not catch this because it checks cue order, duration, and line count, not that the cue timeline fills the master. The Phase 6 test `test_caption_times_are_absolute_and_end_at_the_master()` checks the manifest's sentence times, not actual caption cues; it gives false confidence.

Wrapping defects:

- `captions.py:_wrap()` does `"\n".join(lines[:2])`, silently dropping a third line. One current English chunk (`Clear scope, good data, and honest evaluation matter more than a complicated model.`) requires three lines and loses the third.
- Arabic `textwrap.wrap` splits at spaces without proclitic/article rules. Current examples include:
  - `الـ Training Set للتعلم، الـ` / `Validation Set`
  - `الـ Weights والـ Bias هما الـ` / `Parameters اللي بتتعلم أثناء التدريب.`
  - `الـ Reliability Diagram وCalibration` / `Error`
  - `مجموعات عشوائية لو الـ Features أو` / `Distance Measure سيئة.`
  - `الـ Calibration سؤال مختلف عن الـ` / `Ranking.`

Required caption gate:

- use absolute master sentence spans;
- last cue end == last sentence/master speech end ±0.02 s;
- cue text round-trips without loss (normalize line breaks, compare to source chunk);
- ≤2 lines, ≤46 chars/line, 38/42 char widths;
- no line ends in `الـ`, `ال`, `و`, `ب`, `ل`, `في`, `من`, `على`;
- do not split multiword technical terms (`Training Set`, `Validation Set`, `Forward Pass`, `Distance Measure`, `Reliability Diagram`, `Calibration Error`);
- do not put a Latin technical token at the start of a line when it belongs to the Arabic phrase on the previous line.

### 3.10 Level/runtime (L1/R1)

Current master measurements:

| Language | Duration | RMS | Peak | Longest zero | Runtime cap | Level target |
|---|---:|---:|---:|---:|---:|---:|
| Arabic | 445.609 s | −20.0 dBFS | 0.838 | 0.002 s | 480 s | −20.0 dBFS |
| English | 495.675 s | −22.18 dBFS | 0.841 | 0.229 s | 480 s (8:00) / 455 s (7:35 target) | −20.0 dBFS |

English fails runtime and level. These are pre-render delivery defects, not renderer defects. Fix by remastering with a true-peak limiter or documenting −22.2 dBFS, and by trimming optional rows or accepting 8:16. Do not change the audio builder's per-beat normalization alone; the level is consistent across beats.

---

## 4. Question 3 — Arabic-specific checks

### 4.1 Classification opener

Current Arabic classification sentences:

1. `نفس الـ Dataset ممكن يخدم Taskين حسب الـ Label.` — bridge from regression.
2. `الـ Classification بيتوقع فئة، زي Spam أو Not Spam، قطة أو كلب، أو مستوى خطر.` — definition.
3. `الـ Regression Model ممكن يتعلم Line أو Curve...` — regression contrast.
4. `الخط مش هيمشي على كل نقطة تدريب...` — noise.
5. `الـ Classification Model ممكن يتعلم Boundary...` — boundary.
6. `الـ Boundary ممكن تكون Line أو Curve أو Surface...` — shapes.

Checks:

- first sentence must not be `الخط مش هيمشي...` (regression-line opener); **PASS**.
- first sentence must be a same-dataset/task bridge or a classification definition; **PASS**.
- a definition must appear by sentence 2; **PASS**.
- a regression contrast must appear after the definition; **PASS**.
- no `Unsupervised Learning` tail in the classification beat; **PASS**.
- strict "definition must be sentence 1" policy: **FAIL**; the definition arrives 3.7 s after the bridge. If that policy is required, swap runs `scene-001/seg-5[4]` and `[3]`.

Current Arabic classification geometry in the spec is now correctly anchored (axes/points at 136.17 s, noise/new-house at 141.54 s, boundary at 148.86 s, shapes at 153.68 s), so the older Phase 4 visual-qa P0 is historical for this hash. Add a regression test, because the scheduler behavior that fixed it is not covered.

### 4.2 Training update/repeat

Current training sentences include:

- `تعالوا نشوف Training Loop صغير...`
- `الـ Loss Function...`
- `الـ Data عادةً بتتقسم لـ Mini-Batches...`
- `ابدأ بـ Weights عشوائية.`
- `خد Mini-Batch، اعمل Forward Pass، وقارن...`
- `الـ Backpropagation بيدي Gradient لكل Weight.`
- `الـ Optimizer بيعدل كل Weight بخطوة صغيرة عكس الـ Gradient.`
- `كرر مع الـ Batch اللي بعدها.`

Checks:

- `Optimizer`/update and `كرر`/repeat are both present after the loop frame; **PASS**.
- `Mini-Batch` definition precedes the loop; **PASS**.
- `Loss` is defined before use; **PASS**.
- `Gradient` is explained before first use; **FAIL/P2** (used at sentence 3, explained at sentence 6).
- `Target` is glossed as `Label`; **FAIL/P2** (visual `Target = Label` exists, audio does not).

### 4.3 Deployment traffic / lifecycle

Current deployment sentence 1: `النشر بيضيف Latency وTraffic وPrivacy وMonitoring.` — `Traffic` is **spoken**. The Arabic visual spec includes `Traffic = طلبات` in the deployment detail chip; **PASS**.

Checks:

- `Traffic` appears in the deployment sentence, not only somewhere in the visual; **PASS**.
- `Latency`, `Privacy`, `Monitoring`, `Traffic` each have a visual gloss anchored to deployment; **PASS** (some glosses late).
- deployment lifecycle includes retraining/rollback; **PASS** (`Retraining ... Rollback`).
- spoken deployment definition and calibration→deployment bridge; **FAIL/P1** (visual service card only; AR-N7 dependency).

### 4.4 Mixed labels / code-switching

Measured Arabic sentence tokens:

- overall Latin-script token share: **21.25%** (217 / 1021);
- training beat: **33.3%** (23 / 69);
- classification: 26.5%; neural network: 27.6%; leakage: 24.4%; deployment: 23.5%.

Recommended checks:

1. **Gloss rule:** every Latin technical term at first use has an Arabic gloss in the same or adjacent sentence, or a visual gloss in the same beat. Current pass examples: `Weights/Bias`, `Tuning`, `Latency/Traffic/Privacy/Monitoring`. Current failures/weak items: `Ranking` (spoken before definition), `Cutoff` (visual only), `Precision/Recall/Threshold` (visual only), `Surface` (audio mixed, visual Arabic `سطح`).
2. **Variant rule:** one spelling per term per language. Current defect: source typo `التuning` (Arabic ت + Latin `uning`) and visual `Tuning`; normalize to `الـ Tuning` in text/visual only.
3. **Ratio policy:** overall Latin-token share ≤25%, per-beat ≤35% (current training 33.3% is close; earlier 43% claim was a different tokenization).
4. **Script/direction rule:** every Arabic visual text action has `direction=rtl`, `alignment=right`; Latin-only technical terms use the dual-script font; do not globally flip glyphs. Current tests pass; pixel evidence absent.

### 4.5 Caption line breaks

Arabic-specific line rules:

- width 38 chars/line, max 2 lines;
- never end a line with `الـ`, `ال`, `و`, `ب`, `ل`, `في`, `من`, `على`;
- never split `الـ` from its noun;
- never split a multiword Latin term from its Arabic frame;
- never let `textwrap` truncate a third line.

Current `build_caption_cues` violates all but the width/line count: 12 suspicious Arabic splits, plus the 37.743 s clock drift. The caption builder must be rewritten in absolute mode and wrapped with Arabic-aware boundaries. This is a **source defect**, not a render-phase issue; it is fully testable without video.

---

## 5. Question 4 — Real source defect vs render-phase blocker

Definitions used here:

- **Real source defect:** wrong content, timing, geometry, label, caption, level, or runtime in a plan/manifest/spec/master; detectable and fixable without rendering a video.
- **Render-phase blocker:** cannot be established or fixed from the manifest/spec alone; requires renderer code change, rendered frames, or in-memory frame audit. It blocks render acceptance even when the source is textually correct.

| Issue | Classification | Why | Fix owner | Current status |
|---|---|---|---|---|
| **Linear table** | **Real visual-source defect** | `visual_storytelling._pro_regression()` draws axes, chips, points, line, MAE; no table/row/feature/label object. English visual-qa addendum P0.3; the spoken intro now exists, but the panel remains chart-first. | `visual_storytelling.py` / `build_english_phase5_visual.py` / Arabic builder | P0 visual, pre-render; render confirms |
| **Classification geometry** | **Real visual-source defect** | English: task cards start in s1/s2 and stay active to beat end; price band starts ~149 s inside s3; no clear/cover, so old cards leak under the price band. Boundary line/points now exist but task-card leakage remains. Arabic: current spec is anchored correctly; older P0 is historical. | `build_english_phase5_visual.py` / shared composition | English P0; Arabic current regression test needed |
| **Whole-frame fade** | **Renderer source defect + render-phase blocker** | `deterministic_whiteboard_provider._apply_story_fade()` blends the full frame to 0.92 at boundaries, washing out rail/case/title/headline. No manifest/spec change can prevent it. | `deterministic_whiteboard_provider.py` | Blocked until panel-only fade is implemented and frames inspected |
| **Premium text fit / title/rail/handoff** | **Renderer/spec source defect + render-phase gate** | The audit was volatile during inspection: Arabic failed at the `Training · Validation · Test` detail chip at 09:11 (48 px vs 22 px), then both languages passed at 09:12 (73 records, 0 fit failures). This is in-memory, not pixel proof; rail/handoff fit still needs a formal render gate. | provider region sizing + builder | Audit last observed pass; render gate still open |
| **Level** | **Real master defect** | English −22.18 dBFS vs −20.0 target; builder reduces gain to keep peak −1.5 dBFS. | audio builder/master limiter | Delivery blocker; not renderer |
| **Runtime** | **Real plan/product defect** | English 495.675 s vs 480 s cap; 89-row cut. | English plan/editorial trim or accepted exception | Delivery blocker; not renderer |
| **Caption clock** | **Real integration/source defect** | `build_caption_cues` cumulative; 37.743/43.025 s drift. | `captions.py` + audio manifest fields | Delivery blocker |
| **Caption wrapping** | **Real source defect** | `_wrap` drops third line; Arabic proclitic/Latin splits. | `captions.py` | Delivery blocker |
| **English closing callback** | **Real content defect** | Closing has no spoken generalization/new-house callback; only visual chip. | English plan or visual fallback | P1 content |
| **Arabic spoken definitions** | **Real content dependency** | AR-N4/N5/N5b/N6/N7 unrecorded; precision/recall/calibration/threshold/deployment are visual-first. | new audio or accepted visual product | Conditional content |
| **English EN-N2/N3** | **Real content dependency** | Clustering→neural and threshold are visual-only. | new audio or accepted visual product | Conditional content |
| **Opening/closing event coverage** | **Real audit-source defect** | Both specs have 14 StoryEvents; opening/closing excluded from professional/pacing/semantic gates. | builders/registry/QA policy | QA gap |
| **English `data_preprocessing` alias** | **Real visual-source defect** | `event_concept_id = "dataset"` aliases the beat; semantic audit passes 13 unique concepts, not 14. | English visual builder | QA false pass |
| **Whole-frame / carry / skeleton** | **Render-phase blocker** | Panel fills each beat; no carry ghost or pre-built skeleton; first word often on a near-empty panel. | provider/builder | Blocked |
| **Culling / rail persistence** | **Render-phase blocker** | Structural QA does not prove rail/case/ticks survive at pixels; `beat_cover` removal avoids one culling path, but no frame evidence. | provider/render audit | Blocked |
| **Phase 6 Markdown section table** | **Real report-source defect** | The report zips 7 sections with 16 beats; output maps `model → data_collection`, etc. | `build_phase6_bilingual_bundle.py` | Fix before review circulation |

**Rule of thumb for Phase 6:** if a defect can be found by reading a JSON/Markdown/text file, it belongs in the structural gate and must be fixed before rendering. If it requires a frame or renderer behavior, it belongs in a separate `render_readiness` gate and must not be reported as a content pass.

---

## 6. Question 5 — Test plan and exact files to add/change

### 6.1 New test files

| File | Purpose |
|---|---|
| `/mnt/data/AI-Video-Generation/tests/unit/test_phase6_continuity.py` | Sentence/beat/section/callback/closing/headline/transition/unspoken-visual checks for both languages. Uses manifests, specs, timelines only; no render. |
| `/mnt/data/AI-Video-Generation/tests/unit/test_phase6_captions.py` | Absolute clock, drift, line-loss, Arabic proclitic splits, max line/width, no third-line drop, caption-to-master end. |
| `/mnt/data/AI-Video-Generation/tests/unit/test_phase6_renderability.py` | In-memory `audit_scene_text()` smoke for both scene specs; asserts no `fits=false`, no ellipsis, no out-of-canvas, no premium `ProviderOutputError`. Mark `@pytest.mark.render` and skip if fonts are unavailable. |
| `/mnt/data/AI-Video-Generation/tests/unit/test_phase6_preservation.py` | Full baseline hash table for V5/V6/Phase4/Phase5; path guards; no TTS; no `*.mp4` in bundle dirs. |
| `/mnt/data/AI-Video-Generation/tests/unit/test_phase6_schema.py` | Minimal bundle schema: no top-level `beats`/`sentences`; per-language ownership; plan/artifact hashes; one-language load; no merged `global_index`; MD section table correctness. |

### 6.2 Existing test files to change

| File | Change |
|---|---|
| `/mnt/data/AI-Video-Generation/tests/unit/test_phase6_bilingual.py` | Keep the existing smoke tests; add assertions for actual caption cues, text-fit audit, closing callback, `data_preprocessing` alias, opening/closing event policy, and the corrected Markdown table. Remove reliance on `validation.errors == []` as proof of renderability. |
| `/mnt/data/AI-Video-Generation/tests/unit/test_phase4_arabic.py` | Add classification-opener strictness, training `Gradient` order, deployment `Traffic` scope, mixed-label glossary, Arabic caption line-break tests; change `sentence_speech_seconds <= speech_seconds` to a coverage/exact-gap check with the new fields. |
| `/mnt/data/AI-Video-Generation/tests/unit/test_phase5_english.py` | Add closing callback, runtime/level, linear-table object, classification task-card leakage, `data_preprocessing` alias, opening/closing event coverage, caption drift/line-loss, and V6 hash preservation. |
| `/mnt/data/AI-Video-Generation/tests/unit/test_captions.py` | Add absolute-mode tests, `_wrap` no-third-line-loss, Arabic proclitic rules, and technical-term preservation. |
| `/mnt/data/AI-Video-Generation/tests/unit/test_phase2_visual_repair.py` | Add regression checks for the shared `_pro_regression`/classification geometry if those primitives are modified; keep legacy V3/V6 behavior unchanged. |

### 6.3 Production files to change

| File | Change |
|---|---|
| `/mnt/data/AI-Video-Generation/src/ai_video_generator/video/bilingual_continuity.py` | Remove `shared.beat_ids` from persisted schema or mark validation-only; add artifact hashes, clock/caption contract, renderability/caption gates; scope Arabic `Traffic` and English linear checks to the correct beat; add closing/callback/headline-gap/unspoken-visual checks. |
| `/mnt/data/AI-Video-Generation/scripts/build_phase6_bilingual_bundle.py` | Fix Markdown section table; add `--check-only`/`--no-write`; add output path guard; split content/render/delivery status. |
| `/mnt/data/AI-Video-Generation/src/ai_video_generator/video/captions.py` | Add absolute-manifest mode using `master_start_seconds`/`master_end_seconds`; make wrapping non-lossy; add Arabic proclitic/technical-term rules; never slice to two lines silently. |
| `/mnt/data/AI-Video-Generation/scripts/build_arabic_phase4_audio.py` | Add `sentence_gap_seconds`, `lead/trail`, `hold_seconds` (0 for this cut), and optional `caption` spans; or ensure absolute master fields are sufficient for captions. |
| `/mnt/data/AI-Video-Generation/scripts/build_english_phase5_audio.py` | Same fields; replace the Arabic-specific review note with an English-specific note; add a level/true-peak decision and runtime gate. |
| `/mnt/data/AI-Video-Generation/scripts/build_arabic_phase4_visual.py` | Add regression checks for geometry anchoring; fix title/rail/handoff text regions; ensure no unspoken `Cutoff`/old Drift/good-fit labels; add completion state. |
| `/mnt/data/AI-Video-Generation/scripts/build_english_phase5_visual.py` | Fix task-card/price-band leakage; remove `data_preprocessing` alias; add a real table composition for linear regression; fix title/rail/handoff regions; make closing callback visual explicit; add final completion state. |
| `/mnt/data/AI-Video-Generation/src/ai_video_generator/integrations/deterministic_whiteboard_provider.py` | Replace whole-frame fade with panel-only fade; preserve title/rail/case/headline at full opacity; fix role-specific text-fit sizing and error details; add carry/skeleton support or a retention rule. |
| `/mnt/data/AI-Video-Generation/src/ai_video_generator/integrations/visual_storytelling.py` | Re-author `_pro_regression` as table → features/label → split → line/MAE; make English classification clear old task cards before price band; keep Arabic geometry anchors. |

### 6.4 Test cases (minimum)

1. **No-merge schema:** loading `en` alone returns 89 sentences and 16 beats; loading `ar-EG` alone returns 95/16; no top-level `beats`/`sentences`; no `global_index` shared across languages.
2. **Plan identity:** every manifest beat ID/order/text equals the resolved plan; no placeholder/new-audio row; no duplicate source refs.
3. **Section contract:** 3/4/3/3/1; frame first; closing last; six handoffs exactly.
4. **Sentence boundaries:** monotonic, no overlap, inside beat, coverage ≥0.90; exact sum when `gap/lead/trail` fields exist.
5. **Beat joins:** exact structural contiguity; optional join/zero-hold policy from audio.
6. **Callbacks:** Arabic closing contains `بيتعمم`; English closing must contain `generalization`/`unseen`/`new house` or fail.
7. **Closing:** final beat, sentence count, final completion state.
8. **Headlines:** one per sentence; prefix; absolute start/end; no overlap; no ellipsis; gap ≤ one frame.
9. **Transitions:** unique spoken carriers; no banned generic template; visual handoff template excluded.
10. **Unspoken visual steps:** each `case_detail`/teaching label either grounded or declared glossary; contradiction table catches `Group 1/2/3` and `Validation is the tuning set`.
11. **Arabic specifics:** classification opener, training update/repeat, deployment `Traffic`, mixed-label ratio/glossary, `التuning` normalization.
12. **Captions:** actual `build_caption_cues` last cue ends at master ±0.02; no drift; no lost text; Arabic 12 known bad splits absent; ≤2 lines/46 chars.
13. **Renderability:** `audit_scene_text()` no error; no `fits=false`; no ellipsis; no out-of-canvas; rail/handoff fit.
14. **Preservation:** full hash table unchanged; `--output` guard rejects V5/V6/phase2/3/4/5; no TTS import; no `*.mp4`.
15. **Report:** Markdown section table has `data → dataset`, `model → linear_regression`, `train → training`, `evaluate → leakage`, `deploy → deployment`, `closing → closing`; not the current wrong zip.

### 6.5 Commands

```bash
cd /mnt/data/AI-Video-Generation
PYTHONPATH=src .venv/bin/python -m pytest -q \
  tests/unit/test_phase6_continuity.py \
  tests/unit/test_phase6_captions.py \
  tests/unit/test_phase6_schema.py \
  tests/unit/test_phase6_preservation.py \
  tests/unit/test_phase6_bilingual.py \
  tests/unit/test_phase4_arabic.py \
  tests/unit/test_phase5_english.py \
  tests/unit/test_captions.py \
  -p no:cacheprovider

# Optional in-memory renderability audit (no video output)
PYTHONPATH=src .venv/bin/python -m pytest -q \
  tests/unit/test_phase6_renderability.py -p no:cacheprovider
```

---

## 7. Question 6 — Preservation verification (V5, V6, Arabic Phase 4, English Phase 5)

### 7.1 Current hashes

| Artifact | Current SHA-256 | Baseline / status |
|---|---|---|
| V5 English `final.mp4` | `ca5c8078b0459e58cb31648f5fb3050e0977479143242486fad25f0f3d0662b0` | Matches Phase 1 baseline |
| V5 Arabic `final.mp4` | `ed987bffcdf014100a21cebfd20e8b61bd19b4fec541d5503c6867c9402085d3` | Matches Phase 1 baseline |
| V6 `audio_verified_manifest.json` | `8342a2992049483d9c9229ee1bb3e147603ba653ce4495bd2969198068f1a6f0` | Matches Phase 1/2/4/5 baseline |
| V6 `audio_integrity.json` | `e23daf019eed5aa4274f56f83c0dca3bf19d28dc7344a24bb41a68f42fa6e724` | Matches Phase 2 baseline |
| V6 English master | `6a8d0a69e666e7788bd06525ec3e1a92ef58c2c3e30462c971a4db8fabaa27ff` | Matches Phase 1/2/4/5 baseline |
| V6 Arabic master | `8cd9907c77f26bbe02f920bba024839d65d788073648eea11962b7f632f8035f` | Matches Phase 1/2/4 baseline |
| V6 normalized EN map | `f69ca3e879f8002e2c26fd8d71efe92fda69c7ddbacd04f82096481aa6f456f6` | Matches Phase 2/4/5 baseline |
| V6 normalized AR map | `804779259eb0140bcfb820407bdd0fb322e7597b14bb71a558fcaa5629388271` | Matches Phase 2/4 baseline |
| Arabic Phase 4 manifest | `d13a27d08e381040c8e0504db6d3c603494261b4c5b29dc077865b58ed1e21d5` | Matches Phase 4 source-trace baseline |
| Arabic Phase 4 master | `0e69fd6df30bcd9197ae6af27dddf102d260d19648f0c51097aa8a05390d2c54` | Matches Phase 4 source-trace baseline |
| English Phase 5 manifest | `b0a284348a10bc36e8f49469a8aabfc9636e117fe42183ab091765cc4b22aa91` | Matches Phase 5 audio-addendum baseline |
| English Phase 5 master | `af52614bae2be0dc2e8f85d94663af99cd0dc7e8b94046588a80d63ebdf9c84f` | Matches Phase 5 audio-addendum baseline |
| Phase 4 visual spec | `VOLATILE — re-hash at gate` | Rebuilt during inspection; no independent baseline |
| Phase 4 scene spec | `VOLATILE — re-hash at gate` | Rebuilt during inspection |
| Phase 4 timeline | `VOLATILE — re-hash at gate` | Regenerated with the visual spec |
| Phase 5 visual spec | `VOLATILE — re-hash at gate` | Rebuilt during inspection; earlier addendum hash `714f...` is not current |
| Phase 5 scene spec | `VOLATILE — re-hash at gate` | Rebuilt during inspection; earlier addendum hash `6430...` is not current |
| Phase 5 timeline | `VOLATILE — re-hash at gate` | Regenerated with the visual spec |
| Phase 6 bundle JSON | `VOLATILE — re-hash at gate` | Generated at 09:03, before the 09:09–09:12 visual rebuilds; its QA is stale |

### 7.2 What is preserved

- With its default `--output`, `build_phase6_bilingual_bundle.py` writes only under `phase6/bundle`; it does not modify V5, V6 audio, Phase 2, Phase 3, Phase 4, or Phase 5. The CLI accepts an arbitrary `--output`, so a forbidden-path guard is still required.
- No `*.mp4` exists under `phase4/arabic`, `phase5/english`, or `phase6/bundle`.
- V5 and V6 hashes match the Phase 1/2 baselines exactly.
- Phase 4 manifest/master and Phase 5 manifest/master match the Phase 4/5 report baselines.
- The current bundle `BASELINE_HASHES` checks V6 manifest, both V6 masters, and the V5 report; those pass.

### 7.3 Preservation gaps

1. `BASELINE_HASHES` does **not** include:
   - V6 `audio_integrity.json`;
   - both normalized sentence maps;
   - V5 `final.mp4` hashes;
   - Phase 4/5 manifest/master/visual/scene/timeline hashes.
   A Phase 6 build could overwrite one of those and still report `validation.errors == []`.
2. `build_phase6_bilingual_bundle.py` accepts arbitrary `--output` and has no forbidden-path guard. Defaults are safe, but an explicit `--output artifacts/production_final_v6/phase5/english` would write over Phase 5 artifacts.
3. Phase 5 visual/scene hashes differ from the visual-addendum snapshot. This is Phase 5-internal version drift, not a Phase 6 overwrite, but it means the visual report hash must be re-pinned before rendering. The bundle cannot claim a match to the addendum's `714f...`/`6430...` hashes.
4. The Phase 4/5 source files are untracked and were edited concurrently during the earlier traces. Freeze and hash them before any Phase 6 gate is trusted.

Recommended preservation test:

```python
BASELINE = {
    "artifacts/production_final_v5/english/final.mp4": "ca5c...",
    "artifacts/production_final_v5/arabic/final.mp4": "ed98...",
    "artifacts/production_final_v6/audio/audio_verified_manifest.json": "8342...",
    "artifacts/production_final_v6/audio/audio_integrity.json": "e23d...",
    "artifacts/production_final_v6/audio/english_verified_narration.wav": "6a8d...",
    "artifacts/production_final_v6/audio/arabic_verified_narration.wav": "8cd9...",
    "artifacts/production_final_v6/audio/verified_sentence_map_normalized_en.json": "f69c...",
    "artifacts/production_final_v6/audio/verified_sentence_map_normalized_ar-EG.json": "8047...",
    "artifacts/production_final_v6/phase4/arabic/arabic_phase4_manifest.json": "d13a...",
    "artifacts/production_final_v6/phase4/arabic/arabic_phase4_master.wav": "0e69...",
    "artifacts/production_final_v6/phase5/english/english_phase5_manifest.json": "b0a2...",
    "artifacts/production_final_v6/phase5/english/english_phase5_master.wav": "af52...",
}
```

Add visual/scene/timeline hashes as separate `current_revision` fields, not as immutable baselines, because the visual builders are still under repair.

---

## 8. Risks and limitations

| Risk | Evidence | Mitigation |
|---|---|---|
| Live/untracked source drift | `build_english_phase5_visual.py` and `build_arabic_phase4_visual.py` are untracked; `_headline` changed from 88 to complete text; visual/scene hashes differ between snapshots | Freeze source and artifact hashes before any Phase 6 gate. Report the pinned hash in every review. |
| `validation.errors == []` mistaken for acceptance | Current bundle returns no errors while captions drift; text-fit audit has been volatile (Arabic fail at 09:11, both pass at 09:12) | Split content/render/delivery; make renderability and caption checks blocking. |
| Over-merging plans in the bundle | `shared.beat_ids` is a canonical vector used by `validate_bundle` | Keep plans language-owned; use beat IDs only for comparison, not for loading. |
| Caption fix breaks legacy V5 | `build_caption_cues` is shared with V4/V5 subtitle builders | Add an absolute mode or a new function; keep the legacy cumulative mode for V4/V5 only. |
| Arabic line-break heuristics are fragile | 12 current suspicious splits; proclitic/article rules are language-specific | Build a token-aware wrapper with a small Arabic stopword/proclitic list and golden fixtures. |
| Text-fit fixes change layout/QA | Text-fit status changed during inspection (Arabic failed at 09:11, both passed at 09:12); fixing regions changes action geometry | Re-run professional/pacing/diversity/semantic + `audit_scene_text`; do not relax gates to hide failures. |
| Classification/linear re-authoring changes action IDs | English task-card leakage and chart-first regression need new compositions | Keep action IDs stable where possible; update semantic expectations and regression tests. |
| Opening/closing event addition changes QA counts | Current 14 events exclude frame/closing; adding 2 events changes pacing/professional semantics | Add registry expectations deliberately; test 16-event policy or document 14-event policy. |
| Runtime/level fixes alter master hashes | English trim/limiter changes duration/RMS | Treat as a new revision; re-run hashes and update baseline intentionally, not silently. |
| Arabic pronunciation/register not testable by ASR | Phase 2/4 listening items remain | Keep listening sign-off as a separate human gate; do not mark it pass from text. |
| New-audio dependencies renumbered | AR/EN IDs differ from Phase 3 mapping | Store `phase3_id` in each dependency; never treat a dependency as a recorded plan row. |

---

## 9. Final verdict

- **Minimal shared schema:** the right design is a per-language catalog plus a shared contract/workflow; the current `languages` map is a good base, but `shared.beat_ids`, missing hashes, missing caption/clock fields, and the single `readiness` string must be corrected.
- **Continuity checks:** sentence boundaries, beat joins, section handoffs, callbacks, closing, headline expiry, transition uniqueness, and unspoken-visual checks are all enforceable from current manifests/specs. Current status: structural PASS; **caption clock/wrapping, English closing callback, English runtime/level, and unspoken visuals FAIL**; renderability is unverified and volatile.
- **Arabic:** classification opener and training update/repeat pass; deployment `Traffic` passes; mixed labels and caption line breaks remain real issues.
- **Source vs render:** linear table and English classification geometry are real visual-source defects; the Arabic classification geometry is currently anchored (historical P0); whole-frame fade and pixel/text-fit verification are render-phase blockers; level/runtime are master/plan delivery defects.
- **Preservation:** V5/V6 and Phase 4/5 manifest/master hashes are unchanged; the 09:03 bundle's baseline hash set is incomplete and its Markdown section table is wrong. Fix both before treating the Phase 6 bundle as an integration gate.

**Current Phase 6 status:** content **conditional pass**, render **blocked**, delivery **blocked**. Do not render a final V6 video from these artifacts until the text-fit gate is re-run on a pinned revision, caption clock/wrapping is fixed, the English classification/linear visuals are re-authored, and English level/runtime is resolved or explicitly accepted.

---

## Appendix A — Primary source anchors

| Area | File / function |
|---|---|
| Bundle loader/validator | `/mnt/data/AI-Video-Generation/src/ai_video_generator/video/bilingual_continuity.py` — `LANGUAGE_CONFIGS`, `LanguageCut`, `BilingualBundle`, `load_cut`, `validate_cut`, `validate_bundle`, `bundle_blockers`, `build_bundle_manifest` |
| Bundle CLI/report | `/mnt/data/AI-Video-Generation/scripts/build_phase6_bilingual_bundle.py` — `main`, Markdown section table |
| Phase 6 tests | `/mnt/data/AI-Video-Generation/tests/unit/test_phase6_bilingual.py` |
| Arabic plan | `/mnt/data/AI-Video-Generation/scripts/production_readiness_v6_arabic_plan.py` — `ARABIC_BEATS`, `NEW_AUDIO_DEPENDENCIES` |
| English plan | `/mnt/data/AI-Video-Generation/scripts/production_readiness_v6_english_plan.py` — `ENGLISH_BEATS`, `NEW_AUDIO_DEPENDENCIES` |
| Arabic narrative types | `/mnt/data/AI-Video-Generation/src/ai_video_generator/video/arabic_narrative.py` |
| English narrative types | `/mnt/data/AI-Video-Generation/src/ai_video_generator/video/english_narrative.py` |
| Arabic audio builder | `/mnt/data/AI-Video-Generation/scripts/build_arabic_phase4_audio.py` — run spans, `_sentence_window`, manifest |
| English audio builder | `/mnt/data/AI-Video-Generation/scripts/build_english_phase5_audio.py` — run spans, `_sentence_window`, manifest |
| Arabic visual builder | `/mnt/data/AI-Video-Generation/scripts/build_arabic_phase4_visual.py` — `_schedule_composition_actions`, `build_visual` |
| English visual builder | `/mnt/data/AI-Video-Generation/scripts/build_english_phase5_visual.py` — `_schedule_composition_actions`, `build_visual`, `event_concept_id` |
| Captions | `/mnt/data/AI-Video-Generation/src/ai_video_generator/video/captions.py` — `_split_text`, `_wrap`, `build_caption_cues` |
| Renderer timing/fade | `/mnt/data/AI-Video-Generation/src/ai_video_generator/integrations/deterministic_whiteboard_provider.py` — `frame_progress`, `story_fade_amount`, `audit_scene_text`, `_apply_story_fade`, `_draw_actions` |
| Shared compositions | `/mnt/data/AI-Video-Generation/src/ai_video_generator/integrations/visual_storytelling.py` — `_pro_regression`, `_pro_classification_english`, `_pro_classification_arabic`, `_professional_composition` |
| Professional gate | `/mnt/data/AI-Video-Generation/src/ai_video_generator/video/professional_quality.py` — `evaluate_professional_scene` |
| Pacing gate | `/mnt/data/AI-Video-Generation/src/ai_video_generator/video/visual_pacing.py` — `evaluate_visual_pacing` |
| Semantic gate | `/mnt/data/AI-Video-Generation/src/ai_video_generator/video/semantic_visual_audit.py` — `evaluate_semantic_visuals` |

## Appendix B — Current evidence snapshot

- Arabic manifest: 95 sentences, 16 beats, 33 runs, 445.609 s, 0 cut warnings, 36 reviewed rows, 92/95 ASR strong.
- English manifest: 89 sentences, 16 beats, 40 runs, 495.675 s, 0 cut warnings, 2 reviewed rows, 89/89 ASR strong.
- Arabic visual: 769 actions, 14 StoryEvents, 6 handoffs; current classification geometry anchored.
- English visual: 799 actions, 14 StoryEvents, 6 handoffs; current linear regression chart-first; task-card leakage remains.
- Current `audit_scene_text()`: at 09:12 EET both languages returned 73 sampled records with 0 fit failures; at 09:11 Arabic failed on `Training · Validation · Test` (48 px > 22 px). Both are in-memory, not video evidence.
- Caption drift: 37.743 s Arabic / 43.025 s English.
- English master: −22.18 dBFS, 495.675 s, peak 0.841; Arabic master: −20.0 dBFS, 445.609 s, peak 0.838.

*End of report.*
