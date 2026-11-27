# Phase 2 — Bilingual Sentence Integrity and Narration Continuity Repair

**Date:** 2026-11-27  
**Repository:** `/mnt/data/AI-Video-Generation`  
**Branch:** `integration/full-team-integration`  
**HEAD:** `b99c4812ff0145d60cefba0456914246194715d7`  
**Input audit:** `artifacts/production_final_v6/PHASE_1_ROOT_CAUSE_AUDIT.md`  
**V5 baseline:** `artifacts/production_final_v5/` (read-only)  
**V6 output:** `artifacts/production_final_v6/`  
**Status:** Sentence-integrity repair complete at the audio/source level. Final V6 video rendering remains deferred.

---

## 1. Executive summary

The Phase 1 finding is repaired for both languages.

The V3 sentence windows were rebuilt from the existing 30-minute source using an explicit, validated sentence map. Each V6 concept is one continuous source span from the first expected sentence's verified start to the last expected sentence's verified end. The span is **not** assembled from independently cut sentence clips, so there is no sentence-boundary splice inside a concept.

**Tooling note:** the requested `audio-qa` skill is not installed in this environment; the skill loader returned “Unable to load skill audio-qa.” The audio-qa subagent and the already-present local Vosk models were used instead. No new model download was made in Phase 2.

| Check | English | Arabic |
|---|---:|---:|
| Expected sentences | 42 | 42 |
| Mapped to complete source ranges | **42/42** | **42/42** |
| Genuinely absent from source | 0 | 0 |
| Boundaries in natural source silence | 84/84 | 84/84 |
| Minimum acoustic guard | 95 ms | 95 ms |
| Independent sentence-clip ASR | 42 pass | 30 pass, 11 review, 1 ASR-only fail |
| Prefix/suffix content bleed | 0 | 0 |
| V6 narration master | 274.660 s | 237.030 s |

The 16 sentences that V5 omitted and the four Arabic sentences V5 truncated are all recovered. The V5 failures were **Case A**: the source audio contained the full sentence, and V3 cut it at the wrong time. **No sentence required new TTS, and no TTS was called.**

The V5 `مكلف` contradiction is also resolved at the audio level: that unapproved sentence is no longer inside the V6 data-preprocessing span. The approved 42-sentence set does not contain it.

### Remaining limits

- **No final V6 video has been rendered.** The visual clock and fade logic were repaired and tested, but actual rendered-video inspection remains Phase 3/4 work.
- **The 14 × 3 pedagogical islands remain.** This phase restores sentence integrity and source coverage; it does not add the 14–21 connective bridge sentences identified by the Phase 1 lesson review. That is a separate new-narration/content decision.
- **Arabic perceptual pronunciation remains a listening item.** `حدد`, `صحح`, and `وسجل` are in the V6 data-collection sentence; their shadda/gemination is not verified by ASR. `مكلّف` is no longer in V6.
- **Arabic ASR has code-switch limitations.** 11 rows are marked review and one is an ASR-only fail; all source spans contain the expected content and all concept-level transcripts contain the intended three sentences.

---

## 2. Confirmed root causes

Phase 1 established, and Phase 2 re-confirmed:

1. `_segment_bounds` estimated source segment boundaries from `estimated_duration_seconds`, but the estimates differ from the actual scene WAV by up to 23.6 s.
2. `_split_segment` placed sentence boundaries with a silence/word-rate DP, not forced alignment.
3. `_concept_span` matched the plan text to source text, but then used the DP time ranges. Text matching can succeed while the audio under the range is a different sentence.
4. `_build_concept` labelled the resulting clips with plan text. The labels could not reveal that the audio was shifted.
5. V5 concatenated the mislabelled concept clips faithfully; the continuity audit counted 42 slots, not 42 sentence contents.
6. V5 also applied 12 ms fades at concept edges and inserted exact-zero holds after fragments; these were secondary but real.

The repair replaces the time-range source in the V6 path with a frozen, verified map and keeps the source audio untouched.

---

## 3. Repair design

### 3.1 Explicit verified sentence map

The map contains 42 rows per language with:

- language, concept, sentence index;
- exact expected text;
- source scene/segment and source sentence index;
- scene-relative start/end, duration;
- first/last matched source word;
- alignment confidence and edge/guard evidence;
- source file hash;
- a review flag for ASR-hard Arabic rows.

The map is produced under:

- `artifacts/production_final_v6/phase2/audio-qa/verified_sentence_map.json`
- `artifacts/production_final_v6/phase2/audio-qa/verified_sentence_map.csv`
- per-language evidence: `phase2/audio-qa/evidence/verified_sentence_map_{en,ar}.json`

All eight source scene WAV hashes match the approved V3 source hashes. No source audio was changed.

### 3.2 One continuous concept span

For each concept:

```
span_start = first expected sentence.start
span_end   = last expected sentence.end
concept audio = source_wav[span_start:span_end]
```

The internal sentence boundaries are used only for the manifest/captions/visual timing. The concept audio is not a concatenation of independently cut sentence files. This guarantees:

- no sentence-boundary splice inside a concept;
- natural source pauses preserved;
- no internal silence compression;
- no duplicated guard silence;
- no extra neighbour sentence in the middle of a concept.

The per-sentence WAVs are evidence exports, not the concept assembly.

### 3.3 Shared natural-pause boundaries

Adjacent sentence rows were normalized onto one shared boundary:

- choose a boundary in a detected source silence between the previous sentence's last matched word and the next sentence's first matched word;
- clamp to the natural pause;
- record the shared boundary in the manifest.

This removes the map prototype's guard overlaps (including the Arabic data-collection 1.14 s overlap) without cutting speech.

### 3.4 No arbitrary silence

No silence was inserted inside a sentence. The source span includes the original pauses. The only added audio in the narration master is the explicit editorial inter-concept hold (1.50 s) and final hold (1.05 s), which are existing V5 policy, not sentence padding. The 0.25 s renderer tail is not part of this audio master.

### 3.5 Edge handling

- The V6 builder checks the first/last 20 ms of every concept and sentence clip against a `-38 dBFS` room-tone guard.
- It raises rather than cutting if an edge is not silence.
- It applies only a **5 ms** fade at the outer edge of the continuous span, in verified silence.
- No 12 ms fade is applied to the first/last phoneme.

### 3.6 Visual clock and scene transition

The V5 renderer normalized visual progress over the padded video duration. This shifted every visual event later than its authored audio timestamp. V6 adds:

- `frame_progress()`: maps frame time to the authored timeline;
- `story_fade_amount()`: a **pre-roll** boundary fade that finishes before the next sentence begins, so the new panel is fully visible at the first word;
- the opening fade-in is removed;
- the final fade remains.

The V6 builder still uses the existing 1.5 s / 1.05 s hold policy; no V6 video has been rendered to observe the new timing.

### 3.7 Plan/manifest guard

`_timeline()` now rejects a manifest whose sentence text/order does not match the active plan module. This prevents a future run from silently using the default `concept_pilot_v2_plan` against the production manifest.

---

## 4. Before/after evidence

### 4.1 English training — all three sentences recovered

**V5 (wrong):** 137.697–147.855 s played “Evaluation must therefore use data that were not used to fit the parameters. A small training loop makes the mechanics concrete.” then only “Start with random weights.” The mini-batch and backpropagation sentences were absent.

**V6:** 11.105 s concept span, source 235.375–246.480 s. Full-concept Vosk transcript:

> “start with random weights take one minute batch compute the forward pass and compare the output with the labels using the loss back propagation gives the gradient for every wait”

All three intended sentences are present in order; the “minute batch / wait” tokens are ASR spellings of mini-batch/weight. No evaluation lead-in remains.

### 4.2 Arabic precision/recall — formulas restored

**V5 (wrong):** 178.148–193.784 s started at Accuracy and played F1; Precision and Recall were absent.

**V6:** 18.170 s concept span, source 466.810–484.980 s. Full-concept ASR begins with the Precision/Recall formulas and ends with Accuracy:

> “السجن يساوي … خمسة عشر … سبعين في المئة ريكول يساوي خمسة عشر … ستين في المئة … ممكن تبان عالية لأن معظم الإيميلات عادية …”

The “السجن / ريكول” tokens are ASR misrecognitions of Precision/Recall, not different content. The small Arabic model returns “بسجن … خمسة عشر عشرين … خمسة و سبعين” and “ريكول … خمسة عشر … ستين” for the two formula clips.

### 4.3 Arabic data preprocessing — unapproved head removed

**V5 (wrong):** 31.600–50.631 s began with two unapproved sentences, including “جمع الـ Labels مكلف…” at 31.83–34.80 s; the intended missing-values sentence started only at 40.26 s.

**V6:** 15.880 s concept span, source 517.995–533.875 s. It starts directly with “القيم الناقصة والـ Outliers…” and contains the small-data and inspection/documentation sentences. Full-concept ASR:

> “القيم الناقصة … لازم يتعلقوا قبل التدريب مش بعده وديت الصغيرة ممكن تعطي نتائج غير مستقرة … عشان كده بنبدأ بفحص البيانات ونوثق مصادرها …”

The unapproved `مكلف` sentence is gone from V6.

### 4.4 English deployment — closing sentence restored

**V5 (wrong):** started with “because it turns a vague score…” and ended after “watch the input distribution.” The sudden-change sentence was absent.

**V6:** 18.155 s concept span, source 160.555–178.710 s. Full-concept ASR:

> “deployment ads latency traffic privacy and monitoring concerns log predictions and confident scores protect user data and watch the input distribution a sudden change in camera quality season or user behavior can shift the data”

### 4.5 Arabic training — opening and update restored

**V5 (wrong):** started with the tail “وقارن الـ Output…” and played an unapproved Optimizer sentence; the opening “ابدأ بـ Weights عشوائية” was absent.

**V6:** 11.050 s concept span, source 200.340–211.390 s. Full-concept ASR:

> “ابدأ بويتس عشوائية خذ من يباتش اعمل تاس وقارن الأوت بالليبانيز باستخدام النص الباقي … يدي جريديني لكل ويت”

All three intended sentences are present in order. “بويتس/تاس/الأوت” are ASR spellings.

### 4.6 Arabic calibration and leakage definitions restored

- **Calibration:** V5 started mid-sentence and was missing the calibration definition. V6 12.995 s span begins “الـ Calibration سؤال مختلف عن الـ Ranking…” and includes the 0.9 explanation and the ranking/calibration conclusion.
- **Leakage:** V5 started inside sentence 2. V6 22.405 s span begins “الـ Data Leakage بيحصل…” and contains the definition, examples, and clean-pipeline sentence.

### 4.7 Other recovered rows

The audio-qa map records all 16 Phase 1 missing sentences and all four Arabic truncated sentences as recovered, including:

- EN overfitting s3, precision/recall s3, calibration s3, clustering s1, deployment s3;
- AR data_preprocessing s3, leakage s1/s2, training s1/s2, overfitting s1/s2, precision s1/s2, calibration s1/s2, deployment s2/s3.

---

## 5. Verification

### 5.1 Source and map verification

- 42/42 expected sentences per language are exact matches to the source text and mapped to a source scene/segment/sentence.
- 0 genuinely absent, 0 unresolved.
- 168/168 boundaries (84 × 2) are in detected source silence; the minimum guard is 95 ms, median 107 ms.
- 84/84 concept/sentence rows are marked complete; source scene hashes match the approved manifest.
- The 15 Arabic rows flagged by ASR/guard review were normalized onto shared silence boundaries and manually checked against source ASR and waveform; see `audio_integrity.json` `reviewed_rows`.
- No prefix/suffix content bleed in any Arabic clip.

### 5.2 Actual audio ASR

- **English:** all 42 reconstructed sentence clips pass independent Vosk content checks.
- **Arabic:** 30 pass, 11 review, 1 ASR-only fail, with **zero prefix/suffix content bleed**. The review/fail rows are limited to code-switched English terms and numerals.
- **Full Arabic concept ASR:** all 14 concept spans were transcribed; each contains the intended three sentences in order. This includes the six critical concepts above.
- **English full-concept spot checks:** training and deployment contain all three intended sentences; the other 40 English sentence clips pass independently.
- **The one Arabic ASR-only fail** (`gradient_descent` s2) is “الـ Learning Rate بتحدد حجم الخطوة”. The full-scene ASR has `الرنغيت` at 72.008–72.780; the V6 span starts at 71.809 and the small model returns “إنغريد … تحدد حجم الخطوة.” The word is present; this is an ASR limitation, not a cut.

### 5.3 Audio masters

- English V6 master: 274.660 s, 13,183,724 bytes.
- Arabic V6 master: 237.030 s, 11,377,484 bytes.
- Both masters are 24 kHz mono PCM and end with the explicit final hold.
- V6 speech is longer than V5 English (254.11 s vs ~249.9 s) because the correct spans restore natural pauses and recovered sentences; Arabic is 216.48 s vs ~218.2 s because the mistaken heads/tails are removed.

### 5.4 A/V synchronization

- `_timeline()` with the V6 manifest passes its sentence-sum and order checks.
- At 30 fps, `frame_progress()` maps a frame to the authored audio time within one frame; at 252.367 s the visual clock is 252.367 s, not 0.217 s late.
- `story_fade_amount()` returns 0 at the boundary and >0 only before it; the new panel is fully visible at the first word.
- No final V6 video was rendered, so these are source-level A/V tests, not rendered-frame acceptance.

### 5.5 Regression suite

```
1,035 passed, 3 warnings in 67.52 s
```

New Phase 2 tests (12) cover:

- 84 expected sentence rows and exact text;
- monotonic, non-overlapping shared ranges;
- silent source edges;
- manifest order/duration sums;
- V6 concept audio is a continuous source span (correlation > 0.999);
- no missing/duplicate/overlap/omission;
- V6 concatenation matches timeline;
- visual clock alignment;
- pre-roll fade;
- wrong-plan rejection;
- map validator negative cases.

---

## 6. Exact files changed / created

### New production/source files

- `src/ai_video_generator/video/narration_alignment.py` — map validator and manifest guards.
- `scripts/build_verified_narration_v6.py` — V6 verified-span builder.

### Modified production/source files

- `src/ai_video_generator/integrations/deterministic_whiteboard_provider.py`
  - `frame_progress()` (audio-aligned visual clock);
  - `story_fade_amount()` (pre-roll boundary fade);
  - `_frames()` uses `frame_progress()`;
  - `_apply_story_fade()` uses `story_fade_amount()`;
  - `Iterable` import.
- `scripts/build_concept_visual_diversity_pilot_v2.py`
  - 12 ms edge fade reduced to 5 ms;
  - plan/manifest sentence text+order guard in `_timeline()`.
- `tests/unit/test_phase2_audio_repair.py` — 12 regression tests.

### New V6 artifacts

- `artifacts/production_final_v6/audio/audio_verified_manifest.json`
- `artifacts/production_final_v6/audio/audio_integrity.json`
- `artifacts/production_final_v6/audio/verified_sentence_map_normalized_{en,ar-EG}.json`
- `artifacts/production_final_v6/audio/{en,ar-EG}/*.wav` — 28 concept spans + 84 sentence clips.
- `artifacts/production_final_v6/audio/english_verified_narration.wav`
- `artifacts/production_final_v6/audio/arabic_verified_narration.wav`
- `artifacts/production_final_v6/phase2/audio-qa/verified_sentence_map.{json,csv}`
- `artifacts/production_final_v6/phase2/audio-qa/evidence/` — source ASR, maps, clip verification, validation.
- `artifacts/production_final_v6/phase2/audio-qa/verification/` — V6 clip and concept ASR checks.

### Preserved

- V5 artifacts, hashes, narration audio, captions, and masters: unchanged.
- Approved voices: `Kokoro af_heart` English; Gemini TTS `ar-eg-training-8` Arabic. No provider/model change.
- V3 source audio and approved 42-sentence text: unchanged.
- No new TTS, paid API, voice regeneration, V5 modification, or destructive Git operation.
- No final V6 video rendered.

V5 hashes re-checked after this phase:

- English clean: `ca5c8078b0459e58cb31648f5fb3050e0977479143242486fad25f0f3d0662b0`
- Arabic clean: `ed987bffcdf014100a21cebfd20e8b61bd19b4fec541d5503c6867c9402085d3`
- English narration: `80fb1681fef395ba10b2c217d48d2b3878fa49d22a6518c8243ff76dd4167828`
- Arabic narration: `18d60260f58429baa611fad6c8dbf86b569d8fc406660180cb920b6e86a3b69c`

---

## 7. Remaining limitations

1. **No final V6 render.** The repaired audio and source timing are verified, but the rendered visual transition and A/V playback remain Phase 3/4 acceptance work.
2. **The 14 × 3 lesson architecture is unchanged.** Phase 2 repairs sentence integrity; it does not add the 14–21 connective bridge sentences or the 7–8 minute structure identified by Phase 1. Those require new narration/approval.
3. **Arabic ASR review.** 11 rows are review and one is an ASR-only fail due code-switched English terms/numerals; all 84 source spans are complete and all 14 Arabic concept transcripts contain the intended three sentences. No sentence was marked absent.
4. **Arabic pronunciation/listening.** `حدد`, `صحح`, `وسجل` remain shadda-sensitive and unverified by human listening. The unapproved `مكلف` sentence is removed from V6.
5. **Holds.** The V6 master retains the existing 1.50 s / 1.05 s editorial holds. They no longer follow wrong/missing sentences, but the visual/room-tone transition still needs Phase 3 render inspection.
6. **No human perceptual listening.** ASR and waveform checks are not a substitute for the Arabic pronunciation review.

---

## 8. Acceptance state

- Sentence-to-audio mapping: **repaired**.
- Complete sentence delivery: **84/84 source-mapped; 42/42 English clip ASR pass; 42/42 Arabic concept spans contain the intended three sentences**.
- Missing/truncated V5 sentences: **recovered**.
- Duplicate/overlap/omission: **none in V6 map and manifest**.
- Audio starts/ends: **verified silence guards**.
- A/V sync source logic: **tested; final render deferred**.
- New narration/TTS: **none**.
- Final V6 video: **not rendered, not accepted**.

**This phase does not claim project completion.** The next phase should render a V6 review master and inspect the repaired audio/visual transitions in the actual video, then resolve the remaining pedagogical bridges and Arabic listening items.

---

## 9. Report status

- Phase 2 source/audio repair: complete.
- V6 sentence map: 84/84 complete.
- V6 audio masters: built and verified.
- Regression suite: 1,035 passed.
- Final video render: deferred.
- Overall V6 `/goal`: still open; Phase 1 and Phase 2 complete, Phase 3 pending.
