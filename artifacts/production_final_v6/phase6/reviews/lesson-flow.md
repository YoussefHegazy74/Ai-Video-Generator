# Phase 6 — Bilingual Lesson-Flow Review

**Date:** 2026-11-27  
**Reviewer:** Phase 6 bilingual lesson-flow reviewer (read-only)  
**Repository:** `/mnt/data/AI-Video-Generation`  
**Scope:** the complete English and Egyptian Arabic lessons as one production workflow; Phase 1–5 reports; Phase 4/5 plans, manifests, visual specs, and the Phase 6 bundle.  
**Constraint:** no TTS, render, source, audio, visual, manifest, or bundle edits. This report is the only file written.

**Final snapshot used:** English 89 sentences / 16 beats / 495.675 s; Arabic 95 / 16 / 445.609 s; Phase 6 bundle `conditional_pass` (no render). The visual specs were rebuilt repeatedly during this review; the final text-fit audit below is pinned to the **09:27 EET** specs. The bundle was rebuilt at 09:22, so its QA summary still predates the final 09:27 visual rebuild. Some Phase 4/5 review addenda cite earlier action times; this review uses the current files and flags where the bundle is stale. Because the visual layer is an active build, treat the visual hashes/status as a snapshot and re-hash before release; the lesson-flow conclusions are driven by the stable manifests and narration.

| Artifact | SHA-256 prefix |
|---|---|
| English manifest | `b0a284348a10bc36…` |
| Arabic manifest | `d13a27d08e381040…` |
| Visual specs | active build, last read 09:27; re-hash at release |
| Phase 6 bundle JSON (09:22) | `3ec1b046f86c88e4…` |

---

## 0. Verdict at a glance

**Lesson-flow verdict: CONDITIONAL PASS** for both languages as **visually supported guided explanations**.  
**Final-release verdict: NO-GO.** No video exists, captions are not built, and several spoken/visual gaps remain. The current 09:27 visual specs pass a read-only premium text-fit audit at 960×540, 1280×720, and 1920×1080, so the earlier text-fit blocker is resolved at audit level; frame acceptance remains unverified. Text actions carry `expires=true` and the renderer now honors `end_fraction`, so the earlier expired-action stacking defect is also addressed in source.

The macro problem is fixed. Both lessons now share one 16-beat, five-section, 14-concept spine; both have a frame and a closing; leakage is in Evaluation; clustering is in Models; the training loop has an update and a repeat; deployment has a lifecycle. The lessons are no longer 14 three-sentence islands.

The remaining problem is local. English still has a weak collection→quality backtrack, no spoken labels-return bridge from clustering to neural networks, an unresolved gradient-descent exit, a visual-only calibration→deployment seam, and a closing that answers the opening question only on screen. Arabic has a strong teacherly frame and closing, but its metrics, calibration, and deployment definitions are visual-first; the clustering→neural bridge is missing; and the classification definition has no panel object for about 8.8 seconds while the case card stays on the house table.

Two of the local gaps are visual rather than verbal: the Arabic classification definition (s2) is heard over a blank panel, and Arabic preprocessing shows an imputed `6` that the audio never names. Those are fixable without TTS, but they are real support gaps, not polish.

The two lessons are coherent as **two localized guided explanations on one spine**. They are not equivalent as a **bilingual lesson pair**: an English listener hears definitions that an Arabic listener only sees. That is acceptable only if the product is labeled a guided explainer and the visual glosses are verified in a render. It is not acceptable if the claim is “definition-complete lesson” or “audio-only lesson.”

| Decision | Verdict |
|---|---|
| Ship the final bilingual video now | **NO-GO** |
| Render a review cut after the visual/audio fixes | **CONDITIONAL GO** |
| Call the current cut a definition-complete lesson | **NO** |
| Call it a visually supported guided explainer | **YES, with caveats** |
| Force identical English/Arabic sentence counts | **NO NEED** |

---

## 1. Evidence and method

Read in full: `PHASE_1_ROOT_CAUSE_AUDIT.md`, `PHASE_2_AUDIO_CONTINUITY_REPAIR.md`, `PHASE_3_NARRATIVE_COHESION_PLAN.md`, `PHASE_4_ARABIC_COHESION.md`, `PHASE_5_ENGLISH_COHESION.md`, the Phase 4/5 manifests, visual specs, scene specs, and lesson/audio/visual review addenda, plus `phase6/bundle/bilingual_bundle.json` and `.md`. The Phase 6 `visual-continuity.md` and `independent-integration.md` reviews are used as corroboration for scene-support and render-contract findings; their action timings agree at the sentence level, but their visual hashes and text-fit counts predate the final 09:27 rebuild. The bundle's QA summary is from the 09:22 build and also predates the 09:27 visual rebuild, so it is used for structure only.

Independently checked without modifying anything:

- sentence count, source-reference uniqueness, monotonic timing, and beat boundaries in both manifests;
- the 16-beat order, section shape, and per-beat sentence/runtime balance;
- every `focus_statement` headline's start/end offset against its sentence;
- the visual actions for the known residual scenes: English linear regression, English/Arabic classification, training, deployment, and closing;
- the caption builder against the current manifests, to test whether captions would follow the master clock;
- the Phase 6 bundle's QA summaries and blockers.

At 09:27, a direct `audit_scene_text()` on both scene specs returns 245 English / 237 Arabic text records with no exception at 960×540, 1280×720, and 1920×1080. This supersedes the earlier 317/358 and 56/31 text-fit counts. The specs mark the sentence headlines `expires=true`, and the renderer's `_draw_actions()` now filters by `end_fraction`, so the earlier expired-action stacking defect is addressed in source. This proves authored text fit and expiry; it does not prove bidi shaping or frame output.

Sentence integrity is preserved: **English 89/89 and Arabic 95/95 unique source references**, monotonic timestamps, no duplicate sentence text, no cut warnings, and the final sentence ends 0.300 s (EN) / 0.400 s (AR) before the master end. The V5 sentence-misalignment failure is not reintroduced at the source level.

Not performed: human listening, pronunciation scoring, or a render. Arabic shadda/register and English prosody remain listening items. Visual findings are based on the specs and action timings, not pixels.

---

## 2. What changed since the Phase 4/5 reviews

The review trail contains several stale snapshots. This matters because some earlier findings are now fixed, and some current findings are not in the bundle blockers.

| Earlier finding | Current status |
|---|---|
| English 88 sentences / 497.895 s | **Superseded.** Current build is **89 / 495.675 s**; it includes the linear-regression introduction and the training-definition move. |
| Arabic 91 sentences / 412.722 s | **Superseded.** Current build is **95 / 445.609 s** with the opening, classification, training, and closing additions. |
| Focus headlines are truncated with ellipses | **Resolved at spec level.** The current 09:27 specs use full-sentence headlines, including both closing lines; there are **0 ellipsis** actions. Headline start offsets are ≤0.27 s EN / ≤0.19 s AR, end offsets are 0.00 s, and the 09:27 premium text-fit audit passes at 960/1280/1920. |
| Arabic ranking gloss arrives late | **Resolved at spec level.** `Ranking = ترتيب حسب الـ Score` is placed at the calibration opener, not 9.5 s later. |
| Arabic deployment has no Traffic label | **Resolved at spec level.** `Traffic = طلبات` is in the service gloss; the audio also says Traffic. The spoken deployment definition/bridge is still missing. |
| English training labels are one sentence early | **Superseded in the current spec.** Loss, random, batch/forward, backward, update, and repeat are now sentence-anchored; the repeat label is about 0.9 s early, not a full sentence. Old deployment chips still compete. |
| English precision cards lead the formulas | **Superseded in the current spec.** The metric cards are now at the formula sentences; `Cutoff` remains a visual-only term. |
| Phase 6 bundle Markdown section table is off by one | **Fixed at 09:03; current bundle rebuilt at 09:22.** The table maps data to three beats, model to four, train to three, evaluate to three, and deploy to one. The 09:22 bundle predates the 09:27 visual rebuild, so its QA summary is stale. |
| Arabic classification geometry is still early | **Superseded at action level in the current spec.** Axes/line are 136.2–138.3 s in s3, boundary 148.86 s in s5, shapes 153.7 s in s6. New issue: the s2 definition panel is blank from 127.5 to 136.2 s. |

The current bundle still has one misleading QA signal: both professional summaries report **`text_records: 0`**. The specs contain 190 English and 180 Arabic `write_text` actions, so the professional gate inspected no text. Its `ellipsis: 0` result is therefore not evidence that the headline layer fits or renders. The 09:27 direct audit does pass at three profiles; that supersedes the earlier text-fit failures. Do not cite the bundle's four structural gates as text or render acceptance; cite the current audit and a frame.

The earlier scene-title-band failure is also superseded by the 09:27 rebuild: `audit_scene_text()` now passes with `show_scene_title=True` at 960/1280/1920. Frame-level title overlap and bidi shaping remain render checks, not proven defects; sentence headlines expire by design.

---

## 3. Per-language flow

### 3.1 English

| # | Beat (time; sentences) | Builds on | What it establishes | Example / callback | Entry seam | Flow verdict |
|---:|---|---|---|---|---|---|
| 0 | Opening (0:00–0:20; 3) | — | Examples → model → generalization hook | House hook | Cold open; title carries the thesis | Clear direction; thesis implicit |
| 1 | Dataset (0:20–0:48; 5) | Model | Dataset, sample, feature, label, supervised learning | House price; spam label | Hook → definition (0.51 s) | Good definition chain |
| 2 | Data collection (0:48–1:18; 6) | Dataset/model | Workflow, target, collection, inspection, split, validation | House table implied | Label → workflow | Good; forward terms (architecture, learning rate, early stopping) |
| 3 | Data quality and bias (1:18–1:40; 5) | Collection | Quality, label/feature errors, season shift, scope | House table; summer/winter | Hard cut from validation; “Back to inspection” chip | Seam: temporal backtrack; bias never defined |
| 4 | Linear regression (1:40–2:15; 7) | Dataset/split | Regression, table, label, split, fit, MAE | House table; C1 | “Clear scope…” principle | Narration good; panel is a chart, not a table |
| 5 | Classification (2:15–2:42; 4) | Regression | Category, same dataset, price band, boundary | House/Spam | MAE → category | Good narration; visual mixes price and spam |
| 6 | Clustering (2:42–3:06; 5) | Classification labels | Unsupervised learning, similarity, customers, analyst | Customers | Boundary → no labels | Good; similarity gloss present |
| 7 | Neural network (3:06–3:32; 6) | Clustering/classification | Network, weights/biases, forward, backprop, optimizer, cycle | Model | Hard cut from analyst; no labels-return bridge | **Seam:** EN-N2 missing |
| 8 | Training loop (3:32–4:05; 8) | Neural network | Training definition, loop, loss, batch, update, repeat | Model/loop | Cycle → training definition | Strong; loop complete |
| 9 | Gradient descent (4:05–4:33; 5) | Training | Loss recap, slope, learning rate, too large/too small | Loss curve | Repeat → loss recap | Good start; **unresolved exit** (no schedule) |
| 10 | Overfitting and generalization (4:33–5:13; 6) | Training/learning rate | Overfit, underfit, capacity, generalization, central goal | Validation curve | Hard cut from too-small; no diagnostic bridge | Seam; block itself strong |
| 11 | Data leakage (5:13–6:04; 7) | Split/validation/training | Evaluation contract, test set, reuse, definition, examples, pipeline, consequence | Clean split | “Therefore” from central goal | Strong |
| 12 | Precision and recall (6:04–6:58; 10) | Classification/leakage | Matrix, 100 emails, counts, definitions, formulas, accuracy | Spam | Consequence → matrix | Strong; threshold visual-only |
| 13 | Calibration (6:58–7:21; 3) | Metrics | Definition, ranking contrast, why it matters | Spam | Accuracy caveat → calibration | Strong |
| 14 | Deployment and monitoring (7:21–8:01; 7) | Evaluation | Definition, concerns, logging, drift, decay, retraining, rollback | Service | Hard cut from calibration; no bridge | Good block; weak seam |
| 15 | Conclusion (8:01–8:16; 2) | All | Larger-model caution, production goal | Service; visual recap | Rollback → caution | Natural, but no spoken recap/callback |

**Where the English flow still breaks**

1. **Collection → data quality (P1).** The learner hears split and validation, then the lesson goes back to quality and bias. The visual chip “Back to inspection: quality before split” acknowledges the backtrack, but the audio does not. The block also promises “bias” and never defines it. Fix: move quality before split, or add one spoken “inspection is a zoom-in” line; add a bias gloss.
2. **Clustering → neural network (P1).** The lesson jumps from “the analyst interprets the clusters” to “a neural network is a flexible model.” It never says labels return or that the boundary is too complex for a line. The case card switches Customers → Model and the rail stays MODEL, but the concept is not explained. This is EN-N2, still visual-only. It is the most visible remaining conceptual gap.
3. **Gradient descent → overfitting (P1).** Gradient descent ends on “too small, stable but slow, may appear stuck,” then overfitting starts with a definition. There is no “a falling training loss can still mean memorization” bridge, and the existing learning-rate schedule sentence is not used. The learner gets two failure modes but no resolution. Fix: add the existing schedule sentence (`scene-003/seg-2[7]`) or a visual schedule card, plus a one-line diagnostic bridge.
4. **Calibration → deployment (P1).** “When the probability itself drives a decision, calibration matters” is followed by “Deployment is where the lesson becomes operational.” The deployment definition is a good topic sentence, but the jump from evaluation to operations is not explained. EN-N5 is not recorded; the section handoff and service card carry it. Acceptable for a guided explainer, weak for a lesson.
5. **Closing (P1).** The audio is two aphorisms: a caution about larger models and high scores, then “the goal is not a model that never changes; it is a system that detects change and responds safely.” It is a natural close, but it does not return to the opening “new house” or say “generalization.” The visual title, case detail, and now-complete closing headlines do; the audio does not. The remaining gap is the spoken callback and the first sentence’s visual (the workflow recap appears there), not the headline text. Fix: add the existing generalization definition or EN-N6 before the final line; move the workflow recap to the second sentence or add a thesis card for the first.
6. **Bias is named, not taught (P1 content).** “Data quality and bias deserve as much attention…” is followed by label errors, missing features, and summer/winter photographs. None of those is connected to the word “bias.” Later, “Bias = offset” appears in the neural block, a different sense. The learner meets the same word twice without a distinction. Fix: add a visual gloss (“bias in data = systematic error from sampling, labels, objectives”) and distinguish neural bias as an offset.
7. **Three-way split vs two-way example (P2).** Data collection defines training, validation, and test. Linear regression says “We split the rows into a training set and a test set.” Arabic adds a reconciliation chip; English does not. Add the same chip or use a three-way split in the example.
8. **Audio rhythm inversion (P1 audio).** English run joins have a median of 1.005 s; beat joins have a median of 0.710 s. The lesson pauses longer inside a beat than between beats, so a definition → table join can feel like a bigger break than data → model. It does not cut speech, but it works against the “one explanation” feel.
9. **Opening visual (P1 support).** The panel is a single house with exact prices. The narration’s key claim is “does not memorize one house; it learns a relationship that can be applied to another house,” but no second/unseen house appears. Add a second house or a transfer arrow so the visual states the thesis, not just the dataset.
10. **Closing visual (P1 support).** The five-stage workflow draws during “A larger model is not automatically better.” It recaps process, not the caution. Move the workflow to the second sentence or add a thesis/evidence card for the first.
11. **Two long headlines (render check).** `en-12` s5 and `en-14` s1 are the longest headline actions; they pass the 09:27 text-fit audit, but they need a frame check for clipping and line breaks. Do not reintroduce ellipses to make them fit.

### 3.2 Arabic (Egyptian)

| # | Beat (Arabic label; time; sentences) | Builds on | What it establishes | Example / callback | Entry seam | Flow verdict |
|---:|---|---|---|---|---|---|
| 0 | Opening — الإطار (0:00–0:22; 5) | — | Welcome, generalization hook, quality, model, training | House hook | Cold open with welcome | Clear teacherly frame; model/training before definitions |
| 1 | Dataset — الـ Dataset (0:22–0:41; 5) | Model | Dataset question/definition, sample, feature, label | House | “طيب إيه هو الـ Dataset؟” | Good; `بيوصفها` is P2 |
| 2 | Data collection — جمع البيانات (0:41–1:09; 6) | Dataset/model | Workflow, target, collection, inspection, three split roles | House | Workflow question | Good; roles defined once |
| 3 | Data preprocessing — تجهيز البيانات (1:09–1:34; 4) | Collection | Principle, missing/outliers, small data, inspect/document | House; structured/unstructured chip | “كل نوع…” | Good; “each type” antecedent is weak |
| 4 | Linear regression — الانحدار الخطي (1:34–2:05; 8) | Dataset/split | Regression, house table, features, label, split, fit, MAE | House table | “تعالوا نشوف مثال بيت عملي” | Strong; split reconciliation chip |
| 5 | Classification — التصنيف (2:05–2:38; 6) | Regression | Same dataset, definition, regression contrast, noise, boundary, shapes | House; spam boundary | MAE → same dataset | Strong narration; case card mismatch |
| 6 | Clustering — التجميع (2:38–3:04; 5) | Classification labels | Unsupervised, similarity, customers, analyst, caveat | Customers | Boundary → no labels | Good |
| 7 | Neural network — الشبكة العصبية (3:04–3:37; 7) | Clustering/classification | Network, units, weights/bias, architecture, forward/backprop/optimizer | Model | Hard cut from clustering caveat; no labels-return | Seam; weights used before definition |
| 8 | Training loop — حلقة التدريب (3:37–4:09; 8) | Neural network | Frame, loss, mini-batch, random weights, batch/forward/loss, backprop, update, repeat | Model | Optimizer/cycle → loop | Complete; frame-to-loop delay |
| 9 | Gradient descent — التدرج (4:09–4:37; 6) | Training | Loss recap, slope, learning rate, too large/too small, schedule | Loss curve | Repeat → loss recap | Strong; resolves |
| 10 | Overfitting and generalization — الإفراط والتعميم (4:37–5:10; 7) | Gradient | Diagnostic curve, overfit, underfit, capacity, generalization, goal | Validation curve | “Training curve is a diagnostic” | Strong in and out |
| 11 | Data leakage — تسريب البيانات (5:10–5:49; 6) | Split/validation/training | Contract, test reuse, definition, examples, clean pipeline, consequence | Clean split | “عشان كده” | Strong |
| 12 | Precision and recall — الدقة والاستدعاء (5:49–6:21; 8) | Classification/leakage | Matrix, 100 emails, counts, formulas, accuracy | Spam | “خلينا نحسب…” | Good; visual-first definitions |
| 13 | Calibration — المعايرة (6:21–6:46; 5) | Metrics | Calibration/ranking, 0.9 example, ranking contrast, why, reliability | Spam | Accuracy → calibration | Good; ranking gloss at first use; audio-only gap |
| 14 | Deployment — النشر والمراقبة (6:46–7:11; 5) | Evaluation | Concerns, logging, drift, decay, retraining | Service | Hard cut; no spoken definition | Weak seam; camera example orphan |
| 15 | Closing — الخلاصة (7:11–7:26; 4) | All | Recap, generalization, quality/bias/monitoring, thanks | Service; workflow recap | Retraining → “خلاص” | Strong; answers the opening |

**Where the Arabic flow still breaks**

1. **Opening order (P2, with one P1 edge).** The hook at 1.94 s uses `الـ Model` before the model definition at 11.43 s; the training definition at 16.17 s uses `Parameters` and `Labels` before the dataset defines the label at 35.68 s. The hook works as a preview, but the training definition is a forward reference. English moved its training definition to the training loop; Arabic kept it in the opening. Fix: move the training definition to the training block, or add a visual gloss for parameters/labels at first use.
2. **Collection → preprocessing (P2).** `كل نوع ليه Preprocessing مختلف` has no antecedent for “each type.” The visual chip “Structured: جداول · Unstructured: صور/نصوص/صوت” supplies it, but the audio alone does not. Add a noun (“each type of data”) or keep the chip as the intended gloss.
3. **Classification case card (P2, visual).** The narration is now the right sequence: same-dataset bridge → definition → regression contrast → noise → boundary → shapes. The case card stays `جدول البيوت` while the boundary labels are `Spam` and `إيميل عادي`. The English card is `House / Spam`; Arabic should be `بيت / Spam` or switch at the boundary. The visual is otherwise sentence-anchored in the current spec: regression plot in s3, boundary line/labels in s5, shapes in s6.
4. **Clustering → neural network (P1).** The caveat about bad features/distance is followed by “the neural network is a flexible model.” There is no “labels return; the boundary is too complex for a line” bridge. AR-N3 is the core missing line. The 0.79 s join is healthy, so this is a semantic gap, not an audio cut.
5. **Calibration ranking (P1 audio-only).** The opener still says `الـ Calibration سؤال مختلف عن الـ Ranking` before Ranking is defined in speech. The visual gloss `Ranking = ترتيب حسب الـ Score` is now at the first use, so the on-screen learner is covered. The audio-only learner is not. AR-N6 or an explicit acceptance of visual-first ranking is required.
6. **Deployment (P1).** The block still starts with `النشر بيضيف Latency وTraffic وPrivacy وMonitoring`, a concerns list, not a definition of serving. The service card, API path, `Traffic = طلبات`, and the section handoff carry the definition visually. There is no spoken calibration→deployment bridge (AR-N7). The camera-quality drift example has no camera model anywhere else; it is a generic example, weaker than English’s transaction/service case.
7. **Two hard section joins (P1 conditional).** Opening→dataset is 0.32 s and overfitting→leakage is 0.335 s, below the shortest natural pause (0.35 s). The six section handoff chips exist, but the audio alone would fail these two. Fix with source room tone or accept the rendered section cards; do not add synthetic silence.
8. **Metrics definitions (P1 audio-only).** Precision, recall, and threshold are carried by formulas and visual question chips. The matrix and chips are well placed; the audio does not define the terms in words. AR-N4, AR-N5, and AR-N5b are the spoken upgrades. For a visually supported guided explainer this is acceptable; for an audio-only lesson it is not.
9. **Naturalness (P2).** `بيوصفها Features`, `إذا`, `الـ Data الصغيرة`, `بنfit … ونتوقع`, `Surface معقد`, and `التuning` remain. They do not break comprehension, but they are the expected native-listening cleanup if a block is re-recorded.
10. **Classification definition panel (P1 support).** After the title ends at 127.47 s, the panel is empty until 136.17 s. The s2 definition (`الـ Classification بيتوقع فئة…`, 129.15–135.69) has no category/task object. Add the spam/cat/dog/risk cards at s2; the boundary geometry is now correctly placed in s5.
11. **Preprocessing imputation (P1 unspoken visual).** The panel shows a `6` at 78.37–78.92 and 80.16–80.71 s; the audio only says missing values and outliers must be treated. Remove the value, label it as an example, or narrate it. This is the one place the visual implies a procedure the voice does not teach.
12. **Old precision/deployment cards (P2 timing).** Old precision cards at 351.98/354.47 s and old deployment chips at 424.41–427.29 s compete with the new sentence-anchored chips. Remove or retime them so the screen has one object per idea.

---

## 4. Cross-language comparison

### 4.1 The shared spine is real

Both lessons use the same 16 beat IDs in the same order:

```
FRAME → DATA 3 → MODEL 4 → TRAIN 3 → EVALUATE 3 → DEPLOY 1 → CLOSING
```

Both have 14 concept ticks, a five-station rail, six section handoffs, and the same case-library structure (house, customers, model, clean split, spam, service). The only intentional role difference is the DATA third beat: English is a **rationale** (“Data quality and bias”), Arabic is a **procedure** (“تجهيز البيانات”). That is a localization choice, not a parity defect.

### 4.2 Depth and runtime are not identical, and should not be

| Section | English sentences | English seconds | Arabic sentences | Arabic seconds |
|---|---:|---:|---:|---:|
| Frame | 3 | 19.760 | 5 | 21.539 |
| Data | 16 | 80.105 | 15 | 72.690 |
| Model | 22 | 112.360 | 26 | 122.600 |
| Train | 19 | 100.400 | 21 | 92.770 |
| Evaluate | 20 | 127.970 | 19 | 96.400 |
| Deploy | 7 | 40.845 | 5 | 25.275 |
| Closing | 2 | 14.235 | 4 | 14.335 |
| **Total** | **89** | **495.675** | **95** | **445.609** |

The sentence counts differ by six, but the runtime differs by 50.1 s. Arabic has more, shorter sentences; English has longer clauses and more run joins. The section balance is similar, but the depth profile is not:

- English spends **128 s / 20 sentences** on Evaluation; Arabic spends **96 s / 19**. English gives spoken definitions of precision, recall, and the confusion matrix; Arabic gives a compact worked example with visual definitions.
- English spends **41 s / 7 sentences** on Deployment; Arabic spends **25 s / 5**. English has a spoken deployment definition and lifecycle; Arabic has a visual service card and a shorter list.
- Arabic spends **123 s / 26 sentences** on Models; English spends **112 s / 22**. Arabic gives classification and neural networks more room; those are among its strongest blocks.
- English’s **40 source runs** vs Arabic’s **33** helps explain the English run-join inversion: more intra-beat joins, and a 1.0 s median run join.

This is a legitimate localization difference. Do not force identical sentence counts or identical beat durations. Do align the **learning outcomes and first-use definitions**.

### 4.3 Definition and example parity

| Learning move | English | Arabic | Parity read |
|---|---|---|---|
| Model definition before hook | Yes (7.8 s, then 13.4 s) | No (hook 1.9 s, definition 11.4 s) | Arabic P2 preview; acceptable |
| Training definition before labels/parameters | Yes, in training block after labels/weights | No, in opening at 16.2 s before labels (35.7 s) and parameters (194.2 s) | Arabic P1/P2 forward reference |
| Dataset/sample/feature/label | Spoken | Spoken | Parity |
| Split/validation/test | Spoken; two-way example unreconciled | Spoken; three roles + reconciliation chip | English P2 |
| Classification definition | Spoken, definition-first | Spoken, bridge then definition | Parity with a bridge caveat |
| Classification definition visual support | Category cards then boundary | `s2` panel blank 127.5–136.2 s; boundary in s5 | Arabic P1 support gap |
| Clustering “without labels” | Spoken | Spoken | Parity |
| Clustering → neural bridge | Missing (EN-N2) | Missing (AR-N3) | Shared gap |
| Loss/loop/update/repeat | Spoken | Spoken | Parity; Arabic frame delay |
| Gradient schedule/resolution | Missing | Present | English P1 |
| Overfitting/capacity/generalization | Spoken | Spoken | Parity |
| Leakage contract/examples | Spoken | Spoken | Parity |
| Precision/recall definitions | Spoken | Formulas + visual question chips | Arabic P1 audio-only |
| Threshold | Visual only | Visual only | Shared visual-first limitation |
| Calibration/ranking | Spoken definition + visual ranking | 0.9 example + visual ranking; opener uses Ranking | Arabic P1 audio-only |
| Deployment serving | Spoken definition | Visual service card | Arabic P1 audio-only |
| Closing generalization | Visual only | Spoken | English P1 |
| Bias | Named, not defined | Named in closing, not defined | Shared content gap |

### 4.4 Bilingual coherence verdict

**Coherent as two localized guided explanations on one spine. Not equivalent as a bilingual lesson pair.**

The structure, order, case library, rail, handoffs, and visual grammar are aligned. The scripts are not translations, and that is the right choice: Arabic preprocessing, classification, and calibration use different source windows and sound more natural for it. The cost is that the two lessons teach at different depths. An English listener hears precision, recall, threshold-adjacent, calibration, and deployment definitions; an Arabic listener sees several of them only on the board. Conversely, Arabic closes the loop in words (“التقييم على Data جديدة…”) while English closes it on screen.

That is acceptable if the package is explicitly sold as a **visually supported guided explainer** and the Arabic visual glosses are frame-verified. It is not acceptable if the package claims to be the same definition-complete lesson in two languages, or if it is released as audio-only.

---

## 5. The eight review questions

### 5.1 Does each language open with a clear direction and close naturally?

**English: yes for direction, partial for closure.** The opening moves from “instead of writing every rule by hand” to a model definition to “the model does not memorize one house.” The title “From examples to generalization” states the through-line. The close is natural and well written, but it is a caution plus a production goal, not a spoken return to the opening question. The visual recap and “Generalization” chip carry the callback; the audio does not.

**Arabic: yes, more clearly than English.** Welcome → “the model does not memorize one house” → quality → model → training → “what is the dataset?” is a teacherly frame. The close returns to new data, generalization, quality/bias/monitoring, and thanks. It answers both halves of the opening. This is the stronger closure of the two.

### 5.2 Does each concept build on previously introduced knowledge?

**At the macro level, yes.** The two old prerequisite inversions are fixed: leakage follows the split, validation, training, and generalization; clustering follows classification and precedes the neural network. Training has a definition before its loop, loss before gradient descent, and generalization before evaluation.

**At the local level, no in five places.** Arabic training is defined before labels/parameters; Arabic weights are used before their definition; English validation names architecture/learning rate/early stopping before those terms; English data quality backtracks after the split; Arabic calibration names Ranking before its spoken definition (the visual gloss is synchronous). None of these is a P0 content break, but they are the remaining dependency debt.

### 5.3 Are examples introduced before use and called back where useful?

**Mostly yes.** The house appears in the opening hook, the dataset price example, the linear-regression table, and the classification price band. Spam appears in the label definition, classification, precision/recall, and calibration. Customers appear in clustering. The service/transaction case appears at deployment with a service card. The callbacks are real, not decorative.

**The exceptions are specific.** Arabic classification keeps the house-table case card while the boundary labels are Spam/Ordinary; English uses House/Spam, Arabic does not. Arabic deployment uses a camera-quality drift example with no prior camera case. English deployment replaces the camera with transaction drift, which is coherent with the service case. English opening shows a single house with exact prices, so the panel illustrates the dataset but not “applies the relationship to another house.” English closing mentions “a model that never changes” but not the “new house” that opened the lesson; the visual “Generalization” chip is the only callback.

### 5.4 Are transitions explanatory rather than repetitive templates?

**The spoken transitions are explanatory.** There is no generic “now let’s move on” chain. Arabic uses teacherly markers (`طيب`, `تعالوا`, `خلينا`, `عشان كده`, `خلاص`). English uses topic sentences and “therefore” at the evaluation entrance. The bridges that exist are content bridges: regression → classification, classification → no labels, training → loss, overfitting → evaluation.

**The visual handoffs are uniform by design.** All six are the same `SECTION ✓ → NEXT` template, 1.19 s each. That is a structural signpost, not an explanatory transition; it is acceptable as a rail device, but it does not replace the missing spoken bridges. The hard seams are content gaps, not template fatigue.

**The remaining hard seams:** English collection→quality, clustering→neural, gradient→overfitting, calibration→deployment, and closing; Arabic clustering→neural, calibration ranking/definition, and deployment definition/bridge. Arabic also has two sub-natural section joins.

### 5.5 Are there scenes that still feel standalone?

**English, five seams (plus two visual-support gaps):** data quality (backtrack after split), clustering→neural (no labels-return), gradient→overfitting (no diagnostic bridge and no schedule), calibration→deployment (no bridge), closing (no spoken recap). The first and second are the most noticeable; the opening single-house panel and the closing workflow recap are the additional visual-support gaps.

**Arabic, five:** clustering→neural (no bridge), calibration (Ranking is visual-only at first use), deployment (concerns list, no spoken serving definition, camera orphan), classification (the s2 definition is heard over a blank panel), and the two short section joins (opening→dataset, overfitting→leakage). The Arabic closing is not one of them; it is a genuine synthesis.

**The render layer can make this worse.** The whole-frame fade washes out the rail, case card, and headline at boundaries, and the section handoff chips overlap the first sentence by roughly 0.8–1.4 s. Until the fade is panel-only and the handoffs expire at speech onset, the visual continuity devices will not do their job even though the script is connected.

### 5.6 Known residuals

See the dedicated table in §6.

### 5.7 Is the bilingual integration educationally coherent without forcing identical sentence counts?

**Yes in structure; no in spoken completeness.** The 16-beat, five-section, 14-concept spine is shared. The sentence counts (89 vs 95) and runtimes (8:15.7 vs 7:25.6) are not forced, and that is correct. The lessons are localized, not translated.

The coherence limit is definition parity. English audio-only learners get the metrics and deployment definitions; Arabic audio-only learners get formulas and visual chips. If both are labeled guided explainers and the visuals are verified, the package is coherent. If the claim is “the same definition-complete lesson in two languages,” it is not.

### 5.8 Remaining blockers vs acceptable guided-explainer limitations

See §7.

---

## 6. Known residual check

| Residual | English | Arabic | Status / evidence |
|---|---|---|---|
| **Classification opener** | Definition-first, good | Bridge → definition → regression contrast → noise → boundary → shapes | **Resolved in narration.** The old regression-like opener is gone. Remaining Arabic case card is `جدول البيوت`, not `بيت / Spam` (P2 visual). |
| **Training update/repeat** | 8-sentence loop; update and repeat present | 8-sentence loop; update and repeat present | **Resolved in audio and action timing.** Arabic frame-to-loop delay is about 14.5 s (P2 pacing); English repeat label is ~0.9 s early (minor). |
| **Deployment traffic** | Spoken “latency, traffic, privacy, monitoring”; Traffic chip | Spoken “Latency وTraffic…”; `Traffic = طلبات` gloss | **Resolved as a label and audio mention.** Arabic still lacks a spoken deployment definition/bridge (P1); camera drift is an orphan example (P2); old deployment chips still compete (P2). |
| **Focus headlines** | Full-sentence headlines, including both closing lines; 0 ellipsis; exact expiry; 09:27 premium fit passes | Full-sentence headlines; 0 ellipsis; exact expiry; 09:27 premium fit passes | **Resolved at spec level.** The bundle's professional gate inspected `text_records: 0`, but the direct 09:27 `audit_scene_text()` passes at 960/1280/1920. Frame-level bidi and clipping remain render checks; expiry is encoded and honored. |
| **Mixed labels / caption breaks** | `optimiser` vs `Optimizer`; `Bias = offset` vs data bias; `Target` vs `Label`; closing recap `Define/Data/Train/Test/Deploy` vs rail | English-only chips (`Training · Validation · Test`, `Rollback`), case card mismatch, 85/95 mixed-script headlines, RTL equations and `→` handoff arrow | **Partial/open.** Headline ellipses are fixed. Captions are not built; `build_caption_cues()` ignores absolute master starts and would end 43.0 s EN / 37.7 s AR early, with mid-phrase splits (e.g. “it learns a / relationship…”). Arabic equations such as `الـ Precision = 15 ÷ 20 = 0.75` are set RTL and need a bidi render check; the handoff arrow `→` can read backwards in RTL. |
| **English linear table** | Narration now says “Here is a concrete first pass” and “The table has one row per house” | Arabic also chart-first, but has table/house detail chips | **Narration resolved; visual open.** The English panel is still a scatter/line chart with `Train 80%`, points, fit line, and MAE; there is no table/row/feature/label object. This is the main remaining visual P0. |
| **Classification boundary** | Boundary sentence and line + Spam/Ordinary points present | Boundary line/labels now at s5 in the current spec; s2 definition panel blank 127.5–136.2 s | **Narration resolved; visual partial.** English draws the boundary over the price-band/task-card panel; price ticks and task cards still leak. Arabic timing is anchored, but the definition has no visual object and the house case card remains. |
| **Arabic classification definition** | n/a | No panel object during s2 (129.15–135.69); title ends 127.47, next object 136.17 | **P1 support gap.** Add the spam/cat/dog/risk category cards at s2. This is the special-attention concept; a blank panel during its definition is not acceptable for a polished lesson. |
| **Arabic preprocessing imputation** | n/a | `6` at 78.37–78.92 and 80.16–80.71 s; audio says “missing values and outliers must be treated” | **P1 unspoken visual.** Remove the value, label it as an example, or narrate it. It implies a procedure the voice does not teach. |
| **English opening visual** | Single house with exact prices; no second/unseen house | Generalization bars (0.95/0.72) are illustrative but not spoken | **P1 support gap.** Add a second house or transfer arrow so “does not memorize one house” is visible; the English panel currently states the dataset, not the thesis. |
| **English closing** | Title fixed to “Conclusion: generalization in a changing world”; full closing headlines and visual recap present | Strong spoken recap + generalization + thanks | **English partial.** No spoken generalization callback; the first closing sentence is not visualized (workflow recap appears instead). The headline text is now complete. Arabic passes. |
| **New: English bias gap** | “Data quality and bias” names bias but never defines it; later “Bias = offset” is a different sense | Arabic closing names Bias but does not define it | **P1 content polish.** Add a data-bias gloss and distinguish the neural sense. |
| **New: English gradient exit** | Ends on too-small; existing schedule sentence unused | Has `Learning Rate Schedule` and resolves | **P1.** Add the schedule or a visual schedule card; otherwise the block ends on a failure mode. |
| **New: split reconciliation** | Three-way contract, two-way example, no chip | Three-way contract, two-way example, reconciliation chip | **English P2.** Add the Arabic-style chip. |
| **New: audio rhythm** | Run-join median 1.005 s > beat-join median 0.710 s | Healthy join hierarchy; two hard section joins | **English P1 audio; Arabic P1 conditional.** Fix joins or sign exceptions. |

---

## 7. Remaining blockers vs acceptable guided-explainer limitations

### 7.1 Release blockers

| Blocker | Language | Evidence | Why it blocks | Required action |
|---|---|---|---|---|
| **No rendered video / frame acceptance** | EN/AR | No Phase 4/5/6 video; bundle says “no render”; visual QA is structural | A video product cannot be accepted without a video | Render a review master, inspect all 16 beats and 15 boundaries |
| **Frame-level visual acceptance not run** | EN/AR | The 09:27 text-fit audit passes at 960/1280/1920, but no frame exists; bidi shaping, title overlap, actual rendered fit, and the whole-frame fade/carry/skeleton are unverified | Text fit passing is not pixel acceptance | Render and inspect the frames; add a frame-level text gate; confirm panel-only fade/carry behavior |
| **Captions absent / builder drift** | EN/AR | No caption/subtitle artifact; `build_caption_cues()` ends 43.0 s EN / 37.7 s AR early; mid-phrase splits | A captioned release would be out of sync and hard to read | Build cues from absolute `master_start_seconds`; clause-aware 2–3 line rules; or explicitly drop captions |
| **English linear panel is chart-first** | EN | No table/row/feature/label object; `Train 80%` and `10.3k` appear early; bundle lists it as a blocker | The first model and running example are not shown as described | Re-author table → split → line → MAE; retime old chips |
| **English loudness −22.18 dBFS vs −20.0** | EN | Phase 5 audio QA; manifest/audio | 2.18 dB quieter than Arabic in a bilingual package | True-peak limiter to −20.0 ±0.5 or documented exception |
| **English runtime 8:15.7 vs 8:00 cap** | EN | Manifest; bundle blocker | Product contract, not a lesson-flow defect | Accept and update policy, or trim optional content; do not cut repaired definitions |
| **Spoken-definition gap if claiming “complete lesson”** | EN/AR | EN-N2/N3/N6; AR-N3/N4/N5/N5b/N6/N7 unrecorded | Audio-only learners miss metrics, threshold, ranking, serving, labels-return | Record the lines or label the product a guided explainer with verified visual fallbacks |
| **English closing callback / first-sentence visual** | EN | Audio two aphorisms; closing headlines are now complete, but s1 shows a workflow recap | The opening question is not answered in words; the first closing claim is not visualized | Add existing generalization sentence or EN-N6; move the workflow recap to s2 or add a thesis card |
| **English bias + gradient resolution** | EN | Bias named, not defined; gradient ends on too-small; schedule unused | Promised content is missing; the training arc ends unresolved | Add visual bias gloss + existing schedule sentence/card |
| **Classification visual semantics** | EN/AR | EN boundary over price/task panel; AR s2 definition panel blank 127.5–136.2 s and house case card during Spam boundary; independent review finds EN overlaps | The key classification scene still mixes examples and leaves the Arabic definition unsupported | Clear old stage objects; add AR category cards at s2; show boundary/points at s4/s5; use `House / Spam` or `بيت / Spam` |

### 7.2 Acceptable for a guided explainer (not for a complete lesson)

| Limitation | Why acceptable | Condition |
|---|---|---|
| Visual-first threshold and ranking | The chips are synchronous and legible; the learner sees the term when it is used | Product is labeled “visually supported guided explainer”; render confirms legibility |
| Arabic visual-first precision/recall/calibration/deployment | The matrix, question chips, ranking gloss, and service card carry the ideas | Same; do not claim audio-only parity |
| No spoken English recap | The visual recap, rail completion, and generalization chip carry the structure | Render confirms the recap is readable |
| No spoken thesis line | The existing hook and title state the through-line | The opening hook remains prominent |
| New service/transaction case at deployment | The Service card and drift chip make the switch explicit | The case is introduced, not assumed |
| Arabic camera drift example | It is a generic “inputs change” example | It is labeled as a generic drift example, not a camera model |
| Different sentence counts and scripts | Localization, not translation; naturalness improves | Learning outcomes are aligned; no sentence-level equivalence claim |
| Two short Arabic section joins | Visual section cards are present; video can carry them | Render shows the cards read as deliberate section changes |
| English run-join inversion | It does not cut speech; it is a rhythm defect | Fix before premium release or sign an audio exception |
| Focus headlines as full sentences | The text is now complete and sentence-synced | Text-fit audit passes; frame-level expiry/clipping check remains; do not reintroduce ellipses |

### 7.3 Not acceptable if the claim is stronger

- **“Definition-complete lesson” or “audio-only lesson”:** fails on Arabic precision, recall, threshold, ranking/calibration, and deployment serving; English threshold, clustering→neural, and closing return. The visual glosses do not transfer to audio.
- **“Same lesson in two languages”:** fails on spoken depth and example parity. The spine is the same; the explanations are not.
- **“Final video ready”:** fails on no render, no captions, linear table, classification semantics, and loudness.
- **“Sentence integrity repaired”:** this one is true. The source-level 89/89 and 95/95 checks hold, and the old V5 splice defect is not present.

---

## 8. Final readiness recommendation

**Lesson-flow verdict: CONDITIONAL PASS.**  
**Final-release verdict: NO-GO.**

The Phase 1–5 recovery is real. The lessons now have a frame, a coherent macro order, a complete training loop, a proper evaluation section, a deployment lifecycle, and a closing. The original V6 goal, sentence integrity, is met at the source level. The remaining failures are not a reason to discard the work; they are a reason not to call it finished.

### Must fix before a review render

1. **Text/render contract.** The 09:27 text-fit audit passes at 960/1280/1920, so the region work is done. Before the render, verify title overlap, bidi shaping, actual frame fit, and the caption clock. Add a frame-level text gate; do not rely on the bundle's `text_records: 0` QA summary. The sentence headlines already expire and the renderer honors `end_fraction`.
2. **English linear regression.** Re-author the panel as table → row/features/label → split → scatter/line → MAE. Retime or remove `Train 80%` and `10.3k`.
3. **Classification.** English: clear task cards and price ticks before the boundary; show Spam/Ordinary points and a boundary line at s4. Arabic: add the category/task cards for the s2 definition (the panel is blank 127.5–136.2 s); switch the case card to `بيت / Spam`; keep the now-correct s3/s5 geometry; verify the price-axis composition does not compete with the boundary.
4. **Visual support gaps.** Add the second/unseen house (or a transfer arrow) to the English opening; move the English closing workflow to s2 or add a thesis card for s1; remove, label, or narrate the Arabic preprocessing `6`; remove or retime the old Arabic precision/deployment chips.
5. **English closing.** Add the existing generalization sentence or EN-N6 before the final line. Move the workflow recap to s2 or add a thesis/evidence card for s1; the headline text is now complete.
6. **English bias and gradient.** Add a data-bias gloss that is distinct from neural `Bias = offset`; add the existing learning-rate schedule or a visual schedule card so gradient descent resolves.
7. **Audio.** Rebalance English run joins to 0.60–0.80 s and beat joins to 0.75–0.90 s; master English to −20.0 ±0.5 dBFS or sign a level exception. For Arabic, extend the two short section joins with source room tone or accept the rendered section cards. No TTS.
8. **Captions or a no-caption decision.** If captions ship, build them from absolute `master_start_seconds`, use clause-aware splitting, and test the last cue against the master end. If captions do not ship, state that explicitly and remove the caption blocker from the release claim.
9. **Bundle provenance.** Add SHA-256 hashes for manifests, masters, visual specs, scene specs, timelines, and captions; reconcile the Arabic ASR count (36 `reviewed_rows` vs 3 weak/92-of-95). Pin the release candidate so the review trail cannot ship a stale 497.895/504.750/513.795 English master.

### Must verify in the render

- all 16 beats and 15 boundaries in both languages;
- headline/rail/handoff/case text fit (09:27 audit passes), frame-level clipping, and headline expiry;
- the Arabic classification s2 definition panel and the English opening second house;
- RTL Arabic layout, bidi equations, the `→` handoff arrow, and mixed Latin/Arabic terms;
- the two short Arabic section joins and the English run-join hierarchy;
- caption sync if captions ship;
- loudness match and peak ceiling;
- no mid-sentence scene change, no whole-frame fade over the rail/case/headline, and handoffs that expire at or before the first spoken sentence.

### If the product claim is a complete lesson

Record the missing lines: EN-N2, EN-N3, EN-N6; AR-N3, AR-N4, AR-N5, AR-N5b, AR-N6, AR-N7. Then run a native Arabic listening review. Until then, use the honest label: **visually supported guided explanation**, not definition-complete lesson.

### Bottom line

The bilingual package is educationally coherent **as two localized guided explanations on one shared spine**. It is not yet a finished video, and it is not yet a definition-complete lesson in both languages. Fix the render contract and the few visual/definition seams, render a review master, and then judge the result on frames and listening. The current source-level work deserves that next step; it does not yet deserve a final-release sign-off.
