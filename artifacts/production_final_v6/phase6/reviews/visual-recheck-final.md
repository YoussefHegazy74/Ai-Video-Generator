# Phase 6 — Visual Recheck Final Addendum

**Mode:** read-only. No render, TTS, paid API, or source/media edit. This report is the only write.  
**Date:** 2026-11-27 09:57 EET  
**Verdict:** **Arabic passes the requested text/rail/headline checks; English does not.** `audit_scene_text()` returns zero failures for both languages, but a sentence-midpoint render finds **10 English text actions** that raise `ProviderOutputError` in premium mode. The bundle is correctly `conditional_pass`, but its “text-fit pending” wording is no longer accurate.

---

## 0. Snapshot and duration note

| Artifact | Value |
|---|---|
| Arabic visual spec | 770 actions, SHA-256 `11a18c923cbc2e1751702f93676d4605f02f45e02097840056d8472e67640de4` |
| Arabic scene spec | **445.235 s**, SHA-256 `21294d2d929d7cc1881d0691d04edb298025388b34717ebdaea400b57fee6302` |
| Arabic timeline | 16 beats, 6 handoffs, 445.235 s, SHA-256 `456a4b158a8e354677f238128db3bb68aac76b5728f9246eb7e5a073f688d1cf` |
| English visual spec | 799 actions, SHA-256 `3ed61a5288d12bb1ac17b3ab28fd080c95905fd2453aaa64f18e5b6ee60c7e35` |
| English scene spec | 495.675 s, SHA-256 `73cdcea83d90462dc906cc1c225eb39d8261506e31031c3813f74665ba21a062` |
| English timeline | 16 beats, 6 handoffs, 495.675 s, SHA-256 `247daa603020af05292a86440967d46c34750f33c3d6c911b3cfa4e41b4c2605` |
| Bilingual bundle | SHA-256 `d069c270778dd652638143a629f71beb67dddab9cb4dbf2b27c2276ea266ead3` |
| Captions manifest | SHA-256 `0bbe5e11207b8143b8ed2667bed4aeb3aeb9f0c7a20b248e18b05e331bf1eeb1` |
| Render | **None** |

**Duration discrepancy:** the current Arabic master, visual spec, scene spec, timeline, bundle, and captions manifest are all **445.235 s**, not the 450.335 s stated in the brief. They are internally consistent at 445.235. If 450.335 is the approved master, this snapshot is a different cut; do not render it as the approved one without resolving that.

The workspace was still being rebuilt during this recheck; the hashes above are the reviewed snapshot. The latest English text failures were reproduced twice on this snapshot.

---

## 1. `audit_scene_text()` exact results

Run with `DeterministicWhiteboardProvider(..., premium_visuals=True)`.

| Size / fps | AR records | AR failures | EN records | EN failures |
|---|---:|---:|---:|---:|
| 960×540 / 15 | 232 | **0** | 240 | **0** |
| 1920×1080 / 24 | 232 | **0** | 240 | **0** |

Records by role are identical at both sizes: 14 `focus_statement`, 14 `section_rail`, 5 `section_handoff`, 3 `case_detail`, 28 `focus_kicker`, 14 `case_card`, plus diagram labels. No `fits=False` text or label records.

**Why the sizes are identical:** at 960×540 the provider supersamples ×2 to 1920×1080; at 1920×1080 it renders natively at 1920×1080. Both use the same 1080p text layout, so 960/15 is a downsampled 1080p layout, not an independent small-canvas test.

**Why the audit misses failures:** it samples only `story_event.end_fraction - 0.002` (14 points). Sentence headlines, handoffs, and detail chips expire before the beat end, so the audit captures only 14 of 95/89 headlines and 3 detail chips. A sentence-midpoint render is required for text-fit acceptance.

---

## 2. Sentence-level text render — the exact failures

Same provider, premium mode, sampling every sentence-scoped text action at mid-window and start+0.05. This is the check the audit does not perform.

| Language | Sampled actions | Render exceptions | Unique actions hit | True failing text blocks |
|---|---:|---:|---:|---:|
| Arabic | 246 | **0** | 0 | **0** |
| English | 264 | **33** | 17 | **10** |

The 17 unique hits include 7 co-active headlines/rails that abort only because a neighboring block in the same frame failed. The 10 true failures:

| # | Action | Beat / time | Text | Required vs available |
|---:|---|---|---|---:|
| 1 | `st-english-phase5-ev178-text-177` | en-04 / 80.34 s | `Back to inspection: quality before split` | 48 vs 28 px (shared slot) |
| 2 | `st-english-phase5-ev179-text-178` | en-04 / 80.34 s | `Data quality / bias` | 48 vs 28 px (shared slot) |
| 3 | `st-english-phase5-ev362-text-378` | en-08 / 208.16 s | `Optimizer = update rule (this example: gradient descent)` | 96 vs 57 px (2 lines) |
| 4 | `st-english-phase5-ev569-text-585` | en-12 / 343.39 s | `Scaling features before splitting, using a patient's later records...` | 208 vs 159 px (4 lines at 34) |
| 5 | `st-english-phase5-ev657-text-673` | en-14 / 424.68 s | `Calibration asks whether predicted probabilities match observed...` | 192 vs 182 px (4 lines at 31) |
| 6 | `st-english-phase5-ev716-text-732` | en-15 / 475.03 s | `Retraining: validation + shadow testing` | 48 vs 30 px (shared slot) |
| 7 | `st-english-phase5-ev717-text-733` | en-15 / 475.03 s | `Shadow test = run the new model beside the old one` | 48 vs 30 px (shared slot) |
| 8 | `st-english-phase5-ev758-text-774` | en-16 / 484.73 s | `Larger model ≠ automatically better · test score ≠ trustworthy` | 96 vs 57 px (2 lines) |
| 9 | `st-english-phase5-ev759-text-775` | en-16 / 492.10 s | `Monitor → detect drift → retrain` | 48 vs 30 px (shared slot) |
| 10 | `st-english-phase5-ev760-text-776` | en-16 / 492.10 s | `Rail: DATA · MODEL · TRAIN · EVALUATE · DEPLOY` | 48 vs 30 px (shared slot) |

**Classification:** 4 standalone overflows (rows 3, 4, 5, 8) and 3 two-chip collisions (rows 1–2, 6–7, 9–10). In premium mode these raise `ProviderOutputError`; in legacy mode they clip. Arabic has no equivalent failure.

This is a **source-level blocker**, not a render-phase unknown. The English detail-chip region is 0.075 high; two chips in one window get about 28–30 px each, below the 48 px line. The long headlines need 4 lines and exceed the 159/182 px slots.

---

## 3. Headlines, handoffs, rail, stale text

### 3.1 Headlines

- **Arabic:** 95/95 exact sentence text, exact `master_start/end` within 0.01 s, all `expires=True`; no overlaps; maximum inter-sentence gap 0.83 s. **PASS.**
- **English:** 89/89 exact text, all `expires=True`; no overlaps; maximum gap 0.96 s. Two start offsets: `en-12` s5 starts 0.21 s late (338.09 vs 337.88); `en-14` s1 starts 0.27 s late (418.15 vs 417.88). Both end exactly at sentence end. **PASS with 0.21/0.27 s alignment note.**
- No stale headline: no action remains active after its sentence end; no two headlines active at once.

### 3.2 Handoffs and rail

- **Rail yield:** at every handoff start the rail is absent, the handoff occupies the bottom rail band alone, and the new rail returns after the handoff. Verified by rendering the handoff windows; no rail/handoff bbox overlap. **PASS.**
- **Handoff expiry:** all six handoffs have `expires=True` and end before or at the first spoken sentence.
  - Arabic: all six end **0.16–0.35 s before** the first sentence. **PASS.**
  - English: three end **0.25 s before** (data→model, train→evaluate, evaluate→deploy); three end **exactly at 0.00 s** (frame→data, model→train, deploy→closing). The exact-boundary cases leave no positive lead; at 24 fps the handoff can remain visible for the first frame of speech. **PASS with a 0.00 s edge note.**
- No stacked rail/handoff text. No stale handoff.

### 3.3 Case-detail and legacy composition text

- All sentence-scoped `case_detail` actions have `expires=True`; no stale chip after its sentence.
- The 10 English failures above are three same-window chip pairs plus four standalone overflows; this is the remaining stacked-text defect.
- No role-less `write_text` actions exist; all text has a semantic role. Legacy composition **labels** (shape labels, titles, old precision/deployment cards) still persist in their shape windows and are not sentence-scoped; that is the source of the remaining P1 leaks, not a stale `focus_statement`.

---

## 4. Gates

| Gate | Arabic | English | Notes |
|---|---|---|---|
| Professional | **PASS**, 0/0 | **PASS**, 0/0 | 770/799 actions; `text_records=0`, so typography is not tested. |
| Pacing | **PASS**, 0/0 | **PASS**, 0/0 | 13 transitions; 1.75/1.57 per minute; min hold 2.05/2.253 s; 0 late actions. |
| Semantic | **PASS**, 14/14 | **PASS**, 14/14 | Minimum relevance 1.0. |
| Diversity | **PASS**, 14 unique | **PASS**, 13 unique | English dataset composition repeats for preprocessing; accepted. |

All four gates pass, but they still do not test sentence-level text fit. The English failures in §2 are invisible to all four.

---

## 5. Earlier P1 reconciliation

| Earlier P1 | Current state | Verdict |
|---|---|---|
| **Arabic classification blank definition** | `Classification = فئة` chip now covers s2 131.31–137.13 (s2 131.19–137.12). s1 127.17–130.29 still has only the panel title 125.38–127.10, which ends before s1 begins, so s1 remains blank. Boundary starts 148.49, 2.25 s before s4 150.74; shapes start 153.31, 2.25 s before s5 155.56. | **Partially resolved.** Definition supported; s1 blank and boundary/shape lead remain P1. |
| **Arabic preprocessing imputed `6`** | The `6` is gone; `pp-impute` and `pp-c0` are `✓`. Band frames still lead labels: 71.44–73.20 vs label 80.42; 80.65–81.50 vs 84.50; 86.37–87.68 vs 91.08. | **Resolved** for the unspoken value; band timing remains P2. |
| **English classification price/task leakage** | Boundary label removed; boundary line 156.76. Price ticks 154.86–157.29 cross into s4 (156.66–162.12); `Label = cat/dog?` 157.20, `$240k` 157.49, `Classification MEDIUM` 159.25. | **Not resolved.** P1. |
| **English linear table** | Still chart-first; title 123.10–125.94, axes 101.77, fit 111.47; no house table. | **Not resolved.** P1. The bundle calls this render-phase; it is source-level re-authoring. |
| **Closing recap** | English workflow 481.93–487.74 runs during s1 481.44–487.89; the new thesis chip `Larger model ≠...` 481.57–487.89 fails 96/57. Arabic workflow 435.85–442.19 fits the “complete picture” recap; no generalization callback. | **Not resolved.** P1 English; P2 Arabic callback. |

Other residuals: Arabic precision old cards 355.81/358.30 vs formula sentences 366.57/371.05; Arabic deployment old `إعادة تدريب` 423.10 and chips 428.24–431.12 compete with the sentence-anchored chips; English deployment old chips 445.34–474.75; English precision matrix 369.72 early. These are staging P1s, not new procedures.

---

## 6. Bundle and captions

- `bilingual_bundle.json` is internally consistent at 445.235/495.675 s, 770/799 actions, 6 handoffs, 14 concept events; validation errors/warnings are empty; readiness is `conditional_pass`.
- Bundle blockers still include English runtime 495.7 s > 8:00, English master RMS −22.18 dBFS vs −20.0 ±0.5, whole-frame fade/no carry ghost, English linear chart, and “frame-level text-fit pending.” The first two are non-visual; the last two need updating: the English text-fit failure is already deterministic, and the linear chart is source-level.
- `captions_manifest.json` is `PASS`: 124 AR / 125 EN cues, absolute times, 445.235/495.675 s, max 2 lines. The SRT line breaks still split phrases: English cue 1 ends “by / hand, we show a” and cue 2 starts “program…”; Arabic splits “Parameters / الـ” then “Model…”. The manifest validates timing/line count, not semantic line breaks. This remains an assembly/source issue.

---

## 7. Source-level blockers vs render-phase checks

**True source-level blockers (fix before a premium render):**

1. **English 10 text-fit actions** in §2: four standalone overflows and three same-window chip pairs. They raise in premium mode and clip in legacy mode.
2. **Arabic classification s1 blank / boundary and shapes 2.25 s early**; s2 is now supported.
3. **Arabic linear table missing/fit 14.6 s early; English linear table missing/title 23 s late.**
4. **English classification price/task leak into s4; Arabic precision/deployment old labels early; English deployment old labels.**
5. **English closing thesis chip fails 96/57 and the workflow still runs during s1.**
6. **Caption line breaks** split phrases/terms; the manifest does not catch this.

**Render-phase checks (cannot be accepted from JSON):**

- Whole-frame fade, carry ghost/skeleton, panel-only crossfade.
- Pixel-level bidi/line-break appearance for the 85/95 mixed Arabic headlines and the mixed detail chips.
- Final frame inspection of the 16 beats/15 boundaries, opening/closing frame cards, and title-free top band.
- The rail/handoff handover passes in the render path; no render-phase blocker there.

**Test-design issue:** `audit_scene_text()` samples only event ends, so it misses the 10 English failures. Add sentence-midpoint samples (and at least one sample per `expires=True` action) to the acceptance gate; the 960/540 and 1920/1080 runs are the same 1080p layout because of supersampling.

---

## 8. Bottom line

- **Arabic:** audit 0 failures, 95/95 headlines exact and expiring, all six handoffs before the first sentence, rail yields correctly, gates pass. Remaining issues are P1 staging (classification s1/boundary, linear table, old precision/deployment labels) and P2 band timing. Not frame-accepted.
- **English:** audit 0 failures, 89/89 headlines exact with two small start offsets, handoffs/rail pass, gates pass, but **10 text actions deterministically fail** at both requested sizes. This is a render blocker, not a pending inspection.
- **Bundle:** `conditional_pass` is defensible, but the visual blocker list must be updated to include the English text-fit failures and to classify the linear-table rebuild as source-level.
