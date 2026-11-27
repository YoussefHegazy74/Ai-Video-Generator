# Independent Phase 6 Integration Review

**Reviewer:** independent Phase 6 integration reviewer (read-only)  
**Date:** 2026-11-27  
**Repository:** `/mnt/data/AI-Video-Generation`  
**Scope:** Phase 1–5 reports; Phase 4 Arabic and Phase 5 English artifacts; the Phase 6 bilingual bundle (`bilingual_continuity.py`, `build_phase6_bilingual_bundle.py`, `bilingual_bundle.json`) and the proposed shared workflow.  
**Constraints:** no TTS, no render, no source, audio, visual, or manifest edits. This report is the only file written.  
**Status:** independent critique, not an acceptance sign-off.  
**Snapshot:** bundle 09:03 (`5c9f7876…`); visual specs rebuilt repeatedly during review. The audit oscillated: **09:07 fail** (317/358 text-fit events), **09:11 pass**, **09:16 fail** at the section handoff (EN `DATA ✓ → MODEL` 48 px > 41 px; AR `البيانات ✓ → الموديل` 76 px > 20 px), **09:19 and 09:23 pass** (latest observed hashes English `815871ec…`, Arabic `1cfc7cc5…`; they change on each rebuild). Hashes and pass/fail status are volatile; the bundle is stale. Masters are 495.675 s / 445.609 s.

---

## 0. Verdict at a glance

**Final acceptance: NO-GO.**  
**Phase 6 integration: CONDITIONAL GO, narrowly scoped to renderability, loudness/join repair, and release provenance.**

The Phase 4/5 work is a real recovery, not a cosmetic patch. The sentence-integrity failure is fixed, the macro order is coherent, the frame and closing exist, and the Arabic and English cuts are now recognizably guided explanations rather than 14 disconnected concept cards. That is substantial progress.

But neither language is production-ready, and the Phase 6 bundle is not yet a release gate. The review produced one moving finding worth recording precisely:

- **At 09:07**, the Phase 4/5 visual specs failed the exact premium renderer. `audit_scene_text()` raised `ProviderOutputError` on both scenes; a recording run found **317 English and 358 Arabic text-fit failure events** (141 and 139 distinct failing strings) at 960×540.
- **At 09:11**, one rebuild passed `audit_scene_text()` with zero failures. **At 09:16**, the next rebuild failed again at the section handoff (EN `DATA ✓ → MODEL` 48>41; AR `البيانات ✓ → الموديل` 76>20). **At 09:19 and 09:23**, the next rebuilds pass again, but the hashes change on every rebuild.
- The visual path is therefore **volatile**: four snapshots alternated fail/pass/fail/pass. That is exactly the condition a release gate must pin and re-check.
- **The Phase 6 bundle was built at 09:03**, before any of this. It still says “frame-level text-fit inspection pending,” has no `render_dry_run` field, pins no spec or master SHA-256, and marks `readiness: "conditional_pass"` with `validation.errors: []`. Its 13 tests pass because none calls `audit_scene_text()`.

That is the central integration finding: the visual spec oscillates between pass and fail, and the release gate neither catches nor certifies either state. A shared bundle is the right **release envelope** because the review trail contains multiple master durations and hashes. It is the wrong **production workflow** if it tries to merge the two language pipelines. Packaging does not create continuity; a render contract, a loudness/join pass, and the missing spoken content do.

| Area | English | Arabic | Release verdict |
|---|---|---|---|
| Content/source | 89/89 exact source sentences; P0 definitions mostly restored; 2 hard spoken gaps + closing return | 95/95 exact source sentences; P0 definitions mostly restored; 6 spoken gaps | Source-verified, **not definition-complete** |
| Audio | 495.675 s; −22.18 dBFS RMS; 39 total joins, 7 beat joins < 0.60 s | 445.609 s; −20.0 dBFS RMS; 32 joins, 2 section jumps < 0.35 s | Source-clean, **not delivery-mastered** |
| Visual spec | 4 structural gates pass; dry run oscillated fail/pass/fail/pass, latest 09:19/09:23 pass; linear panel still chart-first | 4 structural gates pass; dry run oscillated fail/pass/fail/pass, latest 09:19/09:23 pass; classification geometry retimed but not re-reviewed | **Volatile**; not frame-accepted |
| Render | none | none | **Not accepted** |

---

## 1. What was reviewed and what was independently checked

Read in full: `PHASE_1_ROOT_CAUSE_AUDIT.md`, `PHASE_2_AUDIO_CONTINUITY_REPAIR.md`, `PHASE_3_NARRATIVE_COHESION_PLAN.md`, `PHASE_4_ARABIC_COHESION.md`, `PHASE_5_ENGLISH_COHESION.md`, the Phase 4/5 manifests, plans, visual specs, scene specs, timelines, ASR coverage, changes CSVs, and all Phase 4/5 review addenda.

Independently checked, without modifying anything:

- master duration, peak, RMS, exact-zero runs, and silence runs from the WAVs;
- manifest sentence counts, beat counts, run counts, and beat boundaries;
- the actual premium text-layout path (`audit_scene_text`) at 960×540/15 fps and 1920×1080/24 fps;
- text-action lifetimes (start/end fractions, zero-duration actions, expired actions);
- all four structural QA gates on both scene specs;
- source/mix/level claims against the final review addenda.

Not performed: human listening, forced alignment, pronunciation scoring, TTS, or video render.

---

## 2. Is a shared bundle/workflow the right architecture?

### 2.1 The right shared layer: a thin bilingual release envelope

A shared bundle is justified. The review trail itself shows why:

- the English master appears as **495.675 s**, **497.895 s**, **504.750 s**, and **513.795 s** in different review files, with different SHA-256 values;
- the Arabic master appears as **412.722 s** in the parent audio review and **445.609 s** in the revised review;
- the Phase 5 report’s join count (20) does not match its own audio QA (15 beat + 24 run = 39);
- the Phase 2 report still calls the V6 masters the audio deliverable, while the Phase 4/5 masters are the actual release candidates.

A canonical `bilingual_bundle.json` with one SHA-256 per artifact, one status per language, and one list of known gaps is not ceremony. It is the difference between shipping the reviewed cut and shipping an earlier build. That is the bundle’s real value: **provenance and a single release truth**, not continuity.

### 2.2 The wrong shared layer: one authoring or assembly workflow

The two languages are not symmetric:

| | English | Arabic |
|---|---:|---:|
| Sentences | 89 | 95 |
| Beats | 16 | 16 |
| Source runs | 40 | 33 |
| Runtime | 495.675 s | 445.609 s |
| Hard new-audio dependencies | 2 (threshold, clustering→neural) | 6 (precision, recall, threshold, ranking/calibration, clustering→neural, calibration→deployment) |
| Section-join risk | 7 short beat joins | 2 hard section joins |
| Layout | LTR, text left / panel right | RTL, panel left / text right |

A single sentence plan or a single builder would either over-constrain Arabic or under-deliver English. The existing separate `arabic_narrative.py` and `english_narrative.py` paths preserve reproducibility and keep the verified audio isolated. The correct shared abstraction is the **contract**: 16 beats, 7 sections, sentence roles, source refs, absolute master times, QA gates, and status. That contract should be formalized; the generation logic should not be merged.

### 2.3 The implemented bundle: right shape, weak gate

The Phase 6 implementation already exists and is architecturally the right shape:

- `src/ai_video_generator/video/bilingual_continuity.py` loads both cuts, keeps their sentence lists separate, and validates a shared 16-beat / 7-section contract;
- `scripts/build_phase6_bilingual_bundle.py` writes `bilingual_bundle.json` / `.md` with per-language counts, durations, ASR coverage, and the four structural QA gates;
- `tests/unit/test_phase6_bilingual.py` asserts shared beat order, section counts, absolute sentence times, handoff shapes, baseline hashes, and “no render.”

That is a thin release envelope, not a merged workflow. It does not rebuild audio, call TTS, or render. Good.

But the bundle is stale and its gate is too weak:

- The bundle JSON is from **09:03**, before the 09:07 fail, 09:11 pass, 09:16 fail, and 09:19/09:23 pass. It still lists “frame-level text-fit inspection pending” and has no record of any of them.
- `validation.errors` is `[]`, `readiness` is `"conditional_pass"`, and the Markdown says “Core bilingual continuity contract: **passed**” without any `render_dry_run` result. That is a structural pass, not a renderability proof; the latest 09:19/09:23 specs pass, but the same path failed two snapshots earlier.
- The validator checks role counts, beat order, sentence monotonicity, `focus_statement` / `section_handoff` expiry, text direction/alignment, and a few known residuals. It does **not** check text fit, zero-duration kickers/case/rail, expired-action stacking, headline-to-sentence mapping, exact handoff pairs, case mapping, master RMS, short joins, captions, or classification geometry. The `blockers` list mentions some of these as prose, but they do not affect `readiness`.
- The bundle references master and spec **paths**, not SHA-256. `BASELINE_HASHES` pins the V6 baseline, not the Phase 4/5 release artifacts. A rebuilt spec or master with the same duration would still validate. The final review addenda pin `af52614b…` and `0e69fd6d…`; the visual hashes changed on every rebuild I observed, and the bundle pins none of them. That is the provenance failure in one sentence.
- The `qa` block contains only the four structural gates. There is no `render_dry_run`, `text_fit`, `zero_duration_actions`, `expired_text_actions`, `level`, `join_stats`, or `captions` field. Its professional QA summary reports `text_records: 0`, because `audit_scene_text()` was never run and no text records were passed to the gate.
- The 13 Phase 6 tests pass. None calls `audit_scene_text()` or `fit_text_block()`; `test_bundle_json_is_current_and_valid` explicitly asserts `readiness == "conditional_pass"`. The green suite therefore would not catch the 09:16 handoff failure or a stale bundle. The visual pass/fail cycle happened entirely outside the bundle gate.

Verdict on the implementation: **right architecture, insufficient and stale gate.** It adds provenance, but not yet a continuity guarantee. Harden it rather than replace it.

### 2.4 Architecture verdict

**Yes to the thin bundle already implemented; no to a shared production workflow.**  
The bundle should be a release gate and provenance record. It should not be sold as a continuity fix. In its current form it is a useful first version, but its `conditional_pass` label is too generous until the exact renderer dry run and the Phase 4/5 master hashes are part of the gate. Continuity is improved by the render contract, the audio joins, and the missing spoken/visual content — not by packaging.

---

## 3. Are both languages production-ready at source/spec level?

### 3.1 Content and source

**English — source-verified, not definition-complete.**  
All 89 sentences resolve exactly to approved source; training, validation, regression, loss, loop, capacity, generalization, test set, leakage consequence, precision/recall definitions, confusion-matrix setup, and the deployment lifecycle are now present. The recall denominator is spoken as 15 + 10 = 25. The old camera orphan is replaced by transaction drift.

Remaining content gaps:

- **No spoken threshold.** `Cutoff = decision threshold` is a visual chip; the audio never says what a cutoff is or that precision/recall trade off against it. EN-N3 is unrecorded.
- **No spoken clustering→neural bridge.** EN-N2 is unrecorded. The learner jumps from “the analyst interprets the clusters” to “a neural network is a flexible model” without the “labels back on, boundary too complex for a line” move.
- **No spoken return to the opening question.** The close is a larger-model caution plus a production goal. EN-N6 is unrecorded; the visual recap carries the through-line only if it renders.
- **Terminology debt:** optimizer, mini-batch, fit, ranking, and class imbalance are used but not fully defined or glossed.
- **Case mismatch:** the classification boundary sentence says “spam,” while the panel/case is the house price band; the “House / Spam” case card is a compromise, not a resolution.
- **Runtime:** 8:15.7, above the Phase 3 recommended 7:35 and the 8:00 planning cap. The full 89-row cut was implemented, not the P0 82-row cut.

**Arabic — source-verified, less definition-complete than English.**  
All 95 sentences resolve exactly; the macro order is right (leakage at 11, clustering at 6); the opening, classification, training loop, and closing are genuine improvements.

Remaining content gaps:

- **No spoken Precision definition** (AR-N4).
- **No spoken Recall definition** (AR-N5).
- **No spoken threshold** (AR-N5b).
- **No spoken ranking/calibration bridge** (AR-N6). The calibration block still opens with “Calibration is a different question from Ranking” before Ranking is defined.
- **No spoken clustering→neural bridge** (AR-N3).
- **No spoken calibration→deployment bridge** (AR-N7); deployment still starts with a concerns list, not a definition of serving.
- **Naturalness/listening debt:** `بيوصفها Features`, MSA calques, `Surface معقد`, `التuning`, and the shadda-sensitive `حدد/صحح/وسجل` remain.
- **Local inconsistencies:** two-way split in the regression example versus the three-way split contract; neural term order; camera drift with no camera model.

Both reports are honest in the fine print: Phase 4 calls the cut a “guided explanation,” not a definition-complete lesson; Phase 5 calls it a “guided explanation.” The problem is the headline “conditional pass for the video product” can be read as a content pass. It is not. It is a **source-level guided-overview pass** with explicit spoken gaps.

### 3.2 Audio

**English.** 495.675 s, 24 kHz mono, peak −1.50 dBFS, **RMS −22.18 dBFS** against a −20.0 target. No clipping, no long exact-zero runs, 89/89 ASR content coverage, 0 cut warnings, all 40 run edges silent. But:

- the level is **2.18 dB below Arabic** (−20.0), which is audible in a bilingual release;
- the master has **39 total transitions** (15 beat + 24 run), not the 20 the report describes; 7 beat joins are below 0.60 s;
- run joins (median 1.005 s) are longer than beat joins (median 0.710 s), inverting the intended hierarchy;
- 2 medium ASR review rows remain; no human listening.

**Arabic.** 445.609 s, 24 kHz mono, peak −1.53 dBFS, RMS −20.0 dBFS. No clipping, no long exact-zero runs, 95/95 sentence refs, 33/33 edge-silent runs, 0 cut warnings, 32 joins with a 0.79 s median. But:

- **two section joins are hard cuts:** opening→dataset 0.32 s and overfitting→leakage 0.335 s, below the shortest natural pause (0.35 s);
- 91–92/95 ASR strong depending on the review version; 3–4 code-switch/number review rows;
- no human listening; Arabic pronunciation remains unverified.

**Audio verdict:** both are **source-verified and splice-safe**, not delivery-mastered. The audio is good enough for a rendered review, not for final acceptance.

### 3.3 Visual

This is the weakest layer. Both specs pass the four structural gates:

- professional quality: 0 warnings/errors;
- pacing: 0 errors;
- diversity: 0 errors;
- semantic visual audit: 0 errors.

Those gates do not test text fit, action lifetime, or whether the renderer can actually draw the scene. The exact renderer says no.

**Renderer dry run — four snapshots during the review:**

| Snapshot | English | Arabic |
|---|---|---|
| 09:07 | raises; 317 failure events / 141 strings | raises; 358 / 139 |
| 09:11 | **passes** at 960×540 and 1920×1080 | **passes** at 960×540 and 1920×1080 |
| 09:16 | raises at `DATA ✓ → MODEL` (48 px > 41 px) | raises at `البيانات ✓ → الموديل` (76 px > 20 px) |
| 09:19, 09:23 (latest) | **passes** | **passes** |

The 09:19 and 09:23 passes are good news, but the path oscillated fail/pass/fail/pass across multiple rebuilds. The handoff class is the fragile one, and the Phase 5 visual addendum’s 22 rail/handoff failures were not fully stale. A release gate must pin the current hash and re-run the audit; a passing snapshot is not a stable contract. Zero-duration text actions (64 per language) also remain a latent hazard. Lock the fix with a `render_dry_run` field, a handoff-specific fit test, and a regression test for zero-duration actions.

Separately, the handoff chips run 1.4 s from the beat start and overlap the first spoken sentence. In the English timeline, the opening→data handoff is 19.76–21.16 s while the dataset sentence starts at 19.76 s; in Arabic, the handoff is 21.54–22.94 s while the dataset beat starts at 21.54 s. The overlap is 0.79–1.4 s depending on the sentence. The text fit can pass while the handoff still reads as a card laid over speech. End it at the first speech onset or make it a persistent section marker.

Beyond text fit:

- **English linear regression is still a chart, not the house table.** The Phase 5 report itself calls this the main remaining P0 visual. The panel does not show table → row → features → label → split → line → MAE; the detail chips assert it, but the panel does not.
- **English classification boundary is now present** (boundary line, Spam/Ordinary points) after the addendum, but price-band/task cards still leak into s3/s4.
- **English whole-frame fade/carry/skeleton remains.** The rail/case/headline wash out at boundaries; the panel resets each beat.
- **Arabic classification geometry needs a current-hash re-review.** The final visual review (`visual-qa-ar-final.md`, 07:47) said labels were fixed but the regression axes/points/line/noise/new house and boundary line were not anchored to the sentences that name them; it called this a P0. The latest observed specs (hashes change on each rebuild) retime the regression chart to 136.17–138.30 s (the regression-line sentence), the noise/new-house labels to 141.54–146.48 s (the noise sentence), and the boundary line/labels to 148.86–151.93 s (the boundary sentence). That looks like the intended fix, but no reviewer has re-run the semantic timing check against a stable hash. Treat it as a **verification gap**, not a confirmed current P0.
- **Arabic and English rail ticks are reversed** relative to their reading direction; the English builder docstring still describes an RTL layout (copy-paste residue).
- Headline expiry is encoded but not honored by the renderer; text is now complete sentences (good for comprehension) but the regions were not re-authored for 80–180-character lines.

**Visual verdict:** **latest snapshot passes, but the visual path is volatile and not frame-accepted.** The audit went fail/pass/fail/pass across multiple rebuilds; the 09:19/09:23 pass must be pinned and re-checked. The specs are a strong design, but no frame has been inspected and the English linear panel is still chart-first.

### 3.4 Render

No Phase 4/5 video exists. No frame has been inspected. No caption burn-in, mux, or A/V sync has been verified in a real MP4. The Phase 2 `frame_progress()` / `story_fade_amount()` fix is tested at source level but not in a rendered frame.

The existing deterministic provider can consume a `PreRecordedNarrator` and supports 660 s, so the render path is feasible. But no Phase 4/5 render adapter or integration test has been run. The exact text-fit audit fails before a frame is drawn. **Render readiness is the dominant blocker.**

### 3.5 Readiness scorecard

| Layer | English | Arabic | Production-ready? |
|---|---|---|---|
| Content/source | 89/89 exact; 2 hard spoken gaps; runtime 8:15.7 | 95/95 exact; 6 spoken gaps; runtime 7:25.6 | **No** — guided overview only |
| Audio | Source-clean; −22.18 dBFS; 7 short beat joins | Source-clean; −20.0 dBFS; 2 hard section joins | **No** — not mastered/signed off |
| Visual spec | Structural gates pass; dry run oscillated fail/pass/fail/pass, latest 09:19/09:23 pass; linear chart P0 | Structural gates pass; dry run oscillated fail/pass/fail/pass, latest 09:19/09:23 pass; classification geometry re-review pending | **Volatile**; not frame-accepted |
| Render | None | None | **No** |

---

## 4. Which blockers are real and which are polish?

### 4.1 Ranked P0/P1/P2 table

P0 = blocks final acceptance. P1 = required for a coherent release or a defensible “conditional pass.” P2 = polish or later phase.

| Rank | Finding | Lang | Evidence | Why it matters | Fix | TTS? | Render? |
|---|---|---|---|---|---|---|---|
| **P0-1** | Visual path is volatile and the Phase 6 bundle does not gate it: audit fail/pass/fail/pass across 09:07–09:23; bundle built 09:03 with no `render_dry_run` or artifact SHA-256 | EN/AR | 09:07 317/358 events; 09:16 EN `DATA ✓ → MODEL` 48>41, AR `البيانات ✓ → الموديل` 76>20; 09:19/09:23 pass; bundle still says pending; 13 tests pass without calling it | A release gate that cannot detect the failure it depends on cannot certify a release; the latest pass is not protected | Pin the latest spec hash; add `qa.render_dry_run`, a handoff-specific fit test, and a zero-duration regression test; set readiness from the recorded result | No | No (dry run) |
| **P0-2** | No rendered frame, A/V sync, caption burn-in, or mux for either language | EN/AR | No Phase 4/5 MP4; Phase 2 timing fix untested in frames | Cannot accept a video product without a video | Render a review master after P0-1; inspect all 16 beats and 15 boundaries | No | Yes |
| **P0-3** | English level −22.18 dBFS vs −20.0 target; 2.18 dB quieter than Arabic | EN | Phase 5 §4.2/§12.6; independent WAV measurement | Bilingual loudness mismatch | True-peak limiter/mastering pass to −20.0; re-measure | No | No (audio) |
| **P0-4** | Arabic section joins 0.32 s / 0.335 s are hard cuts | AR | Phase 4 §6; audio QA §2.2 | Audio-only fails at two section boundaries; visual cards are load-bearing and unrendered | Extend with source room tone to ≥0.6 s, or render/accept section cards | No | No (audio) |
| **P0/P1-5** | Spoken definitions/bridges missing: AR precision, recall, threshold, ranking/calibration, clustering→neural, calibration→deployment; EN threshold, clustering→neural, closing return | EN/AR | Phase 4 §8; Phase 5 §8; manifests list dependencies | P0 if the product is a definition-complete lesson; P1 if it is labeled a guided overview with visual fallbacks | Either record the lines (later TTS phase) or explicitly label the product a guided overview and accept visual fallbacks | Yes for full lesson | No |
| **P0-6** | English linear regression panel is chart-first, not table→split→line→MAE | EN | Phase 5 §9.3; visual QA P0.3 | The first model and running example are not shown as described | Re-author the panel; keep detail chips | No | No (spec) |
| **P0-7** | Phase 2 “one continuous span” guarantee no longer describes the release; no cross-run/edge regression test for Phase 4/5 masters; captions not rebuilt | EN/AR | Phase 2 §3.2/§5.5; Phase 4 33 runs; Phase 5 40 runs | A regression could reintroduce the V5 splice defect; cumulative captions would end ~43 s early | Add multi-run assembly tests; rebuild captions from absolute `master_start_seconds` | No | No |
| **P1-1** | English 7 short beat joins; run joins longer than beat joins | EN | Audio QA addendum §1/§2 | The rhythm still reads as sections, not one explanation | Rebalance joins with source room tone | No | No (audio) |
| **P1-2** | Runtime target drift: EN 8:15.7 vs 7:35/8:00; AR 7:25.6 vs 7:05; EN/AR differ by 50.1 s | EN/AR | Phase 3 §6.3; Phase 4/5 §4.2 | Product contract is ambiguous; a single runtime spec cannot be quoted | Freeze the actual runtime contract; trim or accept | No | No |
| **P1-3** | English closing lacks a spoken generalization return; visual recap is the only callback | EN | Phase 5 §8/§12.3 | The opening question is not answered in words | Record EN-N6 later, or accept/label the visual callback | Yes (optional) | No |
| **P1-4** | English terminology/case debt: optimizer, mini-batch, fit, ranking, class imbalance; spam boundary in house case | EN | Phase 5 independent review §5/§7 | Local comprehension drag, not a hard stop | Glosses/visual labels; case-card alignment | Some | No |
| **P1-5** | Arabic local debt: calibration opener, formulas-not-definitions, deployment serving definition, camera drift, two-way vs three-way split, neural term order, naturalness/shadda | AR | Phase 4 lesson review addendum; independent review §5–§7 | Local coherence and naturalness | Visual glosses, reordering, later re-record | Some | No |
| **P1-6** | Visual timing debt: training labels one sentence early; precision cards lead formulas; deployment old chips lead; preprocessing stray cell; rail ticks reversed; headline gaps | EN/AR | Phase 4/5 visual addenda | The visual layer teaches out of order even when audio is right | Retime/remove old composition labels; fix rail direction; close headline gaps | No | No (spec) |
| **P1-7** | Review/version drift: multiple master durations/hashes; 20 vs 39 joins; 53 vs 49 pauses; 91 vs 92 ASR | EN/AR | Audio QA addenda; Phase 5 §4.2/§6; Phase 4 §11.1 | A release engineer cannot tell which artifact was accepted | Harden the canonical bundle with SHA-256 and one measurement definition | No | No |
| **P1-8** | Schema divergence: `6.2-arabic-phase4` vs `6.3-english-phase5`; different fields/definitions | EN/AR | Manifests | A shared bundle must normalize or version both | Freeze a bundle schema; keep per-language builders | No | No |
| **P1-9** | Arabic classification geometry: final review P0 was against an earlier spec; current spec retimes the chart to s3/s4, but no re-review at the current hash | AR | `visual-qa-ar-final.md` §1.2; visual hash changes on each rebuild | Could be fixed, but it is not verified; do not claim a pass from a stale review | Re-run the semantic timing check on the current spec | No | No (spec) |
| **P1-10** | Headline-to-sentence contract is asserted, not gate-proven: bundle checks count/expiry, not one-to-one text/window mapping | EN/AR | `bilingual_continuity.py` focus checks; focused Phase 6 review §2/§6 | A wrong or stale headline could pass; the “full-sentence” claim is not auditable | Assert headline N == sentence N and its window; add a mutation test | No | No (spec) |
| **P1-11** | Section handoff chips run 1.4 s from beat start and overlap the first sentence by 0.79–1.4 s | EN/AR | EN handoff 19.76–21.16 vs dataset sentence 19.76–22.13; AR handoff 21.54–22.94 vs dataset start 21.54; integration plan §1.4 | The handoff reads as a card over speech, not a pause; this is a continuity defect in the new no-hold timeline | End the chip at first speech onset or make it a persistent section marker | No | No (spec) |
| **P2-1** | Caption wording/clause splits; genre label; spelling variety (`optimiser` vs `generalization`) | EN/AR | Phase 1 §9; Phase 5 §8.1 | Polish | Later | No | No |
| **P2-2** | Carry tab/ghost, panel-only crossfade, final completion state, opening/closing frame cards | EN/AR | Phase 4/5 §9.3 | Continuity polish, partly covered by P0-1/P0-2 | Render-phase | No | Yes |
| **P2-3** | Optional naturalness replacements and new TTS bridges | AR/EN | Phase 4 §8.1; Phase 5 §8 | Quality, not a no-TTS fix | Later approved-TTS phase | Yes | No |

### 4.2 Which blockers are real

The real blockers are P0-1 through P0-7. P0-5 is conditional on the product claim: it is P0 for a definition-complete lesson and P1 for a labeled guided overview. The rest are not stylistic:

- **P0-1** is a release-gate failure caused by a volatile visual path: the audit went fail/pass/fail/pass across multiple rebuilds, and the 09:03 bundle has no dry-run field or regression test to pin the latest pass.
- **P0-2** is the absence of the product itself.
- **P0-3** is a measurable 2.18 dB bilingual mismatch.
- **P0-4** is two audible hard cuts below the shortest natural pause.
- **P0-5** is the difference between a guided overview and the “definition-complete lesson” the reports sometimes imply.
- **P0-6** is a scene/audio mismatch in the first model: the panel is still chart-first, not the house table.
- **P0-7** is a regression risk: the V5 defect was caused by bad cuts; the Phase 4/5 masters are multi-run assemblies with no new cross-run regression gate.

### 4.3 What is polish

The following are real but not blocking: spelling variety, caption clause splits, rail metadata, headline truncation/gaps, carry ghost, opening/closing cards, title collision, optional naturalness replacements, and the exact wording of visual glosses. They should not be used to distract from P0-1/P0-2.

One caution: the “visual QA pass” is not polish evidence. It is a structural pass only. Do not cite 0 warnings/errors as a render acceptance.

---

## 5. Contradictions between Phase 4 and Phase 5 claims (and earlier phases)

### 5.1 Runtime

- Phase 3 recommended ~455 s English / ~425 s Arabic (7:35 / 7:05), with a full-cut estimate of ~497 s / ~471 s.
- Phase 4 delivered **445.609 s Arabic** (7:25.6), 20.6 s over the 7:05 recommendation.
- Phase 5 delivered **495.675 s English** (8:15.7), 40.7 s over the 7:35 recommendation and 15.7 s over the 8:00 cap. It is essentially the full 89-row cut, not the P0 82-row cut.
- The two languages differ by **50.1 s**, so a single “target runtime” cannot describe the bundle.

The reports disclose the numbers, but the “P0 pass” language in Phase 3/4/5 does not match the delivered row lists. Freeze the actual runtime contract.

### 5.2 Loudness

Both manifests declare `target_rms_dbfs: -20.0`. Arabic measures −20.0; English measures **−22.18**. The English report documents the gap as a condition, but the bundle cannot claim both “target −20” and “actual −22.18” without a per-language delivery note. This is a real bilingual integration defect.

### 5.3 Visual QA passes vs render blockers

- Phase 4 report: all four gates pass, 0 warnings/errors.  
  `visual-qa-ar-final.md` (07:47): **P0 classification geometry remains**; “if not fixed: fail.” The current spec appears to retime it, but the current hash has not been re-reviewed.
- Phase 5 report: all four gates pass, 0 warnings/errors; “0 approximate text-fit failures at 24–32 px / 1080p.”  
  `visual-qa-en-revised.md`: **22 rail/handoff actions fail premium text fit**; the four gates do not test text fit.  
  Independent exact renderer at **09:07**: **317 English / 358 Arabic failure events**.  
  Independent exact renderer at **09:11**: **0 failures in both languages**.  
  Independent exact renderer at **09:16**: **handoff failures** — EN `DATA ✓ → MODEL` 48>41, AR `البيانات ✓ → الموديل` 76>20.  
  Independent exact renderer at **09:19 and 09:23** (latest): **0 failures in both languages**.

The gates are real, but they are **structural/semantic spec gates**, not render gates. The reports and the 09:03 bundle still describe a pre-fix state; the visual audit oscillated fail/pass/fail/pass across multiple rebuilds. The contradiction is **instability plus version skew**, not a single stale measurement. The reports should say “spec QA passed; renderability verified at hash X” — and the hash must be stable before the claim is useful.

### 5.4 New-audio dependencies

Both reports say “new TTS: none” and “new-audio rows: 0,” which is true for the cut. Both also list hard dependencies:

- Arabic: AR-N3, N4, N5, N5b, N6, N7 (six core; AR-N1/N2 optional).
- English: EN-N2, EN-N3 (two hard; EN-N1/N4–N6 optional/visual).

This is not a factual contradiction, but it is a **labeling contradiction** with “conditional pass for the video product.” A product that omits the spoken definition of precision, recall, threshold, and ranking is a guided overview, not a definition-complete lesson. The reports should use that label consistently.

### 5.5 Phase 2 continuous-span guarantee vs Phase 4/5 multi-run assembly

Phase 2’s core guarantee is “each concept is one continuous source span; correlation > 0.999; no sentence-boundary splice.” Phase 4 uses 33 source runs and Phase 5 uses 40; the release masters are multi-run assemblies. The Phase 2 regression suite still passes because it tests the V6 continuous-span path, not the Phase 4/5 masters. That is a traceability gap, not a content failure — but it means “1,011 tests pass” is not evidence that the release masters are splice-safe. The builders do check run edges and cut warnings; those checks should become a release gate.

### 5.6 Join and pause counts

Phase 5 report §4.2/§6 says “20 joins (0.29–0.8 s, median 0.8)” and “53 natural pauses.” Its own audio QA addendum says “15 beat joins + 24 run joins = 39” and “49 pauses, 0.39–1.53 s, median 0.54.” The difference is likely a definition (room-tone insertions vs all transitions), but the report does not state it. Arabic’s 32 joins are consistent with 33 runs. The bundle must use one definition and publish one table.

### 5.7 Report claims vs final visual reviews

- Phase 5 report says the 22 rail/handoff text-fit failures were removed by enlarging regions. At 08:42 the addendum found them; 09:11 passed; 09:16 failed the handoff; 09:19/09:23 passed again. The claim is not durable until the hash is pinned, and the handoff class is the fragile one. Add a handoff-specific fit test.
- Phase 4 report says classification regression-line/boundary timing was a source fix; the 07:47 final visual review says labels are fixed but geometry remains a P0. The current spec retimes the regression chart to s3 and the noise/new-house/boundary geometry to s4/s5, which appears to resolve the specific complaint, but the report and the review are not talking about the same hash. Re-review the current hash before using either claim.
- Phase 5 report says the classification boundary line and Spam/Ordinary points were added; the current spec does contain them, so that fix is real. The visual addendum that says “only a chip” is stale. This is a case where the report is ahead of the review, not behind it; the bundle should pin the current spec hash.

### 5.8 Version drift

The review trail contains at least four English master durations and two Arabic master durations. The final addenda pin 495.675 s / `af52614b…` and 445.609 s / `0e69fd6d…`, but the parent reviews and source traces reference older builds. Without a bundle manifest, a release engineer can ship the wrong master. This is the strongest argument for a **thin** shared bundle.

The current Phase 6 bundle does not close this gap yet. It records **paths**, not SHA-256, for the Phase 4/5 masters and manifests; `BASELINE_HASHES` covers only the V6 baseline (`audio_verified_manifest.json`, the V6 narration WAVs, and the V5 report). A regenerated Phase 4/5 master with the same duration would still validate. The bundle is also **stale by construction**: it was written at 09:03, before the 09:10–09:23 visual-spec rebuilds, and nothing in the bundle detects that the spec hashes changed or that the handoff fit failed at 09:16 and passed at 09:19/09:23. Add the final master/manifest/visual/scene/timeline hashes to the bundle and make a mismatch a validation error, not a warning.

---

## 6. Smallest high-impact Phase 6 integration without TTS or render

### 6.1 If Phase 6 can do only one thing: lock the renderability fix

The 09:19 and 09:23 rebuilds pass the exact premium renderer, but the 09:16 rebuild failed at the section handoff. The first job is to keep the handoff fit stable; the second is to make the pass **durable**:

1. **Keep the handoff fit and test it.** EN `DATA ✓ → MODEL` needed 48 px but had 41 px; AR `البيانات ✓ → الموديل` needed 76 px but had 20 px at 09:16. The builder regions are `_HANDOFF` 0.060 in `build_english_phase5_visual.py` and 0.040 in `build_arabic_phase4_visual.py`; keep the current fit, and add a handoff-specific test that fails if the region shrinks or the font grows.
2. **Add `audit_scene_text()` to CI** for both scene specs. Fail on any text-fit record, including rail, handoff, kicker, case detail, and headline.
3. **Rebuild the bundle after the specs** and pin the latest spec/master hashes (09:23 snapshot). Add `qa.render_dry_run` with `passed`, `failure_events`, and `distinct_failing_strings`.
4. **Keep a regression test for zero-duration/expired actions.** The JSON still contains 64 zero-duration text actions per language; the current renderer sometimes tolerates them, but a future change can make them stack again.
5. **Re-review/confirm the Arabic classification geometry** on the current hash and fix the English linear-regression panel (table→split→line→MAE) as a spec change.
6. **Set readiness from the recorded result** — `render_blocked` until the full dry run passes and the hash is pinned; then `conditional_pass` is defensible.

This is the smallest integration that materially protects continuity: it keeps the rail/case/headline design renderable and prevents a silent regression. It requires no TTS and no video render. It is a prerequisite for P0-2 (the actual render).

### 6.2 If Phase 6 can do two things: add the audio join/loudness pass

- Extend the two Arabic hard section joins (0.32/0.335 s) with source room tone to at least 0.6 s.
- Rebalance the seven English short beat joins with source room tone; make beat joins at least as long as run joins.
- Master English to −20.0 dBFS with a true-peak limiter; re-measure peak/RMS and document the delivery level.
- Re-run the existing audio QA measurements and publish one join/pause table.

This directly improves the “separate scenes” perception and the bilingual loudness match. No TTS, no render.

### 6.3 If Phase 6 can do three things: harden the existing bundle

The bundle already exists at `artifacts/production_final_v6/phase6/bundle/bilingual_bundle.json`; do not build a second one. Add the missing gate fields:

- **Hashes:** `languages.*.sha256` for the master, manifest, visual spec, scene spec, and timeline. Make a mismatch a validation error.
- **Render dry run:** `qa.render_dry_run` with `passed`, `failure_events`, `distinct_failing_strings`, `zero_duration_text_actions`, and `expired_text_actions`. The current `validation.errors: []` must not survive a failing `audit_scene_text`.
- **Audio gate:** `qa.audio` with `rms_dbfs`, `peak_dbfs`, `join_count`, `short_joins`, and `section_joins`. The English −22.18 dBFS and the two Arabic 0.32/0.335 s joins should be errors or explicit accepted deviations, not only prose.
- **Caption gate:** `qa.captions` with `absolute_master_times: true`, last cue end, and duration. The Phase 5 source trace warns that cumulative cue timing would end ~43 s early; the bundle should prove it does not.
- **Readiness enum:** `fail | render_blocked | conditional_pass | accepted`. The current artifact should not be `conditional_pass` until the dry run is recorded; `render_blocked` is the safe state for a stale bundle.
- **Structured blockers:** `{id, severity, language, evidence, status}` rather than prose strings. This is what makes the bundle a gate rather than a README.
- **Review hashes:** the final Phase 4/5 reports and review addenda used for the decision.

This does not improve continuity by itself, but it prevents the version drift described in §5.8 and stops a false “contract passed” signal. The current bundle is a good skeleton; it is not yet a release gate.

### 6.4 What not to do

- Do not build a single shared authoring/assembly workflow for both languages.
- Do not generate the missing TTS lines yet; first make the existing cut render and listen.
- Do not render from the current visual specs; the premium text path fails.
- Do not call the current cut a definition-complete lesson; call it a guided overview.
- Do not use a “visual QA passed” line without the exact renderer dry-run result.

---

## 7. What must be true before final acceptance

1. **One canonical artifact set.** The Phase 6 bundle pins the final English and Arabic masters, manifests, visual specs, scene specs, timelines, captions, and source hashes. No stale 497.895/504.750/513.795 English master, no stale 412.722 Arabic master. The bundle’s `readiness` is `render_blocked` until the `audit_scene_text` dry run is recorded and the spec/master hashes are pinned; `conditional_pass` without that record is not acceptable.
2. **Content contract.** 16 beats / 7 sections in both languages. Every sentence is an exact approved source sentence. Every spoken gap is either recorded or explicitly accepted as a visual-only gloss, and the product is labeled a guided overview if it remains unrecorded. No claim of “definition-complete lesson” without the six Arabic / two English lines.
3. **Audio contract.** No TTS in the recut path. All runs edge-silent, no cut warnings, no long exact-zero runs. Bilingual loudness within ±1 dB (or a documented, intentional offset). Arabic section joins ≥0.6 s or accepted with rendered section cards. Human listening sign-off, especially Arabic shadda/naturalness.
4. **Visual contract.** The exact premium renderer’s `audit_scene_text()` passes for every text action at the release canvas. No expired/zero-duration stacking. Rail, handoff, kicker, case, and headline fit. Classification boundary and linear regression table match the speech. Panel-only transition/carry/skeleton or an accepted alternative. RTL/LTR rail direction and macro layout correct.
5. **Render contract.** A rendered review master in both languages; frame inspection at all 16 beats and 15 boundaries; caption burn-in; audio mux; A/V sync within one frame; no mid-sentence scene change.
6. **QA/traceability.** Tests cover the Phase 4/5 multi-run masters, not just V6. CI includes text-fit and audio-edge gates. Review artifacts reference the final hashes and the bundle’s `qa.render_dry_run` result. No contradictory runtime/level/join tables.

Until 1–6 are true, the correct status is **conditional pass at source level, no final acceptance.**

---

## 8. Final readiness recommendation

**NO-GO for final delivery. CONDITIONAL GO for a narrowly scoped Phase 6.**

The Phase 4/5 work has earned a fair hearing: sentence integrity is fixed, the macro order is coherent, and both cuts are credible guided explanations. The remaining failures are not a reason to discard the work; they are a reason not to call it finished.

The recommended Phase 6 is:

1. **Fix and lock the render-contract** — keep the 09:19/09:23 handoff fit stable, add the exact `audit_scene_text` dry run to CI, keep the zero-duration/expired-action regression test, and pin the spec and master hashes.
2. **Audio join/loudness pass** — fix the two Arabic hard joins, the English short joins, and the 2.18 dB level gap; no TTS.
3. **Harden and rebuild the existing bundle** — add master/spec hashes, the render dry-run result, audio/caption gates, structured blockers, and change `readiness` from `conditional_pass` to `render_blocked` until the dry run is recorded.
4. **Then** decide whether to record the missing English/Arabic lines and render the final masters.

A shared bundle is worth keeping **only as this thin release gate**. A shared production workflow would add ceremony without fixing the loudness mismatch, the short joins, or the missing spoken definitions. The current bundle is a good skeleton, but it is stale and currently certifies structural continuity without recording the renderer pass; that is the ceremony risk in concrete form. The bundle should make the gaps impossible to hide — not label them “pending.”

**Bottom line:** the source-level recovery is real; the product is not. Do not ship the current Phase 4/5 specifications as a finished bilingual video. Pin the latest render pass, master the audio, label the product honestly, and then render and accept it.

---

## Appendix A — Independent checks and key measurements

### A.1 Master measurements (independent WAV read)

| Measure | English | Arabic |
|---|---:|---:|
| Duration | 495.675 s | 445.609 s |
| Sample rate / channels / bit depth | 24 kHz / mono / 16-bit | 24 kHz / mono / 16-bit |
| Peak | −1.50 dBFS | −1.53 dBFS |
| RMS | **−22.18 dBFS** | **−20.00 dBFS** |
| Longest near-silence run (>150 ms) | 0.836 s | 0.786 s |
| Manifest sentences / beats / runs | 89 / 16 / 40 | 95 / 16 / 33 |
| Manifest joins (audio QA) | 15 beat + 24 run = 39 | 32 total |
| Short joins | 7 beat < 0.60 s | 2 section < 0.35 s |
| ASR | 89/89 content; 2 medium review | 91–92/95 strong; 3–4 review |

### A.2 Exact renderer dry run

- Provider: `DeterministicWhiteboardProvider`, `premium_visuals=True`.
- Canvas: 960×540 / 15 fps (the builder’s own constants) and 1920×1080 / 24 fps.
- Input: the Phase 4/5 `*_scene_spec.json` and `*_master.wav`.
- 09:07 result: `ProviderOutputError: Premium text block does not fit its region` on both scenes; with failure recording enabled, 317 English / 358 Arabic failure events, 141 / 139 distinct failing strings.
- 09:11 result: **passes** on both scenes at 960×540 and 1920×1080, 0 failure events.
- 09:16 result: **fails at the section handoff** — EN `DATA ✓ → MODEL` 48 px > 41 px; AR `البيانات ✓ → الموديل` 76 px > 20 px.
- 09:19 and 09:23 results (latest): **passes** on both scenes at 960×540/15 and 1920×1080/24, 0 failure events.
- The audit oscillated fail/pass/fail/pass across multiple rebuilds; the latest pass must be pinned and re-checked.
- Residual hazard: 64 zero-duration text actions per language remain in the JSON; the renderer tolerates them in some builds, but a regression test and a bundle dry-run gate are still needed.
- The 09:03 bundle predates all of this; it still says text-fit pending and has no `render_dry_run` field. This is why the bundle is P0-1 even though the latest rebuild passed.

### A.3 Files most relevant to the Phase 6 decision

- `artifacts/production_final_v6/PHASE_4_ARABIC_COHESION.md`
- `artifacts/production_final_v6/PHASE_5_ENGLISH_COHESION.md`
- `artifacts/production_final_v6/phase4/arabic/arabic_phase4_manifest.json`
- `artifacts/production_final_v6/phase5/english/english_phase5_manifest.json`
- `artifacts/production_final_v6/phase4/arabic/arabic_phase4_scene_spec.json`
- `artifacts/production_final_v6/phase5/english/english_phase5_scene_spec.json`
- `artifacts/production_final_v6/phase4/reviews/visual-qa-ar-final.md`
- `artifacts/production_final_v6/phase5/reviews/visual-qa-en-revised.md`
- `artifacts/production_final_v6/phase5/reviews/audio-qa-en-revised.md`
- `artifacts/production_final_v6/phase6/bundle/bilingual_bundle.json` (current bundle, readiness `conditional_pass`)
- `src/ai_video_generator/video/bilingual_continuity.py` (bundle loader/validator)
- `scripts/build_phase6_bilingual_bundle.py` (bundle builder)
- `tests/unit/test_phase6_bilingual.py` (13 tests; none exercises text fit)
- `src/ai_video_generator/integrations/deterministic_whiteboard_provider.py` (`_draw_actions`, `_fit_text`, `audit_scene_text`)
- `src/ai_video_generator/integrations/pre_recorded_narrator.py` (available render path)

### A.4 Limitations

No human listening, forced alignment, pronunciation scoring, TTS, or render was used. The text-fit audit is a renderer dry run, not a frame inspection. The visual specs were rebuilt during this review; the 09:23 snapshot is not guaranteed to be the final artifact, so re-run `audit_scene_text` before acting. The Arabic ASR review rows and the English medium rows remain listening items. The Phase 1 Vosk download process violation is noted in the Phase 1 report and is not repeated here.

---

*End of independent Phase 6 integration review. This is a critique, not an acceptance record.*
