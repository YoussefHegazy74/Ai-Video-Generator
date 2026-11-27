# Production Final V4 — Comprehensive Repair Report

Date: 2026-11-26  
Repository: `/mnt/data/AI-Video-Generation`  
Branch: `integration/full-team-integration`  
HEAD before and after: `b99c4812ff0145d60cefba0456914246194715d7`

## 1. Executive summary

The V3 automated review findings were addressed in the source pipeline, not by
post-editing screenshots. Both lessons were re-rendered from native vector
geometry at **1920×1080, 30 fps**, with the approved narration preserved.

Result:

- **English:** `295.633 s`, 1080p30, 10.3 MB, approved narration with a derived
  DC-corrected/level-matched English master.
- **Arabic:** `263.800 s`, 1080p30, 9.1 MB, approved narration unchanged.
- **Audio continuity:** 42/42 speech segments, 0 overlapping source ranges,
  0 long internal pauses, 28 natural boundary pauses, 14 holds, 0 packet gaps,
  A/V start -0.021 s, A/V end +0.016 s English / +0.020 s Arabic.
- **Visual/semantic audit:** PASS both languages.
- **Pacing, diversity, quality, coverage:** PASS both languages.
- **Subtitles:** 67 English cues and 61 Arabic cues; SRT/VTT validated; optional
  selectable `mov_text` variants delivered.
- **V3 artifacts:** all four validated V3 files remain byte-identical.
- **Tests:** 1,009 passed, 0 failed, 3 third-party warnings.

F01–F11, F13, F15, and F16 are fixed. F14 is improved (DC removed, asymmetry
reduced) with a residual perceptual check. F12 remains a human-listening
judgment because no perceptual listening capability was available.

## 2. Baseline and preservation

### V3 baseline hashes

| Artifact | SHA-256 | Status |
| --- | --- | --- |
| `artifacts/production_readiness_v3/en/pilot.mp4` | `404748c6…d64b650` | unchanged |
| `artifacts/production_readiness_v3/ar-EG/pilot.mp4` | `0be9d31d…b1b92f` | unchanged |
| `artifacts/production_readiness_v3/en/pilot_narration.wav` | `022dc500…abc09` | unchanged |
| `artifacts/production_readiness_v3/ar-EG/pilot_narration.wav` | `10e64cac…80474` | unchanged |

`audit/audit_summary.json` records the full expected/actual hashes and
`v3_preserved.*.unchanged = true` for all four files.

### Approved audio

- English source voice: Kokoro `af_heart`.
- Arabic source voice: Gemini TTS `ar-eg-training-8`,
  `gemini-3.8-flash-tts`.
- No TTS was called. No voice, text, sentence order, or source passage was
  changed.
- The V3 audio was copied into the V4 render; English then received the
  narrowly scoped mastering described in §11. Arabic is byte-identical to V3.

## 3. Repository state

- Branch and HEAD were not changed.
- Before: 201 working-tree entries. After: 207 entries.
- No commit, push, reset, clean, checkout, switch, stash, or rebase.
- Existing user modifications and untracked files were preserved.
- Existing V3 pilots, V3 reports, production videos, and approved audio were not
  overwritten.
- New outputs are under `artifacts/production_final_v4/`.

## 4. Root cause by finding

| ID | Root cause | Correction |
| --- | --- | --- |
| F01 | Overfitting chart plotted a falling "Overfit" curve under a "Validation error rises" note; x-axis was Epoch; capacity labels sat on the epoch axis. | Rewrote the chart as training vs validation error across **model complexity**: training falls, validation is U-shaped and rises, annotation arrows to the rising segment. |
| F02 | `gd-min` marker coordinate was `(0.805, 0.545)`, not the curve minimum `(0.72, 0.58)` on the rising slope. | Put the ring on the third (minimum) step; label below; added a separate "too-large step" label for overshoot. |
| F03 | Red arrow went Monitoring → Prediction; Retrain had no incoming/outgoing connector. | Corrected to Prediction → Monitoring → Retrain → Model service; removed the misleading arrow. |
| F04 | Orange "prediction" circle was at `y=0.47`, detached from a fitted line at `y≈0.34`. | Put it on the line at the computed y, added a leader to the label. |
| F05 | Arabic U+2192 and pure-Latin RTL lines used a font path without the required glyphs; produced `□` tofu. | Replaced unsupported arrows with supported text, and changed the renderer to use the dual-script face for RTL-declared pure-Latin lines. |
| F06 | Arabic preprocessing reused the English label/missing-feature table although the Arabic narration discusses outliers, small data, and provenance. | Added an Arabic-specific composition and aligned left bullets/takeaway to the actual narration. |
| F07 | English classification narration discusses price bands/regression, but the visual remained a boundary diagram. | Added an English price-band composition: $0–$500k axis, Low/Medium/High bands, $240k marker, Regression→Classification cards, matching takeaway. |
| F08 | Data-collection narration mentions label errors/ambiguous cases; table showed only `Price`. | Added a red `A?` label cell and "A? ambiguous / record / correct" chips; updated takeaway. |
| F09 | Leakage examples were narrated over a static generic pipeline. | Added three visible example cards: scaling before split, later patient records, ID correlated with label. |
| F10 | Linear-regression narration explains MAE, but the visual showed only residuals. | Added the MAE formula and a worked `(13k + 12k + 6k) / 3 = 10.3k` example. |
| F11 | The first composition action was scheduled after the sentence-start anchor, leaving the right panel blank for 0.6–1.1 s. | First 2 structural actions are now instant at each boundary; overfitting uses 6 so its axes appear immediately. |
| F12 | Calibration opener is 6.6 s for 7 words (1.06 w/s), with no internal pause >0.35 s; this is TTS cadence, not segmentation. | No audio change; `REQUIRES_HUMAN_REVIEW`. |
| F13 | English clustering source/peak ceiling produced −23.0 LUFS vs −20.8…−21.4 neighbours. | +2.0 dB on clustering only with a −1.0 dBFS limiter; matched to −21.1 LUFS in the encoded MP4. Original preserved. |
| F14 | English master had +0.0278 DC and ~2:1 positive/negative asymmetry. | 20 Hz high-pass on a derived master; DC now 0; asymmetry improved to ~1.65:1. No clipping. |
| F15 | Renderer constants were 960×540/15 fps. | Added width/height/fps options and rendered native 1920×1080/30 fps. |
| F16 | No caption pipeline existed. | Added sentence-timed SRT/VTT generation, validation, and selectable `mov_text` variants. |

## 5. Source files changed

| File | Change |
| --- | --- |
| `src/ai_video_generator/integrations/visual_storytelling.py` | F01–F10/F05 visual compositions and labels |
| `src/ai_video_generator/integrations/deterministic_whiteboard_provider.py` | Dual-script fallback for RTL pure-Latin lines |
| `src/ai_video_generator/video/semantic_visual_audit.py` | Classification audit accepts boundary or price-band composition |
| `src/ai_video_generator/video/captions.py` | **New** caption cue builder, SRT/VTT writers, validation |
| `scripts/build_concept_visual_diversity_pilot_v2.py` | Width/height/fps args; instant boundary reveal |
| `scripts/production_readiness_v3_plan.py` | Arabic phase/takeaway alignment; English classification/data-collection takeaways |
| `scripts/build_production_final_v4_subtitles.py` | **New** caption CLI |
| `scripts/master_production_final_v4_audio.py` | **New** English DC/level mastering; Arabic copy |
| `scripts/audit_production_final_v4.py` | **New** V4 continuity, semantic, metadata, subtitle audit |
| `tests/unit/test_production_final_v4_visuals.py` | **New** 9 focused visual regression tests |
| `tests/unit/test_captions.py` | **New** 5 caption tests |

No unrelated production file was edited.

## 6. Implementation details

### F01 — Overfitting chart

Final composition uses:

- x-axis: **Model complexity** (`تعقيد الموديل`), not Epoch.
- training curve: blue, monotonically falling loss.
- validation curve: red, falling to a minimum then rising.
- `Underfit`, `Good fit`, `Overfit` region chips on the complexity axis.
- `Validation error rises` annotation with an arrow to the rising red segment.
- `gap` marker at the right-hand generalization gap.

The correction is in both languages.

### F02 — Gradient minimum

The green ring is centered on the true valley `(0.72, 0.58)`, not the old
`(0.805, 0.545)`. The label sits below the valley. The final overshoot point is
separately labelled "too-large step" / "خطوة كبيرة أوي".

### F03 — Deployment loop

Final flow:

`Users → API → Model service → Prediction → Monitoring/drift → Retrain → Model service`

There is no Monitoring-to-Prediction arrow. The footer states the loop.

### F04 / F10 — Regression and MAE

- Prediction circle is on the fitted line at `x=0.86`, `y≈0.337`.
- Leader connects it to the "prediction" label.
- Three residual lines remain.
- MAE formula and worked example are visible at the narration point.
- The example values (13k, 12k, 6k → 10.3k) are internally consistent.

### F05 — Arabic glyphs

- Leakage result: `نتيجة شبه مثالية ثم فشل في الإنتاج` (supported "then").
- Classification label: `مثال جديد ب` (no unsupported arrow).
- All Arabic phase bullets now contain Arabic script, e.g.
  `الـ Forward Pass`, `الـ Backpropagation`, `الـ Gradient`,
  `الـ Overfitting`, `الـ Underfitting`, `الـ Precision`, `الـ Recall`.
- `deterministic_whiteboard_provider.py` now uses the dual-script face when an
  RTL-declared line has no Arabic characters.
- Final Arabic frames were inspected at 1080p; no tofu squares remain.

### F06 — Arabic preprocessing

The Arabic scene now shows:

1. **القيم الشاذة** — scatter plot with a highlighted red outlier and
   "تشوّه المتوسط" / "احذف أو عالج القيمة".
2. **Data قليلة** — three points in a red ring, "3 عينات مش كفاية".
3. **مصدر البيانات** — `المصدر → طريقة الجمع → Dataset`.
4. Footer: `Outliers وData قليلة = نتيجة غير مستقرة`.
5. Takeaway/footer: `افحص المصدر قبل أي Modeling`.

The left bullets were changed to `القيم الشاذة / Data قليلة / مصدر البيانات`.

### F07 — English classification

The English scene now shows:

- a price axis `$0 … $500k`;
- bands `LOW $0–150k`, `MEDIUM $150–300k`, `HIGH $300k+`;
- a `$240k` marker in MEDIUM;
- `Regression $240k → Classification MEDIUM`;
- footer `Same price. The band creates the label.`;
- matching left takeaway `Same price; the band creates the label.`

### F08 — Data collection

- Table row 2 label is `A?`, highlighted red.
- Chip: `A? ambiguous` / `A? غامض`.
- Chip: `record / correct` / `سجّل / صحّح`.
- Takeaway: `The decision, sources, and labels shape the dataset.`
  / `القرار والمصادر والـ Labels بيشكلوا الـ Dataset.`

### F09 — Leakage

Three example cards are visible and revealed during the second sentence:

1. `Scale before split` / `Scaling قبل التقسيم`.
2. `Later patient records` / `سجلات المريض اللاحقة`.
3. `ID correlated with label` / `Identifier مرتبط بالـ Label`.

The pipeline, test/future box, red leakage arrow, result, and fix remain.

### F11 — Boundary reveal

`_build_visual` now grants two instant structural actions at every concept
boundary (six for the loss chart). Rendered boundary frames show the panel frame
and axes/table header immediately. Measured new-diagram ink appears within
roughly 0.05–0.30 s after the cut instead of the old 0.6–1.1 s blank interval. The
V3 audio pauses/holds were not changed.

### F15 — Native 1080p30

`build_concept_visual_diversity_pilot_v2.py` gained `--width`, `--height`, and
`--fps`. The provider uses normalized vector geometry and a
`render_width / 1280` scale. At 1920 px it renders at native 1920×1080 (no
upscale); 30 fps is encoded through the normal frame stream rather than frame
duplication. V3 pilots remain unchanged.

### F16 — Captions

`src/ai_video_generator/video/captions.py`:

- reads the approved manifest sentence timeline;
- keeps sentence boundaries and splits only long sentences at balanced
  punctuation/word boundaries;
- wraps to max two lines (42 English / 38 Arabic characters);
- allocates each cue's time by character share inside the approved sentence;
- validates no overlap, no negative durations, max two lines, max 46 chars;
- writes UTF-8 SRT and VTT.

## 7. English output

| Property | Value |
| --- | --- |
| Video | `artifacts/production_final_v4/english/final.mp4` |
| Duration | 295.633 s |
| Resolution / FPS | 1920×1080 / 30 |
| Video codec / bitrate | H.264 / ~107.8 kb/s |
| Audio codec | AAC-LC, 48 kHz stereo, ~162.3 kb/s |
| Size | 10,308,488 bytes |
| SHA-256 | `788dbd05910fe5cd4c5dddea92792452d41291ed84f94e738cbd7d350c7ce2de` |

## 8. Arabic output

| Property | Value |
| --- | --- |
| Video | `artifacts/production_final_v4/arabic/final.mp4` |
| Duration | 263.800 s |
| Resolution / FPS | 1920×1080 / 30 |
| Video codec / bitrate | H.264 / ~106.2 kb/s |
| Audio codec | AAC-LC, 48 kHz stereo, ~161.0 kb/s |
| Size | 9,100,693 bytes |
| SHA-256 | `2fc4f1463cc88b4c842dd71f88a8eaddaa2d2a241cc6afe0e9f92f534d14bc25` |

## 9. Audio and A/V verification

| Check | English | Arabic |
| --- | ---: | ---: |
| Long internal pauses | 0 | 0 |
| Natural sentence-boundary pauses | 28 | 28 |
| Intentional holds | 14 | 14 |
| Missing/duplicated segments | 0 | 0 |
| Audio packet gaps | 0 | 0 |
| A/V start delta | −0.021 s | −0.021 s |
| A/V end delta | +0.016 s | +0.020 s |
| Expected / present segments | 42/42 | 42/42 |

The V3 overlap/duplication defect did not return: 0 overlapping source ranges
and 42 unique sentence texts in each language.

## 10. Audio preservation and mastering

### English derived master

- Source: V3/V4 approved master `022dc500…abc09`; original preserved.
- 20 Hz high-pass (2-pole) removes the measured +0.0278 DC offset.
- Clustering segment `255.3816–275.1673 s` receives **+2.0 dB** and a
  `−1.0 dBFS` look-ahead limiter to match neighbours.
- 0.25 s of silence is appended to match the renderer's intentional video tail.
- Final audio: `62047d96…451a35`, 295.614 s, integrated **−21.1 LUFS**,
  mono-master true peak **−1.0 dBFS**; encoded stereo peak −4.0 dBFS due to
  centre pan; no clipping.
- Clustering: **−21.1 LUFS** in the encoded MP4 (WAV master −21.0), neighbours −21.1/−21.4.
- Waveform: mean 0.0, positive peak +0.890, negative peak −0.5395.
  Asymmetry improved from ~1.97:1 to ~1.65:1; residual asymmetry is source-
  inherent and requires listening confirmation for timbre.

### Arabic master

- Copy of V3 `10e64cac…80474`; byte-identical.
- Integrated −20.1 LUFS, true peak −1.2 dBFS, symmetric ±0.8413.

No voice or narration content changed. The original source WAVs remain intact.

## 11. Subtitles

| File | Cues | Max line | Validation |
| --- | ---: | ---: | --- |
| `subtitles/english.srt` | 67 | 42 chars | PASS |
| `subtitles/english.vtt` | 67 | 42 chars | PASS |
| `subtitles/arabic.srt` | 61 | 38 chars | PASS |
| `subtitles/arabic.vtt` | 61 | 38 chars | PASS |

- All cues are UTF-8; no replacement characters.
- No cue overlaps the next; no cue is under 1 s; no cue exceeds 6.3 s.
- Sentence timings come from the approved manifest, not ASR.
- Soft-subtitle variants:
  - `english/final_with_captions.mp4` (`eng` `mov_text`)
  - `arabic/final_with_captions.mp4` (`ara` `mov_text`)

Clean masters remain available.

## 12. Tests

**Full suite: 1,009 passed, 0 failed, 3 third-party warnings** in 66.80 s.

New focused tests:

- overfitting training/validation curve shape and complexity axis;
- gradient minimum on the valley floor;
- deployment monitor→retrain→redeploy flow;
- regression prediction on the fitted line;
- leakage examples and Arabic no-tofu result;
- Arabic preprocessing outlier/small-data/provenance objects;
- data-collection ambiguous-label cue;
- English price-band composition vs Arabic boundary composition;
- all Arabic phase lines contain Arabic script;
- caption timing, wrapping, UTF-8, SRT/VTT syntax, overlap rejection.

Rendered/manual checks were also completed; see §13.

## 13. Rendered verification

- Both complete videos decoded/probed at 1920×1080, 30 fps.
- All 14 concepts inspected in both languages from the final files.
- F01, F02, F03, F04, F05, F06, F07, F08, F09, F10 final frames inspected.
- F11 boundary frames inspected at 0.05 s intervals; structural visuals appear
  within ~0.05–0.30 s. Contact sheets: `evidence/en/boundaries.png`,
  `evidence/ar-EG/boundaries.png`.
- Full contact sheets inspected for text clipping, missing concepts, repeated
  layouts, and Arabic tofu.
- English and Arabic semantic audits PASS.
- Pacing, diversity, quality, coverage PASS.
- Captions extracted back out of both `mov_text` variants and checked.
- V3 hashes reverified after all work.

## 14. Finding-by-finding status

| ID | Language | Original problem | Change | Rendered evidence | Status |
| --- | --- | --- | --- | --- | --- |
| F01 | Both | Overfitting chart contradicted annotation | Training/validation vs complexity; arrow to rising validation | `evidence/*/overfitting.png` | **FIXED** |
| F02 | Both | Minimum marker on rising slope | Ring on valley at (0.72, 0.58) | `evidence/*/gradient_descent.png` | **FIXED** |
| F03 | Both | Monitoring→Prediction; Retrain disconnected | Correct feedback loop | `evidence/*/deployment.png` | **FIXED** |
| F04 | Both | Prediction marker detached | Marker on fit line + leader | `evidence/*/linear_regression.png` | **FIXED** |
| F05 | Arabic | Missing arrow glyph / tofu | Supported text + dual-script fallback + all phase strings mixed | `evidence/ar-EG/leakage.png`, `classification.png`, `neural_network.png` | **FIXED** |
| F06 | Arabic | Preprocessing narration/visual mismatch | Arabic outlier/small-data/provenance scene | `evidence/ar-EG/data_preprocessing.png` | **FIXED** |
| F07 | English | Price-band narration over boundary | Price axis/bands and regression→classification | `evidence/en/classification.png` | **FIXED** |
| F08 | Both | Label-error sentence not visualised | A? cell and chips; aligned takeaway | `evidence/*/data_collection.png` | **FIXED** |
| F09 | Both | Leakage examples not visualised | Three example cards | `evidence/*/leakage.png` | **FIXED** |
| F10 | Both | MAE not visualised | Formula + worked example | `evidence/*/linear_regression.png` | **FIXED** |
| F11 | Both | Blank right panel 0.6–1.1 s | Instant boundary structure | `evidence/*/boundaries.png`, §13 | **FIXED** |
| F12 | Arabic | Slow calibration opener | No change; cadence is source TTS | audio 214.7–221.3 s | **REQUIRES_HUMAN_REVIEW** |
| F13 | English | Clustering ~2 dB low | +2 dB limited clustering; −21.1 LUFS encoded | `audio/english_mastering_report.json` | **FIXED** |
| F14 | English | DC/asymmetry | DC removed; asymmetry improved | `audio/english_mastering_report.json` | **IMPROVED** |
| F15 | Both | 960×540/15 fps | Native 1920×1080/30 | final probes | **FIXED** |
| F16 | Both | No captions | SRT/VTT + soft-sub variants | `subtitles/` | **FIXED** |

## 15. Remaining limitations

- No ASR or forced alignment was available; captions and transcript use the
  approved manifest timing.
- No perceptual listening test was performed. F12 and the residual English
  asymmetry (F14) are human-review items. F13's level is objectively matched but
  its timbre after limiting should be spot-checked.
- Visual review covered all concepts/transitions plus key frames; it is not a
  formal human comprehension study.
- 1080p30 H.264/AAC is broadly compatible, but not every player was tested.
- `mov_text` subtitle rendering varies by player; sidecar SRT/VTT are the
  primary accessible deliverables.

## 16. Human review required

1. **F12:** Listen to Arabic 214.7–221.3 s. Decide whether
   `الـ Calibration سؤال مختلف عن الـ Ranking` sounds intentionally measured or
   drawn out. No speech was altered.
2. **F14/F13:** Listen to English 252.1–275.2 s and the full track for limiter
   artifacts or residual asymmetry. Objective levels are fixed; perceptual
   timbre is not machine-verifiable here.

## 17. Final deliverables

- English clean: `artifacts/production_final_v4/english/final.mp4`
- Arabic clean: `artifacts/production_final_v4/arabic/final.mp4`
- English with captions: `artifacts/production_final_v4/english/final_with_captions.mp4`
- Arabic with captions: `artifacts/production_final_v4/arabic/final_with_captions.mp4`
- English subtitles: `artifacts/production_final_v4/subtitles/english.srt`,
  `english.vtt`
- Arabic subtitles: `artifacts/production_final_v4/subtitles/arabic.srt`,
  `arabic.vtt`
- Caption manifest: `artifacts/production_final_v4/subtitles/captions_manifest.json`
- English audio master: `artifacts/production_final_v4/english/final_narration.wav`
- Arabic audio master: `artifacts/production_final_v4/arabic/final_narration.wav`
- Mastering reports: `artifacts/production_final_v4/audio/`
- Audit: `artifacts/production_final_v4/audit/`
- Rendered evidence: `artifacts/production_final_v4/evidence/`
- Render source tree: `artifacts/production_final_v4/_render_final/`
- This report: `artifacts/production_final_v4/PRODUCTION_FINAL_REPORT.md`

## 18. Anything unresolved

F12 is intentionally unresolved without listening. F14 is improved, not claimed
perceptually perfect. No other finding is blocked.

No commit, push, branch switch, reset, clean, stash, or rebase was performed.
