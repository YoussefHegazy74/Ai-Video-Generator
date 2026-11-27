# Autonomous Completion — Final Engineering Report

**Date:** 2026-11-21
**Branch:** `integration/full-team-integration`
**Starting/ending HEAD:** `b99c481`
**Git operations:** no commit, push, reset, clean, rebase, or branch switch.

## 1. Starting state and reconciliation

The repository already contained successful 5/10-minute bilingual benchmarks,
renderer 6, the mixed-script glossary, the segmented Salma+Aria experiment, and
a human evaluation page. The active mission was continued rather than restarted.

Initial checkpoint:
`artifacts/mission_completion/checkpoint_initial.md`.

## 2. Root causes

| Area | Root cause |
|---|---|
| Egyptian naturalness | Script prompt allowed MSA/calque phrasing and repeated connectors; compaction truncated sentences with ellipses. |
| Egyptian vowels | Canonical written Arabic was sent directly to TTS without speech-only vowel forms. |
| English pronunciation | Arabic voices received canonical English strings; Arabic voices approximate them. |
| Single voice | Salma+Aria segmented synthesis changed speaker identity inside a sentence. |
| Prosody | Direct MP3 chunk concatenation preserved 1.0–1.6 s edge silence. |
| Azure SSML | Salma/Shakir are non-multilingual and do not support `<lang>` spans; credentials are absent. |

## 3. Implementation changes

- Script prompt `1.4.15` with conversational Egyptian rules and concrete
  prohibited MSA/calque constructions.
- Naturalness validator additions: repeated خلينا/بص/طيب openings, extended MSA
  markers, long sentences, excessive English.
- `integrations/egyptian_speech.py` (`egyptian_speech_v1`): speech-only vowel
  forms, including mandatory `خلينا نفهم` → `خَلّينا نِفهم`.
- Versioned technical glossary now has `arabic_phonetic` and IPA metadata for
  the required ML/math terms.
- `SingleVoicePronunciationNarrator`: one voice, speech-only transformation,
  no segment/voice switching.
- Historical default at that time: `pronunciation_strategy=single`; superseded by
  the safe `lexicon` default in the pronunciation continuation below.
  `phonetic` is opt-in; `phoneme` is
  reserved for Azure and rejected for Edge.
- Azure same-voice SSML supports `<sub alias>` and `<phoneme alphabet="ipa">`
  with one `<voice>`.
- Compaction removes only complete trailing sentences; never cuts mid-sentence.
- Evaluation page generalized for custom scripts/dimensions/difficult phrases.
- New natural same-voice benchmark and local review page.

## 4. Natural Egyptian audio samples

Directory: `artifacts/audio_quality/natural-egyptian-single-voice-v1/`

| Candidate | Strategy | Duration | Silence | Max pause | RMS | Peak |
|---|---|---:|---:|---:|---:|---:|
| Edge Salma canonical | same voice | 102.74 s | 25.5% | 1.16 s | −22.24 dB | −4.15 dB |
| Edge Shakir canonical | same voice | 87.26 s | 25.0% | 1.10 s | −20.57 dB | −4.11 dB |
| Edge Salma phonetic | speech-only | 105.44 s | 25.6% | 1.12 s | −22.25 dB | −3.99 dB |
| Edge Shakir phonetic | speech-only | 88.32 s | 24.3% | 1.10 s | −20.53 dB | −4.38 dB |
| Edge Ava multilingual | one voice | 83.76 s | 22.9% | 0.62 s | −22.19 dB | −1.88 dB |
| Edge Emma multilingual | one voice | 90.68 s | 18.7% | 0.58 s | −18.98 dB | −4.06 dB |
| Azure Salma phoneme | same voice | — | — | — | — | — |
| Azure Shakir phoneme | same voice | — | — | — | — | — |
| Azure Salma alias | same voice | — | — | — | — | — |

Azure is BLOCKED on `AZURE_SPEECH_KEY` / `AZURE_SPEECH_REGION`.

All generated WAVs decode cleanly. Every candidate has a dedicated difficult
phrase sample with `خلينا نفهم`.

## 5. Human evaluation

Page: `artifacts/audio_quality/natural-egyptian-single-voice-v1/index.html`
Screenshot: `.../evaluation-page.png`

Browser smoke test: 12 playable audio elements, 9 forms, 3 blocked Azure cards,
zero console errors, no automatic winner.

**Human listening: PENDING. No voice is approved.**

## 6. English pronunciation results

Technically:

- Same-voice Edge phonetic candidates generated.
- Same-voice Azure phoneme/alias SSML implemented and unit-tested.
- Single-voice multilingual Ava/Emma samples generated.

But actual English pronunciation quality is **PENDING human listening**. No
claim is made from code or duration metrics.

## 7. Single-voice continuity

Default is now one voice. Segmented Salma+Aria is historical and excluded from
the new benchmark. The same-voice wrapper is unit-tested to call the base
narrator once and transform only provider input.

## 8. 30-minute benchmarks

Both fresh 30-minute runs **PASS** duration and full decode:

| Language | Job | Actual | Delta | Chapters / scenes | Decode | Status |
|---|---|---|---:|---|---|---|
| English | `longform-en-30min-v5-20261121` | 1804.273 s | +4.273 s | 30 / 89 | clean | **PASS** |
| Arabic | `longform-ar-30min-v2-20261121` | 1803.271 s | +3.271 s | 30 / 90 | clean | **PASS** |

Both use `foundations_math_30min_full.pdf`, 30-page source and 1800 s target.
Quality reports are `warning` because 33 English and 22 Arabic provenance
records need human review; duration/decode/audio checks pass.

Audio analysis: Arabic 25.7% silence / 1.24 s max pause / −19.32 dBFS RMS;
English 23.4% / 0.78 s / −18.17 dBFS. Both have video/audio stream duration
differences under 0.08 s and zero FFmpeg decode errors.

MP4 paths and SHA-256 are in `docs/bilingual_validation_report.md`:

- English: `artifacts/jobs/longform-en-30min-v5-20261121/final/final.mp4`
  (40,451,663 bytes, SHA-256 `abb35611…b760f5`).
- Arabic: `artifacts/jobs/longform-ar-30min-v2-20261121/final/final.mp4`
  (37,938,510 bytes, SHA-256 `c36ceb5c…c90352`).

## 9. 5/10-minute refreshed benchmarks

Existing valid results remain:

| Language | 5 min | 10 min |
|---|---|---|
| English | 291.413 s, pass | 599.604 s, pass |
| Arabic | 291.812 s, pass | 595.785 s, pass |

## 10. Whiteboard and visual quality

Renderer 6 fresh frames and contact sheet:

- `artifacts/provider_validation/contact_sheet_20261121/contact_sheet.png`
- `artifacts/provider_validation/mixed_script_v5_20261120/frames/`
- `artifacts/provider_validation/mixed_script_v7_20261120/frames/`

Arabic RTL, English LTR terms, equations, digits, and `3/4` labels are visible
without tofu. Human visual review PENDING.

## 11. Tests

- `719 passed` before the 30-minute runs.
- compileall: pass.
- JS syntax (`app.js`, `i18n.js`, evaluation `eval.js`): pass.
- `git diff --check`: pass.
- All natural-benchmark WAVs: decode clean.
- Final suite rerun after 30-minute runs is required.

## 12. Licensing and cost

- Edge: no documented commercial grant; experimental only.
- Azure: licensed commercial path, $15/1M neural characters, 0.5M free/month.
- Azure credentials absent; real Azure audio BLOCKED.
- No paid resources created.

## 13. Remaining blockers

- Human listening review.
- Azure credentials for same-voice phoneme/alias.
- Human review of 30-minute provenance records (33 English, 22 Arabic).
- Human visual/pedagogical review of the 30-minute content.

## 14. Reproduction commands

Natural audio benchmark:

```bash
PYTHONPATH=src .venv/bin/python scripts/run_natural_egyptian_benchmark.py
```

Human review page:

```bash
cd artifacts/audio_quality/natural-egyptian-single-voice-v1
python -m http.server 8765
```

30-minute English:

```bash
PYTHONPATH=src AIVG_LLM_PROVIDER=opencode_go \
.venv/bin/python scripts/run_long_form_video.py \
  --pdf benchmarks/long_form/v1/source/foundations_math_30min_full.pdf \
  --duration 1800 --language en \
  --job-id longform-en-30min-v5-20261121 \
  --output-dir artifacts/long_form/longform-en-30min-v5-20261121 \
  --width 640 --height 360 --fps 12 --plain-logs
```

30-minute Arabic:

```bash
PYTHONPATH=src AIVG_LLM_PROVIDER=opencode_go \
.venv/bin/python scripts/run_long_form_video.py \
  --pdf benchmarks/long_form/v1/source/foundations_math_30min_full.pdf \
  --duration 1800 --language ar-EG \
  --job-id longform-ar-30min-v2-20261121 \
  --output-dir artifacts/long_form/longform-ar-30min-v2-20261121 \
  --width 640 --height 360 --fps 12 --plain-logs
```

Audio benchmark and page:

```bash
PYTHONPATH=src .venv/bin/python scripts/run_natural_egyptian_benchmark.py
cd artifacts/audio_quality/natural-egyptian-single-voice-v1
python -m http.server 8765
```

## 15. Production readiness decision

**Not production-approved for narration quality**, despite the technical
milestones. Bilingual 5/10/30-minute videos now pass duration and decode, and
speaker switching is removed from the default path. However, human listening
has not accepted the Egyptian naturalness or English technical pronunciation,
and Azure same-voice SSML remains BLOCKED. Do not claim the voice problem is
solved until the evaluation page is completed by a human reviewer.

---

# Continuation — Natural Narration Redesign + Video Visual Polish (2026-11-21)

This section records the two parallel missions started after the 30-minute
parity milestone. It does not replace the earlier results above.

## C1. Starting state

- Branch: `integration/full-team-integration`
- HEAD: `b99c481` (unchanged; no commits, pushes, resets, cleans, rebases, or
  branch switches)
- 99 changed/untracked paths at mission start; 119 at final integration
- Existing 5/10/30-minute bilingual videos and all historical artifacts were
  preserved

Ownership plan: `artifacts/mission_completion/parallel_missions_ownership.md`

## C2. Natural narration redesign

### Root causes fixed

- Canonical narration and provider input were the same string, so Arabic voices
  received English technical terms.
- No structured place existed for visible English terms, delivery intent, pause
  hints, emphasis, or pronunciation metadata.
- The renderer/cache identity could ignore the provider's dict-valued
  `cache_identity`, risking stale audio after narrator or speech changes.
- The historical segmented strategy switched speaker identity inside a
  sentence.

### Implemented

- `NarrationSegment` now supports `speech_text`, `visual_text`,
  `delivery_intent`, `pause_hints`, `emphasis_hints`, `pronunciation_hints`,
  and stable `segment_id`; legacy payloads still load.
- `SceneSpec` carries `speech_narration` and `narration_segments`.
- `arabic_terminology_v1` maps reviewed English terms to Arabic spoken terms
  while protecting code, LaTeX, URLs, identifiers, and simple equations.
- Script prompt `1.5.0` asks for natural Egyptian teaching, visible English
  terminology, and structured delivery metadata.
- Validation uses spoken narration for naturalness and checks hint anchors.
- Compaction removes only complete sentences and drops stale speech/hint
  metadata.
- `SingleVoicePronunciationNarrator` remains the default; segmented Salma+Aria
  remains experimental only.
- Azure same-voice SSML supports `<sub>`, `<phoneme>`, and rate-only
  `<prosody>`; real audio is BLOCKED on credentials.
- `narration_pace_v1` applies a 0.95 speech-rate factor (5% slower) through
  Edge/Azure `-5%`, Kokoro `0.95`, or Piper `1.052632`.
- Scene cache identity now includes canonical text, speech text, speech hash,
  segment metadata, narration model/version, terminology, speech normalizer,
  delivery metadata, renderer, narrator, and provider identity.

### Benchmark

`artifacts/audio_quality/natural-narration-redesign-v1/`

- Canonical script SHA-256:
  `5411a8b60d597834665646befa9aee0dd6cbd694711bf3fc1fee98a26b970c68`
- Four Edge same-voice samples generated, each with a dedicated
  `خلينا نفهم` phrase; Azure same-voice IPA candidate BLOCKED.
- Durations: Salma canonical 157.49 s, Salma terminology 164.75 s, Shakir
  terminology 143.81 s, Salma terminology+phonetic 164.14 s.
- Evaluation page:
  `artifacts/audio_quality/natural-narration-redesign-v1/index.html`
- Browser smoke test: 5 cards, 8 audio players, 5 forms, 1 blocked card, zero
  console errors.
- **Human listening: PENDING. No winner. No production voice approved.**

## C3. Video visual polish

### Removed UI

- Dark bottom footer, chapter title, `Scene X of Y`, and embedded progress
  strip from assembly.
- Blue progress bar and cursor dot from the scene renderer.
- Defaults changed to `show_scene_titles=false`, `show_progress=false`; the
  renderer now uses a 2.5% clipping guard instead of a 5% progress reserve.

### Rendering and transitions

- Renderer version `deterministic-whiteboard-7`.
- `fade_white` is the new default non-overlapping transition; `cut` and
  `fade_black` remain.
- 1280×720/24 fps verified with real frames, not upscaling.
- H.264 yuv420p, CRF 20, AAC 48 kHz stereo.
- Duplicate short math `exact_text` bullets are filtered when already present
  in an equation, while standalone labels remain.

### Real visual samples

| Job | Language | Requested | Actual | Resolution | Status |
|---|---|---:|---:|---|---|
| `visual-polish-en-quick-v1-20261121` | en | 45 s | 56.085 s | 1280×720@24 | PASS |
| `visual-polish-ar-quick-v1-20261121` | ar-EG | 45 s | 48.405 s | 1280×720@24 | PASS |
| `visual-polish-ar-5min-v1-20261121` | ar-EG | 300 s | 309.536 s | 1280×720@24 | PASS |
| `visual-polish-en-5min-v1-20261121` | en | 300 s | 293.837 s | 1280×720@24 | PASS |

Paths:

- `artifacts/jobs/visual-polish-en-quick-v1-20261121/final/final.mp4`
- `artifacts/jobs/visual-polish-ar-quick-v1-20261121/final/final.mp4`
- `artifacts/jobs/visual-polish-en-5min-v1-20261121/final/final.mp4`
  (7,691,264 bytes, SHA-256
  `1e72cde1c321c782417180cb55aa2543ef2c40fa5708105da8fff6d9aae1eaec`)
- `artifacts/jobs/visual-polish-ar-5min-v1-20261121/final/final.mp4`
- `artifacts/visual_quality/video-visual-polish-v1/` (baseline and post-polish
  reports, frames, contact sheets)

English 5-minute measurements:

- 5 chapters / 15 scenes
- 293.837 s (−6.163 s; duration pass)
- 7,691,264 bytes
- SHA-256 `1e72cde1c321c782417180cb55aa2543ef2c40fa5708105da8fff6d9aae1eaec`
- 23.8% silence, 0.72 s maximum pause, −18.19 dBFS RMS
- Full decode clean; visual verifier pass.

Arabic 5-minute measurements:

- 5 chapters / 15 scenes
- 7,375,970 bytes
- SHA-256 `6919dcdd31ba49423528b174eebfa62c815df0c475d7705b2de63f6f52f81ec5`
- 25.5% silence, 1.28 s maximum pause, −19.25 dBFS RMS, −1.51 dBFS peak
- Full decode clean, A/V stream delta 0.098 s (probe report)
- Quality status `warning` only for 4 unsupported provenance records; duration
  and decode pass.

## C4. Tests and safety

- Focused narration/pace/renderer/assembly/QA tests: see
  `docs/natural_narration_redesign_report.md` and
  `docs/video_visual_polish_report.md`.
- Full test suite after the English 5-minute sample: **854 passed, 3
  dependency-deprecation warnings**.
- `git diff --check`, compileall, and JS syntax checks are run at final
  integration.
- No credentials were written to reports or tracked files.
- No historical artifact was overwritten; failed benchmark attempts and
  pre-polish baselines are preserved.

## C5. Status summary

| Claim | Status |
|---|---|
| Spoken/visible narration separation | Implemented / tested |
| Arabic terminology speech plan | Implemented / tested / real audio generated |
| English narration unchanged | Tested |
| Single voice identity | Default; verified in manifests and continuous audio |
| 5% slower pace | Implemented / applied to samples |
| Footer/progress removed | Verified in real frames |
| 1280×720/24 fps | Verified with real frames |
| Arabic 5-minute chaptered sample | PASS (309.536 s) |
| English 5-minute chaptered sample | PASS (293.837 s) |
| Human naturalness/pronunciation review | **PENDING** |
| Azure same-voice real audio | **BLOCKED_CONFIGURATION** |
| Edge commercial licensing | **UNRESOLVED** |

Production readiness remains **not approved for narration quality** until a
human completes the evaluation page and accepts the Egyptian naturalness and
English pronunciation. The visual output is materially improved and verified in
real frames.

---

# Continuation — Egyptian Pronunciation Quality (2026-11-21)

This audio-only mission followed the human report that `النهارده` and other
Egyptian words are still mispronounced. The visual renderer and 30-minute
videos were not changed or regenerated.

## P1. Confirmed issue

- Human-reported: `النهارده` is incorrect.
- Reference: Egyptian IPA `/il.na.haːɾ.da/`, narrow `[ɪnːɑˈhɑɾdɑ]`.
- The previous pipeline sent the undiacritized spelling directly to Edge.

## P2. Implemented

- `egyptian_lexicon_v1` with 24 entries and evidence statuses.
- `egyptian_speech_v2`.
- Default `pronunciation_strategy: lexicon` (safe):
  - confirmed: `النهارده` → `إنَّهَارْدَة`;
  - reference-verified: `دلوقتي`, `إزاي`, `عشان`, `الفكرة`;
  - suspected entries only in `lexicon_extended`.
- Whole-word, longest-first, prefix-aware mapping.
- Code, LaTeX, URLs, identifiers, equations protected.
- Visible text and English narration unchanged.
- Cache identity includes the lexicon and speech versions.
- Prompt `1.5.1` adds Egyptian equivalents for common MSA words.
- Human page now has isolated-word players and a **Words pronounced
  incorrectly** field.

## P3. Benchmark

`artifacts/audio_quality/egyptian-pronunciation-v2/`

- Script SHA-256:
  `006c19d1a8ae096858912e95b10e3d8313b32ab9a3787e8379b17b33b57d1174`
- Difficult-script SHA-256:
  `baec312935ca19a5cc7cec26eadb42a866f9cf5c04701cb5eb9b7bce9b0d9c58`
- Six generated Edge candidates: baseline, safe, extended, diacritized,
  ta-marbuta, and Shakir safe.
- Azure same-voice candidate: BLOCKED.
- 60 playable audio elements: full scripts, connected difficult speech, and 48
  isolated-word samples.
- Page: `artifacts/audio_quality/egyptian-pronunciation-v2/index.html`.

Acoustic supporting evidence for isolated `النهارده`:

- baseline 0.99 s / 5 energy peaks;
- safe `إنَّهَارْدَة` 0.71 s / 4 peaks;
- diacritized `النَّهَارْدَة` 0.71 s / 4 peaks;
- ta-marbuta `النهاردة` 0.77 s / 5 peaks.

This proves the forms produce different audio; it does not prove which is
correct. Human listening is PENDING.

## P3.1 Real production-path sample

`artifacts/jobs/pronunciation-ar-sample-v2-20261121/final/final.mp4` (52.885 s,
640×360/12) was generated with the default lexicon. Scene `scene-002` records
`egyptian_lexicon_v1`, replacement `عشان` → `عَشَان` with status
`reference_verified`, and a provider speech hash different from the pre-lexicon
speech hash. This proves the lexicon is applied by the real renderer→narrator
path, not only by the benchmark.

## P4. Tests

- Full suite: **869 passed, 3 dependency-deprecation warnings**.
- `compileall`, benchmark `eval.js` syntax, and `git diff --check` pass.
- New lexicon, benchmark, wrapper, cache, word-boundary, and page tests pass.

## P5. Remaining blockers

- Human listening has not selected a candidate.
- Azure real phoneme/alias audio is BLOCKED on credentials.
- Edge has no SSML phoneme API; `ج` and `ق` may remain MSA even with diacritics.
- Edge commercial licensing remains unresolved.
- No 30-minute video was regenerated in this audio-only mission.

---

# Continuation — Dedicated Egyptian TTS Model Evaluation (2026-11-21)

The dictionary-tuning approach was stopped. Dedicated Egyptian models were
audited and real hosted APIs were tested.

## D1. Candidates

| Model | License | Result |
|---|---|---|
| NAMAA-Egyptian-TTS (Chatterbox 0.5B) | MIT | Full 57.88 s fixed-script sample generated on a CPU-hosted duplicate; GPU Space unstable |
| VoiceTut-TTS (OmniVoice 0.6B) | Apache-2.0 | Hosted + local CPU short smoke samples (Ahmed/Yasmin); full benchmark BLOCKED_RUNTIME; CPU full run would take hours |
| Egyptian Chatterbox fine-tune | Apache-2.0 | BLOCKED_HOSTED; demo BUILD_ERROR |
| Edge Salma baseline | No documented commercial grant | Preserved as baseline |
| Azure Salma | Commercial | BLOCKED_CONFIGURATION |

## D2. Implemented

- `integrations/hosted_egyptian_tts.py`
  - Gradio 5 client without a new dependency;
  - bounded retries/timeouts;
  - NAMAA 280-char chunking;
  - VoiceTut 19-voice parameter mapping;
  - 24 kHz PCM assembly;
  - optional `HF_TOKEN`;
  - typed failures, no Edge fallback.
- Optional settings: `narrator: namaa_space | voicetut_space`, Space IDs,
  VoiceTut speaker/language/steps/guidance/speed, timeout.
- Provider factory and cache identity integration.
- Fixed benchmark `egyptian-tts-model-eval-v1` with Edge + NAMAA full samples
  and explicit blocked candidates.
- Diagnostics page with short smoke samples, clearly marked not comparable.

## D3. Evidence

- Benchmark:
  `artifacts/audio_quality/egyptian-tts-model-eval-v1/`
- Main page:
  `artifacts/audio_quality/egyptian-tts-model-eval-v1/index.html`
- Smoke page:
  `artifacts/audio_quality/egyptian-tts-model-eval-v1/diagnostics/index.html`
- NAMAA full:
  `.../namaa-space-default.wav` (57.88 s, SHA-256
  `429ba281e2f8afd344f2d7e17d6d66baf4835bc31b38ec5bfa96d1ddce79e786`)
- Edge baseline:
  `.../edge-salma-safe-lexicon.wav` (114.46 s).

NAMAA's pace is roughly twice as fast as Edge for the same script; this is a
human-listening question, not a pass.

## D4. Tests

- Full suite: **876 passed, 3 dependency-deprecation warnings**.
- `compileall`, both benchmark JS files, and `git diff --check` pass.

## D5. Blockers

- Human listening PENDING.
- VoiceTut full Space returns null error events.
- NAMAA GPU anonymous quota unreliable; CPU fallback RTF ~8.0.
- Chatterbox fine-tune demo build error; no local PyTorch/GPU setup.
- Azure credentials absent.
- Public Spaces are demos, not production SLAs.

---

# Continuation — Egyptian TTS Next-Generation Discovery (2026-11-21)

## E1. Leading candidate

**KemeTone** (`Rabe3/kemetone`) is the first new candidate with a credible
Egyptian G2P and practical CPU inference:

- 82M Kokoro/StyleTTS2 fine-tune, Apache-2.0, 24 kHz single female voice.
- Core 65-word educational script: **23.95 s**, CPU **RTF 0.611**.
- Egyptian rules verified in phonemes: `ج→g`, `ق→ʔ` in `دلوقتي`, `محتاجين`,
  `الطريقة`.
- Requires diacritized input; undiacritized text produces MSA vowels.
- Cannot handle Latin, digits, or English code-switching; mixed diagnostic
  dropped `Neural Network`, `API`, and `JSON`.

## E2. Baselines

- Edge Salma core: 35.0 s, RTF 0.389.
- NAMAA core: 19.54 s, CPU RTF 10.6, peak 0.0 dBFS with small clipping.
  Too fast for teaching based on duration alone; human listening pending.

## E3. Other candidates

| Candidate | Status |
|---|---|
| SM-TTS-V1 / `sherine` | **BLOCKED_CONFIGURATION**: no public endpoint/docs/credentials |
| Hag Shalaby 0.2B | **NOT RUN**: no hosted endpoint; local F5 not attempted |
| EGTTS V0.1 | **BLOCKED_RUNTIME**: hosted Space error; local XTTS not run |
| Egyptian Qwen3-TTS 1.7B | **BLOCKED_RESOURCE**: no hosted endpoint, 4 GB GPU |
| VoiceTut | **BLOCKED_RUNTIME** for full script; smoke only |
| Chatterbox fine-tune | **BLOCKED_HOSTED** (demo build error) |

## E4. Deliverables

- `artifacts/audio_quality/egyptian-tts-next-generation-v1/`
- Page: `.../index.html`
- Report: `docs/egyptian_tts_next_generation_evaluation.md`
- Core samples: `edge-salma-core.wav`, `namaa-core.wav`,
  `kemetone-core.wav`.
- Mixed diagnostic: `diagnostics/kemetone-mixed-diagnostic.wav`.

Human listening is **PENDING**. No production narrator was changed, no
dictionary was modified, and no 30-minute video was generated.

---

# Continuation — Final Bilingual TTS Evaluation (2026-11-21)

## F1. Result

- **English path: PASS.** Kokoro `af_heart`, English-only sample 7.491 s, ASR
  English probability 1.0 and transcript exactly matches the input.
- **Arabic path: no production approval.** KemeTone is the first full-script
  candidate with intelligible Egyptian speech after a checkpoint-key fix, but
  human listening is PENDING.

## F2. Arabic candidates

| Candidate | Result |
|---|---|
| KemeTone | PASS_TECHNICAL / HUMAN_PENDING; 23.95 s, CPU RTF 0.611 |
| Masri Higgs V3 | SHORT_PASS / FULL_BLOCKED_QUOTA; ASR matched short script |
| Lahgtna | SHORT_WEAK / FULL_BLOCKED_QUOTA |
| NAMAA | FAIL_FOR_TEACHING: 19.54 s, RTF 10.6 CPU, peak 0.0 dBFS, ASR errors |
| Edge | FAIL_FOR_PRONUNCIATION: MSA leakage, ASR substitutions |
| VoiceTut | FULL_BLOCKED (hosted error, CPU RTF 88–97) |
| Habibi | BLOCKED_RUNTIME |
| SM-TTS-V1 / sherine | BLOCKED_CONFIGURATION |
| Hag Shalaby / EGTTS / Qwen3 / Chatterbox | NOT_RUN or BLOCKED |

## F3. Key technical finding

KemeTone’s checkpoint stores weight-normalization tensors as
`parametrizations.weight.original0/1`; the current Kokoro runtime expects
`weight_g/weight_v`. Without remapping, the decoder produced noise despite a
valid WAV. Remapping restored intelligible speech, confirmed by ASR. This must
be handled by any production adapter.

KemeTone still requires diacritized input and cannot handle Latin/digits; the
mixed diagnostic dropped English terms and mangled `3/4 = 0.75`.

## F4. Deliverables

- `docs/final_bilingual_tts_evaluation.md`
- `docs/egyptian_tts_next_generation_evaluation.md`
- `artifacts/audio_quality/egyptian-tts-next-generation-v1/index.html`
- `artifacts/audio_quality/egyptian-tts-next-generation-v1/diagnostics/index.html`
- `artifacts/audio_quality/english-path-v1/english-narration.wav`
- `scripts/run_egyptian_tts_next_generation_benchmark.py`

## F5. Safety

No production narrator, dictionary, renderer, synchronization, or English
provider changed. No 30-minute video. No commits/pushes/resets/cleans.

---

# Continuation — Gemini 3.8 Flash TTS Egyptian Evaluation (2026-11-21)

## G1. Verification

- `gemini-3.8-flash-tts` is documented through the Gemini Developer API.
- Egyptian Arabic is listed as supported.
- The TTS Free Tier lists input and output as free of charge.
- The Extended Voice Library returned 92 `ar-EG` voices.
- No billing upgrade or paid endpoint was used; the API key itself does not
  expose project billing status.

## G2. Generated audio

Three requests were made (one initial + two comparisons), all successful:

| Voice | Duration | Generation | SHA-256 |
|---|---:|---:|---|
| `ar-eg-training-8` | 25.640 s | 10.341 s | `7ba0ab57…e5a6d9` |
| `ar-eg-tutor-11` | 27.920 s | 9.731 s | `cb17f17b…0fb40b` |
| `ar-eg-training-8` Arabic-term style | 26.320 s | 9.610 s | `a56bf820…df182` |

All are valid 24 kHz mono WAV, no clipping. ASR language probability 1.0.
The English term “Machine Learning” was still spoken in English in all three;
a style prompt cannot rewrite the verbatim transcript. Production Arabic-only
narration must pass an Arabic-only script (`تعلّم الآلة`).

## G3. Status

`AUDIO_GENERATED_HUMAN_LISTENING_REQUIRED`

Page: `artifacts/audio_quality/gemini-egyptian-tts-v1/index.html`  
Report: `docs/gemini_egyptian_tts_evaluation.md`  
Script: `scripts/run_gemini_egyptian_tts_eval.py`

No production provider, dictionary, renderer, English path, or frontend was
changed. No 30-minute video. No commits/pushes.

---

# Continuation — Gemini Arabic TTS Integration (2026-11-22)

The selected Gemini male Egyptian voice `ar-eg-training-8` is now the Arabic
provider (`narrator_ar: gemini_tts`). English Kokoro remains unchanged. The
integration adds bounded sentence-aware chunking, mixed-script English-term
preservation, and immediate typed failure on quota errors with no retry or
fallback.

A 225.24 s (3:45) lesson was generated at 24 kHz mono in two documented
free-tier requests. Audio:
`artifacts/audio_quality/gemini-egyptian-tts-integration-v1/gemini-arabic-longform.wav`.

Status: `AUDIO_GENERATED_HUMAN_LISTENING_REQUIRED`. Full suite: 891 passed. No
30-minute video, no commits, no pushes.
