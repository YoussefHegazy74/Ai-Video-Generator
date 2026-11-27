# Phase 6 — Bilingual Audio Continuity Review

**Reviewer:** Phase 6 bilingual audio-continuity reviewer (read-only)  
**Date:** 2026-11-27  
**Repository:** `/mnt/data/AI-Video-Generation`  
**Branch / HEAD:** `integration/full-team-integration` / `b99c4812ff0145d60cefba0456914246194715d7`  
**Scope:** Phase 4 Arabic and Phase 5 English narration masters, manifests, ASR coverage, source builders and plan modules; both languages independently and as one bilingual bundle.  
**Constraints:** read-only. No TTS, paid API, render, source, audio, manifest, or visual edit. This report is the only file written.

**Pinned artifacts:**

| Artifact | SHA-256 | Duration |
|---|---|---:|
| `phase4/arabic/arabic_phase4_master.wav` | `0e69fd6df30bcd9197ae6af27dddf102d260d19648f0c51097aa8a05390d2c54` | 445.609 s |
| `phase4/arabic/arabic_phase4_manifest.json` | `d13a27d08e381040c8e0504db6d3c603494261b4c5b29dc077865b58ed1e21d5` | — |
| `phase5/english/english_phase5_master.wav` | `af52614bae2be0dc2e8f85d94663af99cd0dc7e8b94046588a80d63ebdf9c84f` | 495.675 s |
| `phase5/english/english_phase5_manifest.json` | `b0a284348a10bc36e8f49469a8aabfc9636e117fe42183ab091765cc4b22aa91` | — |

The visual specs were regenerated at 08:51–08:52 local, after the audio masters. The audio findings below are pinned to the masters above; visual-timing observations were re-checked against the regenerated specs.

---

## 0. Verdict

| Layer | Arabic | English | Bilingual bundle |
|---|---|---|---|
| Sentence/source integrity | **PASS** — 95/95 exact, unique | **PASS** — 89/89 exact, unique | **PASS** — 184/184 |
| Audio cut integrity | **FAIL** — one duplicate speech fragment | **PASS** — no neighbor bleed | **FAIL** — Arabic blocker carries over |
| Beat-boundary continuity | **FAIL** — dataset start is a ghost word; 2 short section jumps | **CONDITIONAL PASS** — no hard cut; run-join inversion | **FAIL** — Arabic P0 |
| Exact-zero / pauses | **PASS** — max zero 1.79 ms; 62 pauses | **CONDITIONAL** — 229 ms digital runs; passes 0.35/0.5 s, fails 0.05 s | **CONDITIONAL** — threshold policy unresolved |
| Join rhythm | **PASS** — run 0.74 s, beat 0.83 s | **FAIL** — run 1.025 s > beat 0.725 s | **FAIL** — inconsistent policy |
| Level | **PASS** — −20.00 dBFS | **CONDITIONAL/FAIL** — −22.18 dBFS vs −20.0 target | **FAIL** — 2.18 dB overall, up to 4.08 dB per beat |
| ASR/review rows | **CONDITIONAL** — content present; counts unreconciled; numerals unverified | **PASS** — 89/89 at ≥0.90; 6 rows 0.90–0.96 | **FAIL** — one policy, two thresholds |
| Captions | **NOT IMPLEMENTED** — legacy builder ends 37.743 s early | **NOT IMPLEMENTED** — legacy builder ends 43.025 s early | **NOT IMPLEMENTED** |
| Final verdict | **FAIL (one P0)** | **CONDITIONAL PASS** | **BLOCKED** |

**Bottom line:** the English recut is free of cut speech at sentence and beat boundaries; it remains a conditional pass because of the run-join inversion, the −22.18 dBFS level, and the 229 ms digital-zero runs. The Arabic recut is not clean. Its dataset beat begins with a 0.38 s duplicate fragment from the word `التقييم` in the opening, present at 21.539–21.92 s and recognised by ASR as `قيم` at 21.54 s. That is a new P0 not reported in Phase 4 or in the Phase 6 integration review, and it invalidates any audio-continuity reading of the bundle's “core bilingual continuity contract: passed” claim.

---

## 1. Method and evidence

### 1.1 Metadata layer

- Plan module ↔ manifest: every plan sentence compared in order, with exact text and source ref.
- Manifest ↔ change CSV: every row compared for beat, order, text, and source.
- Manifest ↔ scene spec: every `narration_segment.text` compared to the concatenated beat sentences.
- Manifest ↔ ASR coverage: every coverage row compared in order and text.
- Source refs: every `scene/segment[index]` resolved against the approved V3 scene set; duplicate refs, missing refs, and text mismatches counted.
- Timing: beat start/end contiguity, sentence monotonicity, sentence-inside-beat, `master_start_seconds`/`master_end_seconds`, and visual-timeline equality checked.

### 1.2 Acoustic layer

- 24 kHz mono 16-bit PCM read directly from WAV.
- RMS/peak, clipped samples, exact-zero share, and longest exact-zero run.
- Speech intervals at −38 dBFS with a 20 ms RMS window and 5 ms hop; intervals shorter than 120 ms apart merged as consonant closures.
- Speech-to-speech gaps at every run join, beat join, and section jump.
- Run-edge neighbour check: RMS inside the 0.10 s lead/trail beyond the first/last selected sentence.
- ASR word-window check: every word midpoint assigned to a sentence; words extending >0.12 s outside the sentence window counted as potential bleed.
- Duplicate check: cross-correlation of the Arabic dataset pre-roll against the opening; sample-level comparison where the match was found.
- ASR coverage threshold sensitivity from the published `matched_fraction` values.

### 1.3 Limits

- No human listening. “Audible”, “abrupt”, and “duplicate” are waveform/ASR findings, not a listening sign-off.
- ASR is not content truth. Code-switched Latin terms and Arabic numerals are systematically under-recognised.
- No render exists, so caption burn-in, A/V sync in frames, and section-card legibility were not inspected.
- Source sentence indices depend on the V3 splitter; a different splitter could shift an index.
- No TTS, paid API, render, or source edit was performed.

---

## 2. Bilingual metrics table

| Metric | Arabic (ar-EG) | English (en) | Bilingual check |
|---|---:|---:|---|
| Master duration | **445.609 s** (7:25.6) | **495.675 s** (8:15.7) | 50.066 s difference; separate lessons, not one merged timeline |
| Sentences / beats / source runs | **95 / 16 / 33** | **89 / 16 / 40** | Same 16-beat, 7-section contract; different row/run counts |
| Rows retained / added / dropped | **42 / 53 / 0** | **41 / 48 / 1** | 83 retained, 101 added, 1 dropped |
| New TTS / new-audio rows | **0 / 0** | **0 / 0** | Pass; dependencies are explicit, not recorded |
| Source refs unique / exact text | **95/95** | **89/89** | Pass both |
| Peak / RMS | **−1.53 / −20.00 dBFS** | **−1.50 / −22.18 dBFS** | English 2.18 dB low; per-beat delta up to 4.08 dB |
| Per-beat RMS range | **−21.82 to −18.53 dBFS** (3.29 dB) | **−22.61 to −21.70 dBFS** (0.91 dB) | Arabic is less level-consistent |
| Exact-zero share / longest run | **0.70 % / 1.79 ms** | **4.39 % / 229.17 ms** | Both pass a 0.5 s hold gate; English fails a 0.05 s rule |
| Joins (run + beat) | **32** (17 + 15) | **39** (24 + 15) | English report's “20 joins” is stale |
| Join median | **0.79 s** (run 0.74, beat 0.83) | **run 1.025 s, beat 0.725 s** | Arabic hierarchy correct; English inverted |
| Joins ≥ 0.6 s | **26/32** | **31/39** | Similar aggregate, different distribution |
| Natural pauses | **62** (0.35–0.885 s, median 0.55) | **49** (0.39–1.53 s, median 0.54) | Similar pause culture |
| Section jumps below 0.6 s | **2/6** (0.330, 0.345) | **4/6** (0.480, 0.525, 0.530, 0.530); all ≥0.48 | Arabic audio-only fails; the 0.330 is ghost-masked, true gap ~1.03 after AUD-01 |
| ASR rows | **95** | **89** | — |
| ASR ≥ 0.90 matched fraction | **24/95** | **89/89** | Different reality, different reported “strong” threshold |
| ASR < 0.50 matched fraction | **5/95** | **0/89** | Arabic review set is larger than reported |
| ASR mean matched fraction | **0.763** | **0.995** | — |
| Manifest `reviewed_rows` | **36** (32 medium, 4 low) | **2** (2 medium) | Different semantics; not comparable without a policy |
| Reported “strong” | **92/95 at ≥0.45** | **89/89 at ≥0.90** | Same word, different cutoff — bundle-level QA defect |
| New-audio dependencies | **8** (6 core) | **6** (2 hard) | None recorded |
| Captions | **none; legacy drift 37.743 s** | **none; legacy drift 43.025 s** | Not implemented; cumulative builder is unsafe |
| Runtime vs planning target | 7:25.6; 20.6 s over the 7:05 Phase 3 target | 8:15.7; 15.7 s over the 8:00 cap | Both over target; English is the named residual |
| Audio continuity verdict | **FAIL (AUD-01)** | **CONDITIONAL PASS** | **BLOCKED** |

---

## 3. Gate matrix

Status vocabulary: `PASS`, `PASS_WITH_EXCEPTION`, `FAIL`, `NOT_RUN`, `NOT_IMPLEMENTED`.

### 3.1 Sentence and beat gates

| Gate | Rule | Arabic | English | Bundle |
|---|---|---|---|---|
| **S1 Completeness** | Every plan sentence appears once, in order, exact text, unique ref | **PASS** 95/95 | **PASS** 89/89 | **PASS** 184/184 |
| **S2 Monotonicity** | Start < end; next start ≥ previous end; inside beat | **PASS** | **PASS** | **PASS** |
| **S3 Audio edges** | First/last 20 ms of every run ≤ −38 dBFS; fades only in silence | **PASS** 33 runs | **PASS** 40 runs | **PASS** |
| **S4 ASR content** | Every sentence resolves to content; no missing sentence | **PASS** content; **FAIL** count policy | **PASS** | **FAIL** policy |
| **S5 Sentence gap** | <0.08 s only inside a continuous run; cross-run splice ≥0.15 s | **PASS** | **PASS** | **PASS** |
| **S6 Word boundary** | No sentence start/end inside a word; no prefix/suffix bleed | **PASS** at source-row level | **PASS** | **PASS** |
| **S7 Duplicate/overlap (metadata)** | No repeated source ref; no duplicate sentence text; no omitted selected sentence | **PASS** | **PASS** | **PASS** |
| **S8 Pause preservation** | No compression of internal source pauses | **PASS** 62 pauses | **PASS** 49 pauses | **PASS** |
| **S9 Edge fades** | 5 ms only at outer beat edges; no fade on speech | **PASS** | **PASS** | **PASS** |
| **S10 Neighbour isolation (new)** | No speech from an unselected source sentence inside a run lead/trail; no waveform duplicate >0.10 s | **FAIL** — dataset fragment | **PASS** | **FAIL** |
| **S11 Numeric verification (new)** | Spoken numerals in a worked example are ASR-verified or human-listened | **NOT_RUN** — 7 numeric sentences | **PASS** — ASR recognises 25/15/10/0.60 | **FAIL** |

**S10 is the missing gate.** S3 checks only the first/last 20 ms. The Arabic dataset cut is silent for its first 20 ms, then contains 0.38 s of the previous sentence's tail. The edge test passes; the audio is still wrong.

### 3.2 Join, level, and delivery gates

| Gate | Rule | Arabic | English | Bundle |
|---|---|---|---|---|
| **B1 Beat registry** | 16 beats, fixed order, same IDs, 14 concepts | **PASS** | **PASS** | **PASS** |
| **B2 Section order** | frame → data → model → train → evaluate → deploy → closing; 1,3,4,3,3,1,1 | **PASS** | **PASS** | **PASS** |
| **B3 Duration sum** | Beat sum = master ±0.02 s; no gaps/overlaps | **PASS** | **PASS** | **PASS** |
| **B4 Beat joins** | Section jump ≥0.40 s acoustic, or rendered section card; within-section ≥0.30 s | **FAIL audio-only** — 0.330 / 0.345 | **PASS** — minimum section jump 0.480 | **FAIL** |
| **B5 Join hierarchy** | Median run join ≤ median beat join + 0.05 s | **PASS** — 0.74 ≤ 0.83 | **FAIL** — 1.025 > 0.725 | **FAIL** |
| **B6 Exact-zero hold** | No editorial zero hold; threshold must be stated | **PASS** — 1.79 ms | **PASS at 0.35/0.5 s; FAIL at 0.05 s** — 229 ms | **CONFLICT** — one policy needed |
| **B7 Clipping** | Peak ≤ −1.0 dBFS; no clipped samples | **PASS** | **PASS** | **PASS** |
| **A6 ASR policy** | One threshold and one count; every review row adjudicated | **FAIL** | **PASS** at ≥0.90 | **FAIL** |
| **X10 Captions** | Cues from absolute master times; last cue ends at master | **NOT_IMPLEMENTED** | **NOT_IMPLEMENTED** | **NOT_IMPLEMENTED** |
| **H1 Handoffs** | 6 per language; section sequence matches | **PASS** | **PASS** | **PASS** |
| **H2 Handoff timing** | Handoff ends by first sentence onset + 0.15 s | **FAIL** — 0.79–1.145 s overlap | **FAIL** — 1.10–1.40 s overlap | **FAIL** |
| **H4 Short section card** | If B4 fails, card readable ≥1.0 s or persists to first sentence | **NOT_RUN** — cards in plan, no render | **N/A** | **NOT_RUN** |
| **Z1 Last beat** | Closing is last; no content after | **PASS** | **PASS** | **PASS** |
| **Z2 Last sentence** | Complete; ends within 0.4 s of master end | **PASS** — 0.400 s | **PASS** — 0.300 s | **PASS** |
| **Z3 Opening callback** | Closing returns to the opening thesis in speech or labeled visual | **PASS** | **FAIL/CONDITIONAL** — no spoken return | **FAIL/CONDITIONAL** |

The H2 overlap is visual, but it matters to audio continuity: a 1.4 s handoff chip can compete with the sentence headline while the first sentence is already speaking. At the Arabic dataset boundary, it competes with a ghost word.

---

## 4. Arabic independent validation

### 4.1 Sentence completeness and source refs

| Check | Result |
|---|---|
| Plan sentences in manifest | **95/95**, exact order and text |
| Unique source refs | **95/95**; no duplicate ref |
| Duplicate sentence text | **0** |
| Change CSV rows | **95**; 42 retained + 53 added; exact match to manifest |
| Scene-spec text | 16/16 segments match the beat sentence concatenation |
| Source audio hashes | 3/3 match the manifest |
| Missing source refs | **0** |
| Cut warnings | **0** |
| ASR words >0.12 s outside sentence window | **0** |
| Run edges silent | 33/33, −82.7 to −49.0 dBFS |

At the row level the Arabic cut is source-complete. There is no missing sentence, no duplicated source reference, and no duplicated sentence text. The defect is inside the audio span of one run, not in the row list. The change CSV has no row for the pre-roll fragment, so row-level QA cannot see it.

### 4.2 New P0 — dataset beat starts with a duplicate ghost word

**Finding.** The first 0.61 s of the `dataset` beat is pre-roll before the first dataset sentence. It contains 0.38 s of duplicated speech from the opening's sentence `scene-001/seg-2[7]` (`جودة العلاقة دي بتعتمد على الأمثلة والـ Features وصدق التقييم.`). ASR recognises the fragment as `قيم` at **21.54–21.84 s**; the dataset question `طيب إيه هو الـ Dataset؟` does not start until **22.149 s**.

| Evidence | Value |
|---|---|
| Dataset beat start | **21.539 s** |
| First dataset sentence start | **22.149 s** |
| Pre-roll | **0.610 s** |
| Duplicate speech | **~0.381 s**, ASR `قيم` at 21.54–21.84, confidence 0.974 |
| Opening source sentence | `scene-001/seg-2[7]`, appears in full at 6.738–10.829 s |
| Duplicate waveform match | opening master **10.449–10.830 s**; normalised correlation **0.99999994** |
| Source run start | **94.09 s**; first selected sentence source start **94.70 s** |
| Source run start method | `source_silence_94.050_94.110` |
| Edge test | first 20 ms at −65.99 dBFS; passes S3 |
| Fragment RMS / following room tone | **−29.3 / −58.5 dBFS** (≈29 dB above room tone) |
| Screen at the same time | kicker `الـ Dataset: Samples وFeatures وLabels`, handoff `الإطار ✓ → البيانات` at 21.54/21.57 |

**Why it happens.** In `scripts/build_arabic_phase4_audio.py:334-360`, the previous-sentence bound is looked up only inside the same source segment:

```python
prev_key = (refs[0].scene_id, refs[0].segment_id, first_index - 1)
floor = (float(rows[prev_key]["end"]) + 0.02) if prev_key in rows else 0.0
```

For a segment-first ref (`first_index == 0`, as `scene-001/seg-3[0]` is), `prev_key` is index `-1`, which does not exist, so `floor` becomes `0.0`. `_refine_start` is then allowed to walk backward to an earlier silence. The target start was 94.30 s, but the function found the 94.05–94.11 s silence and moved the cut to 94.09 s, which is just before the tail of the preceding sentence. The first 20 ms is silent, so the builder's edge probe and `cut_warnings` both pass.

**Impact.** A listener would hear the opening end, a short pause, a ghost `…قيم`, another short pause, then `طيب إيه هو الـ Dataset؟`. The screen has already changed to the Dataset section. This violates the Phase 2/6 requirement that no accidental interruption, missing word, or premature scene transition occur. It also contradicts the Phase 4 claim “no duplicate/overlap found” and any audio-continuity reading of the Phase 6 bundle's “core bilingual continuity contract: passed”. The Phase 6 independent integration review's description of both masters as “source-verified and splice-safe” is not supported for Arabic at this boundary; this is exactly the splice class Phase 2 was meant to eliminate.

**Scope.** This is the only beat-start pre-roll word in either master once the first word of a beat is excluded (the Arabic opening's `أهلا` at 0.0 s and English training's `training` at 0.02 s are first words of their beats, not bleed; the dataset's first word is `طيب` at 22.20 s, after the ghost). The same `floor = 0.0` pattern exists in `scripts/build_english_phase5_audio.py:378-404`, but the English source layout did not trigger a speech-bearing lead in the current cut. The guard must be fixed in both builders.

**Fix (no TTS).**

- When `first_index == 0`, set `floor` to the previous source segment's last sentence end (or to the segment start if the source file begins there), not `0.0`.
- Do not move a run start earlier than `run_start - lead_target` unless the whole lead is verified silence.
- Add a regression gate: for every run, the 0.10 s after the cut and before the first selected sentence must be ≤ −45 dBFS; and no 0.10 s waveform segment may correlate >0.99 with a non-adjacent run.
- Rebuild the Arabic master; re-run ASR; verify the `قيم` ghost is gone and the dataset question starts at the beat’s first sentence.

### 4.3 Boundaries, exact-zero, pauses, joins, section jumps, level

| Measure | Arabic result | Gate |
|---|---|---|
| Speech intervals straddling a beat boundary | **0** | PASS |
| Run edges with neighbour speech in lead/trail | **1** — dataset, 0.38 s | **FAIL** |
| Exact-zero share / longest | **0.70 % / 1.79 ms** | PASS |
| Natural pauses | **62**; 0.35–0.885 s; median 0.55 s | PASS |
| Joins | **32** = 17 run + 15 beat | PASS count |
| Run-join median | **0.740 s** (0.505–0.870) | PASS |
| Beat-join median | **0.830 s** (0.330–1.195) | Hierarchy PASS |
| Joins ≥0.6 s | **26/32** | PASS aggregate |
| Section jumps | opening→dataset **0.330 s**; overfitting→leakage **0.345 s**; other four 0.885–1.195 s | **FAIL audio-only (2/6)** |
| Peak / RMS | **−1.533 / −20.001 dBFS** | PASS |
| Per-beat RMS | **−21.82 to −18.53 dBFS** (3.29 dB) | P2 consistency |
| Clip count | **0** | PASS |

The two short section jumps are below the shortest natural pause (0.35 s). The plan has 1.4 s handoff chips at both boundaries (`الإطار ✓ → البيانات` at 21.539 and `التدريب ✓ → التقييم` at the 309.599 beat start; action at 309.63), so the video product can mitigate them. Audio-only fails. The dataset handoff cannot mitigate the ghost word because the ghost is speech, not silence.

**The 0.330 s opening→dataset measurement is measured to the ghost, not to the dataset question.** The opening's last speech offset is 21.225 s; the ghost onset is 21.555 s; the dataset question begins at **22.255 s**. The true gap after AUD-01 is therefore about **1.03 s**, above the 0.6 s policy. Removing the ghost likely fixes one of the two "hard" Arabic section jumps; only overfitting→leakage (0.345 s) should remain. Re-measure after the rebuild.

The Arabic join hierarchy is correct: run joins are shorter than beat joins. This is the opposite of English and should be the reference policy.

### 4.4 ASR coverage and review rows

The Arabic coverage file has 95 rows. No sentence is missing, and every row has at least two matched tokens. The reported “92/95 strong” is reproducible only with a **matched-fraction ≥ 0.45** cutoff:

| Cutoff | Rows ≥ cutoff | Rows < cutoff |
|---|---:|---:|
| ≥0.90 | **24/95** | 71 |
| ≥0.80 | 45/95 | 50 |
| ≥0.70 | 65/95 | 30 |
| ≥0.60 | 80/95 | 15 |
| ≥0.50 | **90/95** | 5 |
| ≥0.45 | **92/95** | 3 |
| ≥0.40 | 95/95 | 0 |

The three rows below 0.45 are the three the Phase 4 report lists: clustering, forward pass, precision spam count. The five rows below 0.50 add the training-role sentence and the mini-batch sentence:

| # | Beat | Sentence | Matched fraction | Similarity | ASR content | Disposition |
|---:|---|---|---:|---:|---|---|
| 15 | data_collection | `الـ Training Set للتعلم، الـ Validation Set للاختيار، والـ Test Set للتقييم النهائي.` | 0.462 | 0.622 | `ال … للتعلم … اختيار وتست للتقييم النهائي` | Code-switch; content present |
| 35 | clustering | `الـ Clustering بيجمع Samples متشابهة.` | 0.400 | 0.472 | `كلاسترز يجمع سامبرز متشابهة` | Code-switch; content present |
| 43 | neural_network | `الـ Forward Pass بيمرر الـ Input خلال الطبقات ويطلع Output.` | 0.400 | 0.486 | `الفروع … بمرر الإنترنت خلال الطبقات ويطلع أو` | Code-switch; content present |
| 50 | training | `خد Mini-Batch، اعمل Forward Pass، وقارن الـ Output بالـ Labels باستخدام الـ Loss.` | 0.462 | 0.593 | `خذ مني اعمل فورورد باس وقارن الأوت بالليبانيز باستخدام اللص` | Code-switch; content present |
| 75 | precision_recall | `الـ Model قال Spam على 20 إيميل.` | 0.429 | 0.910 | `الموضوع سبام على …` | Code-switch + number 20 not verified |

No missing sentence was found. All five are recognition limits, not content omissions. The precision row is the most important because the numeral 20 is not ASR-verified.

**Numeric listening set.** ASR does not recognise the central Arabic worked-example numerals. Seven sentences need a listening sign-off:

| Time | Sentence | ASR result |
|---|---|---|
| 351.70–352.80 | `عندنا 100 إيميل.` | `عندنا … ميل` |
| 353.00–355.00 | `الـ Model قال Spam على 20 إيميل.` | `الموضوع سبام على …` |
| 355.20–358.90 | `15 منهم Spam فعلاً، و5 إيميلات عادية.` | `… منهم سبام فعلا وخمس إيميلات عادية` |
| 359.10–362.30 | `وفوّت 10 إيميلات Spam قال عليها عادية.` | `وفوت عاشر إيميلات سبام …` |
| 362.70–366.90 | `الـ Precision = 15 ÷ 20 = 0.75.` | `بسجن يساوي … في المائة` |
| 367.20–371.60 | `الـ Recall = 15 ÷ 25 = 0.60.` | `ريكول يساوي …` |
| 384.00–390.60 | `Model بيقول 0.9 … حوالي 90% …` | `… في المئة …` |

The source spans are complete and the text is exact, so the numbers are present by construction. They are not independently verified. `asr_coverage` cannot confirm them, and no human listening was performed.

**Manifest review rows.** The manifest's 36 `reviewed_rows` (32 medium, 4 low) are alignment-confidence rows, not 36 ASR failures. The four `low` rows are:

- opening model definition (`scene-001/seg-1[6]`), manifest 0.400, coverage 0.700;
- data-collection validation roles (`scene-001/seg-12[1]`), 0.462 both;
- neural forward pass (`scene-002/seg-1[7]`), 0.400 both;
- precision spam count (`scene-002/seg-10[2]`), manifest 0.286, coverage 0.429.

The manifest and coverage disagree on two of the four rows. The “36 reviewed / 4 low / 5 below 0.50 / 3 below 0.45 / 92 strong” figures are five different counts. One policy and one table are required before sign-off.

### 4.5 Arabic known residuals

| Residual | Current status | Gate |
|---|---|---|
| Training update/repeat | **Resolved in audio.** Sentences 7–8 are `الـ Optimizer بيعدل كل Weight…` and `كرر مع الـ Batch اللي بعدها.` ASR hears `يعدل` and `كرر`. | PASS content |
| Training pacing | The loop frame (`تعالوا نشوف Training Loop صغير…`) arrives 14.5 s before the first loop action (`ابدأ بـ Weights عشوائية`). | P1 pacing |
| Deployment traffic | `Traffic` is named in sentence 1 but not defined in speech. The visual chip `Traffic = طلبات` appears at 406.48. The block still has no spoken deployment definition or calibration→deployment bridge; the camera-drift example remains. | PASS_WITH_EXCEPTION for video; audio-only fail |
| Classification opener | The bridge `نفس الـ Dataset ممكن يخدم Taskين حسب الـ Label` precedes the definition `الـ Classification بيتوقع فئة…` by ~3.5 s. It is a deliberate regression→classification bridge, not a regression-line callback. | PASS with caveat; swap if a definition-first gate is enforced |
| Section jumps | 0.330 s (ghost-masked; ~1.03 s after AUD-01) and 0.345 s; after the ghost fix, likely only overfitting→leakage remains. | FAIL audio-only now; re-measure after rebuild |
| Numerals | Seven numeric sentences not ASR-verified. | NOT_RUN (listening) |

The Arabic training loop is no longer missing update/repeat. The remaining training issue is pacing, not content. Deployment is still a concerns list with a visual definition, and the camera example still has no camera model elsewhere in the lesson.

---

## 5. English independent validation

### 5.1 Sentence completeness and source refs

| Check | Result |
|---|---|
| Plan sentences in manifest | **89/89**, exact order and text |
| Unique source refs | **89/89**; no duplicate ref |
| Duplicate sentence text | **0** |
| Change CSV rows | **89**; 41 retained + 48 added; 1 current-row drop (camera drift) |
| Scene-spec text | 16/16 segments match |
| Source audio hashes | 5/5 match |
| Missing source refs | **0** |
| Cut warnings | **0** |
| ASR words >0.12 s outside sentence window | **0** |
| Run edges silent | 40/40, −240 to −67 dBFS |

The audio antecedent for the linear table is present: `Here is a concrete first pass at the house-price problem.` at 107.16 s precedes `The table has one row per house.` at 111.07 s. The recall denominator is spoken: 15 true positives + 10 missed = 25. The camera-drift row is gone, replaced by transaction drift.

### 5.2 Boundaries, exact-zero, pauses, joins, section jumps, level

| Measure | English result | Gate |
|---|---|---|
| Speech intervals straddling a beat boundary | **0** | PASS |
| Run edges with neighbour speech in lead/trail | **0** | PASS |
| Beat-start pre-roll words | **0** (training `training` at 0.02 s is the first word) | PASS |
| Exact-zero share / longest | **4.39 % / 229.17 ms** | PASS at the 0.35/0.5 s gate; FAIL at the integration plan's 0.05 s rule |
| Natural pauses | **49**; 0.39–1.53 s; median 0.54 s | PASS |
| Joins | **39** = 24 run + 15 beat | PASS count |
| Run-join median | **1.025 s** (0.535–1.135) | **FAIL hierarchy** |
| Beat-join median | **0.725 s** (0.480–0.830) | — |
| Joins ≥0.6 s | **31/39** (23/24 run, 8/15 beat) | Mixed |
| Section jumps | 0.480, 0.525, 0.530, 0.530, 0.825, 0.830 | PASS audio-only |
| Short beat joins (<0.6 s) | **7/15** | P2 |
| Peak / RMS | **−1.500 / −22.181 dBFS** | **FAIL target / CONDITIONAL** |
| Per-beat RMS | **−22.61 to −21.70 dBFS** (0.91 dB) | PASS consistency |
| Clip count | **0** | PASS |

The run-join inversion is the main English audio defect. The lesson pauses about 1.0 s between source runs inside a beat and about 0.725 s between beats. Seventeen run joins sit at 1.025–1.135 s. The cause is in the builder: intra-beat `lead_target`/`trail_target` are 0.25 s, and `_room_tone` may insert 0.30 s more when the zero-gap is below 0.15 s. The Arabic builder uses 0.30/0.40 and no room-tone insertion, and gets the correct hierarchy.

The seven short beat joins are: opening→dataset 0.530, dataset→collection 0.490, neural→training 0.480, gradient→overfitting 0.480, overfitting→leakage 0.525, precision→calibration 0.490, deployment→closing 0.530. All are within the natural range (0.39–1.53), so they are not hard cuts. They are a policy issue, not a content defect.

**Exact-zero threshold conflict.** The integration plan's B6 rule says “no exact-zero run ≥0.05 s” but marks the English 0.229 s run as PASS. The Phase 5 test uses `< 0.35 s`. Those three positions cannot all be true. This review treats the 229 ms English zeros as a P2 caveat only because the Phase 5 test and report use 0.35/0.5 s; under a 0.05 s rule, English fails and needs a room-tone or remaster pass. The bundle must publish one threshold.

### 5.3 ASR coverage and review rows

English ASR is strong and internally consistent:

| Measure | Result |
|---|---|
| Rows | 89 |
| ≥0.90 matched fraction | **89/89** |
| <1.0 | **6** (0.900–0.960) |
| Mean matched fraction | **0.995** |
| Mean similarity | **0.989** |
| Manifest reviewed rows | **2 medium** |
| Lowest rows | split sentence 0.900; weights/biases 0.900; training definition 0.941; leakage examples 0.960; recall 0.917; accuracy 0.958 |

All six sub-1.0 rows are spelling/numeral recognition variants, not missing content. The recall sentence is ASR-verified: `fifteen divided by twenty five … zero point six zero`. The two medium review rows are content-complete.

The English report's “89/89 strong” is fair **if strong means ≥0.90**. The Arabic report's “92/95 strong” uses ≥0.45. The bundle cannot present those as the same metric.

### 5.4 English known residuals

| Residual | Current status | Gate |
|---|---|---|
| Linear table antecedent | **Audio pass.** C1 is present; “The table” has an antecedent. | PASS audio |
| Linear table visual | **Still chart-first.** `Train 80%` appears at 102.51 s and `Area` at 102.88 s, before the table sentence begins at 111.07 s (headline 111.12) and the split sentence begins at 116.53 s (headline 116.64). The panel does not re-author into table → split → line → MAE. | FAIL visual (P0, referenced) |
| Runtime | **8:15.7** (495.675 s); 15.675 s over the 8:00 cap; 40.675 s over the 7:35 Phase 3 target. | CONDITIONAL |
| Level | **−22.18 dBFS** vs −20.0 target; peak −1.50; per-beat −22.61 to −21.70. | FAIL/CONDITIONAL |
| Run-join inversion | **1.025 s run vs 0.725 s beat.** | FAIL/P1 |
| Exact-zero | **229 ms / 4.39 %** digital silence; no run ≥0.5 s. | PASS with P2 caveat |
| Closing return | No spoken generalization callback; visual recap is the fallback. | CONDITIONAL/P1 |
| Threshold / clustering→neural | EN-N3/EN-N2 not recorded; visual chips/case switch. | PASS_WITH_EXCEPTION if labeled guided overview |

The linear-table audio antecedent is no longer a defect. The visual panel is still a release blocker, but it is outside audio-continuity scope and already tracked by the integration review.

---

## 6. Bilingual consistency

### 6.1 Timing semantics: `speech_seconds`, `event_seconds`, captions

The two manifests use the same field set and the same structural meaning:

| Field | Arabic | English | Meaning |
|---|---:|---:|---|
| Sum `speech_seconds` | 445.609 s | 495.675 s | Equals master duration |
| Sum `event_seconds` | 445.609 s | 495.675 s | Equals `speech_seconds`; no holds |
| Sum sentence `duration_seconds` | 407.866 s | 452.650 s | Source-span speech windows |
| Sum `sentence_speech_seconds` | 407.866 s | 452.650 s | Same as above |
| Delta (`speech_seconds` − sentence sum) | **37.743 s** | **43.025 s** | Run-edge room tone/silence |
| Delta as share of runtime | **8.47 %** | **8.68 %** | Similar |
| `hold_seconds` | absent (implicit 0) | absent (implicit 0) | No editorial holds |
| Beat `audio.duration_seconds` | equals `speech_seconds` | equals `speech_seconds` | Consistent |

**Assessment.** Arabic and English are consistent with each other: both set `speech_seconds == event_seconds == beat audio duration` (`build_arabic_phase4_audio.py:500-501`, `build_english_phase5_audio.py:555-556`), and both expose absolute `master_start_seconds`/`master_end_seconds`. This is defensible because there are no editorial holds. It is not the legacy V6 semantic, where `speech_seconds` excludes an appended `hold_seconds`. A downstream consumer that expects `speech_seconds` to equal the sum of sentence durations will be wrong by 37.743 s (Arabic) or 43.025 s (English).

**Caption hazard.** The repository's legacy `build_caption_cues()` (`src/ai_video_generator/video/captions.py:106-158`) advances a cursor by `sentence["duration_seconds"]` and `hold_seconds`; it never reads `master_start_seconds`. Applied directly to these manifests:

| Language | Cues | Last cue end | Master end | Shortfall | `validate_cues` errors |
|---|---:|---:|---:|---:|---:|
| Arabic | 124 | 407.866 s | 445.609 s | **37.743 s** | 0 |
| English | 125 | 452.650 s | 495.675 s | **43.025 s** | 0 |

`validate_cues()` only checks order, overlap, line length, and that cues do not exceed the duration. It does not check that the cue timeline reaches the master end, so it reports success while captions stop 38–43 s early. The visual builders do use absolute master times (`build_arabic_phase4_visual.py:593-656`, `build_english_phase5_visual.py:604-646`), so the visual timeline is correct; the caption path is not.

**Required contract.**

- `sentence_speech_seconds` = sum of sentence source spans.
- `speech_seconds` = delivered beat audio (speech + internal pauses + run-edge room tone), excluding editorial holds.
- `event_seconds` = `speech_seconds` + `hold_seconds` (0 in these cuts).
- Captions must use `master_start_seconds`/`master_end_seconds`, never cumulative sentence durations.
- Add a test that the last cue ends at the master end ±0.1 s and that every cue starts within 0.15 s of its sentence's `master_start_seconds`.

### 6.2 Join policy and rhythm

The two builders use different join policies:

| Policy | Arabic | English |
|---|---|---|
| Intra-beat lead/trail | 0.30 s | 0.25 s |
| Section lead/trail | 0.40 s | 0.30 s |
| Room-tone insertion | none | `_room_tone` up to 0.30 s when zero-gap <0.15 s |
| Special case | none | training loss→loop forced room tone |
| Run-join median | **0.740 s** | **1.025 s** |
| Beat-join median | **0.830 s** | **0.725 s** |
| Hierarchy | **correct** (run < beat) | **inverted** (run > beat) |
| Section jumps | 4/6 ≥0.8; 2 fail | 2/6 ≥0.8; 4 short but ≥0.48 |

The Arabic policy produces the intended rhythm: a shorter pause inside a beat, a longer pause between sections. The English room-tone insertion plus 0.25 s edges produces the opposite. The English addendum already identified this as the main audio-only defect; this review confirms it and adds the split medians.

**Recommendation.** Use the Arabic hierarchy as the shared policy: target run joins 0.60–0.80 s and beat joins 0.75–0.90 s, capped by available source silence. Cap English room-tone insertion at 0.15–0.20 s, or skip it when the measured gap is already ≥0.55 s. Re-measure all 24 run joins and 15 beat joins at −38 dBFS, and require `median(run) ≤ median(beat) + 0.05`.

### 6.3 Level

| Measure | Arabic | English | Delta |
|---|---:|---:|---:|
| Master RMS | **−20.00 dBFS** | **−22.18 dBFS** | **2.18 dB** |
| Peak | −1.53 dBFS | −1.50 dBFS | 0.03 dB |
| Per-beat RMS range | −21.82 to −18.53 | −22.61 to −21.70 | — |
| Loudest beat | training −18.53 | opening −21.70 | 3.17 dB |
| Quietest beat | data_collection −21.82 | training −22.61 | 0.79 dB |
| Worst per-beat delta | training −18.53 | training −22.61 | **4.08 dB** |

The overall 2.18 dB mismatch will be audible in a back-to-back bilingual release. The per-beat delta is worse: the Arabic training beat is 4.08 dB hotter than the English training beat, and the Arabic calibration beat is 3.46 dB hotter. The English master is peak-limited: `normalization_gain_db` is 5.248 dB, but the −1.5 dBFS ceiling stops it before −20 dBFS RMS. A true-peak limiter or a documented −22.2 dBFS delivery level is required. If the languages are played back-to-back, remaster English to −20.0 ±0.5 dBFS. If they are separate products, document the offset, but do not present both as “−20 dBFS target”.

### 6.4 ASR and review-row policy

This is the largest QA-semantics inconsistency:

| Item | Arabic | English |
|---|---|---|
| Coverage rows | 95 | 89 |
| “Strong” count | **92/95** | **89/89** |
| Implied threshold | **≥0.45** | **≥0.90** |
| Rows ≥0.90 | **24/95** | **89/89** |
| Rows <0.50 | **5** | **0** |
| Mean matched fraction | **0.763** | **0.995** |
| Manifest `reviewed_rows` | 36 (32 medium, 4 low) | 2 medium |
| Report review count | 3 (below 0.45) | 2 medium |
| Numeric verification | not ASR-verified | ASR-verified |

A reader who sees “92/95” and “89/89” will assume the same bar. They are not the same bar. Under a single ≥0.90 policy, Arabic is 24/95 strong and English is 89/89. Under a single ≥0.50 policy, Arabic is 90/95 and English is 89/89. Under the report's ≥0.45 Arabic cutoff, English would be 89/89 but the label “strong” no longer means “near-exact”.

**Recommendation.** Adopt one policy, for example:

- `strong`: matched fraction ≥0.90;
- `review`: 0.50–0.90, with a listening disposition;
- `fail`: <0.50, with a listening disposition and a source re-check.

Then publish one table per language with counts and every review row. If code-switch tokenisation is the reason Arabic scores low, fix the tokenizer or report a code-switch-normalised score alongside the raw score; do not lower the bar silently.

### 6.5 Structural parity

The structural contract is consistent:

- 16 beats in both, same IDs and order;
- 7 sections with counts 1,3,4,3,3,1,1;
- schema labels differ (`6.2-arabic-phase4` vs `6.3-english-phase5`) but the manifest, beat, sentence, run, visual-spec, timeline, and scene-spec field sets are identical;
- identical `master_start_seconds` semantics;
- identical 14 concept ticks and 6 handoffs;
- identical `speech_seconds == event_seconds` semantics.

The differences are numeric policy (join padding, level, runtime) and QA threshold, not schema shape. A thin bilingual bundle is therefore viable; a merged authoring workflow is not needed.

### 6.6 The bundle manifest's continuity claim is not supported

`phase6/bundle/bilingual_bundle.json` (09:03) records:

- `validation.errors: []`;
- `readiness: "conditional_pass"`;
- Arabic coverage `strong: 92, weak: 3`;
- English coverage `strong: 89, weak: 0`;
- no audio join metrics, no level delta, no duplicate/neighbour gate, no caption status.

`bilingual_bundle.md` says “Core bilingual continuity contract: **passed**”. If that means the structural 16-beat/7-section contract, it is true. If it means audio continuity, it is false because of AUD-01. The bundle does not distinguish the layers, so the claim is ambiguous; it should be split into `structural_contract: passed` and `audio_continuity: failed` (or `conditional` once AUD-01 is fixed). It is also not a like-for-like ASR statement because of the threshold mismatch. The bundle should be regenerated after AUD-01 with:

- `readiness: "blocked"` or `conditional_pass` with explicit exceptions;
- `qa.audio.neighbour_isolation`, `join_hierarchy`, `level_delta`, `caption_status`;
- `asr.policy_id`, `threshold`, and `review_dispositions`;
- the Arabic numeric listening set.

The bundle's blocker list also omits the English run-join inversion, the English exact-zero caveat, and the Arabic duplicate fragment. It should not be used as the release truth until those are added.

---

## 7. Known residual disposition

| Residual | Language | Current evidence | Disposition |
|---|---|---|---|
| Training update/repeat | AR | Sentences 7–8 present; ASR `يعدل`, `كرر`; loop complete | **Resolved content**; P1 pacing only |
| Deployment traffic | AR | `Traffic` named in sentence 1; visual chip `Traffic = طلبات`; no spoken definition/bridge; camera drift remains | **PASS_WITH_EXCEPTION for video**; audio-only fail |
| Classification opener | AR | Bridge at 125.44, definition at 128.90; intentional same-dataset contrast | **PASS with caveat**; swap if definition-first gate |
| Linear table | EN | C1 at 107.16, table at 111.07; visual `Train 80%` at 102.51 | **Audio PASS; visual FAIL** |
| Runtime | EN | 495.675 s = 8:15.7; 15.675 s over 8:00 | **CONDITIONAL**; accept or trim |
| Level | EN | −22.18 dBFS vs −20.0; 2.18 dB overall; up to 4.08 dB per beat | **FAIL/CONDITIONAL**; remaster or document |
| Run-join hierarchy | EN | Run 1.025 s > beat 0.725 s; 17 run joins ~1.03 s | **FAIL/P1**; rebalance |
| Section jumps | AR | 0.330 s (ghost-masked) / 0.345 s; visual cards exist | **FAIL audio-only now**; AUD-01 likely fixes the first; render/accept cards |
| ASR counts | AR/EN | 92/95 at ≥0.45 vs 89/89 at ≥0.90; 36/5/4/3 counts | **FAIL policy**; one table |
| Numerals | AR | 7 numeric sentences not ASR-verified | **NOT_RUN**; listening |
| Captions | Both | No artifacts; legacy builder drifts 37.743/43.025 s | **NOT_IMPLEMENTED** |
| Digital zeros | EN | 229 ms longest; 4.39 % share | **PASS at 0.35/0.5 s; FAIL at 0.05 s**; policy needed |
| Per-beat level range | AR | 3.29 dB range; training 3.29 dB hotter than data_collection | **P2 consistency** |

---

## 8. Blockers and conditions

### 8.1 Must-fix blockers

| ID | Severity | Language | Finding | Required action |
|---|---|---|---|---|
| **AUD-01** | **P0** | AR | Dataset beat starts with a 0.38 s duplicate fragment of `التقييم` at 21.539–21.92; ASR `قيم` 21.54–21.84; waveform match 0.99999994 to opening 10.449–10.830 | Fix segment-first `floor` in both builders; rebuild Arabic master; add S10 regression; re-ASR |
| **AUD-02** | **P1 (P0 for back-to-back)** | EN/Bundle | English RMS −22.18 dBFS vs −20.0; 2.18 dB below Arabic overall; up to 4.08 dB per beat | True-peak limiter to −20.0 ±0.5, or documented exception; add level-delta gate |
| **AUD-03** | **P1** | EN | Run-join median 1.025 s > beat-join 0.725 s; 17 run joins 1.025–1.135 s | Reduce English lead/trail and room-tone cap; target run 0.60–0.80, beat 0.75–0.90 |
| **AUD-04** | **P1** | AR | Two audio-only section jumps now: 0.330 s opening→dataset (ghost-masked; ~1.03 s after AUD-01) and 0.345 s overfitting→leakage | Rebuild AUD-01 first; re-measure; render/verify the remaining 1.4 s section card or extend with source room tone to ≥0.6 s |
| **AUD-05** | **P1** | AR/Bundle | ASR “strong” is 92/95 at ≥0.45 but 89/89 at ≥0.90; 36 reviewed rows, 4 low, 5 <0.50, 3 <0.45; numerals unverified | One policy, one table, every review row adjudicated; add numeric listening checklist |
| **AUD-06** | **P1 (P0 for caption deliverable)** | Both | No caption artifacts; legacy cumulative builder would end 37.743 s (AR) / 43.025 s (EN) early | Build captions from absolute `master_start_seconds`; add last-cue-end test |

### 8.2 Conditions / signed exceptions

- **AUD-02 exception:** if the languages are separate products, document −22.2 dBFS as the English delivery level. If they are back-to-back, remaster.
- **AUD-03 exception:** accept the inverted run-join rhythm only with a listening sign-off and a note that it is a policy choice, not a natural limit.
- **AUD-04 exception:** the Arabic video may rely on section cards; after AUD-01, re-measure opening→dataset (expected ~1.03 s) and verify the remaining overfitting→leakage card. Cards must render and remain readable for ≥1.0 s. Audio-only fails.
- **AUD-05 exception:** accept code-switch recognition limits only after the five weak rows and seven numeric rows are listened to and dispositioned.
- **AUD-06 exception:** none recommended. Captions are a delivery requirement, and the current path is demonstrably wrong.
- **AUD-07 (P2/P1 by policy):** English 229 ms digital-zero runs. Accept only under a documented ≥0.35 s policy; under the integration plan's 0.05 s rule, repair them.
- **AUD-08 (P2):** Arabic per-beat level range 3.29 dB. Accept as source-driven, or add a beat-level consistency note.
- **AUD-09 (P1):** English runtime 8:15.7. Accept or trim optional content; do not cut the restored false-negative/capacity sentences.
- **AUD-10 (P0 visual, referenced):** English linear panel chart-first. Blocks final visual acceptance, not audio continuity.
- **AUD-11 (P1 content, referenced):** Arabic six core spoken dependencies (N3, N4, N5, N5b, N6, N7) and English two hard dependencies (N2, N3). Label the product a guided overview if unrecorded.
- **AUD-12 (P0 global, referenced):** no render or frame acceptance. The audio is the clock; the visual/render contract still has to pass.

### 8.3 What is not a blocker

- Arabic and English sentence counts differ; that is expected and allowed.
- The two languages have separate builders and plans; the structural contract is the shared layer.
- The English report's 53 natural pauses vs the addendum's 49 is a reporting defect, not an audio defect; the audio has 49 pauses.
- The Arabic 62 natural pauses / 32 joins count is consistent with 95 sentences / 33 runs.
- The English camera-drift row was deliberately replaced by transaction drift; the change CSV's 1 drop is correct.
- The Arabic training frame delay is a pacing choice, not a missing update/repeat.

---

## 9. Required actions and acceptance gates

### 9.1 Before any release render

1. **Fix AUD-01.** Set the segment-first floor in `scripts/build_arabic_phase4_audio.py` and `scripts/build_english_phase5_audio.py`; rebuild the Arabic master; verify the dataset pre-roll is ≤ −45 dBFS from 21.539 to 22.149 and no `قيم` ASR token remains.
2. **Add S10 to the test suite.** For every run, check 0.10 s inside each lead/trail for speech from an unselected sentence, and cross-correlate every 0.10 s window against non-adjacent runs; fail on correlation >0.99. The current audio tests check exact-zero, peak, and monotonic timestamps, but not neighbour speech or duplicates.
3. **Resolve AUD-02.** Remaster English to −20.0 ±0.5 dBFS with a true-peak limiter, or sign the −22.2 dBFS exception. Re-measure per-beat RMS and publish the delta.
4. **Resolve AUD-03.** Rebalance English run joins; re-measure all 24 run and 15 beat joins; require median(run) ≤ median(beat) + 0.05.
5. **Resolve AUD-04.** Rebuild AUD-01 first, then re-measure opening→dataset (expected ~1.03 s). Render or verify the remaining Arabic section card at overfitting→leakage; confirm it is readable for ≥1.0 s and does not compete with the headline.
6. **Resolve AUD-05.** Publish one ASR table with one threshold and a disposition for every weak row and every numeric sentence.
7. **Resolve AUD-06.** Build captions from absolute master times; validate last cue end == master end ±0.1 s; validate no overlap and RTL line rules.
8. **Update the bundle manifest.** Add AUD-01, the level delta, join hierarchy, ASR policy, caption status, and the Arabic listening set. Change “core bilingual continuity contract: passed” to the actual gate result.

### 9.2 After the audio pass

- Render both review masters; inspect all 16 beats and 15 boundaries.
- Verify caption burn-in and A/V sync within one frame.
- Verify the Arabic section cards and the English closing recap.
- Re-run the full unit suite, including a new S10/S11 gate.
- Re-freeze the bundle with hashes for the rebuilt Arabic master and any remastered English master.

### 9.3 Suggested acceptance gates

| Gate | Pass condition |
|---|---|
| **AUD-G1** | Arabic dataset pre-roll ≤ −45 dBFS; no ASR word before the first dataset sentence; no waveform duplicate >0.10 s |
| **AUD-G2** | English RMS −20.0 ±0.5 dBFS, or a signed delivery-level exception; per-beat delta ≤1.0 dB or documented; no clipped samples |
| **AUD-G3** | Median run join ≤ median beat join + 0.05 s in both languages |
| **AUD-G4** | All section jumps ≥0.40 s acoustic, or a rendered section card readable ≥1.0 s |
| **AUD-G5** | One ASR policy; every row strong/review/fail; every review row dispositioned |
| **AUD-G6** | Captions end at master end ±0.1 s; no overlap; absolute times |
| **AUD-G7** | No exact-zero run ≥0.5 s; no digital-zero tail at a join; no speech at a run edge. Under a 0.05 s rule, English 229 ms is a failure and must be repaired. |
| **AUD-G8** | No selected sentence missing or duplicated at row level; 184/184 refs exact. Audio-level duplicate is covered by AUD-G1. |

---

## 10. Limitations

- No human listening. The Arabic numeric chain, shadda/naturalness, and the code-switch rows remain unverified by ear.
- ASR is not content truth. The Arabic `matched_fraction` is depressed by Latin code-switch terms and numeral tokenisation; a low score is not proof of a missing word.
- No render. Caption burn-in, A/V sync, section-card legibility, and frame-level text fit were not inspected.
- The visual specs changed at 08:51–08:52; the audio masters did not. The audio findings are pinned to the master hashes above.
- The bundle manifest was generated at 09:03 during this review window; its continuity claim was checked against the pinned masters and is not supported.
- No TTS, paid API, render, source, audio, manifest, or visual edit was performed.

---

## Appendix A — Arabic dataset fragment evidence

**Timeline**

| Time | Event |
|---:|---|
| 21.539 | Dataset beat starts; kicker `الـ Dataset: Samples وFeatures وLabels`; handoff `الإطار ✓ → البيانات` at 21.57 |
| 21.54–21.84 | ASR word `قيم` (confidence 0.974), a duplicate of the opening's `التقييم` tail |
| 21.84–22.149 | Silence |
| 22.149 | First dataset sentence `طيب إيه هو الـ Dataset؟` starts |
| 22.18 | First dataset focus statement appears |

**Source**

- Selected sentence: `scene-001/seg-3[0]`, source 94.70–96.12 s.
- Run start: 94.09 s, method `source_silence_94.050_94.110`.
- Preceding sentence: `scene-001/seg-2[7]`, source 90.29–94.47 s, already used in the opening at 6.738–10.829 s.
- Duplicate fragment source: 94.09–94.47 s; master 21.539–21.92 s; opening duplicate 10.449–10.830 s.
- Correlation: 0.99999994; RMS both ≈0.03446.

**Builder**

`scripts/build_arabic_phase4_audio.py:334-360`:

- `prev_key` is only the previous index in the same segment.
- `first_index == 0` → `prev_key` index `-1` → `floor = 0.0`.
- `_refine_start` searches backward up to 0.65 s and can select a silence before the preceding sentence's tail.
- The first 20 ms is silent, so `edge_silent` and `cut_warnings` pass.

---

## Appendix B — ASR threshold sensitivity

| Cutoff | Arabic ≥ | Arabic < | English ≥ | English < |
|---|---:|---:|---:|---:|
| 0.40 | 95 | 0 | 89 | 0 |
| 0.45 | **92** | **3** | 89 | 0 |
| 0.50 | **90** | **5** | 89 | 0 |
| 0.60 | 80 | 15 | 89 | 0 |
| 0.70 | 65 | 30 | 89 | 0 |
| 0.80 | 45 | 50 | 89 | 0 |
| 0.90 | **24** | **71** | **89** | **0** |
| 0.95 | 15 | 80 | 85 | 4 |
| 1.00 | 15 | 80 | 83 | 6 |

Arabic mean matched fraction 0.763, median 0.750, mean similarity 0.823. English mean 0.995, median 1.000, mean similarity 0.989.

The “92/95” and “89/89” headlines are therefore not comparable. One policy is required.

---

## Appendix C — Acoustic join measurements

Method: −38 dBFS, 20 ms RMS, 5 ms hop, 120 ms merge. “Gap” is speech offset to next speech onset.

**Arabic beat joins**

| Boundary | Gap |
|---|---:|
| opening → dataset | **0.330 s** |
| dataset → data_collection | 0.580 s |
| data_collection → data_preprocessing | 0.740 s |
| data_preprocessing → linear_regression | 0.885 s |
| linear_regression → classification | 0.775 s |
| classification → clustering | 0.830 s |
| clustering → neural_network | 0.800 s |
| neural_network → training | 1.000 s |
| training → gradient_descent | 0.835 s |
| gradient_descent → overfitting | 0.830 s |
| overfitting → leakage | **0.345 s** |
| leakage → precision_recall | 0.835 s |
| precision_recall → calibration | 0.840 s |
| calibration → deployment | 1.055 s |
| deployment → closing | 1.195 s |

**Arabic run joins:** 17, median 0.740 s, range 0.505–0.870 s.

**English beat joins**

| Boundary | Gap |
|---|---:|
| opening → dataset | 0.530 s |
| dataset → data_collection | 0.490 s |
| data_collection → data_preprocessing | 0.730 s |
| data_preprocessing → linear_regression | 0.825 s |
| linear_regression → classification | 0.735 s |
| classification → clustering | 0.730 s |
| clustering → neural_network | 0.725 s |
| neural_network → training | 0.480 s |
| training → gradient_descent | 0.730 s |
| gradient_descent → overfitting | 0.480 s |
| overfitting → leakage | 0.525 s |
| leakage → precision_recall | 0.730 s |
| precision_recall → calibration | 0.490 s |
| calibration → deployment | 0.830 s |
| deployment → closing | 0.530 s |

**English run joins:** 24, median 1.025 s, range 0.535–1.135 s.

No speech interval straddles a beat boundary in either language. No English run edge contains neighbour speech. The Arabic dataset run is the sole neighbour-speech failure.

---

## Appendix D — Artifact inventory

| Artifact | Bytes | Modified | Note |
|---|---:|---|---|
| `phase4/arabic/arabic_phase4_master.wav` | 21,389,276 | 07:07 | Pinned hash above |
| `phase4/arabic/arabic_phase4_manifest.json` | 114,330 | 07:07 | 95 sentences, 16 beats, 33 runs |
| `phase5/english/english_phase5_master.wav` | 23,792,444 | 08:29 | Pinned hash above |
| `phase5/english/english_phase5_manifest.json` | 96,850 | 08:29 | 89 sentences, 16 beats, 40 runs |
| `phase4/arabic/asr_coverage.json` | 36,462 | 07:26 | 95 rows |
| `phase5/english/asr_coverage.json` | 32,062 | 08:30 | 89 rows |
| `phase4/arabic/arabic_phase4_visual_spec.json` | 981,802 | 08:52 | 769 actions |
| `phase5/english/english_phase5_visual_spec.json` | 992,397 | 08:51 | 799 actions |
| `phase6/bundle/bilingual_bundle.json` | 10,254 | 09:03 | Claims `conditional_pass`; continuity claim not supported |

---

*End of Phase 6 bilingual audio-continuity review. This is a read-only review, not an acceptance record.*
