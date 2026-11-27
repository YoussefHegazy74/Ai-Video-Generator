# NEXT STEPS FOR THE TEAM — V6 Bilingual Lesson Completion

**Primary source of truth:** `artifacts/production_final_v6/FINAL_PRODUCTION_ACCEPTANCE_REPORT.md`  
**Pre-render blocker:** `artifacts/production_final_v6/PHASE_7_RENDER_REPORT.md`  
**Current V6 decision:** **FAIL — no final videos delivered**  
**Overall `/goal`:** **OPEN**

This is the ordered continuation plan. The original intended product is a **complete educational lesson**, not a silent downgrade to a guided overview. If the team chooses a guided overview, that decision must be explicit, written, and reflected in the product name and acceptance report.

---

## 0. Start here

1. Read:
   - `TEAM_HANDOFF.md`
   - `artifacts/production_final_v6/FINAL_PRODUCTION_ACCEPTANCE_REPORT.md`
   - `artifacts/production_final_v6/PHASE_7_RENDER_REPORT.md`
   - `artifacts/production_final_v6/PHASE_6_INTEGRATION_REPORT.md`
   - `artifacts/production_final_v5/PRODUCTION_FINAL_REPORT.md`
2. Run repository checks before changing anything:

```bash
cd /mnt/data/AI-Video-Generation
git status --short
git rev-parse --abbrev-ref HEAD
git rev-parse HEAD
git remote -v
```

3. Do not reset, clean, stash, rebase, switch branches, force-push, or delete artifacts. The worktree contains the implementation history.
4. Confirm the actual V6 delivery state:

```bash
find artifacts/production_final_v6 -type f -name '*.mp4'
```

Expected current result: **no files**. V5 MP4s exist but are not V6 deliverables.

---

## 1. Decide the product contract

Choose one, in writing:

### A. Definition-complete lesson (recommended default)

The lesson must include the missing spoken definitions and bridges. This requires new approved-voice audio and a full re-render/acceptance cycle.

### B. Explicit guided overview

The team may consciously accept visual glosses instead of spoken definitions. This is a product downgrade, not a silent fix. It must be recorded in the handover/report and must not be described as definition-complete. It still requires a render and frame/listening acceptance.

Do not continue under “definition-complete” language while leaving the missing lines visual-only.

---

## 2. Close the missing spoken content

Exact lines are quoted in `PHASE_7_RENDER_REPORT.md` §3. The current plans/masters do not contain them.

### English — Kokoro `af_heart` (local)

| ID | Priority | Required sentence |
|---|---|---|
| EN-N2 | P0 | “Clustering works without labels. When we have labels and a boundary too complex for a line, the neural network is one flexible model family to try.” |
| EN-N3 | P0 | “The model flags an email when its score passes a cutoff, and changing that cutoff trades precision for recall.” |
| EN-N6 | P1 | “Generalization is working on data it has never seen; deployment adds a harder test, because the world changes.” |

Action:

- Verify the local Kokoro runtime and `models/kokoro/` assets.
- Synthesize only these approved lines with `af_heart`; do not regenerate the full lesson.
- Insert them at the clustering→neural, threshold, and closing boundaries.
- Re-run ASR, edge, join, and sentence-continuity checks.

### Arabic — Gemini TTS `ar-eg-training-8` (hosted)

| ID | Priority | Required sentence |
|---|---|---|
| AR-N3 | P0 | «الـ Clustering بيشتغل من غير Labels. لكن لما يكون عندنا Labels وBoundary معقد، فيه أكتر من Model مرن؛ واحد منهم الـ Neural Network.» |
| AR-N4 | P0 | «الـ Precision بتجاوب على سؤال: من كل الإيميلات اللي قلنا عليها Spam، كام واحد كان Spam فعلاً؟» |
| AR-N5 | P0 | «الـ Recall بتجاوب على سؤال: من كل الإيميلات اللي كانت Spam فعلاً، كام واحد لقيناه؟» |
| AR-N5b | P0 | «الـ Model بيحكم إن الإيميل Spam لما الـ Score يعدي حد معين، وتغيير الحد ده بيغيّر الـ Precision والـ Recall.» |
| AR-N6 | P0 | «الـ Precision والـ Recall بيحكموا على القرارات عند حد معين. والـ Ranking معناه ترتيب الأمثلة حسب الـ Score. لكن الـ Calibration بتسأل سؤال تاني: لما الـ Model يقول 0.9، هل هو صح في 90% من الحالات؟» |
| AR-N7 | P0 | «حتى لو الـ Model اتقيّم، لسه Model في Notebook. النشر هو اللي بيحطه قدام مستخدمين حقيقيين، بتأخير وترافيك وخصوصية وتغيّر.» |

Action:

- Obtain explicit authorization for the approved Gemini TTS voice and any paid usage.
- Do not substitute Piper, Edge, or another Arabic speaker; that changes the voice.
- Synthesize only the six lines, then rebuild the Arabic master.
- Re-check naturalness, code-switch, and shadda/pronunciation with a native/fluent listener.

If Arabic synthesis is not authorized, **stop** and retain the blocked status. Do not fake a workaround.

---

## 3. Rebuild the audio masters and downstream artifacts

Use the existing builders, not ad-hoc editing:

- `scripts/build_english_phase5_audio.py`
- `scripts/build_arabic_phase4_audio.py`
- `scripts/build_english_phase5_visual.py`
- `scripts/build_arabic_phase4_visual.py`
- `scripts/build_phase6_bilingual_bundle.py`
- `scripts/build_phase6_captions.py`

After any sentence insertion:

1. Rebuild the affected language master.
2. Rebuild/refresh the manifest, scene spec, visual timeline, captions, and bundle.
3. Re-run ASR coverage and the audio continuity checks.
4. Verify no duplicate, overlap, truncation, or missing sentence.
5. Re-run the Phase 6 tests and the full suite.

Do not edit only the MP4 mux; fix the source and rebuild.

---

## 4. Close the visual source blockers

These are source-level work, not “render-phase” unknowns:

1. **English linear-regression panel:** table → row/features/label → split → line → MAE, not a chart-first panel.
2. **Arabic linear-regression panel:** add/align the spoken table/row/feature/label object; remove the old object lead.
3. **Whole-frame fade/carry/skeleton:** keep the rail/case/headline persistent and use a panel-only transition with a carry ghost/skeleton; do not blend the entire frame.
4. **English classification price/task leakage:** the boundary sentence must not sit over incompatible price-band/task cards.
5. **Arabic classification s1:** fill the panel-blank first sentence; verify boundary/shape timing.
6. **Arabic precision/deployment old objects:** retime or remove old cards that lead their sentences.
7. **English closing panel:** replace the workflow-recap panel with the larger-model/generalization thesis; keep the spoken callback chip.
8. **Caption typesetting:** inspect Arabic RTL/bidi and mixed-script line breaks in actual frames; the source text is not enough.

Acceptance for this section: source-level QA gates pass, and the visual intent is ready for actual-frame inspection.

---

## 5. Resolve delivery/audio conditions

Record decisions, not just measurements:

- English RMS −22.18 dBFS vs −20.0 ±0.5 target.
- English runtime 495.675 s vs earlier 8:00 cap.
- English run-join median 1.025 s > beat-join median 0.725 s.
- Arabic overfitting→leakage 0.340 s section jump.
- Arabic ASR coverage threshold/provenance (92/95 at ≥0.45 vs English 89/89 at ≥0.90; stale ASR after the boundary recut).
- Captions 121 English / 130 Arabic cues; confirm final text after any new lines.

Either fix or explicitly accept each with a named owner and rationale. Do not hide them in a pass/fail aggregate.

---

## 6. Render the final package

Render both languages only after steps 1–5 pass.

Required outputs:

```text
artifacts/production_final_v6/
  english/
    english_clean_master.mp4
    english_captioned_master.mp4
  arabic/
    arabic_clean_master.mp4
    arabic_captioned_master.mp4
  subtitles/
    english.srt
    english.vtt
    arabic.srt
    arabic.vtt
  audio/
    final narration masters
  audit/
    render manifest, technical audit, hashes
  inspection/
    representative frames and subtitle/caption checks
```

Technical requirements:

- 1920×1080.
- 30 fps.
- H.264 video.
- AAC audio.
- Approved voices: English `af_heart`; Arabic `ar-eg-training-8`.
- Clean and captioned variants for each language.
- No voice/provider/model changes.
- No full narration regeneration.
- No paid calls or model downloads without explicit authorization.

Use the project’s validated assembly/render path. Do not invent new settings to make rendering faster or cheaper.

---

## 7. Run the post-render acceptance audit

The final MP4s are the source of truth. Required checks:

### Technical

- FFprobe container/stream metadata.
- Full decode of every MP4.
- Resolution, frame rate, codecs, pixel format, audio sample rate/channels.
- A/V duration alignment.
- Packet-gap analysis against project thresholds.
- No black/blank/corrupt frames.
- Caption stream ↔ SRT/VTT consistency.
- File hashes and render manifest.

### Narration

- Every intended sentence present.
- No sentence cut at scene boundaries.
- No duplicated/missing phrases.
- No unnatural silence or abrupt rhythm change.
- No clipped/overlapping audio.
- Actual listening, including Arabic naturalness/pronunciation; label **UNVERIFIED** if no listener.

### Visual

- Watch both videos end to end.
- Every visual supports the narration.
- No unspoken educational steps.
- No clipped/overlapping text; Arabic RTL/mixed script correct.
- Transitions smooth and consistent.
- Representative frames decoded from the actual MP4s.

### Educational

- Introduction establishes the lesson.
- Each concept follows logically.
- Examples are connected.
- Closing ties the concepts together.
- The lesson is coherent as one instructor-led explanation.

### Independent acceptance

- Fresh reviewers for audio, visual, lesson, and general acceptance.
- Do not accept “tests pass” as video evidence.
- Do not mark `/goal` complete unless every required delivery criterion is verified.

---

## 8. Publish/report

After acceptance:

- Write/refresh the final production acceptance report.
- Publish only reviewed source/docs/reports; never commit `.env`, models, caches, huge media, or credentials.
- Preserve V5 files and all existing verified evidence.
- Include final MP4 hashes and paths.
- Record any remaining perceptual limitations.

If blocked again, update `PHASE_7_RENDER_REPORT.md`/the acceptance report rather than claiming success.
