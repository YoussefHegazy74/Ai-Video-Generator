# Phase 7 — Bilingual Production V6 Rendering

**Date:** 2026-11-27  
**Repository:** `/mnt/data/AI-Video-Generation`  
**Branch:** `integration/full-team-integration`  
**HEAD:** `b99c4812ff0145d60cefba0456914246194715d7`  
**Status:** **BLOCKED AT THE PRE-RENDER GATE — NO VIDEO RENDERED**

**Gate evidence:** `artifacts/production_final_v6/audit/PHASE_7_PRERENDER_GATE.json` (SHA-256 `6d7162c7aa80982f71a296934484f282075281b7b6872d1aea22fd8a9824d5dd`)  
**Phase 6 basis:** `artifacts/production_final_v6/PHASE_6_INTEGRATION_REPORT.md`  
**Output root:** `artifacts/production_final_v6/`  
**Final acceptance:** **not granted**; the overall V6 goal remains open.

---

## 1. Executive summary

The pre-render gate did **not** pass. Two independent conditions block final rendering:

1. **Required spoken content is still missing.** The current English and Arabic masters are guided-overview cuts. They do not contain the core definition/bridge sentences identified in Phases 3–6. The current 89/95-sentence scripts are internally coherent, but they are not the definition-complete lessons those phases specify.
2. **The Arabic missing lines require the approved Gemini TTS voice.** No local Arabic voice matches `ar-eg-training-8`; substituting Piper or another local voice would change the speaker and violate the voice-preservation constraint. Generating those lines requires the approved Gemini TTS path, which is not authorized as a no-cost workflow in this task.

The English missing lines could be produced locally with the preserved Kokoro `af_heart` model, but that does not unblock the bilingual package. Rendering only English while Arabic remains incomplete would not produce the requested bilingual V6 package.

Two required visual changes from Phases 3–6 also remain open: the English linear-regression panel is still chart-first, and the shared renderer still uses a whole-frame fade without the carry ghost/skeleton. Those are source/render-contract work, not final-render acceptance items.

**No TTS, paid API call, model download, voice change, narration regeneration, or video render was performed.**

---

## 2. Pre-render gate results

| Gate | Result | Evidence |
|---|---|---|
| Required Phases 1–6 changes implemented | **FAIL** | English linear table still chart-first; whole-frame fade/carry/skeleton still open; English level/runtime decision open; run-join and Arabic section-jump conditions open. |
| No unresolved sentence-cutting defect | **PASS** | Phase 6 audio recheck: duplicate opening tail removed; 17 Arabic acoustic run joins at 0.52–0.86 s; 0 cut warnings; English master unchanged from the accepted 89-sentence cut. |
| Coherent concept progression in both languages | **CONDITIONAL PASS** | `phase6/reviews/lesson-flow.md`: macro spine, section order, 16 beats, callbacks, and closing are coherent. The cuts remain guided overviews, not definition-complete lessons. |
| No required spoken content missing | **FAIL** | Nine listed lines are absent from the plans and masters; eight are core definition/bridge lines. |
| Existing approved narration sufficient for the intended final scripts | **FAIL** | The current masters match the current guided-overview scripts, but not the definition-complete lesson described by Phases 3–6. |
| Approved audio files and voice configurations preserved | **PASS** | English `Kokoro af_heart`; Arabic `Gemini TTS ar-eg-training-8`; master hashes match the Phase 6 accepted snapshot. |
| No final render already present | **PASS** | No `.mp4` under `phase4/`, `phase5/`, `phase6/`, or planned `english/`/`arabic/` output directories. |

**Gate verdict: BLOCKED. Do not render.**

---

## 3. Missing spoken content

These are the exact lines still absent from the current plans/masters. The IDs and wording come from the Phase 4/5 new-audio tables.

### 3.1 English — Kokoro `af_heart`

| ID | Priority | Required spoken sentence | Required action |
|---|---|---|---|
| EN-N2 | **P0 for definition-complete lesson** | “Clustering works without labels. When we have labels and a boundary too complex for a line, the neural network is one flexible model family to try.” | Synthesize with the preserved local Kokoro `af_heart` model, insert at the clustering→neural boundary, re-run ASR/continuity QA. |
| EN-N3 | **P0 for definition-complete lesson** | “The model flags an email when its score passes a cutoff, and changing that cutoff trades precision for recall.” | Synthesize with local Kokoro `af_heart`, insert at the threshold/precision block, re-run ASR/continuity QA. |
| EN-N6 | P1 / visual fallback exists | “Generalization is working on data it has never seen; deployment adds a harder test, because the world changes.” | Either synthesize and add the closing return, or explicitly accept the visual generalization recap as the close. |

The current English master contains existing-source fallbacks for these ideas: a `Cutoff = decision threshold` visual chip, a Customers→Model case switch, and a closing visual recap. Those fallbacks are acceptable only if the project explicitly chooses a guided overview instead of the definition-complete lesson.

### 3.2 Arabic — Gemini TTS `ar-eg-training-8`

| ID | Priority | Required spoken sentence | Required action |
|---|---|---|---|
| AR-N3 | **P0 for definition-complete lesson** | «الـ Clustering بيشتغل من غير Labels. لكن لما يكون عندنا Labels وBoundary معقد، فيه أكتر من Model مرن؛ واحد منهم الـ Neural Network.» | Synthesize with approved Gemini TTS `ar-eg-training-8`; no local matching Arabic voice exists. |
| AR-N4 | **P0 for definition-complete lesson** | «الـ Precision بتجاوب على سؤال: من كل الإيميلات اللي قلنا عليها Spam، كام واحد كان Spam فعلاً؟» | Synthesize with approved Gemini TTS `ar-eg-training-8`. |
| AR-N5 | **P0 for definition-complete lesson** | «الـ Recall بتجاوب على سؤال: من كل الإيميلات اللي كانت Spam فعلاً، كام واحد لقيناه؟» | Synthesize with approved Gemini TTS `ar-eg-training-8`. |
| AR-N5b | **P0 for definition-complete lesson** | «الـ Model بيحكم إن الإيميل Spam لما الـ Score يعدي حد معين، وتغيير الحد ده بيغيّر الـ Precision والـ Recall.» | Synthesize with approved Gemini TTS `ar-eg-training-8`. |
| AR-N6 | **P0 for definition-complete lesson** | «الـ Precision والـ Recall بيحكموا على القرارات عند حد معين. والـ Ranking معناه ترتيب الأمثلة حسب الـ Score. لكن الـ Calibration بتسأل سؤال تاني: لما الـ Model يقول 0.9، هل هو صح في 90% من الحالات؟» | Synthesize with approved Gemini TTS `ar-eg-training-8`. |
| AR-N7 | **P0 for definition-complete lesson** | «حتى لو الـ Model اتقيّم، لسه Model في Notebook. النشر هو اللي بيحطه قدام مستخدمين حقيقيين، بتأخير وترافيك وخصوصية وتغيّر.» | Synthesize with approved Gemini TTS `ar-eg-training-8`. |

The Arabic cut currently uses visual question chips, a `Cutoff = حد القرار` chip, a ranking gloss, and a section/service card. Those are useful fallbacks for a guided overview, but they are not spoken definitions.

---

## 4. Why the no-cost localized workflow does not unblock Arabic

- English: `kokoro_onnx`, `models/kokoro/kokoro-v1.0.onnx`, and `models/kokoro/voices-v1.0.bin` are present. The three English lines are technically producible locally with `af_heart` if a new approved-audio pass is authorized.
- Arabic: `ar-eg-training-8` is a Gemini TTS voice. No local Arabic voice matching it is installed. The available Piper models are English voices; substituting one would be an audible voice/speaker change.
- The task explicitly forbids paid API calls, voice/provider changes, and model downloads. Generating the Arabic lines therefore requires a separate authorization decision: either approve the approved-voice Gemini TTS call, or explicitly accept the visual fallbacks and stop calling the lesson definition-complete.

**No audio was generated in this phase.**

---

## 5. Other unresolved render conditions

These do not replace the spoken-content blocker; they would still need closure before final acceptance.

| Condition | Status | Evidence |
|---|---|---|
| English linear-regression table | **Open** | Panel is still chart-first; table → split → line → MAE re-author required. |
| Arabic linear-regression table | **Open (P1)** | Arabic panel is also chart-first; table state leads its sentence. |
| Whole-frame fade/carry/skeleton | **Open** | Shared renderer still blends the whole frame; rail/case/headline should persist. |
| English level | **Open** | −22.18 dBFS vs −20.0 ±0.5 dBFS target. |
| English runtime | **Open/policy** | 495.675 s (8:15.7) vs earlier 8:00 cap. |
| English run/beat join hierarchy | **Open (P1)** | Run median 1.025 s is longer than beat median 0.725 s. |
| Arabic overfitting→leakage jump | **Open (P1 audio-only)** | 0.340 s section jump; 1.4 s visual card is the mitigation. |
| Arabic classification s1 / geometry lead | **Open (P1)** | Definition is chipped; s1 panel is still blank and boundary/shape geometry leads its sentence. |
| English classification price/task leakage | **Open (P1)** | Price-band geometry still sits beside the spam boundary sentence. |
| English closing panel recap | **Open (P1)** | First closing chip states the larger-model thesis, but the panel still reads as a workflow recap. |
| Frame acceptance | **Not done** | No render exists; pixel-level bidi/clipping and frame inspection remain. |

---

## 6. Existing artifacts and technical metadata

No final video files were created. The following source/audio artifacts are the current approved inputs.

### 6.1 Audio masters

| Language | Path | Duration | Format | Voice | SHA-256 |
|---|---|---:|---|---|---|
| English | `artifacts/production_final_v6/phase5/english/english_phase5_master.wav` | 495.675 s | 24 kHz mono, 16-bit PCM; peak −1.50 dBFS; RMS −22.18 dBFS | Kokoro `af_heart` | `af52614bae2be0dc2e8f85d94663af99cd0dc7e8b94046588a80d63ebdf9c84f` |
| Arabic | `artifacts/production_final_v6/phase4/arabic/arabic_phase4_master.wav` | 445.235 s | 24 kHz mono, 16-bit PCM; peak −1.50 dBFS; RMS −20.00 dBFS | Gemini TTS `ar-eg-training-8` | `68be31afefe0899c63d815616735cf560e0dfe8b4847cffc9001ff9d5f16263a` |

Audio evidence:

- English: 89 sentences, 16 beats, 40 runs, 89/89 ASR-strong, 0 cut warnings, longest exact-zero 0.229 s.
- Arabic: 95 sentences, 16 beats, 33 runs, 92/95 ASR-strong at the bundle threshold, 0 cut warnings, longest exact-zero 0.0018 s.
- Arabic acoustic run joins: 17, 0.52–0.86 s, median 0.74 s; no join below 0.15 s.
- The prior 0.38 s duplicated opening tail is gone; the dataset pre-roll is room tone.
- ASR coverage is content-level and was not re-run after the boundary-only Arabic recut; sentence text/order did not change.

### 6.2 Captions

| Language | SRT | VTT | Cues | Last end | Tail |
|---|---|---|---:|---:|---:|
| English | `artifacts/production_final_v6/phase6/captions/english.srt` | `artifacts/production_final_v6/phase6/captions/english.vtt` | 121 | 495.375 s | 0.3 s |
| Arabic | `artifacts/production_final_v6/phase6/captions/arabic.srt` | `artifacts/production_final_v6/phase6/captions/arabic.vtt` | 130 | 444.835 s | 0.4 s |

Caption manifest: `artifacts/production_final_v6/phase6/captions/captions_manifest.json`  
Status: **PASS** — absolute master times, ≤2 lines, no overlap, no cue past the master.

### 6.3 Integration bundle

- `artifacts/production_final_v6/phase6/bundle/bilingual_bundle.json`
- SHA-256: `9312271e3af18f9b8a14e09f09ca6052bc51e0f6ed2471e113aab9920e396be5`
- Readiness: `conditional_pass`
- Validation errors: none
- Documented blockers: 9

### 6.4 Preserved V5 reference

- `artifacts/production_final_v5/PRODUCTION_FINAL_REPORT.md`
- SHA-256: `28073414193f47a0bd6dfce898ace0be3f7f93cf2ac3b0d6b8b7ff13469397eb`

No V5 file was modified.

---

## 7. Render outputs

**None created.** The planned paths remain absent:

| Planned output | Status |
|---|---|
| `artifacts/production_final_v6/english/english_clean_master.mp4` | Not created |
| `artifacts/production_final_v6/english/english_captioned_master.mp4` | Not created |
| `artifacts/production_final_v6/arabic/arabic_clean_master.mp4` | Not created |
| `artifacts/production_final_v6/arabic/arabic_captioned_master.mp4` | Not created |
| `artifacts/production_final_v6/subtitles/english.srt` | Source exists under `phase6/captions/`; final copy not created |
| `artifacts/production_final_v6/subtitles/english.vtt` | Source exists under `phase6/captions/`; final copy not created |
| `artifacts/production_final_v6/subtitles/arabic.srt` | Source exists under `phase6/captions/`; final copy not created |
| `artifacts/production_final_v6/subtitles/arabic.vtt` | Source exists under `phase6/captions/`; final copy not created |
| `artifacts/production_final_v6/inspection/*` | Not created |

Because no MP4 exists, the following required post-render checks were **not run** and remain mandatory after unblocking:

- FFprobe stream/container inspection.
- Full MP4 decode.
- A/V duration alignment.
- Packet-gap analysis.
- Sentence-representation check against the rendered audio.
- Duplicate/missing-segment check on the final mux.
- Caption stream ↔ SRT/VTT consistency.
- Resolution/frame-rate/codec verification against 1920×1080, 30 fps, H.264/AAC.
- Representative frames from the actual rendered videos.

---

## 8. Tests and validation

- Phase 6 integration tests: **19 passed**.
- Full unit suite: **1032 passed**, 2 unrelated pypdf deprecation warnings.
- Visual QA gates: professional, pacing, diversity, semantic all pass for both languages.
- Renderer text audit: event-end, sentence-midpoint, and per-action checks pass for both languages.
- Captions: `PASS` for both languages.
- No TTS, paid API, model download, voice/provider change, narration regeneration, or video render.

The test suite verifies the current guided-overview cuts. It cannot certify the missing spoken definitions.

---

## 9. Required next action

1. **Decide the product definition.**
   - **Definition-complete lesson:** record the eight core missing lines (EN-N2, EN-N3; AR-N3, AR-N4, AR-N5, AR-N5b, AR-N6, AR-N7) with the approved voices. English can use local Kokoro `af_heart`; Arabic requires the approved Gemini TTS `ar-eg-training-8` path. EN-N6 is a P1 closing decision.
   - **Guided overview:** explicitly accept the current visual fallbacks and stop describing the lesson as definition-complete.
2. **Rebuild the affected masters** and all downstream manifests, visual plans, captions, and bundle. Re-run ASR, continuity, visual, and caption gates.
3. **Close the required visual blockers:** English linear table, whole-frame fade/carry/skeleton, and the remaining P1 staging issues.
4. **Repeat the Phase 7 pre-render gate.**
5. Only then render both languages at 1920×1080, 30 fps, H.264/AAC, with the approved voices, and run the full post-render audit.

**Do not render the final V6 package yet. Do not mark the overall project goal complete.** The current package is a validated guided-overview source cut, not the requested definition-complete bilingual final render.
