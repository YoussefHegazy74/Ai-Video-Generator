# Phase 6 Audio Recheck — Final Addendum

**Date:** 2026-11-27  
**Scope:** current Arabic Phase 4 recut, unchanged English Phase 5 master, bilingual bundle, and captions.  
**Constraints:** read-only. No TTS, render, paid API, or source edit. This addendum is the only file written.

**Pinned:**

| Artifact | SHA-256 | Duration |
|---|---|---:|
| `phase4/arabic/arabic_phase4_master.wav` | `2638df46252efe817413a90530053132f542d6ed9dcc1b7fc1c916b336bceaad` | 450.335 s |
| `phase5/english/english_phase5_master.wav` | `af52614bae2be0dc2e8f85d94663af99cd0dc7e8b94046588a80d63ebdf9c84f` | 495.675 s |

The English master is unchanged. The Arabic manifest, scene spec, and timeline all target 450.335 s.

---

## 1. Verdict

| Check | Result |
|---|---|
| 0.38 s duplicate opening-tail fragment | **GONE — sample-level pass** |
| Arabic run joins ≥0.15 s | **PASS — 17/17, min 0.285 s** |
| Inserted joins are source room tone, not synthetic silence | **PASS — 17/17 source matches** |
| Arabic join hierarchy (run ≤ beat +0.05) | **FAIL — 1.005 s run vs 0.835 s beat** (new P1) |
| Arabic section jumps ≥0.40 s | **5/6 pass; overfitting→leakage 0.340 s remains** |
| Arabic level / exact-zero | **PASS — −20.02 dBFS, max zero 1.79 ms** |
| English level / rhythm | **UNCHANGED — −22.18 dBFS; run 1.025 > beat 0.725** |
| Captions absolute and within master tail | **PASS — 0.400 s / 0.300 s tails** |
| Audio cut/duplicate P0 | **NONE — prior P0 is fixed** |

**Bottom line:** the duplicate is fixed at waveform level. No sentence-cut, duplicate, omission, or clipping blocker remains; Arabic has no long exact-zero run, and the English 229 ms zeros remain a policy-dependent condition. A new Arabic pacing regression was introduced by the room-tone port: every run join received 0.300 s of source tone, so intra-beat run joins are now longer than beat joins. The prior English level and run-join conditions remain. Captions pass.

---

## 2. Duplicate check — PASS

The dataset beat now starts at **22.765 s**, and its first sentence starts at **22.975 s**. The **0.210 s** pre-roll is room tone, not speech.

| Check | Result |
|---|---|
| Pre-roll RMS | **−58.29 dBFS** |
| Pre-roll peak | −44.33 dBFS |
| Pre-roll exact-zero share | 1.8 % |
| Old ghost template in dataset start | max correlation **0.316**, no match |
| New pre-roll vs old ghost | correlation **−0.017** |
| Pre-roll vs source 94.49–94.70 | correlation **0.9977** |
| Old ghost RMS | −29.21 dBFS (gone) |
| Dataset run start | **94.49 s**, first sentence source **94.70 s** |

The previous build’s duplicate was the source tail 94.09–94.47, ASR `قيم`, matching the opening at 10.449–10.830 with correlation 0.99999994. That template no longer matches anywhere in the dataset start. The `_preceding_row` floor fix worked: the dataset cut starts at 94.49, after the preceding sentence end 94.47 + 0.02.

No new ASR was generated for the new master; the sample-level check above is the authoritative test for the duplicate. See §6 for the stale ASR coverage file.

---

## 3. Arabic run joins and room tone

There are **17 intra-beat run joins**, not 15. Excluding the two forward-adjacent same-segment joins (opening `seg-2[6]→[7]` and closing `seg-6[5]→[6]`) leaves 15; all 15 of that subset also pass. The builder inserted tone at all 17.

| Measure | Result |
|---|---|
| Intra-beat run joins | **17** |
| Acoustic gap minimum | **0.285 s** |
| Acoustic gap median | **1.005 s** |
| Acoustic gap maximum | 1.170 s |
| Joins <0.15 s | **0** |
| Room-tone insertions | **17 × 0.300 s = 5.100 s** |
| Tone segments unique | **17/17** |
| Tone source match | **>0.9997 at ≤1 sample offset, all 17** |
| Tone RMS range | **−44.3 to −63.1 dBFS** |
| Tone exact-zero share | 0.4–7.1 % |

The inserted segments are genuine source room tone, not synthesized or looped silence. Sample hashes are all unique. That part of the port is correct.

**The policy over-inserts.** `_edge_gap_seconds()` counts **exact-zero samples** at the two run edges. Arabic source edges are room tone, not digital zero, so the measured edge gap is effectively 0 for every join and the `<0.15` condition fires at all 17. It adds 0.300 s even where the source already had a natural pause, including the two adjacent same-segment joins:

- opening `seg-2[6]→[7]`: **0.830 s**, although these sentences are source-adjacent;
- closing `seg-6[5]→[6]`: **0.935 s**, also source-adjacent.

The result is a real rhythm regression:

| Metric | Prior build | Current build |
|---|---:|---:|
| Arabic run-join median | 0.740 s | **1.005 s** |
| Arabic beat-join median | 0.830 s | **0.835 s** |
| Hierarchy | run < beat (pass) | **run > beat (fail)** |
| Run joins above natural-pause max 0.935 s | — | **11/17** |

The B5 gate (`median run ≤ median beat +0.05`) now fails at 1.005 vs 0.885. This is not a cut or omission; it is a pacing defect. Fix by measuring acoustic silence rather than exact-zero samples, or by skipping the insert when the combined run-edge silence is already ≥0.15 s. Re-measure after the fix.

The master grew from 445.609 s to 450.335 s (+4.726 s): +5.100 s of tone, offset by −0.374 s of ghost/edge trimming.

---

## 4. Recomputed metrics

| Metric | Arabic | English |
|---|---:|---:|
| Duration | **450.335 s** (7:30.3) | **495.675 s** (8:15.7) |
| RMS | **−20.015 dBFS** | **−22.181 dBFS** |
| Peak | −1.500 dBFS | −1.500 dBFS |
| Clipped samples | 0 | 0 |
| Exact-zero share / longest | **0.726 % / 1.79 ms** | **4.386 % / 229.17 ms** |
| Run joins: count / min / median | **17 / 0.285 / 1.005 s** | 24 / 0.535 / 1.025 s |
| Beat joins: count / min / median | 15 / 0.340 / 0.835 s | 15 / 0.480 / 0.725 s |
| Natural pauses: count / median | **62 / 0.565 s** | 49 / 0.625 s |
| Section jumps ≥0.40 s | **5/6** | 6/6 |
| Shortest section jump | **0.340 s** overfitting→leakage | 0.480 s |
| Per-beat RMS range | −21.84 to −18.62 dBFS (3.22 dB) | −22.61 to −21.70 dBFS (0.92 dB) |
| Captions: cues / last end / tail | **124 / 449.935 s / 0.400 s** | 125 / 495.375 s / 0.300 s |

The only remaining Arabic section jump below 0.40 s is overfitting→leakage at **0.340 s**. The opening→dataset jump is now **0.630 s**, so the prior 0.330 s hard cut is fixed. The overfitting→leakage boundary has a 1.4 s section card in the visual plan; video passes conditionally, audio-only fails the 0.40 s policy.

The Arabic level remains on target and has no long digital silence. English is unchanged: −22.18 dBFS, 229 ms digital runs, and an inverted run-join hierarchy.

---

## 5. Captions — PASS

The SRT/VTT files were rebuilt from absolute master times.

| Check | Arabic | English |
|---|---:|---:|
| Cues | 124 | 125 |
| First cue start | 0.05 s | 0.0 s |
| Last cue end | **449.935 s** | **495.375 s** |
| Master tail | **0.400 s** | **0.300 s** |
| Overlaps | 0 | 0 |
| Monotonic | yes | yes |
| Max lines / chars | 2 / 38 | 2 / 45 |
| Sentence start/end error | **0.0 s, all sentences** | **0.0 s, all sentences** |

Every sentence’s first cue starts at its `master_start_seconds` and last cue ends at its `master_end_seconds`. The caption manifest matches the actual SRT/VTT counts and tails. No cumulative drift.

---

## 6. Bundle and provenance

`bilingual_bundle.json` now reflects the new Arabic master:

- duration **450.335 s**, RMS **−20.01**, peak **0.8414**, longest zero **0.0018 s**;
- captions **124 / 449.935 / 0.400 s**, validation PASS;
- `readiness: conditional_pass`, `validation.errors: []`.

Two provenance issues remain:

1. **ASR coverage is stale.** `asr_coverage.json` and `asr_master_mgb2.json` are from 07:18–07:26, before the 09:32 recut. The bundle’s Arabic `92/3` is not a fresh measurement of the 450.335 s master. Sentence text and order are unchanged, so the content count is probably still representative, but it should be re-run or explicitly marked stale.
2. **The bundle does not list the new Arabic rhythm condition.** Its blocker list omits the B5 inversion (run 1.005 > beat 0.835) and the remaining 0.340 s overfitting→leakage jump. If `conditional_pass` is the intended status, record both as signed exceptions; otherwise the audio gate should block.

The bundle also does not pin the Arabic master hash. Pin `2638df46…` so the reviewed cut cannot drift.

---

## 7. Audio blocker assessment

**No P0 speech-cut/duplicate/omission blocker remains.** The prior duplicate is fixed, all 17 run joins are above 0.15 s, no speech straddles a beat boundary, no clipping, and no long exact-zero run.

**True audio conditions that remain:**

| Item | Severity | Status |
|---|---|---|
| Arabic B5 join hierarchy: run 1.005 > beat 0.835 | P1 | **FAIL** — new, caused by inserting 0.300 s at all 17 joins |
| Arabic overfitting→leakage 0.340 s | P1 audio-only | **CONDITIONAL** — 1.4 s visual card exists; audio-only fails 0.40 s policy |
| English RMS −22.18 vs −20.0 | P1 / P0 for back-to-back | **OPEN, unchanged** — still listed by the bundle |
| English run hierarchy: 1.025 run > 0.725 beat | P1 | **OPEN, unchanged** |
| English 229 ms exact-zero runs | P2 / policy | **OPEN, unchanged** — passes 0.35/0.5 s, fails a 0.05 s rule |

**Visual/content conditions, not audio defects:** Arabic spoken precision/recall/threshold/calibration/clustering bridges; English linear panel chart-first; English runtime 8:15.7; no render/frame acceptance; stale ASR provenance.

**Verdict:** Arabic cut/completeness **PASS**; Arabic rhythm **CONDITIONAL/FAIL B5**; English unchanged **CONDITIONAL**; captions **PASS**; bundle **CONDITIONAL** with the above exceptions. Do not call the audio fully accepted until the B5 inversion is either fixed or signed, and the English level decision is recorded.

**Limitations:** no human listening; room-tone authenticity is a sample-level source match, not an ear check; no new ASR was run; no render or frame inspection.

---

*End of final audio recheck. Read-only; no TTS, render, paid API, or source edit.*
