# Independent Phase 6 Integration Review — Focused

**Scope:** Read-only review of the five requested files. No source, audio, or render edits.

**Verdict:** The separation architecture is sound. The bundle genuinely avoids merging the two plans. However, the enforced gates are strong on timing and weak on the semantic continuity the report claims. “Not render-ready” is correct; “conditional pass” should be read as a **structural** pass, not a continuity pass.

---

## 1. Does the bundle integrate the languages without merging plans or adding ceremony?

**Yes, at the packaging/validation layer.** `LanguageCut` keeps each language’s plan, manifest, visual spec, scene spec, and timeline separate (`bilingual_continuity.py:85-99`). `BilingualBundle` loads both cuts and validates a shared skeleton (`:128-176, 423-480`). `to_dict()` emits two independent language records plus a shared section block. No sentence list is merged, no narration is rebuilt, and no TTS or render call exists in the builder. That is a real and appropriate boundary.

**But the integration is structural, not semantic.** The bundle compares beat IDs, section counts, and handoff shapes across languages. It does not compare lesson content, sentence-level concepts, or callbacks across the two cuts. That is acceptable for a read-only integration layer, but it means “bilingual continuity” is proven only at the skeleton level.

**The shared block is declared, not derived.** `SECTION_ORDER`, `SECTION_COUNTS`, `RAIL_SECTIONS`, and `handoff_policy` are constants; `beat_ids` come from the first cut (`:136-141, 163-172`). Validation checks beat-ID equality and section counts, but never checks the actual beat sections against `SECTION_ORDER`, and never uses `RAIL_SECTIONS` at all. The JSON’s `shared` block can therefore look canonical even if a cut deviates.

**Minor ceremony/bugs:** the “beat ids are not stable” check at `:443-444` is vacuous (`beat_ids[0]` is compared to a value derived from the same cut). The Markdown builder hardcodes `conditional_pass` even when validation fails (`build_phase6_bilingual_bundle.py:93-98`).

---

## 2. Are the enforced continuity gates sufficient?

No. The timing skeleton is well guarded; several semantic claims are not.

| Gate | What is actually enforced | Assessment |
|---|---|---|
| Sentence/beat boundaries | Sentence start/end inside beat ±20 ms, monotonic starts, no overlap, beat cursor = manifest duration ±50 ms, zero cut warnings (`bilingual_continuity.py:298-345`); test adds cross-beat monotonicity (`test_phase6_bilingual.py:61-77`) | **Strong.** This is the best gate in the bundle. |
| Shared beat/section shape | Same 16 beat IDs, section counts 3–4–3–3–1, first beat `frame`, last `closing` (`:434-444, 453-456`) | **Partial.** Canonical section order/contiguity is not checked; only counts and endpoints. |
| Section handoffs | Exactly 6, unique from/to pairs, no self-pair, identical shape across languages (`:446-452, 466-471`) | **Weak.** The six named pairs in the report are not asserted. Both languages could have the same wrong pairs and pass. Handoff “expiry” is only `end_fraction > start_fraction`, not tied to the timeline. |
| Callbacks | ≥4 distinct values from `CASE_LIBRARY`, 16 `case_card` actions (`:353-354, 381-385`) | **Weak.** No seven-case coverage check, no card-to-beat mapping, no card text check. |
| Headlines | Count equals sentence count, `end_fraction > start_fraction`, no `text` ending in `…` (`:349-350, 376-379, 457-463`) | **Weak.** No full-sentence equality, no one-to-one sentence mapping, no sentence-end alignment, no `label` check. This is the largest gap. |
| Closing | Last beat is `closing`; a closing beat exists (`:386-389`); English closing has ≥2 sentences (`:412-414`) | **Good** structurally. No closing-callback content check. |
| Caption absolute times | Sorted `master_start/end`, last end ≤ master + 0.05 s (`test_phase6_bilingual.py:80-92`) | **Data sanity only.** No equality to the master, no caption emitter test, no visual-builder test. |
| No render | Top-level `*.mp4` in Phase 4/5/6 bundle directories (`:416-419`; test `:184-186`) | **Narrow.** Not recursive; no other video formats or frame sequences. Fine for this phase, but not a complete render guard. |
| Baseline hashes | V6 manifest, V5 report, and two `audio/*_verified_narration.wav` files (`:38-51, 473-479`) | **Path mismatch risk.** The cuts use `phase5/english_phase5_master.wav` and `phase4/arabic_phase4_master.wav`, not the hashed files. Unless they are byte-identical, the actual masters are not hash-guarded. |
| QA gates | Four gates pass in the JSON, but `text_records: 0`, `text: {}`; QA failure does not affect readiness or exit code (`build_phase6_bilingual_bundle.py:39-68, 162`; JSON `:269, 296, 342, 369`) | **Pass, but not evidence for text fit or headline completeness.** |

---

## 3. Are the remaining blockers accurate and ranked?

**Mostly accurate as documentation, but not consistently ranked or derived.**

- The JSON lists 7 blockers (`bilingual_bundle.json:185-193`). Only two are computed: English runtime and English RMS (`bilingual_continuity.py:486-494`). The other five are static strings (`:495-503`). They are plausible, but they will not clear automatically when fixed.
- The report’s §10 order — English linear table, whole-frame fade, level/runtime, spoken dependencies, frame acceptance — is defensible as a remediation order. The JSON order starts with runtime/RMS, so it is not a ranking. The two should be aligned or explicitly labeled.
- “No final V6 render” is the acceptance gate, not a fix; listing it last is acceptable only if it is labeled as the gate.
- The whole-frame fade blocker is attributed to Arabic in the JSON/code, while the report describes it generically as a renderer issue. If the renderer is shared, the attribution is misleading.
- The RMS blocker uses `< -21.0` in code (`:491`) while the message and report say `-20 dBFS` target. A master at −20.5 dBFS would pass silently.
- The English linear-table blocker is carried from visual review; the bundle only checks the narration phrase “Here is a concrete first pass” (`:409-411`), not that the panel is chart-first. Label it as carried, not bundle-verified.
- No major blocker is missing. Headline fit and caption inspection are folded into “frame acceptance,” which is reasonable.

---

## 4. Contradictions and overclaims in the report

1. **“Full-sentence headlines” is not enforced.** Report §1.5/§3.1 says 95 Arabic and 89 English headlines “carry the complete sentence.” The code only checks count, positive duration, and no ellipsis in `text` (`bilingual_continuity.py:349-350, 376-379, 457-463`). It never compares headline text to the sentence, never maps headline N to sentence N, never checks end at sentence end, and ignores `label`. The test repeats the weak check (`test_phase6_bilingual.py:113-117`).

2. **Exact section handoffs are not enforced.** Report §1.3 names six exact pairs. The code checks only count, uniqueness, no self-pair, and identical shape (`:446-452, 466-471`). It does not assert the expected pairs or that endpoints are in `SECTION_ORDER`. The handoff pairs are also absent from the bundle JSON, so the report’s list is not auditable from the artifact.

3. **Seven-case coverage is overstated.** Report §1.4 lists house, house/spam, customers, model, split, spam, and service. The code requires only ≥4 distinct allowed values (`:381-385`), and the 16 `case_card` actions are not tied to the beat cases. The bundle JSON has no case list.

4. **Several “Fixed” residuals are narration checks, not visual checks.** Report §7 says the Arabic classification geometry is anchored, the training visuals label update/repeat, and both languages visualise Traffic. The code checks only that the Arabic classification *first sentence* contains the bridge phrase and not the line phrase (`:392-401`); that `training.text` contains “Optimizer” and “كرر” (`:405-407`); and that Arabic visual text contains “Traffic” (`:402-404`). It does not verify geometry anchoring, training visual labels, or English Traffic. `test_known_residuals_are_closed` mirrors these weak checks (`test_phase6_bilingual.py:132-150`).

5. **The baseline hash claim names the wrong files.** Report §1.7/§2.4 calls the hashed audio “V6 English/Arabic masters.” `BASELINE_HASHES` hashes `artifacts/production_final_v6/audio/english_verified_narration.wav` and `arabic_verified_narration.wav` (`:38-51`), while the bundle masters are `phase5/english_phase5_master.wav` and `phase4/arabic_phase4_master.wav` (`:53-82`). Unless those are byte-identical, the actual masters are not protected by the guard. Visual, scene, and timeline specs are not hash-guarded either.

6. **“Tests assert … ending at the master” is not true.** Report §3.4 says the tests assert monotonic absolute times ending at the master. The test asserts `ends[-1] <= cut.duration + 0.05` (`test_phase6_bilingual.py:92`), not equality, and it does not test a caption builder or “the Python visual builders.” The 43.025 s / 37.743 s drift figures are not in the bundle JSON.

7. **RTL/LTR enforcement may be vacuous.** Direction and alignment are checked only when `action_type == "write_text"` (`bilingual_continuity.py:371-375`; test `:110-112`). The QA summary reports `text_records: 0` and all `motion_kinds` as `draw` (JSON `:251-253, 269, 323-325, 342`). If text is carried on draw actions, no direction/alignment check runs. At minimum, this is unproven and should be verified.

8. **QA pass is not a readiness gate.** The builder hardcodes “conditional_pass” in the Markdown even on validation errors (`build_phase6_bilingual_bundle.py:93-98`), exits 0 when validation errors are empty regardless of QA `passed` (`:162`), and `readiness` in `to_dict()` ignores blockers and QA (`bilingual_continuity.py:175`). Report §3.3’s “refuses to report success if the core contract fails” is true only for `validate_bundle`, not for QA.

9. **The “current JSON” test is weak.** `test_bundle_json_is_current_and_valid` compares only `shared.beat_ids` (`test_phase6_bilingual.py:163-171`). A stale bundle with the same beat IDs and empty errors passes; languages, details, blockers, QA, and validation errors are not compared to a fresh build.

10. **“Same section order” is only partially checked.** Beat-ID equality across languages is real, but canonical section order and contiguity are not checked; `SECTION_ORDER` is emitted, not validated. Section counts plus first/last beat could pass with an interleaved section order.

---

## 5. Is the readiness recommendation correct?

**“Not ready for final render” is correct and well supported.** No render exists, the renderer still has the whole-frame transition issue, the English regression panel is not table-first, English is over the runtime cap and below the RMS target, and the spoken dependencies remain.

**“Conditional pass at the integration/spec level” is directionally correct but too broad as written.** The bundle supports a *structural* pass: both languages load, the 16-beat skeleton matches, sentence times are inside beats, cut warnings are zero, the four QA gates pass, and the no-render/hash guards run. It does not support several items in the report’s “Ready” list:

- “full-sentence, sentence-expiring headlines” — not enforced;
- “six unique section handoffs” — uniqueness only, not the named pairs;
- “case-library callbacks” — ≥4 allowed cases, not seven-case coverage;
- “Traffic/training residuals” — narration-string checks, not visual checks;
- “baseline hash guard” — hashes different files than the masters.

Recommended wording: **“Conditional structural pass; semantic continuity asserted, not gate-proven; render blocked.”** Keep the overall V6 goal open. Do not let the single `readiness: conditional_pass` field imply that the headline, handoff, callback, and residual claims have been accepted.

---

## 6. Smallest high-impact fix

**Tighten the focus-statement gate to a real headline-to-sentence contract.** This is the smallest change that converts the report’s central visual claim from an assertion into a fact.

In `validate_cut`, after the sentence/beat checks:

1. Flatten sentences in beat order with their absolute `master_start_seconds` / `master_end_seconds`.
2. Sort `focus_statement` actions by `start_fraction` (or by action order, if that is the spec’s contract).
3. Assert the counts match (already done) and that headline *N* corresponds to sentence *N*.
4. Assert normalized headline text equals the sentence text, checking both `text` and `label`.
5. Assert the headline window maps to that sentence’s absolute start/end within a small tolerance, using the same normalization basis as the visual spec (master-relative or beat-relative).
6. Add one test that mutates a copy (wrong text, late expiry, or missing headline) and expects an error.

This is roughly 20 lines plus a test. It catches the current gaps in one place: full-sentence completeness, sentence-end expiry, one-to-one mapping, and the `text` vs `label` ambiguity. If the underlying visual spec already satisfies it, the report’s claim becomes true. If it does not, the report should downgrade “Fixed” immediately.

**Cheap follow-ons:** hash the actual master paths; assert the final caption end equals the master (not just ≤); validate the six handoff endpoints; derive Markdown readiness and exit status from QA as well as validation errors.

---

## 7. Bottom line

- **Architecture:** sound; separate plans are genuinely preserved, and the bundle is a lean read-only layer.
- **Gates:** sufficient for sentence/beat timing and basic structure; not sufficient for headline completeness/expiry, exact handoffs, seven-case callbacks, caption output, or master integrity.
- **Readiness:** not render-ready is correct; “conditional pass” should be narrowed to structural until the headline gate and the evidence claims are fixed.
