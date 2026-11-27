# Phase 5 — English Lesson Narrative and Presentation Improvement

**Date:** 2026-11-27  
**Repository:** `/mnt/data/AI-Video-Generation`  
**Branch:** `integration/full-team-integration`  
**HEAD:** `b99c4812ff0145d60cefba0456914246194715d7`  
**Status:** Source-level implementation complete. No TTS, no paid API, no V5/V6 media edit, and no final video render.

> **Phase 6 update:** English audio is unchanged at 495.675 s. Phase 6 expanded the headline/detail text bands, made headline starts exact, moved section handoffs into the rail band, and built absolute-time captions. Current renderer text-fit, handoff, caption, and blocker evidence is in `PHASE_6_INTEGRATION_REPORT.md`.

**Primary deliverable:** this report.  
**Working artifacts:**
- `scripts/production_readiness_v6_english_plan.py`
- `scripts/build_english_phase5_audio.py`
- `scripts/build_english_phase5_visual.py`
- `src/ai_video_generator/video/english_narrative.py`
- `tests/unit/test_phase5_english.py`
- `artifacts/production_final_v6/phase5/english/`

---

## 1. Executive summary

The revised English lesson is a **connected, visually supported guided explanation** built from approved `af_heart` source audio. It is not a rendered video, and it is not yet frame-accepted.

| Measure | Current V6 English | Revised Phase 5 English |
|---|---:|---:|
| Spoken sentences | 42 | **89** |
| Beats | 14 concepts | **16** (opening + 14 concepts + closing) |
| Runtime | 274.660 s (4:35) | **495.675 s (8:15.7)** |
| New TTS | none | **none** |
| Retained current rows | 42 | **41** |
| Added existing-source rows | 0 | **48** |
| Current rows dropped | 0 | **1** (camera drift, replaced by fraud/transaction drift) |
| New-audio rows in the cut | 0 | **0** |
| Source runs | 14 | **40** |
| Cut warnings | n/a | **0** |
| ASR-strong sentences | 42/42 after Phase 2 | **89/89** |
| Visual QA | stale headline / full resets | **Professional, pacing, diversity, and semantic gates pass with 0 warnings/errors** |

**What changed**

1. **A real frame.** The lesson opens with “Instead of writing every decision rule by hand…” → model definition → “The model does not memorize one house…” hook. The training definition moved out of the opening and into the training loop, after labels and weights have been introduced.
2. **Five sections.** DATA 3 → MODEL 4 → TRAIN 3 → EVALUATE 3 → DEPLOY 1, plus opening and closing.
3. **Leakage moved to Evaluation (11).** It follows the split, validation, training, and generalization.
4. **Clustering moved to Models (6).** It answers the question classification raises: what if there are no labels?
5. **Classification is definition-first.** Definition → same dataset → price band → boundary. The V6 regression-line opener is gone, and the mid-concept blank-panel wipe is removed.
6. **Training is a complete loop.** Training definition → loop frame → loss → random weights → batch/forward/loss → backprop → update → repeat.
7. **Metrics are coherent.** Confusion matrix definition → 100 emails → 20 predicted → 15/5 → 10 missed → precision/recall definitions → formulas → accuracy insight. The recall denominator 25 is fully spoken.
8. **Overfitting is grounded.** Overfit → underfit → many/few parameters → capacity → generalization → central goal.
9. **Deployment is a lifecycle.** Definition → latency/traffic/privacy/monitoring → logging → transaction drift → decay → retraining/shadow testing → rollback.
10. **Closing is tighter.** The 18.2 s spoken workflow summary and the 4.2 s evidence thesis are gone; the visual workflow recap carries them. The closing audio is the larger-model caution plus the production-system goal.

**Verdict:** **conditional pass for the video product.** The lesson is coherent and the two P0 content gaps from the first review are repaired. The remaining conditions are a spoken threshold and clustering→neural bridge, a visual generalization callback, a render-phase linear-table/fade rebuild, and a documented −22 dBFS delivery level. No render exists yet.

---

## 2. Skills and reviewer method

The requested `educational-content-review`, `audio-qa`, and `visual-semantic-qa` skills are **not installed** in this environment. Only `humanizer` is present under `~/.config/opencode/skills`.

I used the available `general` and `explore` agents in those roles:

| Role | Output |
|---|---|
| English lesson review | `phase5/reviews/lesson-review-en.md`; revised addendum `lesson-review-en-revised.md` |
| English audio QA | `phase5/reviews/audio-qa-en.md`; revised addendum `audio-qa-en-revised.md` |
| English visual QA | `phase5/reviews/visual-qa-en.md`; revised addendum `visual-qa-en-revised.md` |
| Independent narrative critique | `phase5/reviews/independent-review-en.md` |
| Source/render trace | `phase5/reviews/source-trace-en.md` |

The lead reconciled the reviews before changing source. The revised lesson was re-inspected by the lesson and audio reviewers. The visual addendum is from the preceding visual-plan generation; the final source fixes after it are listed in §10.3. The `build` role was performed by the lead because no `build` subagent is available.

**Constraints observed:** no TTS, no paid API, no provider/voice change, no V5/V6 media edit, no final render. The approved English voice remains Kokoro `af_heart`.

---

## 3. Current English lesson (before)

V6 English is 42 complete sentences in 14 concepts, 254.11 s of speech / 274.66 s with holds. It is sentence-complete and lesson-incomplete:

- no opening frame, no closing, 0/14 explicit spoken transitions;
- leakage before the split and before a trained model;
- clustering after calibration as an orphan;
- classification starts with a definition but has no spoken boundary and a mid-concept blank-panel wipe;
- training starts mid-loop and stops at the gradient;
- overfitting never defines generalization;
- precision/recall starts with a formula and no 100-email setup;
- deployment ends on a camera-drift example with no decay, retraining, or close;
- 13 exact-zero holds of 1.50 s plus a 1.05 s final hold;
- full visual reset at every concept; dominant headline stale for 67.9% of speech.

### 3.1 Current openings

| Concept | Current first sentence | Problem |
|---|---|---|
| Dataset | `Each example is a sample...` | Dataset itself undefined. |
| Data collection | `Decide what the model will predict...` | Imperative; model and workflow frame missing. |
| Preprocessing | `Data quality and bias deserve...` | Topic thesis, but the title says preprocessing and the visual shows imputation. |
| Leakage | `Data leakage occurs...` | Test/split/validation undefined. |
| Regression | `We split the rows...` | No table, row unit, label, or regression definition. |
| Classification | `Classification predicts a category...` | Definition is good, but the boundary is only visual. |
| Neural network | `A forward pass...` | Mechanism before the network definition. |
| Training | `Start with random weights.` | Starts mid-loop; no loss, update, or repeat. |
| Gradient | `Gradient descent computes...` | Loss undefined. |
| Overfitting | `Overfitting means...` | Validation and generalization missing. |
| Precision/recall | `Precision is fifteen divided by twenty...` | Formula first; setup and threshold missing. |
| Calibration | `Calibration asks...` | Definition is good; ranking still abstract. |
| Clustering | `Clustering groups samples...` | Circular “similar”; orphan position. |
| Deployment | `Deployment adds latency...` | Concerns list; no definition, decay, retraining, or close. |

---

## 4. Revised English design

### 4.1 Final order

```
OPENING FRAME
  examples → model definition → generalization hook

DATA
  1 Dataset
  2 Data collection
  3 Data quality and bias

MODEL
  4 Linear regression
  5 Classification
  6 Clustering
  7 Neural network

TRAIN
  8 Training loop
  9 Gradient descent
  10 Overfitting / generalization

EVALUATE
  11 Leakage
  12 Precision / recall
  13 Calibration

DEPLOY
  14 Deployment

CLOSING
  larger-model caution → system that detects change and responds safely
```

Section shape: **3 – 4 – 3 – 3 – 1**, plus the frame and closing.

### 4.2 Runtime and row budget

| Item | Value |
|---|---:|
| Master duration | 495.675 s (8:15.7) |
| Spoken sentences | 89 |
| Beats | 16 |
| Source runs | 40 |
| Retained V6 rows | 41 |
| Added existing-source rows | 48 |
| Current rows dropped | 1 (camera drift, replaced by transaction drift) |
| New-audio rows | 0 |
| Cut warnings | 0 |
| Master peak / RMS | −1.5 dBFS / −22.18 dBFS |
| Longest exact-zero run | 0.229 s |
| Natural pauses | 53; 0.275–0.8 s; median 0.41 s |
| Joins | 20; 0.29–0.8 s; median 0.8 s |

The runtime is longer than V6 because the lesson adds 48 approved-source sentences: definitions, examples, transitions, the complete training loop, the confusion-matrix setup, the leakage contract, and the deployment lifecycle. It is 15.7 s over the earlier 8:00 planning cap; optional trims are listed in §12.

### 4.3 Before/after by beat

Exact sentence-level rows are in `phase5/english/phase5_english_changes.csv` (89 rows). This table is the concept-level summary.

| Beat | Current V6 | Revised English | Exact source change | Class |
|---|---|---|---|---|
| Opening | none | 3 sentences / 19.8 s. Examples → model → “does not memorize one house.” | Adds `1/1[3]`, `1/1[7]`, `1/2[7]`. | Existing recut |
| Dataset | 3 / 18.23 s; starts at sample. | 5 / 28.2 s. Definition → sample → feature → label → supervised. | Adds `1/3[0]`, `1/3[4]`; keeps `1/3[1–3]`. | Existing recut |
| Data collection | 3 / 14.15 s; imperatives. | 6 / 29.7 s. Workflow → target → collect → inspect → split → validation. | Adds `5/1[0]`, `5/1[4]`, `4/1[2]`; keeps `5/1[1–3]`. | Existing recut |
| Data quality and bias | 3 / 11.70 s; title says preprocessing. | 5 / 22.1 s. Quality/bias → labels → features → summer shift → “clear scope…” bridge. | Keeps `4/4[0–2]`; adds `4/4[3]`, `1/4[10]`. | Existing recut + retitle |
| Linear regression | 3 / 18.11 s; starts at split. | 7 / 35.0 s. Definition → house intro → row → label → split → fit → MAE. | Adds `2/1[1]`, `1/5[0–1]`; keeps `1/5[3–6]`. | Existing recut |
| Classification | 3 / 20.81 s; definition + price band. | 4 / 27.5 s. Definition → same dataset → price band → boundary. | Keeps `2/1[2–4]`; adds `2/1[8]`; drops `2/1[9]`. | Existing recut |
| Clustering | 3 / 14.94 s; orphan. | 5 / 23.9 s. Unsupervised → definition → customers → unknown names → analyst. | Adds `2/3[0]`, `2/3[4]`; keeps `2/3[1–3]`; **moves block to 6**. | Existing recut + block move |
| Neural network | 3 / 13.30 s; starts at forward pass. | 6 / 26.0 s. Network → weights → forward → backprop → optimizer → cycle. | Adds `3/1[2]`, `3/1[4]`, `3/1[9]`; keeps `3/1[6–8]`. | Existing recut |
| Training loop | 3 / 11.11 s; starts at random weights. | 8 / 33.0 s. Training definition → loop frame → loss → random → batch/forward/loss → backprop → update → repeat. | Adds `3/1[0]`, `3/5[0]`, `3/2[0]`, `3/5[4–5]`; keeps `3/5[1–3]`. | Existing recut |
| Gradient descent | 3 / 16.54 s; starts at slope. | 5 / 27.8 s. Loss recap → slope → learning rate → too large → too small. | Adds `3/2[2]`, `3/2[6]`; keeps `3/2[3–5]`. | Existing recut |
| Overfitting | 3 / 25.73 s; starts at definition. | 6 / 39.6 s. Overfit → underfit → many/few parameters → capacity → generalization → central goal. | Adds `3/4[2–5]`; keeps `3/4[0–1]`. | Existing recut |
| Leakage | 3 / 27.23 s; before split/model. | 7 / 51.3 s. Evaluation contract → test set → reuse → definition → examples → pipeline → consequence. | Adds `3/4[8]`, `4/1[3–4]`, `4/1[9]`; keeps `4/1[6–8]`; **moves block to 11**. | Existing recut + block move |
| Precision/recall | 3 / 21.68 s; formulas first. | 10 / 53.7 s. Matrix definition → 100 emails → 20 predicted → 15/5 → 10 missed → precision/recall definitions → formulas → accuracy insight. | Adds `4/2[3]`, `4/5[0–4]`, `4/2[4–5]`; keeps `4/5[5–7]`. | Existing recut |
| Calibration | 3 / 22.45 s; definition. | 3 / 23.0 s. Definition → ranking contrast → why it matters. | Keeps `4/4[7–9]`. | Existing recut |
| Deployment | 3 / 18.16 s; camera drift. | 7 / 40.8 s. Definition → concerns → logging → transaction drift → decay → retraining/shadow → rollback. | Adds `5/6[0]`, `5/6[2]`, `5/6[5–6]`; keeps `5/4[0–1]`, `5/4[3]`; drops camera `5/4[2]`. | Existing recut + replacement |
| Closing | none | 2 / 14.2 s. Larger-model caution → system that detects change and responds safely. | Adds `5/4[7]`, `5/6[7]`. | Existing recut |

### 4.4 Added-row budget

The 48 added rows are concentrated in the concepts that had missing setup/resolution. The 41 retained rows are the V6 rows; the camera drift row is the only current-row drop, replaced by the transaction-drift row.

---

## 5. Special-attention areas

| Area | Before V6 | After Phase 5 |
|---|---|---|
| Opening | Starts at `Each example is a sample...` | Examples → model → “does not memorize one house” |
| Classification | Definition, price band; boundary visual only | Definition → same dataset → price band → spoken boundary |
| Training | Random weights → batch → backprop | Training definition → loop frame → loss → random → batch/forward/loss → backprop → update → repeat |
| Deployment | Latency list → logging → camera drift | Definition → concerns → logging → transaction drift → decay → retraining/shadow → rollback |
| Closing | None; ends on drift | Larger-model caution → system that detects change and responds safely |

### 5.1 Classification

The English classification block is definition-first, not regression-first:

1. `Classification predicts a category...`
2. `The same dataset can support different tasks depending on the label.`
3. `A price is a regression target; a price band...`
4. `A classification model might learn a boundary...`

The boundary sentence is now spoken; the visual adds a boundary line and Spam/Ordinary points at that sentence. The textbooky “high-dimensional feature space” sentence was cut for runtime and clarity.

### 5.2 Training

The training definition moved from the opening to the start of the training block. The loop is complete:

`Training is the process...` → `A small training loop...` → loss definition → random weights → batch/forward/loss → backprop → optimizer update → repeat.

The visual loop is sentence-anchored: Loss at the loss sentence, random at random weights, batch/forward at the batch sentence, backward at backprop, update at the update sentence, repeat at the repeat sentence. The old one-sentence-early labels were corrected.

### 5.3 Deployment

The camera orphan is gone. Deployment is now a production lifecycle:

`Deployment is where the lesson becomes operational` → latency/traffic/privacy/monitoring → logging → transaction-mix drift → decay → retraining with validation/shadow testing → rollback.

The fraud/transaction case is new at deployment, but the Service card and drift chip make the switch explicit. The visual includes Traffic, Drift, Retraining, and Rollback chips.

### 5.4 Opening and closing

The opening uses the source’s concrete hook: the model does not memorize one house; it learns a relationship that applies to another. The closing is two sentences: a caution that a larger model/high score is not automatically better, and the production goal: a system that detects change and responds safely.

The spoken workflow summary is removed; the visual closing recap carries the project sequence and feedback loop. A spoken generalization callback (EN-N6) remains a new-audio dependency if the close must return to the opening in words rather than visually.

---

## 6. Transition-by-transition

The final master has **20 joins** (0.29–0.8 s, median 0.8 s) and **53 natural pauses** (0.275–0.8 s, median 0.41 s). There are no joins below 0.15 s and no 1.5 s exact-zero holds. The longest exact-zero run is 0.229 s from source silence.

| # | Boundary | Spoken carrier | Class | Visual support |
|---:|---|---|---|---|
| 0 | Opening → Dataset | “does not memorize one house” → dataset definition | Existing | Generalization visual → house table |
| 1 | Dataset → Collection | Label definition → `A complete workflow starts with problem definition` | Existing | Decision chips; same table |
| 2 | Collection → Quality | Split/validation → data-quality principle | Existing + visual | Split chip; “back to inspection” chip |
| 3 | Quality → Regression | “Clear scope, good data, honest evaluation…” → regression definition | Existing | DATA ✓ → MODEL handoff |
| 4 | Regression → Classification | MAE → classification definition | Existing | Price table → price band |
| 5 | Classification → Clustering | Boundary → `Unsupervised learning works without labels` | Existing | Label column struck; groups |
| 6 | Clustering → Neural | Analyst → network definition | Existing + visual | Customers → Model case switch; EN-N2 optional |
| 7 | Neural → Training | Cycle → training definition → loop frame | Existing | Network → loop; section handoff |
| 8 | Training → Gradient | Repeat → loss recap | Existing | Loop loss node → curve |
| 9 | Gradient → Overfitting | Too-small → overfitting definition | Existing | Loss curve → validation curve |
| 10 | Overfitting → Leakage | Evaluation contract → test set | Existing | TRAIN ✓ → EVALUATE handoff |
| 11 | Leakage → Precision | Consequence → confusion-matrix definition | Existing | Clean split → matrix |
| 12 | Precision → Calibration | Accuracy insight → calibration definition | Existing + visual | Matrix → ranking/reliability |
| 13 | Calibration → Deployment | Why it matters → deployment definition | Existing + visual | EVALUATE ✓ → DEPLOY handoff |
| 14 | Deployment → Closing | Rollback → larger-model caution → goal | Existing + visual | Service → workflow recap/completion |

The two remaining spoken dependencies are **threshold** and **clustering→neural**: the first has a visual `Cutoff = decision threshold` chip; the second has a Customers→Model case switch and section rail. Both are acceptable for a guided overview, not for a definition-complete spoken lesson.

---

## 7. Exact source changes

### 7.1 New source files

| File | Purpose |
|---|---|
| `src/ai_video_generator/video/english_narrative.py` | English-only beat/sentence plan types, source resolution, order/duplicate validation. |
| `scripts/production_readiness_v6_english_plan.py` | 16-beat, 89-sentence plan; case library; explicit new-audio dependencies. |
| `scripts/build_english_phase5_audio.py` | Aligns all source sentences with Phase 2 ASR evidence, cuts 40 runs, joins with source room tone, normalizes once, writes the English master/manifest. |
| `scripts/build_english_phase5_visual.py` | Builds the LTR visual spec: panel right, text left, rail/ticks, sentence headlines, case cards, handoffs, technical glosses. |
| `tests/unit/test_phase5_english.py` | Plan, source, manifest, audio, visual, LTR, timing, and QA tests. |

**No existing V6 file was modified.** The V3 plan, V6 builder, V6 validators, V6 audio, and V5 artifacts remain read-only.

### 7.2 Exhaustive sentence diff

`artifacts/production_final_v6/phase5/english/phase5_english_changes.csv` contains all 89 rows:

- 41 `RETAINED`;
- 48 `ADDED EXISTING AUDIO`;
- 1 current-row drop: `scene-005/seg-4[2]` camera drift, replaced by `scene-005/seg-6[2]` transaction drift;
- 0 new-audio rows;
- leakage and clustering flagged as block moves.

### 7.3 Audio and visual artifacts

| Artifact | Path |
|---|---|
| English master | `phase5/english/english_phase5_master.wav` |
| Audio manifest | `phase5/english/english_phase5_manifest.json` |
| All-sentence alignment | `phase5/english/alignment_all_sentences.json` |
| Master ASR | `phase5/english/asr_master_en.json` |
| ASR coverage | `phase5/english/asr_coverage.json` |
| Visual spec | `phase5/english/english_phase5_visual_spec.json` |
| Scene spec | `phase5/english/english_phase5_scene_spec.json` |
| Visual timeline | `phase5/english/english_phase5_visual_timeline.json` |
| Change CSV | `phase5/english/phase5_english_changes.csv` |

---

## 8. Remaining audio dependencies

No new speech was generated. These lines are **not recorded**.

| ID | Purpose | Proposed line | Priority | No-TTS fallback |
|---|---|---|---|---|
| EN-N1 | Exact lesson thesis | “This lesson follows one question: can a model learn from examples and still work on data it has never seen?” | Optional | Existing “does not memorize one house” hook + title card |
| EN-N2 | Clustering → neural | “Clustering works without labels. When we have labels and a boundary too complex for a line, the neural network is one flexible model family to try.” | Core for full lesson | Customers→Model case switch + supervised sentence |
| EN-N3 | Threshold | “The model flags an email when its score passes a cutoff, and changing that cutoff trades precision for recall.” | Core if spoken threshold required | `Cutoff = decision threshold` visual chip |
| EN-N4 | Precision → calibration | “Precision and recall judge the decisions at that cutoff. But when the model says 0.9, is it right about ninety percent of the time?” | P1 | Calibration definition + section card |
| EN-N5 | Calibration → deployment | “Even an evaluated model is still a model in a notebook. Deployment is where it meets latency, traffic, privacy, and change.” | P1 | Existing deployment definition + handoff |
| EN-N6 | Closing return | “Generalization is working on data it has never seen; deployment adds a harder test, because the world changes.” | P1 | Visual generalization recap + final goal line |

**Hard new-audio dependencies for the final cut:** EN-N2 and EN-N3. EN-N1 is optional because the existing hook carries the through-line; EN-N4–N6 are visual or existing-source fallbacks.

### 8.1 Naturalness / terminology

The approved source is British-leaning (`optimiser`, `behaviour`, `colour`) and the lesson uses American `generalization`. Captions and visual text should use one variety. Optional source-text fixes only if re-recording: none required for this cut.

---

## 9. Visual implementation

The visual plan is a validated `VisualSpec` + `SceneSpec`; it is **not rendered**.

### 9.1 What is implemented

| Device | Implementation |
|---|---|
| LTR macro layout | Text left (x 0.045–0.475), panel right (x 0.50–0.96); no mirroring. |
| Five-station rail | DATA · MODEL · TRAIN · EVALUATE · DEPLOY + **14 ticks left-to-right**; current tick blue, completed green, future gray. |
| Current-sentence headline | 89 headlines, one per sentence, verbatim prefix, expires at the sentence end. |
| Kicker numbering | `DATA · 1/14` … `DEPLOY · 14/14`; no 15/14 or 16/14. |
| Case library | House table, House/Spam, Customers, Model, Clean split, Spam, Service. |
| Section handoffs | Six chips: opening→data, data→model, model→train, train→evaluate, evaluate→deploy, deploy→closing. |
| Technical glosses | Split roles, label error, missing feature/site difference, season shift, house table/features/label/split/fit/MAE, spam boundary, mini-batch, update, ranking, calibration, cutoff, precision/recall, latency/traffic/privacy/monitoring, drift, shadow testing, rollback, weights/bias/optimizer, tuning, similarity, generalization/rail recap. |
| Classification | No `beat_cover`; boundary line + Spam/Ordinary points at the boundary sentence. |
| Preprocessing | Dataset table used as the quality/bias substrate; no imputation procedure; quality/bias chips. |
| Deployment | Transaction drift/retraining/rollback chips; Service card; no camera orphan. |
| Closing | Workflow recap/feedback loop; complete closing headlines, not ellipses. |

### 9.2 Visual QA result

- 799 actions; 14 concept story events; 16 beats.
- 89 focus statements, 224 concept ticks, 32 kickers, 16 case cards, 16 rails, 6 handoffs, 31 detail chips.
- **Professional quality:** passed, **0 warnings**.
- **Visual pacing:** passed, **0 errors**; 14 events, 13 transitions, 1.57/min, minimum hold 2.25 s, no late actions.
- **Visual diversity:** passed, **0 errors**.
- **Semantic visual audit:** passed, **0 errors**.
- No `beat_cover`; text is LTR/left; panel is right; no out-of-canvas actions.
- Approximate text-fit check at 24–32 px base / 1080p: **0 failures** after region expansion; exact renderer base-size check remains pending.

### 9.3 Remaining visual work

These are render-phase and are not claimed as accepted:

- **Linear regression panel is still chart-first.** Detail chips carry the house table/features/label, but the panel does not re-author into table → split → line → MAE. This is the main remaining P0 visual.
- **Whole-frame fade/carry/skeleton.** The renderer still blends the whole frame at boundaries; the rail/case/headline should remain at full opacity, with a panel-only crossfade and a carry ghost.
- **Frame-level text fit.** Regions were enlarged and the approximate check passes, but `audit_scene_text()` / rendered frames are required.
- **Opening/closing frame events.** Opening/closing actions exist but are outside the 14-concept semantic audit; frame-card acceptance requires render inspection.
- **Preprocessing table annotations.** Quality/bias chips are present; the table itself should mark a wrong label, missing cell, site difference, and season shift.

No V6 or Phase 5 frame has been rendered.

---

## 10. Reviewer findings

### 10.1 Lesson review

- Parent review: **REVISE**; P0 recall denominator, capacity, threshold, runtime, clustering→NN; P1 closing, accuracy title, camera, training-definition placement, data-quality order, classification detail.
- Revised addendum: **CONDITIONAL PASS**. The recall denominator and capacity are resolved; deployment is coherent and camera-free; the closing is tighter but lacks a spoken generalization callback; threshold and clustering→NN remain visual-first; runtime 8:15.7 is over the earlier 8:00 cap.
- Conditions: accept visual threshold/bridge or add EN-N2/N3; fix closing visual title/headlines and add a generalization callback; move the training definition (done in the final cut); decide runtime.

### 10.2 Audio QA

- Parent review: 88-sentence 8:24.75 master; two P0 content gaps; run-join rhythm and level conditions.
- Revised addendum: **CONDITIONAL PASS** on the final 89-sentence 495.675 s master. Both P0 content gaps pass; exact-zero, natural pauses, sentence timestamps, deployment→closing join pass; remaining run-join hierarchy (run joins longer than beat joins), seven short beat joins, and −22.18 dBFS level.
- Conditions: decide N2/N3; accept or rebalance run joins; resolve or document level; closing visual recap required.

### 10.3 Visual QA

- Parent review: **FAIL/BLOCKED** for V6 visuals; no Phase 5 visual spec at the time.
- Revised addendum: spec/audio versions now agree; classification blank and preprocessing imputation resolved; rail/case/handoffs/headlines present; text fit, classification boundary, linear table, whole-frame fade, and rail metadata were the remaining P0/P1s.
- Source fixes after the addendum: the 22 rail/handoff text-fit failures were removed by enlarging the rail/handoff/headline/detail regions (0 approximate fit failures at 24–32 px base / 1080p); LTR rail ticks/metadata corrected; classification boundary line + Spam/Ordinary points added; training/deployment anchors corrected; closing headlines untruncated; preprocessing stray cell removed; regression intro restored.
- Remaining render blockers: linear regression table re-authoring, whole-frame fade/carry/skeleton, and the exact renderer `audit_scene_text()` / frame text-fit check.

### 10.4 Independent review

- The Phase 3 order is a real improvement; the CSV is a stale pre-P0 row list.
- Existing English audio can carry nearly all P0 content; only the thesis, clustering→NN, threshold, precision→calibration, calibration→deployment, and closing return are candidates for new speech.
- The Phase 5 cut implements the P0 recuts, including the four existing bridges (`1/4[10]`, `3/3[0]`, `4/2[3]`, `1/9`), the regression move, the precision trim, and the deployment rebuild.
- The lesson is a guided explainer, not a full lesson with retrieval/application.

### 10.5 Source trace

- All rows resolve exactly to the approved source; 0 duplicate refs.
- The Phase 5 path is separate and does not touch V6 or Arabic Phase 4.
- Caption timing must use absolute `master_start_seconds`, not cumulative sentence durations. The master has 43.025 s more than the sum of sentence speech durations; cumulative captions would end 43.025 s early. The visual builder uses absolute master times, and the manifest test asserts monotonic absolute timestamps ending at the master.
- The data-quality/bias visual uses the dataset-table composition and is semantically aliased to `concept_id="dataset"` for the audit; opening/closing actions are frame cards outside the 14 concept story events.
- No rendered frames; visual QA is structural, not pixel evidence.

### 10.6 Conflicts resolved

| Conflict | Resolution |
|---|---|
| Keep 88 vs restore false-negative/capacity | **Restore both**; cut the closing summary/evidence thesis and optional feature/classification detail to fund runtime. Final 89 sentences. |
| Camera vs fraud/transaction deployment | **Replace camera** with `5/6[2]` transaction drift; add rollback/retraining. |
| Closing summary audio vs visual | **Move summary to visual recap**; closing audio is larger-model caution + goal. |
| Threshold spoken vs visual | **Visual cutoff chip** in this cut; EN-N3 is a hard new-audio dependency for full lesson. |
| Clustering→NN spoken vs visual | **Visual case switch/section rail**; EN-N2 is a hard new-audio dependency for full lesson. |
| Training definition in opening vs loop | **Move to training loop**; opening is 3 sentences. |
| Runtime 8:00 vs content completeness | **8:15.7**, documented; optional trims in §12. |

---

## 11. Validation and test evidence

### 11.1 Audio

| Check | Result |
|---|---|
| Master | 495.675 s, 24 kHz mono 16-bit |
| Peak / RMS | −1.5 dBFS / −22.18 dBFS |
| Longest exact-zero run | 0.229 s |
| Natural pauses | 53; 0.275–0.8 s; median 0.41 s |
| Joins | 20; 0.29–0.8 s; median 0.8 s |
| Joins <0.15 s | 0 |
| Cut warnings | 0 |
| Source runs | 40, all edge-silent at −38 dBFS |
| Duplicate/overlap | no duplicated speech; 7 guard overlaps in silence |
| ASR | 89/89 strong; 2 medium review rows |

**ASR:** all 89 sentences resolve to source content. The only review rows are recognition variants (spelling/numeral), not missing content. The precision block’s 25 is now spoken as 15 true positives + 10 missed.

### 11.2 Visual

| Gate | Result |
|---|---|
| `evaluate_professional_scenes` | Passed, 0 warnings |
| `evaluate_visual_pacing` | Passed, 0 errors; 14 events, 13 transitions, 1.57/min, min hold 2.25 s |
| `evaluate_visual_diversity` | Passed, 0 errors |
| `evaluate_semantic_visuals` | Passed, 0 errors |
| Headline expiry | 89/89 end > start |
| Handoff expiry | 6/6 end > start |
| Kicker numbering | 1/14 … 14/14 |
| LTR | text x ≤0.49; panel points x ≥0.499 |
| `beat_cover` | none |
| Approx. text fit | 0 failures at 24 px / 1080p; frame check pending |

### 11.3 Tests

- `pytest tests/unit/test_phase5_english.py -q`: **9 passed**.
- Full unit suite: **1011 passed**, 2 unrelated pypdf warnings.
- No TTS, paid API, render, or V5/V6 artifact edit.

---

## 12. Remaining conditions and status

### Conditions for pass

1. **Accept or record the spoken threshold** (`EN-N3`). The visual `Cutoff = decision threshold` chip is the current fallback.
2. **Accept or record the clustering→neural bridge** (`EN-N2`). The Customers→Model case switch and rail are the fallback.
3. **Add a visual generalization callback** at the closing (or record EN-N6); the current close is a larger-model caution + production goal, not a spoken return to the “new house” hook.
4. **Render-phase visual P0:** re-author linear regression as table → split → line → MAE, and make the boundary fade panel-only with a carry ghost/skeleton. Run `audit_scene_text()` and frame inspection.
5. **Runtime:** accept 8:15.7 or trim optional content. Do not cut the restored false-negative or capacity sentences. Candidate trims: data-quality principle, retraining detail, analyst sentence, supervised sentence, or one precision setup row.
6. **Level:** master is −22.18 dBFS against a −20.0 target because the peak ceiling is −1.5 dBFS. Document the delivery level or use a true-peak limiter before release.
7. **Run-join hierarchy:** run joins (median 0.8 s) are longer than beat joins (median ~0.7 s). Optional rebalance; no hard cuts.

### Status

- Phase 5 English narrative plan: **implemented**.
- English audio recut: **built**; no TTS.
- English visual plan: **built and structural QA passed**; **not rendered**.
- Full V6 package: **not rendered**.
- Overall V6 `/goal`: **open**; final acceptance is not claimed.

**Final verdict: conditional pass for the video product. The English lesson is now a connected guided explanation with the two P0 content gaps repaired, but it is not yet a definition-complete spoken lesson and has not been frame-accepted.**
