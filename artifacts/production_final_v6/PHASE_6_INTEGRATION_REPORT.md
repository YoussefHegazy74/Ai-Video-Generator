# Phase 6 — Bilingual Lesson Continuity Integration

**Date:** 2026-11-27  
**Repository:** `/mnt/data/AI-Video-Generation`  
**Branch:** `integration/full-team-integration`  
**HEAD:** `b99c4812ff0145d60cefba0456914246194715d7`  
**Status:** Integration layer complete at source/spec/test level. No TTS, no paid API, no V5/V6 media edit, and no final V6 render.

**Primary deliverable:** this report.  
**Integration entry point:** `scripts/build_phase6_bilingual_bundle.py`  
**Bundle contract:** `src/ai_video_generator/video/bilingual_continuity.py`  
**Bundle artifact:** `artifacts/production_final_v6/phase6/bundle/bilingual_bundle.json`  
**Captions:** `scripts/build_phase6_captions.py` → `artifacts/production_final_v6/phase6/captions/`

---

## 1. Executive summary

Phase 6 integrates the Arabic Phase 4 and English Phase 5 paths into one **bilingual production bundle** without merging their plans or regenerating narration.

| Measure | English | Arabic (Egyptian) |
|---|---:|---:|
| Sentences | 89 | 95 |
| Beats | 16 | 16 |
| Source runs | 40 | 33 |
| Runtime | 495.675 s (8:15.7) | 445.235 s (7:25.2) |
| Retained rows | 41 | 42 |
| Added existing-source rows | 48 | 53 |
| Current rows dropped | 1 (camera) | 0 |
| New TTS | none | none |
| ASR-strong / total | 89/89 | 92/95; 3 review rows |
| Cut warnings | 0 | 0 |
| Master RMS | −22.18 dBFS | −20.00 dBFS |
| Peak | −1.50 dBFS | −1.50 dBFS |
| Longest exact-zero | 0.229 s | 0.0018 s |
| Visual actions / events | 799 / 14 | 770 / 14 |
| Renderer text audit | 240 records, 190 per-action checks, 0 failures | 232 records, 181 per-action checks, 0 failures |
| Captions | 121 cues, last end 495.375 s, 0.3 s tail | 130 cues, last end 444.835 s, 0.4 s tail |
| Visual QA | 4/4 gates pass, 0 warnings/errors | 4/4 gates pass, 0 warnings/errors |

**What Phase 6 actually changed**

1. **One bundle, two language-specific plans.** The English and Arabic plans remain separate; a shared `BilingualBundle` loads both and validates the common contract.
2. **Sentence/beat contract.** Every sentence starts and ends inside its beat; no sentence crosses a concept boundary; beat order and the 3–4–3–3–1 section shape are identical.
3. **Six named section handoffs.** Both languages use the same ordered pairs: frame→data, data→model, model→train, train→evaluate, evaluate→deploy, deploy→closing. Each handoff now ends **before the first spoken sentence** of the new section, and the bottom rail yields to the handoff chip and returns with the new station marked.
4. **Full-sentence headline contract.** Every one of the 89 English and 95 Arabic sentence headlines is the verbatim spoken sentence, with one headline per sentence, matched start/end to that sentence's absolute master window. The old 15 Arabic / 28 English ellipsis headlines are gone.
5. **Explicit text expiry.** Sentence headlines, handoffs, and case-detail chips carry `expires=True`. Legacy composition text still uses `end_fraction` as a reveal end and remains visible for readback. The renderer no longer stacks every past headline in the same region.
6. **Renderer fit contract.** Two renderer defects were fixed: explicit title/kicker regions above the body start no longer collapse to a 20 px slot, and expired text no longer competes for the live sentence's slot. The bundle now runs the renderer's premium text audit at 960×540 and 1920×1080, a sentence-midpoint pass, and an isolated per-action pass; both languages have **0 failures**.
7. **Arabic audio recut.** The first sentence of a segment no longer uses `floor = 0.0`, which had duplicated the opening's `التقييم` tail at the dataset boundary. The join guard measures acoustic silence, not digital zero, and inserts source room tone only for genuine short gaps. The duplicate fragment is gone; all 17 Arabic acoustic run joins are 0.52–0.86 s.
8. **Caption contract.** Captions are built from absolute `master_start_seconds` / `master_end_seconds`, not cumulative sentence durations. English and Arabic captions both validate: ≤2 lines, ≤47/38 characters per line, last cue 0.3/0.4 s before the master tail.
9. **Case-library contract.** Both languages carry the shared six cases (house, customers, model, split, spam, service); English additionally distinguishes house/spam.
10. **Baseline and no-render guards.** The bundle verifies the V6 audio manifest, V6 verified narrations, V5 report, and the actual Phase 4/5 masters; it fails if a final `.mp4` appears in Phase 4/5/6.

**Readiness:** **conditional pass at the integration/spec/test level; not render-ready.** The common workflow is coherent, renderable at the plan level, and tested. Remaining blockers are the English linear-regression table re-author, whole-frame fade/carry/skeleton, English level/runtime, the documented new-audio dependencies, and frame-level acceptance without a render.

---

## 2. Architecture

### 2.1 Language-specific plans, shared integration

```
Arabic Phase 4                          English Phase 5
  plan / audio / manifest                 plan / audio / manifest
  visual / scene / timeline               visual / scene / timeline
            \                              /
             \                            /
       BilingualBundle + continuity contract
       (load, validate, hash guard, text audit, QA)
                      |
          phase6/bundle/bilingual_bundle.json
          phase6/bundle/bilingual_bundle.md
          phase6/captions/{english,arabic}.{srt,vtt}
```

The plans are deliberately not merged. Each language keeps its own source spans, sentence counts, visual composition, and runtime. The bundle is a read-only integration layer.

### 2.2 New source files

| File | Purpose |
|---|---|
| `src/ai_video_generator/video/bilingual_continuity.py` | `LanguageCut`, `BilingualBundle`, language registry, loader, sentence/beat/headline/handoff/caption validation, renderer text audit, baseline hash guard, QA contract. |
| `scripts/build_phase6_bilingual_bundle.py` | Entry point: loads both languages, runs visual QA and the renderer text audit, writes the bundle JSON/Markdown, exits non-zero on contract errors. |
| `scripts/build_phase6_captions.py` | Builds SRT/VTT from absolute manifest times for both languages. |
| `src/ai_video_generator/video/captions.py` | Absolute-time cue allocation, two-line wrapping, validation. |
| `tests/unit/test_phase6_bilingual.py` | 19 integration tests covering load, shared beats/sections, sentence boundaries, headline equality/timing, handoffs, renderer text fit, captions, residuals, QA, hashes, Arabic boundary regressions, and no-render. |
| `tests/unit/test_premium_visual_upgrade.py` | Added renderer regressions for expired-headline culling and explicit title regions above the body. |

### 2.3 Bundle contract

The bundle validates:

- same 16 beat IDs and section order in both languages;
- section counts 3–4–3–3–1, frame + closing;
- sentence text/source order matches each plan;
- sentence `master_start/end` inside the beat, monotonic, non-overlapping;
- beat cursor equals master duration;
- zero cut warnings;
- ASR coverage rows match sentence count, weak rows ≤5;
- 14 concept story events, 16 rails, 16 case cards, 6 handoffs, 224 ticks;
- exactly one verbatim headline per sentence, sentence-aligned and expiring at sentence end;
- `expires=True` on headlines, handoffs, and detail chips;
- the six named handoffs, each ending before the first spoken sentence;
- shared case-library coverage; no unknown case;
- no `beat_cover`, no out-of-canvas action, correct RTL/LTR direction and alignment;
- closing is the final beat;
- renderer premium text audit passes at 960×540, 1920×1080, sentence midpoints, and per action;
- V5/V6 and Phase 4/5 baseline hashes unchanged;
- no final render artifact.

### 2.4 Baseline hashes

| Artifact | SHA-256 |
|---|---|
| V6 `audio_verified_manifest.json` | `8342a2992049483d9c9229ee1bb3e147603ba653ce4495bd2969198068f1a6f0` |
| V6 English verified narration | `6a8d0a69e666e7788bd06525ec3e1a92ef58c2c3e30462c971a4db8fabaa27ff` |
| V6 Arabic verified narration | `8cd9907c77f26bbe02f920bba024839d65d788073648eea11962b7f632f8035f` |
| V5 report | `28073414193f47a0bd6dfce898ace0be3f7f93cf2ac3b0d6b8b7ff13469397eb` |
| Phase 4 Arabic master | `68be31afefe0899c63d815616735cf560e0dfe8b4847cffc9001ff9d5f16263a` |
| Phase 5 English master | `af52614bae2be0dc2e8f85d94663af99cd0dc7e8b94046588a80d63ebdf9c84f` |

---

## 3. Integration changes

### 3.1 Full-sentence headlines and expiry

Before Phase 6, the visual builders truncated dominant headlines at 88 characters with an ellipsis: 15 Arabic and 28 English headlines ended with `…`. The final closing headlines in English were also shortened to prefixes.

The contract is now:

- one headline per sentence;
- exact normalized text equality with the spoken sentence;
- start and end aligned to the sentence window (within 0.01 s);
- expiry at the sentence end;
- explicit `expires=True` so legacy text does not share the same lifetime rule.

Result: **0 ellipsis headlines** and **0 headline/sentence mismatches** in either language.

### 3.2 Renderer text lifetime and region fixes

The premium renderer previously filtered actions only by `start_fraction`, so every past headline remained in the same region and stacked into the live sentence's slot. A second legacy behavior treated every `end_fraction` as a display end, which would hide composition labels that are meant to persist after their reveal.

The fix is explicit:

- new sentence-scoped actions set `expires=True`;
- legacy actions keep their reveal-end behavior;
- explicit regions above `start_y` use their authored coordinates instead of being clamped into the body;
- the bundle audits both the renderer's sampled story-event pass and every text action in isolation.

### 3.3 Arabic classification geometry

The Arabic classification beat has six sentences: same-dataset bridge → definition → regression contrast → noise → boundary → boundary shapes. The builder re-anchors:

| Geometry | Anchored sentence |
|---|---|
| axes, regression line, points a0–a5 | regression contrast |
| noise point, new-house point | noise sentence |
| boundary line | boundary sentence |
| shape cards | boundary-shapes sentence |

The definition sentence also gets a spoken-term chip, `Classification = فئة`. The unlabeled composition no longer appears during the bridge.

### 3.4 Arabic audio recut

Two source-level defects were repaired without new speech:

- **Duplicate tail removed.** The first sentence of a segment had no `sentence_index - 1`, so its floor fell back to `0.0` and the lead search reached into the previous spoken sentence. The dataset beat duplicated the opening's `التقييم` tail for 0.38 s. The floor now uses the preceding aligned row end (or a bounded 0.60 s window when none exists). The dataset lead is now 0.21 s of room tone at RMS 0.0012 / peak 0.006 — no speech.
- **Join guard now measures acoustic silence.** The first pass counted exact-zero samples, but Arabic source edges are room tone, so it inserted 0.300 s at all 17 joins and inverted the run/beat hierarchy. The guard now measures 20 ms frame RMS below −40 dBFS and inserts verified source room tone only when the acoustic gap is genuinely under 0.15 s. On this cut no insertion was needed: all 17 acoustic run joins are 0.52–0.86 s, median 0.74 s, and the run/beat hierarchy passes.

The Arabic master changed from 445.609 s to **445.235 s**. No sentence text, voice, or source approval changed.

### 3.5 Captions

Both manifests carry absolute sentence times. `build_phase6_captions.py` uses those values directly; cumulative allocation would end the English track 43.025 s early and the Arabic track 37.743 s early.

| Track | Cues | Max lines | Max chars | Last end | Tail |
|---|---:|---:|---:|---:|---:|
| English | 121 | 2 | 47 | 495.375 s | 0.3 s |
| Arabic | 130 | 2 | 38 | 444.835 s | 0.4 s |

Both tracks pass `validate_cues`: no overlap, no cue after the master, no empty cue, no more than two lines, no line over 48 characters. The Arabic cue-boundary audit found no cue ending in the `الـ` prefix; a few line wraps inside a cue remain for final typeset inspection.

### 3.6 Shared QA and guards

`build_phase6_bilingual_bundle.py` runs, for each language:

- `evaluate_professional_scenes`;
- `evaluate_visual_pacing`;
- `evaluate_visual_diversity`;
- `evaluate_semantic_visuals`;
- `audit_text_fit` (renderer audit + per-action fit).

It writes the combined result and refuses to report success if the core contract or text audit fails. It does not render, synthesize, or download models.

---

## 4. English continuity evidence

| Check | Result |
|---|---|
| Master | 495.675 s, 24 kHz mono |
| Sentences / beats / runs | 89 / 16 / 40 |
| ASR | 89/89 strong; 2 review rows |
| Cut warnings | 0 |
| Exact-zero | longest 0.229 s; no hold-sized zeros |
| Natural pauses | 49; median 0.625 s |
| Beat joins / run joins | 15 at min 0.480 s / 24 at min 0.535 s; medians 0.725 / 1.025 s |
| Visual actions / events | 799 / 14 |
| Headlines / ticks / handoffs | 89 / 224 / 6 |
| Renderer text audit | 240 records at both canvases / 129 midpoints / 190 per-action checks / 0 failures |
| Visual QA | professional, pacing, diversity, semantic all pass, 0 warnings/errors |
| Captions | 121 cues; last end 495.375 s; 0.3 s tail |

**English before/after examples**

| Boundary | Before V6 | Phase 5/6 |
|---|---|---|
| Opening | started at `Each example is a sample...` | examples → model → “does not memorize one house” |
| Dataset→Collection | label → imperatives | label → workflow frame → target → collect → inspect → split → validation |
| Regression→Classification | definition/price band; boundary visual only | definition → same dataset → price band → spoken boundary |
| Training | random weights → batch → backprop | training definition → loop frame → loss → random → batch/forward/loss → backprop → update → repeat |
| Overfitting | overfit → underfit → capacity, no generalization | overfit → underfit → many/few parameters → capacity → generalization → central goal |
| Leakage | before split/model | evaluation contract → test set → reuse → definition → examples → pipeline → consequence |
| Precision | formula first | matrix → 100 emails → 20 predicted → 15/5 → 10 missed → definitions → formulas → insight |
| Deployment | concerns → camera drift | definition → concerns → logging → transaction drift → decay → retraining/shadow → rollback |
| Closing | ends on drift | larger-model caution → system that detects change and responds safely |

---

## 5. Arabic continuity evidence

| Check | Result |
|---|---|
| Master | 445.235 s, 24 kHz mono |
| Sentences / beats / runs | 95 / 16 / 33 |
| ASR | 92/95 strong at the bundle threshold; 3 code-switch/number review rows |
| Reviewed alignment rows | 36 (confidence review, not missing content) |
| Cut warnings | 0 |
| Exact-zero | longest 0.0018 s |
| Natural pauses | 62; median 0.565 s |
| Beat joins / run joins | 15 at min 0.340 s / 17 acoustic at 0.52–0.86 s; run median 0.74 s |
| Dataset boundary | 0.21 s room tone; RMS 0.0012; no duplicated speech |
| Visual actions / events | 770 / 14 |
| Headlines / ticks / handoffs | 95 / 224 / 6 |
| Renderer text audit | 232 records at both canvases / 123 midpoints / 181 per-action checks / 0 failures |
| Visual QA | professional, pacing, diversity, semantic all pass, 0 warnings/errors |
| Captions | 130 cues; last end 444.835 s; 0.4 s tail |

**Arabic before/after examples**

| Boundary | Before V6 | Phase 4/6 |
|---|---|---|
| Opening | starts mid-dataset | welcome → generalization hook → roadmap → model → training |
| Dataset | duplicated opening tail at the boundary | clean room-tone lead; first sentence starts after it |
| Data collection | three imperatives | workflow → target → collect → inspect → split → three roles |
| Regression | starts at split | definition → house → row → features → label → split → fit → MAE |
| Classification | regression-line callback | same-dataset bridge → definition + chip → regression contrast → noise → boundary → shapes |
| Training | random weights → batch → backprop | loss → mini-batch → loop → random → batch/forward/loss → backprop → update → repeat |
| Leakage | before split/model | evaluation contract → test set → reuse → definition → examples → pipeline → consequence |
| Metrics | formulas first | matrix setup → 100-email setup → formulas → accuracy insight |
| Deployment | concerns → camera drift | definition → concerns → logging → transaction drift → decay → retraining/rollback |
| Closing | ends on drift | recap → generalization → quality/bias/monitoring → thanks |

**Arabic-specific review**

- Classification opener: same-dataset bridge first; geometry is sentence-anchored; a spoken-term definition chip covers the definition window.
- Training update/repeat: narration and visual labels both present; review found the training nodes correctly ordered.
- Deployment Traffic: spoken and present in the visual chip.
- Concept headlines: full sentence, no ellipsis, RTL/right-aligned.
- Preprocessing: the unspoken numeric imputation example (`6`) was replaced by a generic `✓` marker.
- Mixed labels/captions: technical English terms remain intentional; direction/alignment is enforced; captions are built with punctuation-aware splits and line-validated; final typeset inspection remains a frame check.
- Known new-audio dependencies: precision/recall/calibration/threshold, calibration→deployment, and the clustering bridge remain visual-first.

---

## 6. Before/after transition examples

| Boundary | English carrier | Arabic carrier | Visual continuation | Class |
|---|---|---|---|---|
| Opening→Dataset | hook → dataset definition | hook/roadmap → dataset definition | frame card → house table; handoff ends before speech | Existing |
| Dataset→Collection | label → workflow | label → workflow | label column → decision chips | Existing |
| Collection→Quality | split/validation → quality | split/roles → preprocessing | split chip → quality/bias table | Existing |
| Quality→Regression | “Clear scope…” → regression definition | inspect/document → regression definition | DATA ✓ → MODEL handoff | Existing |
| Regression→Classification | MAE → classification definition | label → same-dataset bridge | price table → price band | Existing |
| Classification→Clustering | boundary → unsupervised | boundary → unsupervised | label strike → groups | Existing |
| Clustering→Neural | analyst → network | analyst → network | Customers → Model case switch | Existing + visual |
| Neural→Training | cycle → training definition | optimizer → training loss | network → loop | Existing |
| Training→Gradient | repeat → loss recap | repeat → loss recap | loss node → curve | Existing |
| Gradient→Overfitting | too-small → overfit | too-small → curve/overfit | loss curve → validation curve | Existing |
| Overfitting→Leakage | evaluation contract → test set | evaluation contract → test set | TRAIN ✓ → EVALUATE | Existing |
| Leakage→Precision | consequence → matrix | consequence → matrix | split → matrix | Existing |
| Precision→Calibration | accuracy → calibration | accuracy → calibration | matrix → reliability | Existing |
| Calibration→Deployment | why → deployment definition | why → deployment | EVALUATE ✓ → DEPLOY | Existing |
| Deployment→Closing | rollback → larger-model caution → goal | retraining → recap/generalization/thanks | Service → workflow recap | Existing + visual |

No repeated generic transition template is used. The six section handoffs are unique, and each language has language-specific teacherly carriers. The handoff chip and the rail share the bottom band: the rail yields to the handoff, then returns with the new station marked.

---

## 7. Known residuals and fixes

| Residual | Status | Evidence |
|---|---|---|
| Arabic duplicate opening tail at dataset | **Fixed** | Dataset lead is 0.21 s room tone, RMS 0.0012; no speech sample match. |
| Arabic short run joins | **Fixed** | 17 acoustic joins, 0.52–0.86 s; no join below 0.15 s. |
| Renderer text-fit failures / stacked expired headlines | **Fixed** | 0 failures in 240/232 scene records and 190/181 per-action checks. |
| Headline truncation / stale headline | **Fixed** | Full-sentence equality and sentence-end expiry enforced for 89/95 headlines. |
| Handoffs overlapping the first sentence | **Fixed** | All handoffs end at or before the first sentence start. |
| Captions absent / cumulative drift | **Fixed** | Absolute-time SRT/VTT built; 121/130 cues; 0.3/0.4 s tail. |
| Arabic classification opener | **Fixed** | Same-dataset bridge first; geometry and definition chip sentence-anchored. |
| Training loop update/repeat not explained | **Fixed** | Both lessons narrate update and repeat; visuals label them. |
| Deployment traffic representation | **Fixed** | Both narrations and visual chips include Traffic. |
| Arabic preprocessing unspoken numeric example | **Fixed** | `6` replaced by a generic `✓`; no unspoken value. |
| English linear table | **Open (render blocker)** | Panel remains chart-first; detail chips carry table/features/label; table-first re-author required. |
| Arabic linear table | **Open (P1)** | Arabic regression panel is also chart-first and the table state leads its sentence. |
| Whole-frame fade/carry/skeleton | **Open (render blocker)** | Renderer still blends the whole frame; rail/case/headline should persist. |
| English level | **Open** | −22.18 dBFS vs −20.0 target; 2.18 dB below Arabic. |
| English run/beat join hierarchy | **Open (P1)** | Run median 1.025 s is longer than beat median 0.725 s. |
| Arabic overfitting→leakage jump | **Open (P1 audio-only)** | 0.340 s section jump; the 1.4 s visual section card is the mitigation. |
| English runtime | **Open/policy** | 8:15.7 vs earlier 8:00 cap; content-complete, 15.7 s over. |
| English classification price/task leakage | **Open (P1)** | Price-band geometry still sits beside the spam boundary sentence. |
| Arabic classification case-card mismatch | **Open (P1)** | The classification example is spam, while the active case card still reads the house table. |
| Arabic classification s1 / geometry lead | **Open (P1)** | The definition is chipped, but s1 remains panel-blank and the boundary/shape geometry begins about 2.25 s early. |
| Arabic precision/deployment old objects | **Open (P1)** | Some composition labels still lead their spoken sentence; the sentence headline remains authoritative. |
| English precision/deployment staging | **Open (P1)** | The precision matrix and deployment chips lead their spoken sentences; the sentence headline remains authoritative. |
| English collection/gradient/calibration seams | **Open (P1)** | Collection→quality backtrack, gradient exit, and calibration→deployment transition still need tightening. |
| English closing panel recap | **Open (P1)** | The first closing chip now states the larger-model thesis, but the panel composition still reads as a workflow recap. |
| Spoken threshold / clustering / closing return | **Open** | English EN-N2/N3 and closing callback; Arabic precision/recall/calibration/threshold, clustering, and deployment bridges. |
| Frame acceptance | **Not done** | No V6 render; pixel-level bidi and frame-level checks remain; text-fit is validated. |

---

## 8. Tests and validation

### 8.1 Bundle validation

- `scripts/build_phase6_bilingual_bundle.py`: **0 contract errors**, 9 documented blockers.
- `bilingual_bundle.json`: `readiness: conditional_pass`, both languages, same 16 beats, 3–4–3–3–1 sections.
- Renderer text audit: **pass** for both languages at 960×540 and 1920×1080, plus midpoint and per-action checks.
- Captions: **PASS** for both languages.
- Baseline hashes unchanged for V6 manifest, V6 verified narrations, V5 report, and Phase 4/5 masters.
- No `.mp4` in Phase 4/5/6 bundle directories.

### 8.2 Visual QA

| Language | Professional | Pacing | Diversity | Semantic |
|---|---|---|---|---|
| English | pass, 0 warnings | pass, 0 errors | pass, 0 errors | pass, 0 errors |
| Arabic | pass, 0 warnings | pass, 0 errors | pass, 0 errors | pass, 0 errors |

### 8.3 Tests

- `tests/unit/test_phase6_bilingual.py`: **19 passed**.
- `tests/unit/test_phase4_arabic.py`: **9 passed**.
- `tests/unit/test_phase5_english.py`: **9 passed**.
- Full unit suite: **1032 passed**, 2 unrelated pypdf deprecation warnings.
- No TTS, paid API, model download, render, or V5/V6 media edit.

---

## 9. Reviewer results

### 9.1 Phase 6 parallel reviews

The integration plan, source architecture, bilingual audio, bilingual visual, lesson-flow, and independent integration reviews were run in parallel. Their detailed reports are in `phase6/reviews/`.

Key findings and dispositions:

| Finding | Disposition |
|---|---|
| Visual spec not renderable; 317/358 text-fit events | **Fixed.** Renderer lifetime/region bugs fixed; 0 failures in the event-end, midpoint, and per-action audits. |
| English sentence-midpoint failures (10) | **Fixed.** Detail/headline bands expanded, long chips shortened, headline starts made exact; 0 midpoint failures at 960/1080. |
| No captions; cumulative drift | **Fixed.** Absolute-time SRT/VTT built and validated. |
| Arabic duplicated opening tail | **Fixed.** First-segment floor and acoustic join guard; dataset lead is clean. |
| Handoffs overlap first sentence | **Fixed.** Handoffs end at/before the first sentence; rail handover added. |
| English linear table chart-first | **Open.** Render blocker; needs table-first re-author. |
| Whole-frame fade/carry/skeleton | **Open.** Render blocker; needs panel-only transition. |
| English level/runtime | **Open.** −22.18 dBFS, 8:15.7. |
| Spoken definition gaps | **Open.** New-audio dependencies documented; visual fallbacks remain. |
| Text-fit volatility / stale bundle | **Addressed.** Bundle rebuilt with master/spec hashes, text audit, captions, and 19 tests. |

The final Arabic master is **445.235 s**, not the 450.335 s snapshot in the audio recheck. The recheck's B5 finding came from the first, exact-zero join gate; the acoustic gate removed the unnecessary inserts and restored a run median of 0.74 s against a beat median of 0.84 s. The duplicate fix and 0.21 s room-tone pre-roll are unchanged. The ASR coverage count (92/95) is content-level from the approved-source pass; ASR was not re-run after the boundary-only recut, and sentence text/order did not change. Caption cues are now 121 English / 130 Arabic after punctuation-aware splitting; timing and tails are unchanged (495.375/444.835 s).

The lead integration verdict is unchanged in kind: the shared bundle is the right boundary, it improves continuity without merging plans, and it makes the remaining blockers explicit. The workflow is **not** render-ready.

---

## 10. Readiness recommendation

**Conditional pass at the integration/spec/test level. Not ready for final render.**

Ready:

- both language plans and approved-source audio;
- sentence/beat boundaries and shared section shape;
- six named section handoffs that end before the new speech;
- full-sentence, sentence-expiring headlines with renderer fit proof;
- Arabic duplicate/join repair and bilingual captions;
- case-library callbacks, traffic/training residuals, and preprocessing cleanup;
- bilingual bundle validation, baseline hash guard, and regression tests.

Not ready:

1. **English linear-regression table re-author.** The panel must show table → split → line → MAE, not a chart from the start.
2. **Whole-frame fade/carry/skeleton.** The renderer must keep rail/case/headline at full opacity and use a panel-only transition.
3. **English level and runtime.** −22.18 dBFS vs −20.0 ±0.5 target; 8:15.7 vs 8:00 cap.
4. **Spoken dependencies.** English EN-N2/N3 and closing return; Arabic precision/recall/calibration/threshold, clustering, and deployment bridges.
5. **Remaining audio rhythm conditions.** English run joins are longer than beat joins; Arabic overfitting→leakage is 0.340 s with a visual card.
6. **Frame acceptance.** No V6 render exists; pixel-level bidi, clipping, and frame-level checks remain.

Do not render the final V6 package until these are resolved or explicitly accepted. The overall V6 goal remains open.
