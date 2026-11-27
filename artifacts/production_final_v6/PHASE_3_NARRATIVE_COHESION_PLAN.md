# Phase 3 — Bilingual Educational Narrative Cohesion Redesign

**Date:** 2026-11-27  
**Repository:** `/mnt/data/AI-Video-Generation`  
**Branch:** `integration/full-team-integration`  
**HEAD:** `b99c4812ff0145d60cefba0456914246194715d7`  
**Status:** Design and evidence only. No TTS, no narration generation, no source change, and no video render in this phase.

**Inputs:**
- `artifacts/production_final_v6/PHASE_1_ROOT_CAUSE_AUDIT.md`
- `artifacts/production_final_v6/PHASE_2_AUDIO_CONTINUITY_REPAIR.md`
- `artifacts/production_final_v5/PRODUCTION_FINAL_REPORT.md`
- `artifacts/production_final_v6/audio/audio_verified_manifest.json`
- `artifacts/production_final_v6/audio/audio_integrity.json`
- `artifacts/production_final_v6/phase2/audio-qa/verified_sentence_map.json`
- `artifacts/production_final_v6/phase3/lesson-review/` (report + sentence plans + runtime)
- `artifacts/production_final_v6/phase3/independent-review/REPORT.md`
- `artifacts/production_final_v6/phase3/audio-review/REPORT.md`
- `artifacts/production_final_v6/phase3/visual-review/REPORT.md`
- Source scene sets for English and Arabic, and `scripts/production_readiness_v3_plan.py`

**The proposed new lines in §10.3 are not in the audio.** Every existing-source sentence is marked **EXISTING AUDIO RECUT**. Every genuinely new sentence is marked **NEW AUDIO REQUIRED**. No sentence is claimed as recorded unless it already exists in the approved source.

---

## 1. Executive summary

Phase 2 repaired what the learner **hears**: all 42 expected sentences per language are now present and complete. Phase 3 addresses what the learner **understands**: V6 still has no opening frame, no closing, no spoken handoffs, and a full visual reset at every concept.

The current V6 lesson is 14 three-sentence islands:

- 42 sentences per language, 14 concepts, **0/14 explicit spoken transitions**;
- no opening question and no closing return;
- 13/13 concept boundaries reset the full composition;
- a stale dominant headline for **67.9% of English speech** and **72.4% of Arabic speech**;
- 13 editorial holds of 1.50 s plus a 1.05 s final hold; the inter-concept holds are exact digital zero;
- no shared visual object across concepts.

The final recommendation keeps the 14 concepts and both approved voices, but changes the structure:

1. **Five sections:**
   - Data foundations: Dataset → Data collection → Data quality and bias
   - Models: Linear regression → Classification → Clustering → Neural network
   - How models learn: Training loop → Gradient descent → Overfitting/generalization
   - Evaluation: Leakage → Precision/recall/accuracy → Calibration
   - Production: Deployment
2. **Move leakage from position 4 to Evaluation (position 11).** Leakage depends on a split, a test set, validation, and a trained model. Taught at position 4, it defines a test set before the lesson has introduced one.
3. **Move clustering from position 13 to Models (position 6).** It is a model family, not an evaluation step. It answers the question classification raises: “What if there are no labels?”
4. **Restore the lesson frame:** one new opening thesis, approved-source model and training definitions, and an existing-source closing recap and thanks.
5. **Recut existing setup/resolution sentences** from the approved 30-minute source. The Phase 3 core plan, before the P0 pass, expands the lesson from 42 to about 85 English / 88 Arabic sentences: 42/41 retained, about 38/40 existing-source recuts, and **5 English / 7 Arabic new connective sentences**. The P0 pass adds one more short English threshold line, for **6 English / 7 Arabic new sentences** in the recommended cut.
6. **Apply a P0 pass** before implementation: add training and validation definitions, add a threshold gloss, move the regression definition earlier, trim the overloaded precision block, split deployment from closing, retitle English preprocessing, fix the English close, and add the Arabic ranking clause.
7. **Visual spine:** a persistent five-station rail matching the final order, a current-beat headline, a case-library card, a section handoff during the hold, and a mirrored Arabic page. These are visual-only changes.

**Target runtime:** about **7.5–7.7 minutes English / 7.0–7.2 minutes Arabic** after the P0 pass. The V6 4.5-minute cut is the source of the compression: three sentences per concept cannot carry definition + example + resolution + handoff. A 4.5-minute product is a different artifact — a chaptered overview — not this lesson.

**No new audio has been generated. No V6 video has been rendered. The overall goal remains open.**

---

## 2. Method, reviews, and limits

### 2.1 What Phase 2 settled

The prior V5 conditional acceptance is superseded: the Phase 1 V6 audit found content-level sentence misalignment, so V5 is **not** accepted. Phase 2 repaired the audio, but it did not repair the narrative.

- V6 contains all 42 expected sentences in both languages; 84/84 sentence spans are complete.
- English clip ASR passes 42/42. Arabic passes 30, has 11 review rows and 1 ASR-only failure; the failure is `gradient_descent` s2, and source word timestamps confirm “Learning Rate” is present. That is a recognition limitation, not a cut.
- No prefix/suffix content bleed and no genuinely absent sentence.
- V6 masters: English 274.660 s, Arabic 237.030 s, including holds.

Phase 2 deliberately left the 14×3 architecture and the missing bridges to this phase. Its test suite passes (1,035 tests); Phase 3 changes no source code.

V5 outputs, V6 audio masters, source WAVs, and validated artifacts are read-only in this phase. The approved voices remain `af_heart` (English) and `ar-eg-training-8` (Egyptian Arabic). No provider or model change is proposed.

### 2.2 What Phase 3 reviewed

Five independent streams:

| Stream | Contribution |
|---|---|
| **lesson-review** | Concept matrix, sentence plan, source candidates, runtime, English/Arabic assessment. |
| **independent continuity review** | Challenged the order, found the P0 definition gaps, overloaded precision, English preprocessing mismatch, English close error, and visual-rail conflict. |
| **explore** | Traced the planner, builder, validators, visual timeline, scheduler, registry, and tests; established the minimal implementation surface. |
| **audio-review** | Measured all 26 transition boundaries, exact-zero holds, source-room-tone availability, existing-source candidates, and bridge-placement rules. |
| **visual-review** | Measured 13/13 resets, stale headlines, late labels, blank panels, fade pop, and the Arabic LTR macro layout. |

No `educational-content-review` skill is installed. The `report` skill was loaded, but it is an OpenCode issue template, not a lesson-design tool; its evidence discipline was applied instead. No TTS, paid API, model download, or render was used in Phase 3.

### 2.3 Limits

- No human listening test and no V6 render.
- Arabic new lines require native-speaker review; ASR cannot judge register or prosody.
- New-sentence durations are estimates.
- Source indices depend on the same sentence splitter used by the manifests; a different splitter can shift an index by one.
- The visual findings are based on the V5 rendered frames and the V6 schedule, not a V6 render.

---

## 3. Current V6 lesson

### 3.1 Current order and timings

| # | Concept | English V6 | Arabic V6 | Current family |
|---:|---|---:|---:|---|
| 1 | Dataset | 0.000–18.230 | 0.000–14.925 | data |
| 2 | Data collection | 19.730–33.880 | 16.425–29.820 | data |
| 3 | Data preprocessing | 35.380–47.075 | 31.320–47.200 | data |
| 4 | Leakage | 48.575–75.805 | 48.700–71.105 | data |
| 5 | Linear regression | 77.305–95.410 | 72.605–85.295 | model |
| 6 | Classification | 96.910–117.720 | 86.795–103.850 | model |
| 7 | Neural network | 119.220–132.515 | 105.350–119.020 | model |
| 8 | Training | 134.015–145.120 | 120.520–131.570 | training |
| 9 | Gradient descent | 146.620–163.160 | 133.070–146.405 | training |
| 10 | Overfitting | 164.660–190.390 | 147.905–167.810 | training |
| 11 | Precision/recall | 191.890–213.570 | 169.310–187.480 | evaluation |
| 12 | Calibration | 215.070–237.520 | 188.980–201.975 | evaluation |
| 13 | Clustering | 239.020–253.955 | 203.475–218.975 | model (orphan) |
| 14 | Deployment | 255.455–273.610 | 220.475–235.980 | deployment |

Times are master-timeline positions, including the 1.5 s inter-concept holds and the 1.05 s final hold. The final timeline changes after the redesign.

### 3.2 What is still wrong

1. **No frame.** The lesson opens directly on dataset s1. There is no question, agenda, or closing.
2. **No spoken handoffs.** 0/14 concepts have an explicit transition; only lexical handoffs and source-section transitions remain.
3. **Prerequisite inversions.** Leakage is taught before the split and before a model. Training is used from preprocessing onward but never defined. Validation is named but not defined. Linear regression is used before its definition, which arrives in classification.
4. **An orphan model.** Clustering sits after calibration, disconnected from the model families.
5. **A metrics block without setup.** English precision/recall starts from numbers; Arabic starts from formulas. Neither defines the threshold that produced the counts.
6. **An English title/content mismatch.** The title says “Data preprocessing”; the audio teaches data quality and bias; the visual suggests imputation/outliers/scaling.
7. **Arabic is not a translation.** Its source windows differ in preprocessing, classification, and calibration. The Arabic metrics definitions and the calibration/ranking definition are missing.
8. **Visual resets.** 13/13 boundaries replace the full composition; no object, roadmap, or section marker survives. The dominant headline is stale for most of the speech.
9. **Exact-zero holds.** The editorial holds total 20.55 s, more than all 28 natural sentence pauses combined (17.61 s EN / 15.23 s AR).

The 14 concepts are not random. The spine — data → model → training → evaluation → deployment — is real. The failure is that the spine is never spoken or shown.

---

## 4. Final narrative design

### 4.1 Proposed order

```
OPENING FRAME
  Lesson question → model definition → training definition

DATA
  1 Dataset
  2 Data collection
  3 Data quality and bias  (the data_preprocessing concept; English retitled, Arabic keeps the preprocessing framing)

MODEL
  4 Linear regression
  5 Classification
  6 Clustering
  7 Neural network

TRAIN
  8 Training loop
  9 Gradient descent
  10 Overfitting and generalization

EVALUATE
  11 Leakage
  12 Precision / recall / accuracy
  13 Calibration

DEPLOY
  14 Deployment

CLOSING
  Workflow summary → return to the opening question
```

Section shape: **3 – 4 – 3 – 3 – 1**, plus the frame and closing.

### 4.2 Why these two moves

**Leakage moves from 4 to 11.** Leakage is not a data-cleaning topic. It is a guarantee about the test set: information from the test set or the future must not enter training. At position 4, the learner has not yet met a split, a test set, validation, or a trained model. At position 11, it protects every metric that follows and opens the Evaluation section with the right contract: honest data first, then honest metrics.

**Clustering moves from 13 to 6.** Clustering is a model family, not an evaluation step. After classification, the learner naturally asks what happens when there are no labels. Clustering answers that question, and it removes the only true orphan in the current order.

### 4.3 Why neural network stays at the end of Models

The neural network block is mechanics-heavy: forward pass, backpropagation, optimizer, cycle. Keeping it at the end of Models makes it the “flexible model” that the Training section then explains. The cost is a forward reference to “optimizer.” The plan fixes that with a one-clause optimizer gloss or accepts the immediate Training follow-up. The independent review rates this placement P1, not fatal.

The stricter dependency-first alternative moves neural network after gradient descent:

```
Models: regression → classification → clustering
Train: training loop → gradient descent → neural network → overfitting
```

That removes the optimizer forward reference and the duplicate forward/backprop/update, but it requires another reorder, a new training→network bridge, and a heavier trim of the network block. It remains a documented alternative (§4.4), not the primary plan.

### 4.4 Alternatives considered

| Order | Strength | Cost | Verdict |
|---|---|---|---|
| **V6 delivered** | Follows the original 14 labels. | Leakage before split; clustering orphaned; NN before training; no frame. | Rejected. |
| **This plan** | Fixes leakage and clustering; adds frame, definitions, bridges, closing; reuses most existing audio. | Still has NN before loss/GD; needs an optimizer gloss. | **Recommended.** |
| **Dependency-first** | Strict prerequisites; NN after GD; training block is coherent. | Another reorder; new bridge; trim network mechanics; rail changes. | Alternative if the optimizer gloss is rejected. |
| **Insert-only, no reorder** | Freezes the 42-row map; lowest audio risk. | Keeps leakage before split and clustering after calibration; only fixes surface continuity. | Not sufficient for a lesson. |
| **Case-first / spiral** | Strongest pedagogy. | Needs a full rewrite and 10+ minutes. | Out of scope. |
| **4.5-minute cut** | Meets a short runtime. | Three sentences per concept cannot hold definition + example + bridge. | Different product: chaptered overview. |

---

## 5. Concept dependency map

### 5.1 The map

| # | Concept | Prerequisite | What it establishes | Question that motivates the next concept | Current status | Required fix |
|---:|---|---|---|---|---|---|
| 1 | Dataset | none | sample, feature, label, dataset; rows and columns | Where do examples come from, and what should the model predict? | **Partial** — dataset itself undefined. | Add “A dataset is a collection of examples.” |
| 2 | Data collection | dataset, model | task/decision, sources, records, labels, split | Raw data is messy; how do we make it trustworthy? | **Broken** — starts with imperatives; model undefined. | Add workflow question, model definition, split, validation definition. |
| 3 | Data quality and bias | collection | quality, missingness, label errors, site differences, bias | With a clean table, what model predicts a number? | **Partial** — English title/audio/visual mismatch; Arabic procedure is coherent. | Retitle English; keep Arabic; visual match. |
| 4 | Linear regression | clean split, training definition | continuous target, fit, MAE, row unit | What if the answer is a category? | **Partial** — “rows” and “fit” undefined; regression definition arrives in classification. | Move “Regression predicts a continuous number…” here; add house intro, row, label. |
| 5 | Classification | regression | category, label choice, boundary | What if there are no labels? | **Partial EN / broken AR** — EN boundary visual not spoken; AR lacks a clean definition and task examples. | Add boundary sentence; add AR definition and regression-line contrast. |
| 6 | Clustering | classification | similarity, groups, analyst interpretation | What if we have labels again, but the boundary is too complex for a line? | **Broken** — “without labels” dropped; block misplaced after calibration. | Move after classification; add unsupervised lead-in; add similarity gloss. |
| 7 | Neural network | clustering/classification | layers, weights, forward pass, backprop, update | How are the weights actually learned? | **Broken** — network definition missing; layers/weights undefined. | Add network and weights definitions; add optimizer gloss or immediate Training follow-up. |
| 8 | Training loop | neural network, training definition | random weights, batch, loss, gradient, update, repeat | How does the optimizer choose the step? | **Broken** — starts mid-loop; no training definition; loss undefined. | Add training definition in frame; move loss definition here; add loop frame, update, repeat. |
| 9 | Gradient descent | training | slope, learning rate, too-large/too-small step | What if the model fits the training data too well? | **Partial** — loss undefined; too-small step dropped. | Add loss recap, too-small step, schedule. |
| 10 | Overfitting / generalization | training, validation | capacity, validation, generalization | Can we trust the test set? | **Partial** — validation undefined; generalization dropped. | Add validation definition, capacity, generalization, central-goal sentences. |
| 11 | Leakage | split, test set, validation, trained model | test/future contamination, frozen pipeline, consequence | Which metric should we trust? | **Broken** — taught before split and model. | Move to Evaluation; add test-set and consequence sentences. |
| 12 | Precision / recall / accuracy | classification, matrix, threshold | matrix, class errors, accuracy limits | Are the probabilities honest, not just the ranking? | **Broken** — setup/definitions missing; block overloaded. | Add setup, definitions, threshold; trim accuracy definition and matrix transition. |
| 13 | Calibration | metrics | probability vs observed frequency, ranking | How does the model behave once users rely on it? | **Partial** — AR definition and ranking missing. | Add calibration bridge/definition; add ranking clause; drop undefined opener. |
| 14 | Deployment | all prior | serving, monitoring, drift, retraining | How do we close the loop? | **Broken** — no retraining/close; deployment absorbs summary. | Add bridge, decay, retraining; split closing. |

### 5.2 Dependency graph

```
Dataset ──► Data collection ──► Data quality and bias
                                      │
                                      ▼
                              Linear regression
                                      │
                                      ▼
                               Classification ──────► Precision / recall
                                      │                       │
                                      ▼                       ▼
                                 Clustering             Calibration
                                      │                       │
                                      ▼                       │
                               Neural network                 │
                                      │                       │
                                      ▼                       │
                               Training loop                  │
                                      │                       │
                                      ▼                       │
                              Gradient descent                │
                                      │                       │
                                      ▼                       │
                        Overfitting / generalization          │
                                      │                       │
                                      ▼                       │
                                  Leakage ◄───────────────────┘
                                      │
                                      ▼
                                 Deployment
```

Cross-links that matter:

- **Dataset → everything:** features and labels are the vocabulary.
- **Split → regression, leakage:** the same train/validation/test contract.
- **Training definition → preprocessing, regression, network:** those blocks use the term, so it is defined in the frame.
- **Validation → overfitting, leakage:** both depend on the honest held-out signal.
- **Classification → precision/recall:** the matrix is a classification report.
- **Overfitting → leakage:** both explain why a reported score can lie.
- **Metrics → calibration:** hard decisions at a threshold vs. the reliability of the scores.
- **All → deployment:** production is the integration test.

### 5.3 Definition schedule

These are the P0 holes. “Existing” means the sentence exists in the approved source and needs a recut, not new TTS.

| Term | First use | Definition source | Scheduled before first use? | Fix |
|---|---|---|---|---|
| Model | Frame / data collection | EN 1/1[7]; AR 1/1[6] | Yes, frame | Existing recut. |
| Dataset | Dataset block | EN 1/3[0]; AR 1/3[0–1] | Yes, dataset | Existing recut. |
| Training | Preprocessing / split / network | EN 3/1[0]; AR 2/1[1] | **No** | Add to frame. |
| Test set | Split / leakage | EN 4/1[3]; AR 2/9[3] | Yes, split + leakage | Existing recut. |
| Validation | Split / overfitting | EN 4/1[2]; AR 2/9[2] | **No definition** | Add after split. |
| Split | Data collection | EN 5/1[4]; AR 3/1[4] | Yes, named | One sentence for train/validation/test roles. |
| Loss | Training | EN 3/2[0]; AR 2/2[0] | Yes, training | Existing recut; GD recaps only. |
| Gradient | Training / GD | EN 3/2[3]; AR 2/2[3] | Partial | Acceptable if GD follows immediately. |
| Parameters / weights | Neural network | EN 3/1[4]; AR 2/1[5] | Yes, network | Existing recut. |
| Optimizer | Neural network | No explicit source definition | **No** | One-clause gloss: “the optimizer is the update rule.” |
| Mini-batch | Training | EN 3/2[8–9]; AR 2/2[8–9] | **No** | Visual batch annotation or one clause. |
| Linear regression / fit | Linear regression | EN 2/1[1], 1/5[5]; AR 1/5[2], 1/7[5] | **No** | Move regression definition earlier. |
| Generalization | Overfitting | EN 3/4[4–5]; AR 2/4[4–5] | Yes, overfitting | Existing recut. |
| Precision / recall / accuracy | Metrics | EN 4/2[4–5] plus the accuracy insight (4/5[7]); AR new TTS (accuracy optional) | EN yes; AR no | EN existing; AR new definitions. |
| Threshold | Metrics | Not defined in either source | **No** | One short new sentence both languages. |
| Ranking | Calibration | Not defined in either source | **No** | AR clause in new bridge; EN optional. |
| Similarity / distance | Clustering | Source caveat only | **No** | Visual distance annotation; optional clause. |
| Scaling / frozen transformation | Leakage | Source terms only | **No** | Visual “scale” chip; existing frozen-transformation sentence. |
| Monitoring / drift / rollback | Deployment | EN 5/4[0–4]; AR 3/4[0–4] | Yes, by example | Visual chips; optional gloss. |

The four P0 gaps are **training, validation, threshold, and linear regression**. The Arabic ranking gap is a fifth P0 for Arabic. The rest can be visual glosses or one-clause additions.

---

## 6. Current vs proposed flow

### 6.1 Current

```
Dataset → Data collection → Preprocessing → Leakage →
Regression → Classification → Neural → Training → Gradient →
Overfitting → Precision/Recall → Calibration → Clustering → Deployment
```

- 14 blocks, no section names in narration.
- No opening or closing.
- No explicit transition.
- A full visual reset at every block.
- 42 sentences; a 4.5-minute cut of a 30-minute script.

### 6.2 Proposed

```
OPENING: the lesson question — will the model generalize to data it has not seen?
  model definition → training definition

DATA
  1 Dataset
  2 Data collection
  3 Data quality and bias  (the data_preprocessing concept; English retitled, Arabic keeps the preprocessing framing)

MODEL
  4 Linear regression
  5 Classification
  6 Clustering
  7 Neural network

TRAIN
  8 Training loop
  9 Gradient descent
  10 Overfitting and generalization

EVALUATE
  11 Leakage
  12 Precision / recall / accuracy
  13 Calibration

DEPLOY
  14 Deployment

CLOSING: workflow summary → return to the opening question
```

### 6.3 Runtime

| Version | English | Arabic |
|---|---:|---:|
| Current V6 (speech + holds) | 274.66 s (4:35) | 237.03 s (3:57) |
| Phase 3 core, P0 + P1 | ~472 s (7:52) | ~434 s (7:14) |
| Phase 3 full, including P2 | ~497 s (8:17) | ~471 s (7:51) |
| Recommended P0 pass | ~455 s (7:35) | ~425 s (7:05) |

Estimates vary by 10–20 s depending on optional rows. The exact runtime is a Phase 4A measurement after the final row list is locked.

If 4.5 minutes is a hard product constraint, this plan cannot work. Three sentences per concept cannot hold definition + example + bridge. That path requires rewriting all 42 sentences and a full re-record, which is a different project.

---

## 7. Transition-by-transition redesign

The V6 timings are not repeated here because the new timeline is rebuilt after the reorder. The boundary order and carriers are the design; timings are a Phase 4A artifact.

| # | Boundary | Learner just understood | Why the next concept is needed | Motivating question | Carrier | Class | Visual continuation |
|---:|---|---|---|---|---|---|---|
| 0 | Cold open → Dataset | Nothing yet. | The lesson needs a question and a vocabulary. | “Can a model learn from examples and still work on data it has never seen?” | **NEW** EN-N1 / AR-N1; existing model definition; existing training definition; dataset definition. | **NEW + EXISTING** | Question card → house table. |
| 1 | Dataset → Data collection | Samples, features, labels, dataset. | The table does not define itself; someone chooses the decision, sources, and label. | “Where does this table come from, and what decision is it supposed to support?” | EN 1/4[0] “The workflow begins with a question…”; AR 1/4[0]. | **EXISTING RECUT** | Same table; label column expands into decision chips. |
| 2 | Collection → Data quality | Task, sources, records, split, validation. | Collected data is rarely clean; gaps, wrong labels, and site differences change the model. | “What do we do with the gaps, wrong labels, and inconsistent measurements?” | EN current data-quality block; AR 1/11[2] principle lead-in. | **EXISTING** | Same table; highlight a missing cell and a wrong label. |
| 3 | Data quality → Regression | Quality limits; inspection before modeling. | With a clean table, choose the simplest model that predicts a number. | “What is the simplest model that turns these features into a price?” | EN 1/5[0] house intro; AR 1/7[0]; regression definition EN 2/1[1] / AR 1/5[2]. | **EXISTING RECUT** | Same table becomes the house table; features and label highlighted. |
| 4 | Regression → Classification | Split, fit, predict, MAE. | Not every answer is a number; categories need a different model. | “What if the answer is not a number, but a category?” | EN 2/1[2] definition + 2/1[8] boundary; AR 1/5[3] definition + [5] regression line. | **EXISTING RECUT** | Keep the regression line; color points by class; line becomes a boundary. |
| 5 | Classification → Clustering | Categories, labels, boundary. | What if there is no label at all? | “What can we learn when nobody has given us the answers?” | EN 2/3[0] “Unsupervised learning works without labels.”; AR 1/6[0]. | **EXISTING RECUT** | Strike the label column; points lose colors and group by similarity. |
| 6 | Clustering → Neural | Groups without labels; analyst interpretation. | With labels and a complex boundary, a line or simple curve is not enough. | “What if we have labels again, but the boundary is too complex for a line?” | **NEW** EN-N3 / AR-N6: “the neural network is one flexible model family to try.” | **NEW AUDIO** | Keep grouped points; add labels; boundary curves; becomes layers. |
| 7 | Neural → Training | Layers, weights, forward pass, backprop, optimizer, cycle. | The weights start random; training makes them useful. | “How do the weights go from random to useful?” | EN 3/5[0] “A small training loop makes the mechanics concrete.”; AR 2/5[0]. | **EXISTING RECUT** | Network thumbnail stays; zoom into one weight; loop runs on it. |
| 8 | Training → Gradient | One batch, forward pass, loss, backprop, update, repeat. | The update uses the gradient; gradient descent explains direction and step size. | “How does the optimizer choose the direction and size of each step?” | EN 3/2[2] loss recap; AR 2/2[2]. | **EXISTING RECUT** | Weight/update diagram stays; loss curve appears as inset. |
| 9 | Gradient → Overfitting | Slope, learning rate, too-large/too-small step. | A falling training loss can still mean memorization; validation is the honest signal. | “If the training loss keeps falling, is it better—or just memorizing?” | EN 3/4[3–5] capacity/generalization; AR 2/4[3–5]. | **EXISTING RECUT** | Continue the loss curve; add validation curve; gap opens. |
| 10 | Overfitting → Leakage | Over/underfitting, capacity, validation, generalization. | Even a held-out test set can be contaminated. | “What if the test set was never really unseen?” | EN 3/4[8] evaluation bridge; AR 2/4[8]. | **EXISTING RECUT** | Keep train/validation/test split; red arrow leaks from test into training. |
| 11 | Leakage → Precision/Recall | Leakage, clean pipeline, consequence. | With a clean test set, choose the metric; accuracy alone can mislead. | “The test set is clean—which number should we trust?” | EN 4/5[0–4] spam setup; AR 2/10[0–4]. | **EXISTING RECUT + NEW threshold** | Clean test set flows into the 100-email matrix. |
| 12 | Precision → Calibration | Precision, recall, accuracy, cost of errors. | Metrics judge hard decisions; calibration judges the probability itself. | “A model can rank well, but does 0.9 really mean 90%?” | **NEW** EN-N4 / AR-N5. | **NEW AUDIO** | Sort the same predictions by confidence; reliability bars replace the matrix. |
| 13 | Calibration → Deployment | Calibration definition, 0.9 example, ranking vs calibration. | A trustworthy model still has to run as a service. | “If the model is honest on the test set, what changes when it meets users?” | **NEW** EN-N5 / AR-N7. | **NEW AUDIO** | Reliability curve becomes a live monitoring dashboard. |
| 14 | Deployment → Closing | Serving, monitoring, drift, retraining. | The lesson must return to its opening question. | “Did the model generalize, and will it keep working?” | EN summary 5/4[5] + **NEW** EN-N6; AR recap 3/6[0] + generalization [5] + thanks [10]. | **EXISTING + NEW** | Service card → completed rail; final thesis card. |

### 7.1 Boundary rules

1. **Audio is the clock.** If a bridge delays the concept start, the visual start moves later. Do not cut the visual early to preserve an old timestamp.
2. **Do not show the next concept’s diagram under a bridge that still talks about the previous topic.** Use the previous frame, a neutral section card, or the next concept’s panel depending on the bridge type.
3. **One signpost per section, not per concept.** The lesson needs four to six well-placed bridges plus visual continuity, not a generic “now let’s move on” at every boundary.
4. **Section handoffs happen during the hold.** Advance the rail, update the carry tab, and show a structural chip; do not white-out the panel.
5. **Every added sentence must be source-verified.** A `dropped_context.csv` timing alone is not enough; the new row needs the Phase 2 alignment fields.

---

## 8. English narrative assessment

### 8.1 Strengths to preserve

- Calibration is the strongest block: full definition, 0.9 example, ranking distinction, resolution.
- Leakage has a clear definition and three concrete examples.
- Classification has a clean task definition and spam/cat/dog/disease examples.
- Overfitting defines both overfitting and underfitting.
- The V6 sentence repair makes the spoken content match the intended text.

### 8.2 Current weaknesses and fixes

| Concept | Current issue | Fix | Class |
|---|---|---|---|
| Dataset | “Dataset” itself undefined. | Add EN 1/3[0]. | Existing recut. |
| Data collection | Three imperatives; no workflow frame; model undefined. | Add EN 1/4[0] workflow question; model definition in frame; split EN 5/1[4]; validation EN 4/1[2]. | Existing recut. |
| Data quality | Title says preprocessing; audio teaches quality/bias; visual suggests imputation/outliers. | Retitle to “Data quality and bias”; align visual. Do not add a procedure unless the title stays. | Visual + title. |
| Linear regression | “Rows” and “fit” undefined; regression definition arrives in classification. | Add EN 1/5[0], [1], [3]; move EN 2/1[1] here. | Existing recut. |
| Classification | Boundary mechanism is visual, not spoken. | Add EN 2/1[8]; keep definition and examples. | Existing recut. |
| Clustering | “Without labels” and analyst resolution dropped. | Add EN 2/3[0]; move after classification; optional analyst [4]. | Existing recut + reorder. |
| Neural network | No network definition; layers/weights undefined. | Add EN 3/1[2], [4]; optional cycle [9]. | Existing recut. |
| Training | Starts mid-loop; no training definition; no update/repeat. | Add training definition EN 3/1[0] in frame; move loss EN 3/2[0]; add loop EN 3/5[0], update [4], repeat [5]. | Existing recut. |
| Gradient descent | “Loss” undefined; only too-large step. | Add loss recap EN 3/2[2]; too-small [6]; schedule [7]. | Existing recut. |
| Overfitting | Generalization not named; validation undefined. | Validation is defined after the split (see Data collection); add EN 3/4[3–5]. | Existing recut. |
| Leakage | Test set/split undefined; consequence dropped. | Move to Evaluation; add EN 4/1[3], [9]; bridge EN 3/4[8]. | Existing recut + reorder. |
| Precision/recall | Numbers from nowhere; setup/definitions dropped; 11 sentences overloaded. | Add EN 4/5[0–4], 4/2[4–5]; add threshold; drop separate accuracy definition and matrix transition. | Existing recut + new threshold. |
| Calibration | Only lacks a bridge. | Add EN-N4. | New audio. |
| Deployment | Ends on drift; no retraining/summary/close. | Add EN 5/4[3–5]; split closing; add EN-N5 and EN-N6. | Existing + new. |

### 8.3 English narrative rules

- Open with the through-line question, not a generic “welcome.”
- Use “so far” only at genuine section boundaries, at most four or five times.
- Define technical terms at first use; do not use “the rows,” “the layers,” or “the loss” before their referents.
- Use the house example across data → regression → classification; use spam for metrics/calibration/deployment; use customers for clustering; use the house/service for drift.
- Write bridges as “the next question,” not “because.” A bridge should not imply a false causal chain.
- Do not add generic filler or repeated “now let’s move on.”

### 8.4 English technical fixes

1. **Closing:** “Generalization is working on data it has never seen; deployment adds a harder test, because the world changes.” Do not say “keeps working when the world changes” — that is robustness to drift, not generalization.
2. **Calibration→deployment:** “Even an evaluated model is still a model in a notebook. Deployment is where it meets latency, traffic, privacy, and change.” Do not single out calibration as the final evaluation step.
3. **Threshold:** “The model flags an email when its score passes a cutoff, and changing that cutoff trades precision for recall.” Precision/recall are threshold-dependent.
4. **Optimizer:** “The optimizer is the update rule”; gradient descent is one way to set the step. Do not equate the two.
5. **Similarity:** “Similar means close in feature space,” or a visual distance annotation. Otherwise “clustering groups similar samples” is circular.
6. **Class imbalance:** Name it once in the audio or label it on the matrix visual. “Accuracy may still look high because most emails are ordinary” is class imbalance; the learner should meet the term.
7. **Flexible model:** Say “the neural network is one flexible model family to try,” not “we need a neural network.” Kernel methods and trees are also flexible.
8. **Camera example:** The lesson has no camera model. Replace it with spam/house monitoring or add a one-sentence camera use case.

---

## 9. Arabic narrative assessment

### 9.1 Native-language verdict

Arabic is not a translation of English. Its source windows differ, especially in:

- **Preprocessing:** a coherent missing-values → small-data → inspect/document argument.
- **Classification:** line/noise/new-house → boundary → line/curve/surface, but no clean classification definition or spam/cat/dog task examples.
- **Calibration:** opens with “Calibration is a different question from Ranking” before defining Ranking.
- **Metrics:** starts with bare formulas; English has a confusion-matrix setup.

The Arabic voice is professional and clear in the accuracy, preprocessing, and clustering blocks. The problem is register oscillation and missing connective tissue, not the voice itself.

### 9.2 Current weaknesses

1. **No welcome or closing.** The source has both; the 42-sentence window drops them.
2. **No teacherly transitions.** 0/14 explicit transitions; sentences often start as isolated statements.
3. **Register oscillates.** About 20.1% Latin tokens overall, 43% in the training block; MSA/calques sit inside Egyptian syntax.
4. **Screen/voice terminology split.** The screen uses Arabic labels while the voice says English terms; acceptable when consistent, but the lesson mixes both without a first-use gloss.
5. **Foundational definitions still missing or only named:** Precision, Recall, Accuracy, Calibration, Ranking, Threshold, Mini-Batch, Forward Pass, Confidence Scores, Optimizer, Similarity. V6 already restores the overfitting, leakage, and weights definitions; keep them.
6. **Metrics are read as formulas.** “Precision = 15 ÷ 20 = 0.75” is not a teacherly explanation; the learner needs the question the metric answers.
7. **Classification opens regression-like.** The first sentence is about a line missing noisy points; it can be a contrast, but it is not a classification definition.
8. **Grammar/pronunciation items:** dataset “بيوصفها Features” should be “بيتوصف بـ Features” or “بيوصفه Features”; `حدد/صحح/وسجل` are shadda-sensitive; `مكلّف` is already removed from V6 but remains a listening item if the sentence is reused.
9. **Deployment is short and ends on drift.** No retraining/summary/close.

### 9.3 Arabic narration rules

- Write as a professional Egyptian instructor, not a literal translator and not childish.
- Keep established English technical terms; add a short Arabic gloss at first use, e.g. “الـ Precision، يعني الدقة.”
- Use natural Egyptian discourse markers sparingly: “زي ما شفنا,” “اللي فات ده,” “بعد ما,” “عشان كده,” “خلينا نشوف.”
- Avoid repetitive generic transitions (“دلوقتي هنروح لـ”) and MSA calques where an Egyptian form is natural.
- Explain each metric by the question it answers, then give the formula.
- Use the house example for data/regression/classification; spam for precision/recall/calibration; customers for clustering; production monitoring for deployment.
- Do not rank Arabic globally against English. The two lessons fail differently; fix the specific gaps.

### 9.4 Arabic new lines

All lines below are **NEW AUDIO REQUIRED**. None is in the current V6 audio.

| ID | Purpose | Proposed Egyptian Arabic line | Est. |
|---|---|---|---:|
| AR-N1 | Opening thesis | الدرس ده كله بيجاوب على سؤال واحد: هل الـ Model يقدر يتعلم من الأمثلة، ويفضل شغال على بيانات ما شفهاش؟ | 5.0 s |
| AR-N2 | Precision definition | الـ Precision بتجاوب على سؤال: من كل الإيميلات اللي قلنا عليها Spam، كام واحد كان Spam فعلاً؟ | 4.5 s |
| AR-N3 | Recall definition | الـ Recall بتجاوب على سؤال: من كل الإيميلات اللي كانت Spam فعلاً، كام واحد لقيناه؟ | 4.5 s |
| AR-N4 | Threshold gloss | الـ Model بيحكم إن الإيميل Spam لما الـ Score يعدي حد معين، وتغيير الحد ده بيغيّر الـ Precision والـ Recall. | 5.0 s |
| AR-N5 | Metrics → calibration (with ranking and calibration definition) | الـ Precision والـ Recall بيحكموا على القرارات عند الحد ده. والـ Ranking معناه ترتيب الأمثلة حسب الـ Score. لكن الـ Calibration بتسأل سؤال تاني: لما الـ Model يقول 0.9، هل هو صح في 90% من الحالات؟ | 8.0 s |
| AR-N6 | Clustering → neural | الـ Clustering بيشتغل من غير Labels. لكن لما يكون عندنا Labels وBoundary معقد، فيه أكتر من Model مرن؛ واحد منهم الـ Neural Network. | 7.5 s |
| AR-N7 | Calibration → deployment | حتى لو الـ Model اتقيّم، لسه Model في Notebook. النشر هو اللي بيحطه قدام مستخدمين حقيقيين، بتأخير وضغط وخصوصية وتغيّر. | 7.0 s |

**Optional P1:** AR-N8 Accuracy definition: `الـ Accuracy هي نسبة التوقعات الصح من كل التوقعات.` (3.5 s). The independent review recommends dropping it because the existing accuracy insight already explains the idea and the precision block is long. Include it only if native review finds the block too abrupt.

**No new Arabic closing is required.** The existing recap `خلاص، إحنا دلوقتي عندنا صورة كاملة.` (3/6[0]), the generalization sentence `التقييم على Data جديدة بيقولنا إذا كان الـ Model بيتعمم ولا بيحفظ.` (3/6[5]), and the thanks (3/6[10]) close the lesson and answer the opening question.

### 9.5 Arabic naturalness fixes

These are **optional P2**, only if the block is already being re-recorded. They are not part of the core plan.

| Current | Proposed | Why |
|---|---|---|
| `كل Sample بيوصفها Features.` | `كل Sample ليه Features.` | Removes the agreement/resumptive-pronoun problem. |
| `الـ Feature هي خاصية قابلة للقياس...` | `الـ Feature هي حاجة نقدر نقيسها...` | Replaces MSA with Egyptian. |
| `الـ Data الصغيرة ممكن تعطي...` | `البيانات القليلة ممكن تدّي...` | Removes a calque. |
| `بنfit ... ونتوقع...` | `بنfit ... وبنتوقع...` | Fixes the aspect mismatch. |
| `Surface معقد` | `سطح معقد` | Fixes the agreement. |
| `مقدماً` / `إذا كانت ذات معنى` | `من الأول` / `لو ليها معنى` | Replaces MSA inserts. |
| `دخلت Identifier` | `أدخلت Identifier` | Restores parallelism. |
| `يتخطى / يتذبذب / يتباعد` | `يعدي / يترنح / يطلع بره` | Replaces an MSA triad. |

---

## 10. Audio change classification

### 10.1 Existing-audio recuts

These are exact source sentences already in the approved 30-minute voice. They can be recut in the new plan; no TTS is required. “Existing” here means present in the approved 30-minute source, **not** necessarily present in the current 42-row V6 cut. The table lists the P0/high-value recuts; the full row list, including optional rows, is in the Phase 3 sentence plans (`sentence_plan_en.csv` / `sentence_plan_ar.csv`).

| Concept | English source and sentence | Arabic source and sentence | Purpose |
|---|---|---|---|
| Frame | 1/1[7] “The result is a model: a reusable mapping from input to prediction.” | 1/1[0] `أهلاً بيكم في درس النهارده.`; 1/1[6] `النتيجة اسمها Model، وده Mapping من الـ Input للـ Prediction.` | Define model; restore Arabic welcome. |
| Frame | 3/1[0] “Training is the process of adjusting a model's parameters so its predictions move closer to the labels.” | 2/1[1] `الـ Training هو عملية تعديل Parameters الـ Model عشان توقعاته تقرب من الـ Labels.` | Define training before first use. |
| Dataset | 1/3[0] “A dataset is a collection of examples.” | 1/3[0] `طيب إيه هو الـ Dataset؟`; 1/3[1] `الـ Dataset مجموعة من الأمثلة.` | Supply the missing definition. |
| Data collection | 1/4[0] “The workflow begins with a question, not an algorithm.” | 1/4[0] `الـ Workflow بيبدأ بسؤال، مش بخوارزمية.` | Frame the imperatives. |
| Data collection | 5/1[4] “Split into training, validation, and test sets before fitting preprocessing.” | 3/1[4] `اقسم لـ Training وValidation وTest قبل ما تعمل أي Preprocessing.` | Establish the split. |
| Data collection | 4/1[2] “The validation set guides choices such as architecture, learning rate, and early stopping.” | 2/9[2] `الـ Validation Set بيوجه اختيارات زي Architecture وLearning Rate وEarly Stopping.` | Define validation. |
| Data quality | Current EN block 4/4[0–2]; optional [3] summer/winter | 1/11[2] `كل نوع ليه Preprocessing مختلف...`; current 1/11[5–7] | English retitle; Arabic principle lead-in. |
| Linear regression | 1/5[0] “Here is a concrete first pass at the house-price problem.”; [1] one row per house; [3] label is the sale price | 1/7[0] `تعالوا نشوف مثال بيت عملي.`; [1] row per house; [3] label is sale price | Ground “rows,” “table,” and “price.” |
| Linear regression | 2/1[1] “Regression predicts a continuous number…” (place here; added recut, not in the current 42-row map) | 1/5[2] `الـ Regression بيتوقع رقم مستمر...` (place here; added recut) | Define regression before use. |
| Classification | 2/1[2] definition; 2/1[8] boundary | 1/5[3] `الـ Classification بيتوقع فئة...`; 1/5[5] regression-line contrast | Define classification and boundary. |
| Clustering | 2/3[0] “Unsupervised learning works without labels.”; optional [4] analyst | 1/6[0] `الـ Unsupervised Learning بيشتغل من غير Labels.`; optional [4] caveat | Supply the defining setting. |
| Neural network | 3/1[2] network definition; [4] weights/biases; optional [9] cycle | 2/1[3] network definition; [5] weights/biases; optional [6] architecture | Define layers/weights before use. |
| Training | 3/2[0] loss definition; 3/5[0] loop frame; [4] update; [5] repeat | 2/2[0] loss; 2/5[0] loop; [4] update; [5] repeat; optional [6] epoch | Define loss and complete the loop. |
| Gradient descent | 3/2[2] loss recap; [6] too-small; [7] schedule | 2/2[2] loss recap; [6] too-small; [7] schedule | Balance failure modes and resolve. |
| Overfitting | 3/4[3] capacity; [4] generalization; [5] central goal | 2/4[3] capacity; [4] generalization; [5] central goal | Define the through-line term. |
| Leakage | 3/4[8] evaluation bridge (place at head of leakage; added recut); 4/1[3] test set; [9] consequence | 2/4[8] evaluation bridge (added recut); 2/9[3] test set; [8] consequence | Define the test set and the consequence. |
| Precision/recall | 4/2[0] accuracy (omitted in the P0 cut; the accuracy insight carries it); 4/5[0–4] 100-email setup; 4/2[4] precision; [5] recall | 2/10[0–4] 100-email setup | Turn formulas into a worked example. |
| Calibration | No recut; current block is complete | 2/11[1] 0.9 example; [2] ranking; [3] why it matters | Keep the Arabic resolution. |
| Deployment | 5/4[3] decay; [4] retraining; [5] summary (summary moves to the closing card) | 3/4[3] decay; [4] retraining; 3/6[0] recap; [5] generalization; [10] thanks | Complete the lifecycle and close. |

**Reorders, placements, and drops:**

| ID | Move | Why |
|---|---|---|
| R01 | Leakage from 4 to 11 | Depends on split/test/validation and a trained model. |
| R02 | Clustering from 13 to 6 | Model family; labels → no labels; removes the orphan. |
| R03 | Neural network stays after clustering and before training | Preserves the model → training link. |
| R04 | Place the **added** loss definition in training, not gradient descent | Defines loss before first use. This is a placement decision for a new recut, not a move of a current verified row. |
| R05 | Place the **added** evaluation bridge at the head of leakage | Opens Evaluation with the contract. This is a placement decision for a new recut, not a move of a current verified row. |
| R06 | Drop the Arabic calibration opener (`2/11[0]`) | Undefined Ranking; redundant once the new bridge exists. This is the only current-row drop in the core plan. |
| R07 | Place the **added** regression definition in linear regression, not classification | Defines the model before its first use. This is a placement decision for a new recut, not a move of a current verified row. |

### 10.2 Visual-only changes

| ID | Change | Current evidence | Proposed |
|---|---|---|---|
| V01 | Five-station rail | No section identity; every concept is a new card. | DATA 3 → MODEL 4 → TRAIN 3 → EVALUATE 3 → DEPLOY 1, 14 ticks, current tick filled. |
| V02 | Course title | Header says “A Teaching-Pace Pilot.” | Use the course title, e.g. “Machine Learning: Concepts, Methods, and Workflow.” |
| V03 | Current-beat headline | 67.9% EN / 72.4% AR stale dominant headline. | Demote concept focus to a kicker; promote the current phase cue to the dominant line. |
| V04 | Case-library card | Full reset; examples switch without a visual marker. | House table (DATA + regression/classification), Customers (clustering), split pipeline (leakage), Spam (metrics/calibration/deployment); explicit switch. |
| V05 | Carry tab + ghost | No shared object survives a boundary. | Persistent tab icon/label; previous object ghost for 2.5 s. |
| V06 | Section handoff chip | Dead 1.5 s hold. | Keep the completed diagram; advance the rail; show `DATA ✓ → MODEL`, etc. |
| V07 | Panel-only transition + skeleton | Whole-frame fade; one-frame white pop; near-empty first word. | Keep title/rail/tab; crossfade panel only; pre-build skeleton at −0.3 s. |
| V08 | Remove classification wipe | `beat_cover` drives the panel white at ~112 s EN. | Remove or replace with an additive highlight. |
| V09 | Arabic macro mirror | Panel contents are RTL, but the page is LTR: text left, diagram right. | Translate the panel left; text right; rail right-to-left; carry tab right. |
| V10 | Matrix flow | Matrix visible but not tied to the spoken setup. | Animate 100 emails into the matrix; label TP 15, FP 5, FN 10, TN 70. |
| V11 | Calibration visual | Bars and perfect line; ranking vs calibration only in audio. | Show sorted predictions, then reliability bars; label both. |
| V12 | Deployment traffic chip | Chip row omits traffic. | Add traffic and connect it to the serving path. |
| V13 | Captions | Mid-phrase splits; possible third-line drop. | Clause-aware segmentation; never split `يfit` from its object. |
| V14 | Arabic glosses | Mini-Batch, Loss, Confidence Scores, Latency, Traffic, Privacy, Monitoring are unglossed. | Visual glosses: `Mini-Batch = دفعة صغيرة`, `Loss = مقياس الخطأ`, `Ranking = ترتيب حسب الثقة`. |

These can be implemented without new audio, but they require a Phase 4 render to inspect.

**Audio-mix changes (shared, no new words):** replace the exact-zero holds with 0.6–0.8 s of source room tone (0.8–1.0 s at section jumps, minimum ~0.55 s Arabic); normalize the assembled track once rather than per concept; trim only in verified silence; and use a deliberate 1.0–1.2 s editorial hold where the source has no natural pause. Do not fabricate synthetic tone.

### 10.3 New audio required

**Core new audio: 6 English / 7 Arabic sentences.** Every row is **NEW AUDIO REQUIRED**. None is in the current V6 audio.

| ID | Lang | Where | Exact sentence | Why | Est. |
|---|---|---|---|---|---|
| EN-N1 | EN | Opening | “This lesson follows one question: can a model learn from examples and still work on data it has never seen?” | States the through-line. | 5.0 s |
| EN-N2 | EN | Precision | “The model flags an email when its score passes a cutoff, and changing that cutoff trades precision for recall.” | Defines threshold; metrics are threshold-dependent. | 4.5 s |
| EN-N3 | EN | Clustering → neural | “Clustering works without labels. When we have labels and a boundary too complex for a line, the neural network is one flexible model family to try.” | Bridges the unsupervised detour; avoids claiming NN is the only flexible model. | 7.0 s |
| EN-N4 | EN | Precision → calibration | “Precision and recall judge the decisions at that cutoff. But when the model says 0.9, is it right about ninety percent of the time?” | Bridges metrics to calibration. | 7.5 s |
| EN-N5 | EN | Calibration → deployment | “Even an evaluated model is still a model in a notebook. Deployment is where it meets latency, traffic, privacy, and change.” | Bridges evaluation to operations; does not imply calibration is final. | 7.0 s |
| EN-N6 | EN | Closing | “Generalization is working on data it has never seen; deployment adds a harder test, because the world changes.” | Answers the opening question; separates generalization from drift. | 6.5 s |
| AR-N1 | AR | Opening | `الدرس ده كله بيجاوب على سؤال واحد: هل الـ Model يقدر يتعلم من الأمثلة، ويفضل شغال على بيانات ما شفهاش؟` | States the through-line in Egyptian. | 5.0 s |
| AR-N2 | AR | Precision | `الـ Precision بتجاوب على سؤال: من كل الإيميلات اللي قلنا عليها Spam، كام واحد كان Spam فعلاً؟` | No verbal Arabic definition exists. | 4.5 s |
| AR-N3 | AR | Recall | `الـ Recall بتجاوب على سؤال: من كل الإيميلات اللي كانت Spam فعلاً، كام واحد لقيناه؟` | No verbal Arabic definition exists. | 4.5 s |
| AR-N4 | AR | Precision | `الـ Model بيحكم إن الإيميل Spam لما الـ Score يعدي حد معين، وتغيير الحد ده بيغيّر الـ Precision والـ Recall.` | Defines threshold. | 5.0 s |
| AR-N5 | AR | Precision → calibration | `الـ Precision والـ Recall بيحكموا على القرارات عند الحد ده. والـ Ranking معناه ترتيب الأمثلة حسب الـ Score. لكن الـ Calibration بتسأل سؤال تاني: لما الـ Model يقول 0.9، هل هو صح في 90% من الحالات؟` | Defines ranking and calibration; bridges metrics. | 8.0 s |
| AR-N6 | AR | Clustering → neural | `الـ Clustering بيشتغل من غير Labels. لكن لما يكون عندنا Labels وBoundary معقد، فيه أكتر من Model مرن؛ واحد منهم الـ Neural Network.` | Bridges the unsupervised detour. | 7.5 s |
| AR-N7 | AR | Calibration → deployment | `حتى لو الـ Model اتقيّم، لسه Model في Notebook. النشر هو اللي بيحطه قدام مستخدمين حقيقيين، بتأخير وضغط وخصوصية وتغيّر.` | Bridges evaluation to deployment. | 7.0 s |

**Optional P1:** EN-N7 optimizer gloss (“The optimizer is the update rule: it decides how far each weight moves,” 3.5 s) if the network remains before training; EN-N8 similarity gloss (“Here, similar means close in feature space,” 3.5 s) if the visual annotation is not enough; AR-N8 accuracy definition (3.5 s). These are not part of the core count.

### 10.4 New audio replacements

These are existing 42-sentence lines that should be re-recorded only if the block is already being re-recorded. They are **NEW AUDIO REPLACEMENTS**, not additions.

- Arabic dataset: `بيوصفها Features` → `بيتوصف بـ Features` or `بيوصفه Features`.
- Arabic dataset: `إذا` → `لو` where natural.
- Arabic linear regression/leakage: `بنfit/يfit` spoken consistently as English “fit” with an Arabic frame.
- Arabic calibration: `من المرات بين الأمثلة` → a more natural Egyptian phrase.
- Arabic precision/recall/accuracy: formulas → question-led explanation (overlaps AR-N2/N3; if adopted, the old formula sentences are replaced, not added).
- English preprocessing: if the procedure title is kept, replace the data-quality/bias block with procedure lines. The recommended fix is to retitle, not replace.
- Arabic `حدد/صحح/وسجل`: re-record only if listening confirms missing shadda/gemination.

### 10.5 Final split

| Class | English | Arabic |
|---|---:|---:|
| Core existing-audio recuts | ~38 | ~40 |
| Core new-audio sentences | 5 + 1 threshold = 6 | 7 |
| Optional new-audio | 2 glosses | 1 accuracy definition |
| Visual-only changes | 14 shared | 14 shared |
| Audio-mix changes | 4 shared | 4 shared |
| P0 pass net | ~82 sentences | ~83 sentences |

The 85/88 baseline includes the P1/P2 enrichment. The P0 pass removes that enrichment, trims the precision block, and adds the prerequisite definitions, so the net is roughly 82 English / 83 Arabic sentences: 42/41 retained, about 34/35 existing recuts, and 6/7 new sentences. The exact row list is a Phase 4A artifact, not a claim in this report.

---

## 11. Visual continuity plan

The visual review was built on the old order and treated clustering as a branch. The final order removes the branch. The rail is linear:

```
DATA 3 → MODEL 4 → TRAIN 3 → EVALUATE 3 → DEPLOY 1
```

### 11.1 Devices

| Device | What it does | Fixes | Priority |
|---|---|---|---|
| **Five-station rail** | 14 ticks, current tick filled, completed ticks checked; clustering is a normal MODEL tick, not a branch. | “Where am I?”; the old branch conflict. | P0 |
| **Current-beat headline** | Concept focus becomes a small kicker; the current phase cue becomes the dominant line. | 67.9% EN / 72.4% AR stale headline. | P0 |
| **Case-library card** | House table for DATA and simple models; Customers for clustering; split pipeline for leakage; Spam for metrics/calibration/deployment. Explicit switch. | Example resets; “one running example” is not honest across all 14 concepts. | P0 |
| **Carry tab + ghost** | Persistent icon/label in the text column; previous object ghost for 2.5 s. | No shared object across resets. | P0 |
| **Section handoff chip** | During the hold, keep the completed diagram; advance the rail; show `DATA ✓ → MODEL`, etc. | Dead 1.5 s hold; no section handoff. | P0 |
| **Panel-only transition + skeleton** | Keep title/rail/tab; crossfade panel only; pre-build the skeleton at −0.3 s. | White pop; near-empty first word; classification blank. | P0 |
| **Arabic macro mirror** | Translate panel left; text right; rail right-to-left; carry tab right. | Panel-before-text eye path. | P0 Arabic |
| **Current-object highlight** | One subtle highlight per sentence on the named object. | Frozen tails; late-label perception. | P1 |
| **Callbacks** | Reuse the spam card, matrix, loss curve, label strike, customer colors. | 14 unrelated diagrams. | P1 |
| **Completion state** | At the final hold, fill all 14 ticks and set the carry tab to “Service.” | Abrupt ending. | P1 |

### 11.2 What must not reset

- The top title and rule.
- The five-station rail and 14 ticks.
- The carry tab frame and current icon.
- The text-column position/width (left EN, right AR).
- The board color and grid.
- The color semantics: blue = data/action, amber = caution/decision, green = good/clean, red = error/leak.
- The Arabic right margin and internal RTL flow.

The concept-specific panel may reset; the frame around it must not.

### 11.3 Arabic page

The Arabic panel contents are already RTL. The page is not. Translate the panel left by `dx = −0.455` (x 0.50–0.96 → 0.045–0.505); keep the internal arrows and word order. Move the text column right, the rail right-to-left, and the carry tab to the right column bottom. Do not apply a global horizontal flip; that would mirror glyphs and double-mirror the RTL flows. Do not mirror numerals, formulas, or Latin technical terms.

### 11.4 Visual QA gates

- Focus headline remains a verbatim substring of the narration, or use a separate `section_heading` semantic role. Do not change `focus_statement` to a non-verbatim question without updating the QA gate.
- Persistent overlay actions stay out of `event.action_ids`, or end before the concept speech end, or they will fail the post-reveal hold check.
- Re-emit section/carry actions after each concept’s active background so they survive the renderer’s culling, or add a dedicated retention rule.
- The pre-roll fade must finish before the first word. Phase 2 code exists; render inspection is pending.

---

## 12. Implementation order and gates

### Phase 4A — Narrative plan module

1. Approve the five-section order and the P0 runtime.
2. Build `scripts/production_readiness_v6_narrative_plan.py`:
   - imports and reorders the existing immutable `ConceptLesson` objects;
   - adds `SECTIONS`, `CONCEPT_SECTION`, `CONCEPT_DEPENDENCIES`, `TRANSITIONS`, `CASE_LIBRARY`, `FRAME`, and `CLOSING`;
   - does not edit `production_readiness_v3_plan.py`.
3. Generalize the plan shape to N sentences per beat and multi-span beats. The current `ConceptLesson` is a fixed three-element tuple; the new module needs a `NarrativeBeat` with role (`opening`, `lead_in`, `content`, `resolution`, `bridge`, `recap`, `closing`), section, 1–N sentences, and source hints.
4. Freeze the exact row list after source verification.

**Gate:** order, dependency map, and transition table approved before audio or visual work.

### Phase 4B — Existing-audio recut

1. Re-cut the existing setup/resolution sentences from the verified source.
2. Add the existing opening-frame definitions, closing recap, training/validation definitions, and the regression move.
3. Reorder leakage and clustering as whole blocks.
4. Rebuild the verified sentence map and manifest for the new sequence.
5. Verify no duplicate source ranges, no overlap, no omissions, no sentence cuts; ASR-check the new spans.
6. Rebuild the audio masters; no TTS.

**Gate:** every added sentence is EXISTING AUDIO, source-verified, with full Phase 2 alignment evidence; no sentence is cut.

### Phase 4C — New connective narration

1. Approve the exact new lines: EN-N1–N6, AR-N1–N7, optional EN-N7/N8 and AR-N8.
2. Generate only those lines in the approved voices (`af_heart`, `ar-eg-training-8`), with no provider/model change and no paid API call without explicit approval.
3. Manually listen to the new Arabic lines; check register, terminology, and shadda.
4. Recut them into the new timeline; ASR/waveform verify.
5. Do not regenerate the 42 approved sentences unless a replacement is explicitly approved.

**Gate:** new lines pass human Arabic review and content alignment; no unapproved voice change.

### Phase 4D — Visual redesign

1. Add the five-station rail, current-beat headline, case-library card, carry tab/ghost, and section handoff.
2. Add the panel-only transition and pre-built skeleton; remove the classification wipe.
3. Mirror the Arabic page; add visual term glosses.
4. Rebuild captions from the new manifest.
5. Keep focus headlines verbatim or add the separate semantic role.

**Gate:** visual-only changes do not require narration changes; RTL page path reviewed.

### Phase 4E — Render and inspect

1. Render V6 review masters in English and Arabic.
2. Inspect all 14 concepts, the 13 inter-concept boundaries, and the opening and closing cards.
3. Check audio/visual sync, caption sync, Arabic RTL, case card, rail, and the final hold.
4. Run the full tests and the content audit.
5. Only then consider acceptance.

No final video is rendered in Phase 3.

### 12.1 Code surface

| File | Change |
|---|---|
| **New** `scripts/production_readiness_v6_narrative_plan.py` | Reordered concepts; sections, dependencies, transitions, frame, closing, case library. |
| `scripts/build_verified_narration_v6.py` | Add `--plan-module`; accept N rows and multi-span beats; remove the 42/3 hardcodes. |
| `src/ai_video_generator/video/narration_alignment.py` | Add a narrative mode for N rows, roles, and sections; keep the legacy 42-row/3-per-concept validator for V6 reproducibility. |
| `scripts/build_concept_visual_diversity_pilot_v2.py` | Generalize `_timeline`, `_scaffold`, `_schedule_actions`, `_scene`; add section/carry actions. |
| `src/ai_video_generator/video/concept_registry.py` | Add roles/entries for frame, closing, and new beats; keep existing 14 IDs. |
| `src/ai_video_generator/integrations/visual_storytelling.py` | Add `_section_rail`, `_case_card`, `_section_handoff`; reuse `_summary`. |
| `src/ai_video_generator/integrations/deterministic_whiteboard_provider.py` | Optional retention rule for the rail/carry tab; otherwise re-emit per concept. |
| `src/ai_video_generator/video/professional_quality.py` | Separate `section_heading` role from verbatim `focus_statement`. |
| `tests/unit/test_phase4_narrative.py` | New tests: order, DAG, map reorder, section actions, N-row timeline, no new audio in visual-only mode. |

The hardcoded `CONCEPT_FOCUS` map in `build_concept_visual_diversity_pilot_v2.py` overrides the plan’s focus for existing IDs; keep those headlines verbatim or move the override into the new plan module. The 3-sentence assumption is cross-cutting: plan dataclass, V3 span builder, V6 row normalization, V6 expected-text writing, map validators, manifest validator, visual timeline, scaffold, scheduler, and tests. A local change in one layer will fail in another. The implementation must generalize the whole chain or keep the legacy path separate.

---

## 13. Risks and limitations

1. **Runtime contract.** The full plan is at or above 8 minutes English. The P0 pass lands near 7.5–7.7 / 7.0–7.2. If 4.5 minutes is fixed, this plan is the wrong product.
2. **New audio consistency.** New lines must use the same approved voices and style. Any model/provider change is out of scope.
3. **Arabic naturalness.** New Arabic lines need native review; ASR cannot validate register or prosody. If the voice match is poor, prefer visual glosses over a voice mismatch.
4. **Reordering.** Leakage and clustering moves change concept order, `global_index`, manifest order, section labels, and the visual rail. The 42 row ranges are reusable; the map artifact is not valid as-is.
5. **Multi-span beats.** The current builder requires one source file and one continuous span per concept. The new frame, split, validation, training definition, and some data-collection/preprocessing lead-ins cross scenes. The builder must support multi-span beats or the plan must group source-adjacent sentences differently.
6. **Source-candidate accuracy.** The source indices in §10.1 come from the Phase 3 review; each must be re-verified against the new plan module before cutting. English opening and Arabic closing segments may need new alignment evidence.
7. **Visual persistence.** The renderer culls geometry older than the active background. Re-emit section/carry actions per concept or add a retention rule.
8. **Visual QA gates.** A non-verbatim focus headline fails `professional_quality`; persistent overlays can fail the post-reveal hold check. Use separate roles and keep overlays out of `event.action_ids`.
9. **No implementation claim.** Nothing in §10.3 is in the current V6 audio. No V6 video exists. The visual changes are design recommendations.
10. **Genre.** This is a coherent guided explanation, not a full lesson with retrieval and application. If the product is a lesson, add two or three predict/recall moments or a companion practice sheet; otherwise label it an explainer/overview.
11. **Arabic vs English.** Do not rank the languages globally. The two lessons fail differently: Arabic has stronger local coherence in preprocessing and clustering and a more explicit frame; English has stronger definitions but more unresolved exits.

---

## 14. Review reconciliation

| Conflict | Resolution |
|---|---|
| **Order:** the lead plan puts leakage in Evaluation; the initial Phase 3 draft kept it in Data. | Adopt the lead plan: leakage at 11, clustering at 6. The independent review endorses both moves. |
| **Audio policy:** the audio review recommended insert-only Policy A and freezing the 42-row map; this plan moves leakage and clustering. | Adopt Policy B (whole-block permutation), rebuild the map order and timeline, and reuse every concept’s row ranges. Policy A remains the fallback if the reorder is rejected. The audio review’s “two new bridges” count assumes the V6 order; the final bridge locations and count are recomputed in §7 and §10.3. |
| **Neural network:** lead keeps it before training; independent prefers dependency-first after GD. | Keep it at the end of Models, add an optimizer gloss. Dependency-first remains a documented alternative if the gloss is rejected. |
| **New audio count:** Phase 1 estimated 14–21 new sentences; lead estimated 5 EN / 7 AR. | Adopt 6 EN / 7 AR core (lead + threshold). Optional glosses are P1. The 14–21 estimate was not a minimum. |
| **Precision overload:** 11 sentences / 48 s. | Trim the block to 9: drop the separate accuracy definition and the matrix transition. Then add the threshold line, for 10 total. |
| **Deployment + closing:** lead combined them. | Split: deployment 6 sentences, closing 2 EN / 3 AR. |
| **English preprocessing:** title/audio/visual mismatch. | Retitle to “Data quality and bias”; keep the current audio; align the visual. Do not add a procedure unless the title stays. |
| **English close:** “keeps working when the world changes” conflates generalization with drift. | Replace with “Generalization is working on data it has never seen; deployment adds a harder test, because the world changes.” |
| **Visual rail:** visual review used a clustering branch on the old order. | Rebuild as a linear five-station rail matching the final order: DATA 3 → MODEL 4 → TRAIN 3 → EVALUATE 3 → DEPLOY 1. |
| **“Arabic is worse”:** Phase 1 grade gap 2.04 vs 2.18. | Treat it as a failure-mode difference, not a league table. Fix the specific Arabic gaps. |
| **Genre:** lesson vs overview. | This plan is a guided explanation. If a full lesson is required, add retrieval/application or a companion sheet; do not claim the current plan is a full lesson. |

The lesson-review and independent reviews agree on the core direction: keep the 14 concepts, fix the frame, move leakage and clustering, add definitions and bridges, and use visual continuity. The audio review supplies the implementation policy for that direction; the visual review’s rail is rebuilt to match the final order. The disagreements were about allocation, not the need for a coherent spine.

---

## 15. Status

- Phase 3 narrative redesign plan: **complete**.
- Current vs proposed flow: **complete**.
- Concept dependency map: **complete**.
- Transition-by-transition recommendations: **complete**.
- English and Arabic narrative improvements: **complete**.
- Existing-audio vs new-audio split: **complete**.
- New narration implemented: **no**.
- Final V6 video rendered: **no**.
- Overall V6 `/goal`: **open**; Phase 1 and Phase 2 complete, Phase 3 ready for approval, Phase 4 implementation pending.
