# Phase 6 — Bilingual Visual-Continuity Review

**Role:** Phase 6 bilingual visual-continuity reviewer  
**Scope:** Arabic Phase 4 and English Phase 5 visual plans, read independently and as one bundle.  
**Mode:** Read-only. No render, TTS, paid API, or source/media edit. This report is the only write.  
**Date:** 2026-11-27  
**Verdict:** **Design-level conditional pass. Render-level fail as-is.** The sentence-anchored architecture is sound and all four existing QA gates pass, but the current specs contain deterministic premium-text failures that will stop a professional render, plus several sentence-support and bilingual-parity defects.

---

## 0. Snapshot

The Phase 4/5 artifacts were rebuilt repeatedly during this review. All times and counts below are pinned to this snapshot; re-hash immediately before a render.

| Artifact | Value |
|---|---|
| Arabic visual spec | 769 actions, 14 story events, 95 focus statements, SHA-256 `fd52f34a6bf0274dae4929603a265701066cda84e2dfcd24e005e60d78aa0eb8` |
| Arabic timeline | 16 beats, 6 handoffs, 445.609 s, SHA-256 `a1273dc9c853edea03d68bcb4bfaf54c4e82fb2f0f259538c0c5fb94e7ae5e2f` |
| Arabic scene spec | 445.609 s, SHA-256 `77b509b7f6047e0b8c8a00ccd4d3f4ba936b65793ca30a09315d0fd69eeade63` |
| English visual spec | 799 actions, 14 story events, 89 focus statements, SHA-256 `b570d3393190a72c8134ad8a2ac1ac551064c260dd8f79caef388c2bf270d412` |
| English timeline | 16 beats, 6 handoffs, 495.675 s, SHA-256 `247daa603020af05292a86440967d46c34750f33c3d6c911b3cfa4e41b4c2605` |
| English scene spec | 495.675 s, SHA-256 `913ecad0c39eb0add739b1dd747b03a0126408e6ddb235a8c5a89edbac67bac2` |
| Render | **None** |

The two builders were still being edited during and after the artifact snapshot. At the latest 09:19 check, **Arabic text fit passes** (the handoff region was fixed), while **English still has 25 standalone / 31 contextual premium failures**; the scene-title band still fails in both. Re-run the text-fit and timing checks after any rebuild.

### 0.1 Review reconciliation

| Prior claim | Current snapshot | Status |
|---|---|---|
| AR final: classification geometry still early (axes 126.13, boundary 138.39) | Axes/line 136.17–138.30 in s3; boundary 148.86–150.88 in s5; shapes 153.68–155.41 in s6 | **Stale.** Geometry now lands in the sentences that name it. New issue: s1–s2 panel is blank. |
| AR final: headline/handoff expiry resolved; scheduler short-action resolved | 95 headlines, no overlaps; handoffs 1.19–1.40 s; short actions stay at mapped start | **Confirmed.** |
| AR final: RTL ticks correct; title y 0.035 is a render check | Tick 1 at x 0.94; the title region moved to y 0.010 but the scene-title band still deterministically fails premium `_fit_text` (24 px available, 69 px required) | **Confirmed + elevated to P0.** |
| AR final: whole-frame fade washes anchors | Fade is 0.20 s pre-roll, max 0.92, not a long wash; it still fades the outgoing chrome and the two frame-card cuts are hard | **Partly stale, still P2.** |
| EN revised: 22 rail/handoff text actions fail | 16 rails + 6 handoffs + 1 detail + 2 headlines + 6 slot-shared detail actions = **31 contextual failures** | **Undercounted.** |
| EN revised: ticks reversed and panel metadata wrong | Tick 1 x 0.06; panel [0.50, 0.96], text [0.045, 0.475] | **Stale.** Code and timeline are correct; comments are stale. |
| EN revised: precision cards lead formulas | Cards at 397.71/402.09/409.50, on the formula sentences | **Stale.** Matrix cells still lead the counts. |
| EN revised: training labels one sentence early | Loss 223.16, random 227.40, Batch/Forward 229.78/231.92, Backward 235.60, Update 239.09, repeat 242.46 | **Stale.** Nodes are anchored; arrows still lead by 6–12 s. |
| EN revised: classification has no boundary visual | Boundary line 156.76, Spam 157.23, Ordinary 157.69 | **Stale.** Boundary exists; price/task cards still leak into s4. |
| EN revised: linear chart has no table | Still a chart; title at 123.10, fit at 111.47 | **Current.** |
| EN revised: 88-char ellipsis truncation | Full sentences now; 2 four-line headlines fail the premium box | **Changed.** No truncation, new fit failures. |
| EN revised: captions must be rebuilt | No V6 SRT exists; V5 SRT still broken | **Current / blocker.** |

---

## 1. Gate results

| # | Gate | Arabic | English | Bundle | Evidence |
|---:|---|---|---|---|---|
| G1 | Sentence-level headline, one active, expires at sentence end, no stale concept headline | **PASS** | **PASS** | **PASS** | 95/95 and 89/89 `focus_statement` actions; no overlaps; every action ends at its sentence end; `max_focus_lag` 0.639/0.516 s. |
| G2 | Headline completeness and render fit | **PASS** | **FAIL** | **FAIL** | English `en-12` s5 (170 chars) and `en-14` s1 (179 chars) need 4 lines / 136 px in a 117 px box; `_fit_text` fails. |
| G3 | Rail/14 ticks, current/completed/future state, correct reading direction | **PASS** | **PASS** | **PASS** | Arabic tick 1 x 0.94 → tick 14 x 0.06; English tick 1 x 0.06 → tick 14 x 0.94; 224 ticks each. |
| G4 | Rail/handoff/kicker/detail text fit | **PASS** | **FAIL** | **FAIL** | Arabic passes after the handoff fix; English 16 rails + 6 handoffs + 1 detail + 6 slot-shared detail actions fail. |
| G5 | Case cards/callbacks | **PASS** | **PASS** | **PASS** | 16 cards each; house (AR) / house-spam (EN) → customers → model → split → spam → service; P2 Arabic classification label. |
| G6 | Closing/completion state | **PASS** | **CONDITIONAL** | **CONDITIONAL** | Both complete the rail/tick state; English s1 “larger model” is supported by a workflow recap, not a thesis visual. |
| G7 | Sentence/beat boundaries and resets | **PASS** | **PASS** | **PASS** | All 16 beat windows match the timeline; first sentence starts 0–0.61 s after beat start; 13 fades + 2 hard cuts. |
| G8 | No unspoken educational steps | **CONDITIONAL** | **PASS** | **CONDITIONAL** | Arabic preprocessing shows an unexplained imputed `6`; all other named procedures are spoken. |
| G9 | RTL Arabic vs LTR English macro layout | **PASS** | **PASS** | **PASS** | AR panel x 0.045–0.505 / text 0.525–0.955; EN panel x 0.50–0.96 / text 0.045–0.475. |
| G10 | Mixed labels, bidi, caption line breaks | **FAIL / UNVERIFIED** | **PASS** | **FAIL / UNVERIFIED** | 85/95 Arabic headlines are mixed-script; Arabic detail chips now fit but bidi is unverified; no V6 caption track exists. |
| G11 | Repeated transition templates and visual calm | **PASS** | **PASS** | **PASS** | 13 transitions; 1.75/1.57 per minute; min hold 2.05/2.25 s; no late actions; P2 template/fade notes. |
| G12 | Renderable as-is | **FAIL** | **FAIL** | **FAIL** | Scene-title band and multiple text regions fail premium `_fit_text` deterministically. |

**Overall:** G1, G3, G5, G7, G9, G11 pass. G2, G4, G10, G12 fail. G6, G8 are conditional. The architecture passes; the renderable artifact does not.

---

## 2. Bilingual beat table

Both languages use the same 16 beat IDs in the same order. Sentence counts diverge because Arabic has 95 sentences and English 89; durations diverge by 50.066 s.

| # | Beat | Section | AR window (s) | EN window (s) | AR sent. | EN sent. | AR acts | EN acts | AR case | EN case |
|---:|---|---|---:|---:|---:|---:|---:|---:|---|---|
| 1 | opening | frame | 0.00–21.54 | 0.00–19.76 | 5 | 3 | 33 | 54 | house | house |
| 2 | dataset | data | 21.54–41.25 | 19.76–47.99 | 5 | 5 | 42 | 42 | house | house |
| 3 | data_collection | data | 41.25–68.82 | 47.99–77.73 | 6 | 6 | 57 | 57 | house | house |
| 4 | data_preprocessing | data | 68.82–94.23 | 77.73–99.86 | 4 | 5 | 46 | 46 | house | house |
| 5 | linear_regression | model | 94.23–125.14 | 99.86–134.84 | 8 | 7 | 51 | 54 | house | house |
| 6 | classification | model | 125.14–158.10 | 134.84–162.37 | 6 | 4 | 50 | 51 | house | house_spam |
| 7 | clustering | model | 158.10–183.90 | 162.37–186.22 | 5 | 5 | 47 | 48 | customers | customers |
| 8 | neural_network | model | 183.90–216.83 | 186.22–212.22 | 7 | 6 | 76 | 76 | model | model |
| 9 | training | train | 216.83–248.99 | 212.22–245.20 | 8 | 8 | 47 | 47 | model | model |
| 10 | gradient_descent | train | 248.99–276.75 | 245.20–273.02 | 6 | 5 | 43 | 42 | model | model |
| 11 | overfitting | train | 276.75–309.60 | 273.02–312.62 | 7 | 6 | 45 | 44 | model | model |
| 12 | leakage | evaluate | 309.60–348.72 | 312.62–363.91 | 6 | 7 | 44 | 45 | split | split |
| 13 | precision_recall | evaluate | 348.72–381.17 | 363.91–417.63 | 8 | 10 | 46 | 48 | spam | spam |
| 14 | calibration | evaluate | 381.17–406.00 | 417.63–440.60 | 5 | 3 | 51 | 49 | spam | spam |
| 15 | deployment | deploy | 406.00–431.27 | 440.60–481.44 | 5 | 7 | 45 | 49 | service | service |
| 16 | closing | closing | 431.27–445.61 | 481.44–495.68 | 4 | 2 | 46 | 47 | service | service |

### 2.1 Boundary and handoff table

Fifteen internal boundaries. Six are section changes with a handoff chip; the other nine are concept resets within a section. The 13 story-event boundaries get the renderer’s 0.20 s pre-roll white fade; the opening→dataset and deployment→closing cuts are outside `story_events` and therefore hard cuts.

| # | Boundary | AR time | EN time | AR handoff | EN handoff | Type | First AR/EN sentence |
|---:|---|---:|---:|---|---|---|---|
| 1 | dataset | 21.54 | 19.76 | FRAME→DATA 21.54–22.94 | FRAME→DATA 19.76–21.16 | **hard cut** | 22.15 / 19.76 |
| 2 | data_collection | 41.25 | 47.99 | — | — | fade 0.20 s | 41.33 / 48.02 |
| 3 | data_preprocessing | 68.82 | 77.73 | — | — | fade 0.20 s | 69.04 / 77.98 |
| 4 | linear_regression | 94.23 | 99.86 | DATA→MODEL 94.23–95.63 | DATA→MODEL 99.86–101.27 | fade 0.20 s | 94.48 / 100.17 |
| 5 | classification | 125.14 | 134.84 | — | — | fade 0.20 s | 125.44 / 135.09 |
| 6 | clustering | 158.10 | 162.37 | — | — | fade 0.20 s | 158.40 / 162.62 |
| 7 | neural_network | 183.90 | 186.22 | — | — | fade 0.20 s | 184.17 / 186.47 |
| 8 | training | 216.83 | 212.22 | MODEL→TRAIN 216.83–218.23 | MODEL→TRAIN 212.22–213.62 | fade 0.20 s | 217.23 / 212.25 |
| 9 | gradient_descent | 248.99 | 245.20 | — | — | fade 0.20 s | 249.29 / 245.45 |
| 10 | overfitting | 276.75 | 273.02 | — | — | fade 0.20 s | 277.05 / 273.02 |
| 11 | leakage | 309.60 | 312.62 | TRAIN→EVALUATE 309.60–311.00 | TRAIN→EVALUATE 312.62–314.02 | fade 0.20 s | 310.00 / 312.93 |
| 12 | precision_recall | 348.72 | 363.91 | — | — | fade 0.20 s | 349.02 / 364.16 |
| 13 | calibration | 381.17 | 417.63 | — | — | fade 0.20 s | 381.47 / 417.88 |
| 14 | deployment | 406.00 | 440.60 | EVALUATE→DEPLOY 406.00–407.40 | EVALUATE→DEPLOY 440.60–442.00 | fade 0.20 s | 406.40 / 440.89 |
| 15 | closing | 431.27 | 481.44 | DEPLOY→CLOSING 431.27–432.67 | DEPLOY→CLOSING 481.44–482.84 | **hard cut** | 431.67 / 481.44 |

Boundary semantics are sound: every handoff starts at the new beat, lasts 1.19–1.40 s, sits in the top band (AR y 0.105–0.145; EN y 0.105–0.165), and does not overlap the headline. The two hard cuts are the continuity inconsistency, not the handoff text.

---

## 3. Arabic audit

### 3.1 Headlines and expiry — pass

- 95 `focus_statement` actions, one per sentence, full verbatim sentences (no ellipsis).
- Each action starts at its sentence’s `master_start_seconds` and ends at `master_end_seconds`; no two overlap.
- Inter-sentence gaps are 0.08–0.83 s (mean 0.45 s); the only gap > 0.75 s is 0.83 s at the clustering caveat. This is a visible blink, not a stale headline.
- No V5-style dominant headline remains. The 16 right-column beat titles (`focus_kicker`) are beat-scoped; the 14 panel composition headers are separate objects.

### 3.2 Rail, ticks, handoffs, case — pass semantically, fail typographically

- Rail: five stations `البيانات · الموديل · التدريب · التقييم · النشر`, current `▸`, completed `✓`; 16 re-emissions.
- Ticks: 14 per beat; tick 1 at x 0.94 (rightmost), tick 14 at x 0.06; correct RTL. Current tick blue, completed green, future gray; closing completes 1–13 green and 14 blue.
- Handoffs: six, correct windows and expiry.
- Case card: house → customers → model → split → spam → service; coherent.
- P2: classification still carries `جدول البيوت` (“house table”) while the panel switches to spam/ordinary email; English uses `House / Spam`. Add an Arabic `house_spam` case label.
- P2: handoff `الإطار ✓ → البيانات` and `النشر ✓ → الخلاصة` introduce FRAME/CLOSING, which are not rail stations. The five-station rail never shows them.
- P2: the handoff arrow is U+2192 in an RTL string. It is neutral and not mirrored, so it can read right-to-left as data → frame. Use `←` or reverse the phrase order. The rail `▸` has the same LTR-marker issue.

### 3.3 Sentence support and scene resets — several P1 residuals

| Beat | Finding | Evidence |
|---|---|---|
| classification | **P1 blank definition.** After the title ends at 127.47, the panel is empty until 136.17. s2 (129.16–135.09, “classification predicts a category… spam/not spam/cat/dog/risk”) has no visual object. | `cl-title` 125.75–127.47; next object `cl-x-axis` 136.17. |
| classification | Geometry itself is now correctly anchored, contrary to the final review: axes/line 136.17–138.30 in s3 (135.69–140.44), noise/new house 141.54–144.72 in s4 (140.83–147.89), boundary 148.86–150.88 in s5 (148.41–152.90), shapes 153.68–155.41 in s6 (153.22–157.80). | Action times vs sentence windows. |
| linear_regression | Fit line 103.31–106.79, residuals 106.79–111.01, new point 110.43–111.36, 12–5 s before the fit sentence at 115.82. The panel is a chart; the audio’s “table has one row per house” (102.42–104.30) has no table. | `rg-fit` etc.; s6 at 115.82. |
| data_preprocessing | Three bands are one sentence early: band 1 frame 70.32–72.07 vs labels 79.26; band 2 frame 79.22–80.07 vs labels 83.07; band 3 frame 84.94–86.25 vs labels 89.65. | `pp-r0/r1/r2` frames vs `pp-r*-title`. |
| data_preprocessing | Unspoken imputation: `F1: 12 ؟ 7` then a `6` at 80.16–80.71; another `6` at 78.37–78.92. The audio says only that missing values/outliers must be treated. | `pp-missing`, `pp-impute`, `pp-c0`. |
| precision_recall | Matrix cells TP/FP/FN/TN at 350.55–352.53, during setup/100-email sentence, not the count sentences (355.22–362.31). Old metric cards at 351.98 (precision) and 354.47 (recall) lead the formulas at 362.75/367.22. | `pr-TP-cell` etc.; `pr-precision-metric`. |
| deployment | Old composition `مراقبة/انحراف` at 417.15–419.70 (s3) and `إعادة تدريب` at 419.27–421.82 (s3) precede the retraining sentence 426.91–430.87. Old chips `انحراف/خصوصية/سجلات/زمن الاستجابة` at 424.41–427.29. | `dp-monitor`, `dp-retrain`, `dp-*-chip`. |
| calibration | Gap line/label at 396.30–399.34, in s4 (decision), not the calibration-gap sentence s5 (400.14–405.60); no decision object for s4. | `cal-gap`, `cal-gap-label`. |
| clustering | `مجموعة 1/2` at 161.26–162.60, before s4 (170.55–176.62) says the algorithm does not know names; no analyst object. | `cu-l0`, `cu-l1`. |
| overfitting | `ملاءمة` (“good fit”) at 288.05–291.84 is not spoken. | `pl-good-lbl`. |
| opening | `تدريب 0.95` / `اختبار 0.72` / `فرق التعميم` at 7.95–14.23 are not in the opening audio. | `gen-bar-train`, `gen-bar-test`, `gen-gap`. |

### 3.4 Composition titles are scheduled like annotations

Arabic `lk-title` starts at 322.20 (12.6 s into leakage), `pp-title` at 78.81 (10 s into preprocessing), `cl-title` at 125.75 (at beat start). A panel title that appears mid-beat reads as a late caption. Treat composition titles as beat-start chrome, not semantic labels. P2 unless it causes overlap.

### 3.5 Text fit — passes at the latest check

At the project’s native 1280×720 render with `premium_visuals=True`, the 09:16–09:19 re-layout cleared the Arabic rail, detail-chip, numeric-kicker, and handoff failures. The current Arabic text actions all pass the provider’s `_fit_text`; the earlier 6 handoff failures are gone. The remaining Arabic typography risk is bidi/mixed-label line breaking (§7.2), not box height.

The right column is still tightly stacked (title 0.010–0.110, handoff 0.105–0.145, kicker 0.115–0.210, headline 0.215–0.405, detail chip 0.440–0.600, case 0.665–0.790, rail 0.850–0.950). The boxes overlap, but the text fits; a frame is needed to confirm the handoff does not visually compete with the kicker at section changes.

---

## 4. English audit

### 4.1 Headlines and expiry — pass, with two exceptions

- 89 `focus_statement` actions, one per sentence; no overlaps; each ends at sentence end.
- Gaps 0.32–0.96 s (mean 0.60 s); 18 gaps > 0.75 s. This is more visible than Arabic but still a pause, not a stale headline.
- Two headlines are deliberately shortened:
  - `en-16` s1: “A larger model is not automatically better.” drops “and a high test score is not automatically trustworthy.”
  - `en-16` s2: “The goal is not a model that never changes.” drops “it is a system that detects change and responds safely.”
  Both are valid prefixes, so the professional gate passes, but the on-screen claim is incomplete at the lesson’s closing thesis. P1.
- Two headlines fail the premium box: `en-12` s5 (170 chars, 4 lines, 136 px vs 117 px) and `en-14` s1 (179 chars, 4 lines, 136 px vs 117 px). P0 render blocker.

### 4.2 Rail, ticks, handoffs, case — correct direction, fail text fit

- Rail and 14 ticks are left-to-right: tick 1 x 0.06, tick 14 x 0.94. The revised review’s “ticks reversed” finding is stale; the builder comment is stale, not the geometry.
- `panel_x_range [0.50, 0.96]` and `text_x_range [0.045, 0.475]` are correct in the current timeline; the revised review’s metadata finding is stale.
- Handoffs: six, correct expiry.
- Case cards: house → house/spam → customers → model → split → spam → service; coherent and better than Arabic at classification.
- Text fit: 16 rails fail (33 px vs 30 px), 6 handoffs fail (33 px vs 23 px), 1 detail chip fails (`Optimizer = update rule…` 66 px vs 34 px).
- Three detail-chip pairs share one region at the same time and will fail slot allocation even though each chip fits alone:
  - en-04: `Back to inspection…` + `Data quality / bias` (78.08–82.61).
  - en-15: `Retraining…` + `Shadow test…` (471.03–479.04).
  - en-16: `Monitor → detect drift → retrain` + `Rail: …` (488.82–495.38).
  That adds 6 contextual failures, for **31 English text actions** that cannot render in premium mode.

### 4.3 Sentence support — the main P1/P0 scene gaps

| Beat | Finding | Evidence |
|---|---|---|
| linear_regression | **P1 chart-first panel** (the Phase 5 doc calls this the main remaining P0 visual). Axes at 101.77, points 104.72–111.90, fit line 111.47–113.49, title only at 123.10–125.94. The audio’s table sentence is 111.07–113.50, split 116.64–122.16, fit 122.68–127.74. The panel never shows the house table; the title arrives 23 s into the beat. | `rg-*` vs sentence windows. |
| classification | **P1 clutter/leak.** Category cards 135.83–141.16 support s1. `Same data, different label` 143.46–145.61 supports s2. Price band 149.04–157.29 supports s3 but ticks/task card leak into s4 (156.76–162.12); `Label = cat/dog?` at 157.20 and `$240k` at 157.49 coexist with the new boundary line 156.76. The boundary itself is now present and correctly timed. | `cl-price-*`, `cl-task-animal`, `boundary-line`. |
| training | **PASS on node order.** Loss 223.16 in s3, random 227.40 in s4, Batch/Forward 229.78/231.92 in s5, Backward 235.60 in s6, Update 239.09 in s7, repeat 242.46 just before s8 (243.36). Arrows lead nodes by 6–12 s. | `tl-node*` vs sentences. |
| deployment | Old chips duplicate/lead the new chips: Latency 445.34, Privacy 447.40, Logs 451.19, Drift 462.16, note 474.75; new detail chips at 444.90, 457.67, 471.03, 479.35. All terms are spoken; this is redundancy, not an unspoken step. | `dp-*-chip`. |
| precision_recall | Matrix TP/FP/FN/TN at 369.72–375.72, during the definition/100-email sentences, before the counts at 378.45–387.52. The old metric cards are now correctly formula-anchored (397.71, 402.09, 409.50), contrary to the revised review. | `pr-TP-cell` etc.; `pr-*-metric`. |
| calibration | Chart 419.02–428.87 supports s1; s2 (ranking) and s3 (decision) have no visual change beyond detail chips. | `cal-*`; s2 431.85, s3 436.28. |
| opening | **P1.** The panel is a single-house illustration (0.60–15.89) with exact `$300k`/`220k/300k/410k`; the audio’s key claim is “does not memorize one house; applies the relationship to another house.” No second/unseen house is shown. | `ph-*`. |
| closing | **P1.** The five-stage workflow draws 481.93–487.74 during “A larger model is not automatically better.” The feedback loop 489.73–491.90 supports s2. s1 has no thesis/evidence visual. | `pw-*`. |

### 4.4 Text fit summary

At 1280×720, premium:

| Role | Failures | Example | Required vs available |
|---|---:|---|---:|
| `section_rail` | 16 | `DATA · MODEL · TRAIN · EVALUATE · DEPLOY` | 33 px vs 30 px |
| `section_handoff` | 6 | `MODEL ✓ → TRAIN` | 33 px vs 23 px |
| `case_detail` | 1 standalone + 6 slot-shared | `Optimizer = update rule…` | 66 px vs 34 px |
| `focus_statement` | 2 | `Calibration asks…` / `Scaling features…` | 136 px vs 117 px |

The rail/handoff failures are only 3–10 px short and are the easiest fixes. The detail-pair failures are created by the 0.075 region plus simultaneous chips; the slot allocator divides the region, then each chip needs a full line.

---

## 5. Bilingual bundle

### 5.1 What matches

- Same 16 beat IDs and order; same five rail stations; same six section handoffs; same 14 concept events and 224 ticks; same 16-beat case-card sequence (except the classification label).
- Both use a sentence-scoped headline, a beat-scoped title/kicker, a persistent rail/case, and a sentence-anchored detail chip.
- Both pass the professional, pacing, and semantic gates with 0 warnings/errors:
  - AR: 14/14 semantic events, min relevance 1.0, 13 transitions, 1.75/min, min hold 2.05 s.
  - EN: 14/14, min relevance 1.0, 13 transitions, 1.57/min, min hold 2.25 s.
- Both have 13 pre-roll fades and 2 hard cuts; both use the same 0.20 s white pulse.

### 5.2 Where they diverge

| Dimension | Arabic | English | Consequence |
|---|---|---|---|
| Classification support | Blank panel 127.5–136.2 during definition | Category cards + price band + boundary | Arabic is the weaker language for the special-attention concept. |
| Linear table | Chart, fit 12 s early | Chart, title 23 s late, fit 11 s early | Neither shows the spoken table; English stages the title worse. |
| Preprocessing | Imputation `6`, bands early | Dataset table, quality chips | Arabic teaches an unspoken value; English has no imputation. |
| Precision | Old cards early (351.98/354.47) | Cards formula-anchored | Arabic is one build behind English here. |
| Opening | Generalization cards, 0.95/0.72 | Single house, exact prices | Arabic has the better concept shape but unspoken numbers; English has the better numbers but no “another house.” |
| Text fit | **PASS** at latest check | 31 contextual failures | Arabic’s re-layout cleared all text-fit failures; English remains the larger text-fit problem. |
| Case label | `house` during classification | `house_spam` | Arabic callback under-describes the switch. |

The bundle is structurally parallel but not quality-parallel. The two builders duplicate the chrome code and the scheduler, so every fix has to be applied twice and the two languages have already drifted (Arabic precision cards, English linear title/tick metadata, different classification support). A shared layout/text-fit contract is the systemic fix.

### 5.3 Why the four gates passed while these defects remain

- **Professional quality** receives `text_records=0`; the provider only fills those records during a render with `capture_text_audit=True`. Its missing-label, ellipsis, out-of-canvas, and overlap checks are therefore vacuous on the current specs. It does not run `fit_text_block`.
- **Pacing** measures event duration, reveal, hold, density, and semantic relevance. It does not compare an object to the sentence that names it, so a fit line 12 s early or a blank classification definition still passes.
- **Semantic visual audit** checks that required action-ID fragments exist anywhere in the event. It does not check timing; it also covers only the 14 concept events, so opening and closing are outside it.
- **Professional focus** checks one focus statement per event (prefix match, start lag), not all 95/89 headlines and not their expiry.

Passing the four gates is necessary but not sufficient. The text-fit gate and a sentence-to-object timing audit are the missing checks.

---

## 6. Unspoken-step audit

The task’s five named risks:

| Named step | Spoken? | Visual timing | Verdict |
|---|---|---|---|
| Classification geometry | Yes: regression line in s3, noise/new house in s4, boundary in s5, shapes in s6 (AR); categories s1, same-data s2, price band s3, boundary s4 (EN) | AR geometry 136.17/141.54/148.86/153.68; EN 135.8/149.0/156.76 | **PASS on speech grounding.** AR definition panel is blank; EN task/price objects leak, but no new procedure. |
| Training update/repeat | Yes: update and repeat are explicit in both | AR update 243.35 in s7, repeat 246.32 just before s8; EN update 239.09 in s7, repeat 242.46 before s8 | **PASS.** Arrows lead nodes, but the steps are spoken and labels are sentence-anchored. |
| Deployment traffic | Yes: `Traffic` in AR s1 and EN s2; detail chips present | AR 406.40; EN 444.90 | **PASS.** Old chips duplicate; no unspoken step. |
| Linear table | Yes: “table has one row per house” in both | AR table missing; EN table missing; chart/fit early | **PASS on speech, FAIL on support.** The visual under-teaches, but does not introduce an unspoken step. |
| Preprocessing | AR: only “missing values and outliers must be treated”; EN: quality/bias, no imputation | AR `6` at 80.16 and 78.37; bands early | **AR CONDITIONAL/FAIL:** the specific imputed value is unspoken. **EN PASS.** |

Other unspoken glosses (not procedures): opening `0.95/0.72` (AR), exact prices (EN), `Good fit` / `ملاءمة`, `Group 1/2` before the analyst sentence, `Cutoff = threshold` before the threshold is named, calibration gap in s4. These are P1/P2 glosses, not new procedures. If the project enforces “no unspoken content” strictly, remove them or narrate them; the current cut should not claim a strict pass.

---

## 7. RTL/LTR, mixed labels, captions

### 7.1 Macro direction — pass

| Check | Arabic | English |
|---|---|---|
| Panel | x 0.045–0.505 (left) | x 0.50–0.96 (right) |
| Text column | x 0.525–0.955 (right) | x 0.045–0.475 (left) |
| Text alignment | `rtl`, right | `ltr`, left |
| Tick 1 | x 0.94 (rightmost) | x 0.06 (leftmost) |
| Rail text | Arabic, RTL | English, LTR |
| Internal panel mirror | Panel translated only; glyphs/arrows not flipped | No mirror |

The macro mirror is correct. The English review’s “reversed ticks” and “wrong panel metadata” are stale; the current code and timeline are correct. The English builder docstring and tick comment still say “right-column RTL”/“tick 1 rightmost,” which is a maintenance trap, not a render defect.

### 7.2 Mixed labels — fail/unverified

- 85 of 95 Arabic headlines contain both Arabic and Latin (`Model`, `Dataset`, `Features`, `Weights`, `Learning Rate`, `Precision`, etc.). The renderer switches to FreeSerif for mixed lines, while pure Arabic uses Noto Naskh; the two faces have different metrics and weight.
- The Arabic detail chips are the densest mixed lines (`Weights = أوزان · Bias = انحياز · Activation = دالة تفعيل`; `Latency = استجابة · Traffic = طلبات · Privacy = خصوصية · Monitoring = مراقبة`; `Reliability Diagram = المتوقع مقابل الملاحظ · Calibration Error = الفرق`). The 0.160 re-layout gives them room, but bidi ordering and formula integrity remain unverified without a frame.
- RTL arrows/markers: the handoff uses `→` and the rail uses `▸`. Both are LTR-pointing glyphs in RTL text; the handoff arrow can read backwards. Use `←` for Arabic handoffs, or reverse the text order, and use a left-pointing rail marker.
- No frame exists, so bidi reordering, formula integrity, and line breaks are unverified. The failure risk is high because the chips are already outside the fit box.

### 7.3 Captions — blocked at assembly

There is no V6 caption/subtitle artifact in Phase 4 or Phase 5. The V5 SRT files are known-bad and must not be reused:

- Arabic V5 breaks “كل مثال اسمه Sample، وكل Sample / بيوصفها Features.” at a term boundary.
- English V5 breaks “A feature is a measurable property, such as a / house's size…” after the article “a,” and “Decide what the model will predict, who / will use…” mid-clause.
- V5 caption timings are for the V5 audio and do not match the 445.609/495.675 s V6 masters.

Phase 6 must rebuild captions from the sentence spans in `alignment_all_sentences.json` / the timeline (`master_start_seconds`–`master_end_seconds`), with bidi-aware wrapping and no mid-term breaks. This is a source/assembly fix, not a render-phase tweak. Until it exists, the caption-line-break gate is **not testable**.

---

## 8. Transition templates and visual calm

- **Templates:** every beat uses the same panel fill, title, kicker, case card, rail, 14 ticks, and (at section changes) the same `X ✓ → Y` handoff. This is consistent branding and it makes the rail/case legible. It is also repetitive; the 16 beats are 16 new slides with the same chrome.
- **Fades:** 13 story boundaries get a 0.20 s whole-frame blend to white (max 0.92) *before* the boundary; at the boundary the new frame is full opacity. This is a short pulse, not a 0.9 s wash. It still fades the outgoing rail/case/headline, so the continuity anchors blink at the cut. Opening→dataset and deployment→closing are hard cuts with no fade. P2/P1 render polish.
- **Calm:** pacing gates pass; no late actions; min hold 2.05/2.25 s; max concurrent actions 24/26 at beat starts (mostly chrome). The dense beats are neural (76 actions) and closing (46–47 actions in 14.2 s); neither has label collisions in the spec.
- **Noise:** the English detail-chip pairs (en-04/en-15/en-16) and the Arabic old/new precision/deployment objects are the calm failures: two competing labels or an old card next to the new one.
- **Carry/skeleton:** neither spec has a carry ghost or a pre-built skeleton. This is a render-phase continuity feature, not a content defect. It matters most at opening→dataset and deployment→closing because those are the two hard cuts.

---

## 9. Blockers

### P0 — must fix before a professional render

| # | Blocker | Evidence | Fix class |
|---:|---|---|---|
| P0-1 | **Scene title cannot fit its band.** With `professional_visuals=True` (the professional render path), `show_scene_title=True`; `_TITLE_R` at y 0.010 (AR) / 0.030 (EN) makes the title band 24 px at 720p. `_fit_text` needs 43 px (EN) / 69 px (AR) at the minimum premium size and raises `ProviderOutputError` on the first frame. With legacy visuals it clips instead of raising, which is also unacceptable. | Provider `_fit_text` with the scene titles. | **Source-level:** set `show_scene_title=False` (the per-beat title already carries the label), or move the title region below the band and enlarge it. |
| P0-2 | **English premium text fit: 31 contextual failures.** 16 rails (33 px vs 30 px), 6 handoffs (33 px vs 23 px), 1 detail (66 px vs 34 px), 2 headlines (136 px vs 117 px), plus 6 slot-shared detail actions. | Provider `_fit_text` at 1280×720, premium. | **Source-level:** rail 0.070→0.075, handoff 0.060→0.075, shorten or widen the two long headlines, and stop stacking two chips in one region. |
| P0-3 | **No V6 caption track; V5 captions are broken.** | No Phase 4/5 SRT; V5 Arabic/English SRT line breaks shown above. | **Source/assembly:** rebuild from sentence spans; do not reuse V5. |

### P1 — blocks frame acceptance

| # | Issue | Evidence | Fix class |
|---:|---|---|---|
| P1-1 | Arabic classification definition panel is blank 127.5–136.2. | `cl-title` ends 127.47; `cl-x-axis` starts 136.17; s2 is 129.16–135.09. | Source: add category/task cards for s1–s2. |
| P1-2 | Neither language shows the spoken house table in linear regression; the fit line leads the fit sentence (AR 12 s, EN 11 s). English composition title arrives at 123.10, 23 s into the beat. | `rg-*`/`rg-title` vs s2–s7. | Source: table → split → line → MAE, title at beat start. |
| P1-3 | English closing s1 uses a workflow recap for “a larger model is not automatically better”; Arabic closing has no generalization callback object. | `pw-*` 481.93–487.74; EN closing s1 481.57–487.89. | Source: thesis/evidence card, or move workflow to s2. |
| P1-4 | Old composition objects lead/compete with the sentence-anchored chips: AR precision cards 351.98/354.47; AR deployment chips 424.41–427.29; AR linear fit 103.31; AR preprocessing bands; EN classification price/task leak 148.12–158.70; EN deployment old chips 445.34–474.75; EN precision matrix 369.72–375.72. | Action times in §3.3/§4.3. | Source: remove or re-time the old composition actions; keep one object per idea. |
| P1-5 | Arabic preprocessing `6` is an unspoken imputation value. | `pp-impute` 80.16–80.71; `pp-c0` 78.37–78.92; audio says only “treat.” | Source: remove the value, label it “example,” or narrate it. |
| P1-6 | Arabic mixed-script detail chips and RTL handoff arrow are unverified and likely to break. | 85/95 mixed headlines; chips now fit but bidi is unverified; `→` in RTL. | Source/render: add bidi tests and `←`. |
| P1-7 | Composition titles are scheduled as annotations, not beat chrome (AR leakage 322.20; EN linear 123.10, precision 396.49, leakage 332.50). | `*-title` times vs beat starts. | Source: force titles to beat start/instant. |

### P2 — polish/documentation

- Arabic classification case card `جدول البيوت` vs English `House / Spam`.
- Rail/handoff taxonomy: `FRAME`/`CLOSING` are not rail stations.
- Opening exact numbers `0.95/0.72` (AR) and `$300k`/`220k/300k/410k` (EN) are illustrative, not spoken.
- `Good fit` / `ملاءمة`, `Group 1/2` before the analyst sentence, `Cutoff` before the threshold is named, calibration gap in s4.
- 0.20 s whole-frame fade; no carry tab/ghost/skeleton; 2 hard cuts.
- Builder docstring/tick comments still say “right-column RTL” and “tick 1 rightmost” for English; code is correct.
- `case_detail` is not a renderer-recognized role; it gets body-size typography. Add it to the detail-style branch or rename it.

---

## 10. Source-level fix vs render-phase blocker

| Item | Source-level fix? | Render-phase? | Notes |
|---|---|---|---|
| Scene-title band / title overlap | **Yes** | Confirms | `show_scene_title` or region move; deterministic. |
| Rail/handoff/kicker/detail text fit | **Yes** | Confirms | Region heights and role styles; add a fit gate. |
| Long English headlines | **Yes** | Confirms | Shorten, split, or enlarge the region. |
| Arabic classification blank | **Yes** | Confirms | Add composition objects for s1–s2. |
| Linear table | **Yes** | Confirms | Re-author the composition. |
| Old chips / early geometry | **Yes** | Confirms | Remove or re-time in the builder. |
| Preprocessing `6` | **Yes** | Confirms | Remove/relabel. |
| Captions | **Yes** (assembly) | Confirms | Rebuild from sentence spans. |
| Whole-frame fade / carry / skeleton | No | **Yes** | Provider-level transition; needs frames. |
| Bidi shaping / mixed-font line breaks | Partly | **Yes** | Needs a rendered frame; may also need a font/line-break fix. |
| Tick descenders / safe-bottom | No | **Yes** | Inspect at 720p and 1080p. |
| Rail/case/title wash at boundaries | No | **Yes** | 0.20 s pre-roll; panel-only fade. |

The important distinction: a *render blocker* can have a *source-level fix*. P0-1–P0-2 are deterministic layout failures; they should be fixed in the builders and verified with a text-fit test before any render. P0-3 is an assembly/source fix. The only true render-phase blockers are the fade/carry/skeleton behavior and pixel-level bidi/clipping, which cannot be signed off from JSON.

---

## 11. Recommended order

1. Add a `fit_text_block(..., premium=True)` gate over every text action at 1280×720 and 1920×1080, with the renderer’s actual base sizes and roles. Fail the build, not the render.
2. Fix the title band (`show_scene_title=False` is the smallest change) and re-run the gate.
3. Arabic text fit is clean; enlarge the English rail/handoff regions, shorten or widen the two long headlines, and split the three English chip pairs.
4. Re-run the fit gate on the two long English headlines and the three detail-chip pairs after the region change; do not stack two chips in one slot.
5. Re-author/anchor the P1 scene objects: Arabic classification s1–s2, both linear tables, Arabic preprocessing, Arabic precision, both deployment old chips, English closing thesis.
6. Rebuild captions from sentence spans; never reuse V5.
7. Render a review master at 1280×720 (and one 1080p text-fit probe); inspect the 16 beats and 15 boundaries, especially 0.00, 21.54, 125.14, 156.76, 406.00, 431.27, 481.44, and the six handoffs.
8. Only then claim frame acceptance. The current JSON cannot.

---

## 12. Evidence and limits

**Read:** Phase 4/5 visual specs, scene specs, timelines, manifests; `phase4/reviews/visual-qa-ar*.md`, `phase5/reviews/visual-qa-en*.md`; `scripts/build_arabic_phase4_visual.py`, `scripts/build_english_phase5_visual.py`; `src/ai_video_generator/video/professional_quality.py`, `visual_pacing.py`, `semantic_visual_audit.py`; `src/ai_video_generator/video/text_layout.py`; `deterministic_whiteboard_provider.py`; V5 SRT files for the caption comparison.

**Checks run:** all four gates on both scene specs (professional, pacing, semantic; diversity was reported by the prior reviews and is not re-run here); action-time extraction from the visual specs; sentence-window comparison; exact `_fit_text` at 1280×720 with `premium_visuals=True`; tick/rail/case/handoff enumeration; headline gap/overlap computation; V5 SRT line-break inspection.

**Limits:** no render exists, so pixel claims are predicted from code and spec. The artifacts were rebuilt during the review; all numbers are pinned to the hashes in §0 and must be re-verified. No human playback, OCR, or Arabic native-speaker line-break review. The text-fit check uses the project’s 1280×720 provider defaults; a 1080p render uses different base sizes and should be probed separately.

---

## 13. Bottom line

The Phase 4/5 visual plans are a real improvement over V5: sentence headlines expire, the rail and ticks are present and correctly directed, the case card and handoffs carry continuity, and the four gates pass. The bilingual bundle is structurally aligned.

They are not renderable as-is. Arabic text fit now passes, but the scene title cannot fit its reserved band, 25 English standalone (31 contextual) text actions fail the premium fit, two English headlines need four lines, and the Arabic definition of classification has an eight-second blank panel. Those are source-level fixes, not reasons to abandon the design. The remaining P1s are staging and support issues: the linear table is still missing, the English closing is a workflow recap, and old composition objects still compete with the new sentence-anchored chips.

**Arabic: conditional pass at design level; fail at render level.**  
**English: conditional pass at design level; fail at render level.**  
**Bundle: structurally aligned, not quality-aligned; fail as-is for a Phase 6 render until P0-1–P0-3 are closed.**
