# Phase 4 — Arabic Lesson Narrative and Presentation Improvement

**Date:** 2026-11-27  
**Repository:** `/mnt/data/AI-Video-Generation`  
**Branch:** `integration/full-team-integration`  
**HEAD:** `b99c4812ff0145d60cefba0456914246194715d7`  
**Status:** Source-level implementation complete. No TTS, no paid API, no V5/V6 media edit, and no final V6 render.

> **Phase 6 update:** the Arabic master was recut from existing audio to 445.235 s. A 0.38 s duplicated opening tail at the dataset boundary was removed, and source room tone now fills sub-0.15 s run joins. All 17 acoustic run joins are 0.52–0.86 s (median 0.74 s). See `PHASE_6_INTEGRATION_REPORT.md` for current metrics; the Phase 4 findings below remain the content/design basis.

**Primary deliverable:** this report.  
**Working artifacts:**
- `scripts/production_readiness_v6_arabic_plan.py`
- `scripts/build_arabic_phase4_audio.py`
- `scripts/build_arabic_phase4_visual.py`
- `src/ai_video_generator/video/arabic_narrative.py`
- `tests/unit/test_phase4_arabic.py`
- `artifacts/production_final_v6/phase4/arabic/`

---

## 1. Executive summary

The revised Arabic lesson is a **coherent, visually supported guided explanation** built from approved source audio. It is not a rendered video and it is not yet a definition-complete spoken lesson.

| Measure | Current V6 Arabic | Revised Phase 4 Arabic |
|---|---:|---:|
| Spoken sentences | 42 | **95** |
| Beats | 14 concepts | **16** (opening + 14 concepts + closing) |
| Runtime | 237.03 s (3:57) | **445.609 s (7:25.6)** |
| New TTS | none | **none** |
| Retained current rows | 42 | **42** |
| Added existing-source rows | 0 | **53** |
| New-audio rows in the cut | 0 | **0** |
| Source runs | 14 | **33** |
| Cut warnings | n/a | **0** |
| ASR-strong sentences | 42/42 after Phase 2 | **92/95**; 3 code-switch/number review rows |
| Visual QA | stale headlines / full resets | **Professional, pacing, diversity, and semantic gates pass with 0 warnings/errors** |

**What changed**

1. **A real frame.** Welcome → existing generalization hook → roadmap → model definition → training definition. The exact Phase 3 thesis line is **not** recorded; the existing source hook carries the objective.
2. **Five sections.** DATA 3 → MODEL 4 → TRAIN 3 → EVALUATE 3 → DEPLOY 1, plus opening and closing.
3. **Leakage moved to Evaluation (11).** It now follows the split, validation, model training, and generalization.
4. **Clustering moved to Models (6).** It now answers the question classification raises: what if there are no labels?
5. **The classification opening is fixed.** Same-dataset bridge → classification definition → regression contrast → line/noise → boundary → boundary shapes.
6. **The training loop is complete.** Loop frame → loss → mini-batch → random weights → batch/forward/loss → backprop → update → repeat.
7. **Deployment is a lifecycle.** Concerns → logging/monitoring → drift → decay → retraining, followed by a closing that returns to generalization, quality/bias/monitoring, and thanks.
8. **Visual continuity.** Arabic macro-RTL layout (panel left, explanation right), five-station rail with 14 ticks, sentence-synchronous headline, active case card, six section handoffs, and sentence-anchored technical glosses.

**Verdict:** **conditional pass for the video product.** The macro lesson is connected and the source/visual QA gates pass. Two section jumps remain short in audio alone, three ASR rows need listening, and six spoken metric/bridge definitions remain new-audio dependencies or visual fallbacks. No render exists yet, so frame-level acceptance is still open.

---

## 2. Skills and reviewer method

The requested `educational-content-review`, `audio-qa`, and `visual-semantic-qa` skills are **not installed** in this environment. Only `humanizer` is present under `~/.config/opencode/skills`. Phase 2 already recorded that `audio-qa` is unavailable; Phase 3 recorded the same for `educational-content-review`.

I used the available `general` and `explore` agents in those roles and kept the gap explicit:

| Role | Agent | Output |
|---|---|---|
| Arabic lesson review | `general` as `lesson-review` | `phase4/reviews/lesson-review-ar.md`; revised addendum `lesson-review-ar-revised.md` |
| Spoken-flow / boundaries | `general` as `audio-qa` | `phase4/reviews/audio-qa-ar.md`; revised addendum `audio-qa-ar-revised.md` |
| Scene-to-narration | `general` as `visual-qa` | `phase4/reviews/visual-qa-ar.md`; revised addendum requested |
| Independent challenge | `general` | `phase4/reviews/independent-review-ar.md` |
| Source/render trace | `explore` | `phase4/reviews/source-trace.md` |

The lead reconciled the reviews before changing source. The `build` role was performed by the lead because this environment exposes only `explore` and `general` subagents; no `build` subagent is available. The revised lesson was re-inspected by the lesson and audio reviewers; their addenda are cited in §10.

**Constraints observed:** no TTS, no paid API, no provider/voice/model change, no V5/V6 media edit, no final render. The approved Arabic voice remains Gemini `ar-eg-training-8`.

---

## 3. Current Arabic lesson (before)

### 3.1 What V6 contains

V6 Arabic is 42 complete sentences in 14 concepts, 216.48 s of speech / 237.03 s with holds. It is sentence-complete and lesson-incomplete:

- no welcome, objective, or closing;
- 0/14 explicit spoken transitions;
- leakage before the split and before a trained model;
- clustering after calibration as an orphan;
- classification opens on a regression-line callback;
- training opens on `ابدأ بـ Weights عشوائية` and stops at the gradient;
- deployment is a concerns list and ends on drift;
- 13 exact-zero holds of 1.50 s plus a 1.05 s final hold;
- full visual reset at every concept.

### 3.2 Current openings

| Concept | Current first sentence | Problem |
|---|---|---|
| Dataset | `كل مثال اسمه Sample، وكل Sample بيوصفها Features.` | Dataset itself never defined. |
| Data collection | `حدد الـ Model هيتوقع إيه...` | Imperative; model and workflow frame missing. |
| Preprocessing | `القيم الناقصة والـ Outliers...` | Definite noun phrase without a topic frame. |
| Leakage | `الـ Data Leakage بيحصل...` | Test/split/validation undefined. |
| Regression | `بنقسم الصفوف...` | No table, no row unit, no label, no regression definition. |
| Classification | `الخط مش هيمشي...` | `الخط` has no antecedent; the opener is a regression resolution. |
| Neural network | `الـ Forward Pass...` | Mechanism before the network definition. |
| Training | `ابدأ بـ Weights عشوائية.` | Starts mid-loop; no loss, update, or repeat. |
| Gradient | `الـ Gradient Descent...` | Loss undefined. |
| Overfitting | `الـ Overfitting معناه...` | Validation undefined; no diagnostic frame. |
| Precision/recall | `الـ Precision = 15 ÷ 20 = 0.75.` | Formula first; setup and threshold missing. |
| Calibration | `الـ Calibration سؤال مختلف عن الـ Ranking.` | Ranking undefined. |
| Clustering | `الـ Clustering بيجمع Samples متشابهة.` | Circular “similar”; orphan position. |
| Deployment | `النشر بيضيف Latency...` | Concerns list; no definition, decay, retraining, or close. |

### 3.3 Why the order was wrong

Leakage at position 4 is a guarantee about a test set the learner has not met. Clustering at position 13 appears after calibration even though it is a model family. The Arabic source itself teaches leakage in `scene-002/seg-9`, after the split and training, and clustering in `scene-001/seg-6` with the paradigms. The revised order follows the source’s logic, not the English sentence order.

---

## 4. Revised Arabic design

### 4.1 Final order

```
OPENING FRAME
  welcome → generalization hook → roadmap → model definition → training definition

DATA
  1 Dataset
  2 Data collection
  3 Data preprocessing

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
  12 Precision / recall / accuracy
  13 Calibration

DEPLOY
  14 Deployment

CLOSING
  recap → generalization → quality/bias/monitoring → thanks
```

Section shape: **3 – 4 – 3 – 3 – 1**, plus the frame and closing.

### 4.2 Runtime and row budget

| Item | Value |
|---|---:|
| Master duration | 445.609 s (7:25.6) |
| Spoken sentences | 95 |
| Beats | 16 |
| Source runs | 33 |
| Retained V6 rows | 42 |
| Added existing-source rows | 53 |
| New-audio rows | 0 |
| Cut warnings | 0 |
| Master peak / RMS | −1.5 dBFS / −20.0 dBFS |
| Longest exact-zero run | 1.79 ms |

No synthetic silence is inserted. Joins use source room tone; the digital-zero trim prevents a 0.27 s exact-zero tail.

### 4.3 Before/after by beat

Exact sentence-level rows are in `phase4/arabic/phase4_arabic_changes.csv` (95 rows). This table is the concept-level summary.

| Beat | Current V6 | Revised Arabic | Exact source change | Class |
|---|---|---|---|---|
| Opening | none | 5 sentences / 21.54 s. Welcome, existing generalization hook, roadmap, model, training. | Adds `1/1[0]`, `1/2[6]`, `1/2[7]`, `1/1[6]`, `2/1[1]`. | Existing recut |
| Dataset | 3 / 14.93 s; starts at sample. | 5 / 19.71 s. Question → definition → sample → feature → label. | Adds `1/3[0–1]`; keeps `1/3[2–4]`. | Existing recut |
| Data collection | 3 / 13.40 s; imperatives. | 6 / 27.58 s. Workflow → target → collect → inspect → split → three roles. | Adds `3/1[0]`, `3/1[4]`, `1/12[1]`; keeps `3/1[1–3]`. | Existing recut |
| Data preprocessing | 3 / 15.88 s; starts at missing values. | 4 / 25.41 s. Principle → missing/outliers → small data → inspect/document. | Adds `1/11[2]`; keeps `1/11[5–7]`. | Existing recut |
| Linear regression | 3 / 12.69 s; starts at split. | 8 / 30.91 s. Definition → house → row → features → label → split → fit → MAE. | Adds `1/5[2]`, `1/7[0–3]`; keeps `1/7[4–6]`. | Existing recut |
| Classification | 3 / 17.06 s; starts at regression line. | 6 / 32.96 s. Same-dataset bridge → definition → regression contrast → noise → boundary → shapes. | Adds `1/5[4]`, `1/5[3]`, `1/5[5]`; keeps `1/5[6–8]`. | Existing recut |
| Clustering | 3 / 15.50 s; orphan after calibration. | 5 / 25.81 s. Unsupervised → definition → customers → analyst → caveat. | Adds `1/6[0]`, `1/6[4]`; keeps `1/6[1–3]`; **moves block to 6**. | Existing recut + block move |
| Neural network | 3 / 13.67 s; starts at forward pass. | 7 / 32.93 s. Network → units → weights/bias → architecture → forward → backprop → optimizer/cycle. | Adds `2/1[3–6]`; keeps `2/1[7–9]`. | Existing recut |
| Training loop | 3 / 11.05 s; starts at random weights. | 8 / 32.16 s. Frame → loss → mini-batch → random weights → batch/forward/loss → backprop → update → repeat. | Adds `2/5[0]`, `2/2[0]`, `2/2[8]`, `2/5[4–5]`; keeps `2/5[1–3]`. | Existing recut |
| Gradient descent | 3 / 13.34 s; starts at slope. | 6 / 27.77 s. Loss recap → slope → learning rate → too large → too small → schedule. | Adds `2/2[2]`, `2/2[6–7]`; keeps `2/2[3–5]`. | Existing recut |
| Overfitting | 3 / 19.91 s; starts at definition. | 7 / 32.85 s. Curve diagnostic → overfit → underfit → capacity example → capacity → generalization → central goal. | Adds `2/3[0]`, `2/4[3–5]`; keeps `2/4[0–2]`. | Existing recut |
| Leakage | 3 / 22.41 s; before split/model. | 6 / 39.12 s. Evaluation contract → test reuse → definition → examples → clean pipeline → consequence. | Adds `2/4[8]`, `2/9[4]`, `2/9[8]`; keeps `2/9[5–7]`; **moves block to 11**. | Existing recut + block move |
| Precision/recall | 3 / 18.17 s; formulas first. | 8 / 32.45 s. Matrix setup → 100 emails → 20 predicted → 15/5 → 10 missed → precision → recall → accuracy insight. | Adds `2/10[0–4]`; keeps `2/10[5–7]`. | Existing recut |
| Calibration | 3 / 13.00 s; undefined ranking. | 5 / 24.83 s. Calibration/ranking opener → 0.9 example → ranking contrast → why it matters → reliability diagram. | Keeps `2/11[0–2]`; adds `2/11[3–4]`. | Existing recut |
| Deployment | 3 / 15.51 s; concerns list. | 5 / 25.28 s. Concerns → logging → drift → decay → retraining. | Keeps `3/4[0–2]`; adds `3/4[3–4]`. | Existing recut |
| Closing | none | 4 / 14.34 s. Recap → generalization → quality/bias/monitoring → thanks. | Adds `3/6[0]`, `3/6[5]`, `3/6[6]`, `3/6[10]`. | Existing recut |

### 4.4 Added-row budget by beat

| Beat | Added existing-source rows |
|---|---:|
| Opening | 5 |
| Dataset | 2 |
| Data collection | 3 |
| Preprocessing | 1 |
| Linear regression | 5 |
| Classification | 3 |
| Clustering | 2 |
| Neural network | 4 |
| Training | 5 |
| Gradient descent | 3 |
| Overfitting | 4 |
| Leakage | 3 |
| Precision/recall | 5 |
| Calibration | 2 |
| Deployment | 2 |
| Closing | 4 |
| **Total** | **53** |

The other 42 rows are the current V6 rows, retained unchanged.

---

## 5. Special-attention areas

| Area | Before V6 | After Phase 4 |
|---|---|---|
| Opening | Starts at `كل مثال اسمه Sample...` | `أهلاً بيكم...` → `الـ Model مش بيحفظ بيت واحد...` → roadmap → model → training |
| Classification | `الخط مش هيمشي على كل نقطة تدريب...` | `نفس الـ Dataset ممكن يخدم Taskين...` → `الـ Classification بيتوقع فئة...` → regression contrast → noise → boundary → shapes |
| Training | `ابدأ بـ Weights عشوائية.` | `تعالوا نشوف Training Loop صغير...` → loss → mini-batch → random weights → batch/forward/loss → backprop → update → repeat |
| Deployment | `النشر بيضيف Latency...` and ends on drift | concerns → logging/monitoring → drift → decay → retraining → closing |
| Closing | none | `خلاص، إحنا دلوقتي عندنا صورة كاملة` → generalization → quality/bias/monitoring → thanks |

### 5.1 Classification opening

**Before:** `الخط مش هيمشي على كل نقطة تدريب...` — a definite line with no antecedent, under a classification title.

**After:**

1. `نفس الـ Dataset ممكن يخدم Taskين حسب الـ Label.` — bridge from regression.
2. `الـ Classification بيتوقع فئة، زي Spam أو Not Spam، قطة أو كلب، أو مستوى خطر.` — definition.
3. `الـ Regression Model ممكن يتعلم Line أو Curve...` — explicit contrast.
4. `الخط مش هيمشي على كل نقطة تدريب...` — noise explanation.
5. `الـ Classification Model ممكن يتعلم Boundary...` — mechanism.
6. `الـ Boundary ممكن تكون Line أو Curve أو Surface...` — resolution.

The regression definition is in Linear regression, not Classification. `الخط` now refers to the regression line introduced in sentence 3. The visual recolors the same house table from a price label to price bands and then bends the line into a boundary.

### 5.2 Training loop

**Before:** random weights → batch/forward/loss → backprop gradient. No loss definition, no update, no repeat.

**After:** loop frame → loss definition → mini-batch definition → random weights → batch/forward/loss → backprop → optimizer update → repeat.

The loop is complete, and the visual nodes are timed to the spoken sentences rather than the whole beat.

### 5.3 Deployment

**Before:** latency/traffic/privacy/monitoring → logging → drift. Ends on drift.

**After:** the same concerns → logging/monitoring → drift → decay → retraining. The closing then returns to generalization, quality/bias/monitoring, and thanks.

The spoken definition of deployment and the calibration→deployment bridge remain new-audio dependencies; the visual section handoff and service card carry them in the no-TTS cut.

### 5.4 Opening and closing

**Opening:** `أهلاً بيكم` → `الـ Model مش بيحفظ بيت واحد؛ هو بيتعلم علاقة تنفع لبيت تاني` → roadmap → model definition → training definition. The visual title states the objective: `هدف الدرس: من الأمثلة إلى التعميم`.

**Closing:** `خلاص، إحنا دلوقتي عندنا صورة كاملة` → evaluation on new data → data quality/bias/monitoring → thanks. This answers both halves of the opening: does it generalize, and will it keep working?

---

## 6. Transition-by-transition

The revised audio has **32 joins** and **62 natural pauses**. Join median is **0.79 s**, longer than the natural pause median (0.55 s). 26/32 joins are ≥0.6 s. Four of six section jumps are 0.875–1.185 s; two remain short.

| # | Boundary | Spoken carrier in the revised cut | Class | Visual support | Join |
|---:|---|---|---|---|---:|
| 0 | Opening → Dataset | Existing hook/roadmap/model/training → `طيب إيه هو الـ Dataset؟` | Existing | Title/objective → house table | 0.32 s |
| 1 | Dataset → Data collection | Label definition → `الـ Workflow الكامل بيبدأ بتعريف المشكلة` | Existing | Label column → decision chips | 0.57 s |
| 2 | Collection → Preprocessing | Split roles → `كل نوع ليه Preprocessing مختلف` | Existing | Split bar → raw table | 0.53 s |
| 3 | Preprocessing → Regression | Inspect/document → `الـ Regression بيتوقع رقم مستمر` | Existing | Clean table → house table | 0.875 s |
| 4 | Regression → Classification | MAE → `نفس الـ Dataset ممكن يخدم Taskين` | Existing | Regression line → label swap | 0.765 s |
| 5 | Classification → Clustering | Boundary shapes → `الـ Unsupervised Learning بيشتغل من غير Labels` | Existing | Strike label column → groups | 0.82 s |
| 6 | Clustering → Neural | Analyst → network definition | Existing + visual | Section card / model card | 0.79 s |
| 7 | Neural → Training | Optimizer/cycle → `تعالوا نشوف Training Loop صغير` | Existing | Network thumbnail → loop | 0.99 s |
| 8 | Training → Gradient | Repeat → loss recap | Existing | Loop loss node → curve | 0.65 s |
| 9 | Gradient → Overfitting | Too-small/schedule → `منحنى التدريب أداة تشخيص` | Existing | Loss curve → train/validation curves | 0.76 s |
| 10 | Overfitting → Leakage | Evaluation contract `عشان كده التقييم لازم يستخدم Data...` | Existing + visual | Section card / split pipeline | 0.335 s |
| 11 | Leakage → Precision | Consequence → 100-email setup | Existing | Clean test set → matrix | 0.83 s |
| 12 | Precision → Calibration | Accuracy insight → `الـ Calibration سؤال مختلف عن الـ Ranking` | Existing + visual | Matrix → reliability/ranking gloss | 0.83 s |
| 13 | Calibration → Deployment | Why calibration matters → deployment concerns | Existing + visual | Section card / service card | 1.045 s |
| 14 | Deployment → Closing | Retraining → recap → generalization → quality → thanks | Existing | Service → workflow/completion | 1.185 s |

**Two short section jumps** need the visual section cards; audio alone would fail them:

- opening → dataset: **0.32 s**;
- overfitting → leakage: **0.335 s**.

Both are source-limited. The visual handoff chips are present at both boundaries. This is the main audio-only condition in §12.

---

## 7. Exact source changes

### 7.1 New source files

| File | Purpose |
|---|---|
| `src/ai_video_generator/video/arabic_narrative.py` | Arabic-only `BeatSpec` / `ResolvedBeat` / `ArabicLessonPlan`, source resolution, section/order/duplicate validation. |
| `scripts/production_readiness_v6_arabic_plan.py` | The 16-beat, 95-sentence Arabic plan; case-library mapping; explicit new-audio dependencies. |
| `scripts/build_arabic_phase4_audio.py` | Aligns every source sentence with Phase 2 local-ASR evidence, cuts 33 source runs, joins with source silence, normalizes once, writes the Phase 4 master/manifest. |
| `scripts/build_arabic_phase4_visual.py` | Builds the RTL visual spec: panel left, text right, rail/ticks, sentence headlines, case card, six handoffs, technical glosses. |
| `tests/unit/test_phase4_arabic.py` | Plan, source, manifest, audio, visual, RTL, timing, and QA tests. |

**No existing V6 file was modified.** The V3 plan, V6 builder, V6 validators, V6 audio, and V5 artifacts remain read-only and reproducible.

### 7.2 Exhaustive sentence diff

`artifacts/production_final_v6/phase4/arabic/phase4_arabic_changes.csv` contains every row:

- 42 `RETAINED`;
- 53 `ADDED EXISTING AUDIO`;
- 0 new-audio rows;
- leakage and clustering flagged as block moves.

### 7.3 Audio and visual artifacts

| Artifact | Path |
|---|---|
| Arabic master | `phase4/arabic/arabic_phase4_master.wav` |
| Audio manifest | `phase4/arabic/arabic_phase4_manifest.json` |
| All-sentence alignment | `phase4/arabic/alignment_all_sentences.json` |
| Master ASR | `phase4/arabic/asr_master_mgb2.json` |
| ASR coverage | `phase4/arabic/asr_coverage.json` |
| Visual spec | `phase4/arabic/arabic_phase4_visual_spec.json` |
| Scene spec | `phase4/arabic/arabic_phase4_scene_spec.json` |
| Visual timeline | `phase4/arabic/arabic_phase4_visual_timeline.json` |
| Change CSV | `phase4/arabic/phase4_arabic_changes.csv` |

### 7.4 Validation of source rows

- 95/95 refs resolve to exact approved-source sentences.
- 0 duplicate refs.
- 0 unselected sentences inside a source run.
- 33/33 runs edge-silent at −45 dBFS.
- 0 cut warnings.
- V6 42-row manifest unchanged.

---

## 8. Remaining audio dependencies

No new speech was generated. The approved Arabic voice is Gemini `ar-eg-training-8`; no installed local voice matches it. A Piper or other local voice would be a **voice change**, not a localized repair. These lines are therefore **not recorded**.

| ID | Purpose | Proposed line | Priority | No-TTS fallback |
|---|---|---|---|---|
| AR-N1 | Exact lesson thesis | `الدرس ده كله بيجاوب على سؤال واحد: هل الـ Model يقدر يتعلم من الأمثلة، ويفضل شغال على بيانات ما شفهاش؟` | Optional | Existing hook + title card. |
| AR-N2 | Classification → clustering | `بس مش كل المشاكل ليها Labels؛ ساعات الهدف نفسه إننا نكتشف مجموعات من غير ما نحدد الإجابة مقدمًا.` | Optional | Existing unsupervised lead-in + 0.82 s join. |
| AR-N3 | Clustering → neural | `الـ Clustering بيشتغل من غير Labels. لكن لما يكون عندنا Labels وBoundary معقد، فيه أكتر من Model مرن؛ واحد منهم الـ Neural Network.` | Core for full lesson | Section card; 0.79 s join. |
| AR-N4 | Precision definition | `الـ Precision بتجاوب على سؤال: من كل الإيميلات اللي قلنا عليها Spam، كام واحد كان Spam فعلاً؟` | Core for lesson | Visual question chip. |
| AR-N5 | Recall definition | `الـ Recall بتجاوب على سؤال: من كل الإيميلات اللي كانت Spam فعلاً، كام واحد لقيناه؟` | Core for lesson | Visual question chip. |
| AR-N5b | Threshold gloss | `الـ Model بيحكم إن الإيميل Spam لما الـ Score يعدي حد معين، وتغيير الحد ده بيغيّر الـ Precision والـ Recall.` | Core | Visual `Cutoff = حد القرار` chip. |
| AR-N6 | Ranking + calibration bridge | `الـ Precision والـ Recall بيحكموا على القرارات عند حد معين. والـ Ranking معناه ترتيب الأمثلة حسب الـ Score. لكن الـ Calibration بتسأل سؤال تاني: لما الـ Model يقول 0.9، هل هو صح في 90% من الحالات؟` | Core | Restored calibration opener + visual ranking gloss. |
| AR-N7 | Calibration → deployment | `حتى لو الـ Model اتقيّم، لسه Model في Notebook. النشر هو اللي بيحطه قدام مستخدمين حقيقيين، بتأخير وترافيك وخصوصية وتغيّر.` | Core/P1 | Section card + service card. |

**Core set if the full lesson is approved:** AR-N3, N4, N5, N5b, N6, N7 = 6 lines, roughly 36–40 s. AR-N1/N2 are optional. The current 7:25.6 cut is the no-TTS guided explanation, not the definition-complete spoken lesson.

### 8.1 Optional naturalness replacements

Only if a block is already being re-recorded; no new TTS in this phase:

- `كل Sample بيوصفها Features` → `كل Sample ليه Features`.
- `إذا` → `لو` where natural.
- `والـ Data الصغيرة` → `البيانات القليلة`.
- `بنfit ... ونتوقع` → `بنfit ... وبنتوقع`.
- `Surface معقد` → `سطح معقد`.
- `مقدماً` / `إذا كانت ذات معنى` → `من الأول` / `لو ليها معنى`.
- `دخلت Identifier` → `أدخلت Identifier`.
- `يتخطى / يتذبذب / يتباعد` → `يعدي / يترنح / يطلع بره`.
- Source typo `التuning` → `الـ Tuning` in the scene set/visual label only; the audio is unchanged.

---

## 9. Visual implementation

The visual plan is a validated `VisualSpec` + `SceneSpec`; it is **not rendered**.

### 9.1 What is implemented

| Device | Implementation |
|---|---|
| Arabic macro-RTL | Panel translated to x 0.045–0.505; explanation column x 0.525–0.955; right-aligned RTL text; internal panel arrows unchanged. |
| Five-station rail | `DATA · MODEL · TRAIN · EVALUATE · DEPLOY` text line + **14 concept ticks** re-emitted per beat; current tick blue, completed green, future gray. |
| Current-sentence headline | 95 headlines, one per sentence, verbatim prefix, expires at the sentence end. No stacking. |
| Kicker numbering | `DATA · 1/14` … `DEPLOY · 14/14`; no 15/14 or 16/14. |
| Case library | House table, customers, model, split, spam, service. |
| Section handoffs | Six chips: opening→data, data→model, model→train, train→evaluate, evaluate→deploy, deploy→closing. |
| Technical glosses | Split roles, `Cutoff`, precision/recall questions, ranking, reliability/calibration error, Latency/Traffic/Privacy/Monitoring, camera drift, Rollback, Weights/Bias/Activation, Tuning, data types, Target/Gradient. |
| Opening/closing visuals | Opening uses a generalization visual; closing uses a workflow visual, not a generic metric summary. |
| Panel timing | Composition actions are remapped from beat progress onto sentence windows; completed-diagram hold is reserved at 8% + 0.05 s. |

### 9.2 Visual QA result

- 769 actions; 16 beats; 14 concept story events (opening/closing actions are frame cards outside the concept semantic audit).
- 95 focus statements, 224 concept ticks, 32 kickers, 16 case cards, 16 rails, 6 handoffs, 15 detail chips.
- **Professional quality:** passed, **0 warnings**.
- **Visual pacing:** passed, **0 errors**; 14 concept events, 13 transitions, 1.75 transitions/min, minimum completed hold 2.05 s, no late actions.
- **Visual diversity:** passed, **0 errors**.
- **Semantic visual audit:** passed, **0 errors** (14 concept events; preprocessing clean-table cell and registry composition names fixed).
- No `beat_cover`; overlays are after the active background and re-emitted per beat, so the renderer’s culling does not remove the rail/case/headline.
- Text actions are RTL/right-aligned; panel geometry is x 0.045–0.505.

### 9.3 Remaining visual work

These are render-phase polish, not source blockers:

- carry tab + 2.5 s carry ghost;
- panel-only crossfade with a pre-built skeleton;
- final completion state;
- frame-level inspection at 0.0, 14.99, 84.84, 204.30, 285.19, 381.04, 405.51 s and section boundaries.

No V6 frame has been rendered, so none of these is frame-accepted.

---

## 10. Reviewer findings

### 10.1 Lesson review

- Parent report: **conditional fail** as a connected lesson; 14 three-sentence islands.
- Revised addendum: **conditional pass**. No P0 content defect. Resolved: opening/frame/closing, macro order, classification, training, closing, source integrity, stale headlines.
- Remaining P1: calibration ranking at first use; deployment spoken definition/bridge; precision/recall/threshold spoken definitions; two-way vs three-way split in the worked example; neural term order; leakage `Tuning`.
- Most remaining fixes are visual-only; the genuine spoken upgrades are AR-N4/N5/N5b/N6/N7.

### 10.2 Audio QA

- Parent report: join-rhythm failure; 412.722 s, 91 sentences; 25 joins with 0.225 s median.
- Revised addendum: **conditional pass for the video product**. 445.609 s, 95 sentences, 33 runs, 0 cut warnings; 62 natural pauses (0.35–0.885 s, median 0.55); 32 joins (0.32–1.185 s, median 0.79); 26/32 joins ≥0.6 s; longest zero 1.79 ms.
- Two section jumps remain short: opening→dataset 0.32 s, overfitting→leakage 0.335 s. Visual section cards are the mitigation; audio-only would fail.
- ASR: 91/95 strong in the addendum’s cutoff; final `asr_coverage.json` reports **92/95 strong, 3 review**. The review rows are code-switch/number recognition limits, not missing sentences.
- Conditions: two section cards; listen to the review rows; approve six core new lines or visual fallbacks; reconcile QA counts.

### 10.3 Visual QA

- Parent report: P0 headline expiry, beat-relative panel timing, scene mismatches (opening misconception card, classification regression line, missing split/Traffic/Rollback, wrong closing summary).
- Revised addendum: **conditional pass**. It found a short-action scheduler bug, classification regression-line/boundary timing, and semantic timing in training/linear/preprocessing.
- Source fixes: headlines and handoffs expire; short actions stay at their mapped sentence start; composition labels use a token matcher plus manual anchors for classification/training/linear/preprocessing; opening uses generalization; closing uses workflow; 14 ticks read right-to-left; split/Traffic/Rollback/ranking/metrics/neural/Tuning chips added; preprocessing clean-table cell added; composition family names match the registry.
- All four source QA gates now pass: professional, pacing, diversity, and semantic visual audit, 0 warnings/errors. A final visual verification was requested; this report does not claim frame acceptance.

### 10.4 Independent review

- Macro order is genuinely coherent; leakage/clustering moves are right.
- Phase 3 CSV omitted training, validation, regression move, and threshold; the Phase 4 plan closes training/validation/regression from existing audio and treats threshold as a visual/new-audio dependency.
- The no-TTS cut is a **guided overview**, not the full spoken lesson; six core new lines remain.
- Explicitly agreed with the Phase 4 direction: existing source first, no provider/voice change, no claim that new lines are recorded.

### 10.5 Source trace

- All 79 no-TTS rows in the reviewed candidate resolve exactly; no duplicate source refs.
- The candidate audio was not compatible with the old visual builder (flat manifest, no holds, no concept IDs); Phase 4 therefore uses a separate Arabic-only path.
- Fixed: per-run fades moved to beat edges only; `speech_seconds` includes run-edge silence; calibration focus present; no `beat_cover` culling; mirrored text re-emitted per beat.
- English V6 remains reproducible because the Phase 4 path is separate.

### 10.6 Conflicts resolved

| Conflict | Resolution |
|---|---|
| Keep calibration opener vs drop it | **Keep** the existing opener and add an early visual ranking gloss. The independent review preferred keeping it for no-TTS; the lesson review preferred dropping it. Keeping names calibration and avoids a new spoken dependency. |
| Opening thesis AR-N1 vs existing hook | **Existing hook + roadmap**, no new TTS. AR-N1 is optional. |
| Threshold required vs no source | **Visual `Cutoff = حد القرار`** in the cut; AR-N5b is the spoken dependency. |
| Metrics definitions | **Visual question chips**; AR-N4/N5 are the spoken dependencies. |
| Two-way split in regression vs three-way contract | Kept the source wording; added a visual caption reconciling the simplified example. A re-record is the only full fix. |
| Neural term order | Kept source order; added visual Weights/Bias/Activation glosses. Reordering is optional. |
| Deployment bridge | Visual section/service card; AR-N7 is the spoken dependency. |

---

## 11. Validation and test evidence

### 11.1 Audio

| Check | Result |
|---|---|
| Master | 445.609 s, 24 kHz mono 16-bit |
| Peak / RMS | −1.5 dBFS / −20.0 dBFS |
| Longest exact-zero run | 1.79 ms |
| Natural pauses | 62; 0.35–0.885 s; median 0.55 s |
| Joins | 32; 0.32–1.185 s; median 0.79 s |
| Joins ≥0.6 s | 26/32 |
| Cut warnings | 0 |
| Source runs | 33, all edge-silent at −45 dBFS |
| Duplicate/overlap | none found |
| ASR | 92/95 strong; 3 review rows |

**ASR review rows** (all exact source refs, no missing sentence):

1. `الـ Clustering بيجمع Samples متشابهة.` — code-switch (`Clustering`/`Samples`).
2. `الـ Forward Pass بيمرر الـ Input خلال الطبقات ويطلع Output.` — code-switch (`Forward Pass`/`Input`/`Output`).
3. `الـ Model قال Spam على 20 إيميل.` — code-switch (`Model`/`Spam`) plus the number; listening item.

The manifest lists 36 `reviewed_rows`: these are alignment-confidence rows (medium/low) inside continuous runs, not 36 ASR failures. The ASR-weak count is 3 at the coverage threshold used here. No sentence is missing.

### 11.2 Visual

| Gate | Result |
|---|---|
| `evaluate_professional_scenes` | Passed, 0 warnings |
| `evaluate_visual_pacing` | Passed, 0 errors; 14 concept events, 13 transitions, 1.75/min, min hold 2.05 s |
| `evaluate_visual_diversity` | Passed, 0 errors |
| `evaluate_semantic_visuals` | Passed, 0 errors; 14 concept events |
| Headline expiry | 95/95 actions have end > start |
| Handoff expiry | 6/6 actions have end > start |
| Kicker numbering | 1/14 … 14/14; no 15/14 or 16/14 |
| RTL macro | All non-rail text actions x ≥ 0.5, RTL/right; panel points x ≤ 0.506 |
| `beat_cover` | none |

### 11.3 Tests

- `pytest tests/unit/test_phase4_arabic.py -q`: **9 passed**.
- `pytest tests/unit -q`: **1002 passed**, 2 unrelated pypdf deprecation warnings.
- Targeted Phase 2/V6 regression set: **33 passed**.
- No TTS, paid API, render, or V5/V6 artifact edit was performed.

---

## 12. Remaining conditions and status

### Conditions for pass

1. **Two section cards / visual handoffs** at opening→dataset (0.32 s) and overfitting→leakage (0.335 s). The visual plan includes handoff chips; a render must confirm they read as deliberate section cards. Audio-only would fail these two joins.
2. **Listen to and sign off the three ASR review rows**, especially the precision spam count (`Model said Spam on 20 emails`). The other two are clearly code-switch, but no human listening was performed.
3. **Approve the six core new lines or verify their visual fallbacks**: AR-N3, N4, N5, N5b, N6, N7. The cut uses visual fallbacks; it is not definition-complete in speech.
4. **Render inspection** of the visual plan: headline expiry, panel timing, RTL layout, rail ticks, handoffs, split/cutoff chips, and closing workflow. No V6 frame exists.
5. **Optional source cleanup**: the two-way regression split vs the three-way data-collection contract; neural term order; opening model definition before the hook; `التuning` typo. These are P1/P2, not blockers.

### Status

- Phase 4 Arabic narrative plan: **implemented**.
- Arabic audio recut: **built**; no TTS.
- Arabic visual plan: **built and QA-passed**; **not rendered**.
- Full V6 package: **not rendered**.
- Overall V6 `/goal`: **open**; final acceptance is not claimed.

**Final verdict: conditional pass for the video product. The Arabic lesson is now one connected guided explanation, but it is not yet a definition-complete spoken lesson and has not been frame-accepted.**
