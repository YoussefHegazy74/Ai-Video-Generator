# Audio Quality and Pronunciation Report

**Date:** 2026-11-21 (updated; original audit 2026-11-20)
**Scope:** Egyptian Arabic narration, English technical-term pronunciation,
English reference narration, structured speech/visible separation, and the
calmer narration pace.
**Human listening status:** **PENDING — no human has listened to these samples
in this session. Automated metrics are not a substitute for listening.**

## 1. Audit of the existing benchmarks

Source videos:

- English 5 min: `artifacts/jobs/longform-en-5min-v6-20261120/final/final.mp4`
- English 10 min: `artifacts/jobs/longform-en-10min-v4-20261120/final/final.mp4`
- Arabic 5 min: `artifacts/jobs/longform-ar-5min-v4i-20261120/final/final.mp4`
- Arabic 10 min: `artifacts/jobs/longform-ar-10min-v1-20261120/final/final.mp4`

Reproducible audit: `scripts/audit_narration_audio.py`

```text
artifacts/audio_quality/audit-v1-20261120/report.json
artifacts/audio_quality/audit-v1-20261120/report.md
```

Measured:

| Benchmark | Duration | RMS | Peak | Silence | Max pause | Words/s | A/V delta |
|---|---:|---:|---:|---:|---:|---:|---:|
| English 5 min | 294.336 s | −18.23 dB | −1.47 dB | 23.1% | 0.68 s | 3.42 | 0.11 s |
| English 10 min | 593.685 s | −18.20 dB | −1.42 dB | 23.3% | 0.68 s | 3.50 | 0.07 s |
| Arabic 5 min | 301.675 s | −19.53 dB | −1.50 dB | 29.9% | 1.58 s | 2.32 | 0.076 s |
| Arabic 10 min | 601.685 s | −19.57 dB | −1.50 dB | 30.4% | 1.58 s | 2.29 | 0.063 s |

Root cause found in the Edge adapter: it concatenated per-sentence MP3 chunks
without trimming chunk-edge silence. Each chunk carried roughly 0.7–1.4 s of
leading/trailing silence, producing 1.0–1.6 s dead gaps between sentences.
The Arabic silence ratio was ~30%, versus ~23% for the English Kokoro videos.

This is a concrete cause of the reported unnatural rhythm. The adapter now
converts each chunk to PCM, trims edge silence, and inserts a controlled
140 ms sentence pause. Segment-level pronunciation synthesis trims each
language segment and inserts a 60 ms cross-language pause.

The audited existing Arabic videos had ~30% silence and 1.58 s maximum pauses.
The historical Arabic 5-minute v5 video (segmented pronunciation, trimmed chunks,
renderer 6) measures 291.9 s, 26.8% silence, and 1.22 s maximum pause. The
fresh Arabic 10-minute v2 measures 595.9 s, 26.2% silence, and 1.16 s maximum
pause. The remaining long pauses are sentence/scene punctuation, not chunk-edge
dead air. Paths:
`artifacts/jobs/longform-ar-5min-v5-20261120/final/final.mp4` and
`artifacts/jobs/longform-ar-10min-v2-20261120/final/final.mp4`.

The audit cannot prove dialect authenticity, prosody, or pronunciation; those
remain pending human listening.

## 2. Pronunciation strategy

**Current default: one voice identity per video with the safe Egyptian lexicon
(`pronunciation_strategy: lexicon`).** The Salma+Aria segmented strategy below is retained as a historical
experiment only; it is not the production default because it changes speaker
identity inside a sentence.

The structured narration pipeline now resolves three separate forms before
synthesis:

1. Canonical educational text (`SceneSpec.narration`).
2. Visible text (`SceneSpec.narration_segments[*].visual_text`).
3. Spoken text (`SceneSpec.speech_narration`), including reviewed Arabic
   terminology (`arabic_terminology_v1`).

Known English terms are spoken in Arabic while the canonical English term stays
visible. Unknown terms remain unchanged rather than being guessed. Code, LaTeX,
identifiers, URLs, and simple equations are protected.

The historical segmented strategy is implemented in
`integrations/pronunciation.py` and `integrations/narration_synthesizer.py`:

- Versioned technical glossary `technical_terms_v1` with canonical English
  spelling, spoken form, IPA metadata, language, strategy, and aliases.
- Whole-word, longest-first matching, so identifiers are not rewritten.
- Egyptian Arabic runs use `ar-EG-SalmaNeural`.
- Recognized English terms use a separate English voice
  (`en-US-AriaNeural`) with canonical English spelling.
- Acronyms such as CNN, RNN, LSTM, SGD, MSE, API, GPU, ML, and AI are spelled
  for the English voice (for example `C N N`).
- Segment loudness is matched to −20 dBFS RMS; 8 ms fades and a 60 ms pause
  prevent clicks and abrupt cuts.
- If the narration has no code-switch, the native Arabic performance is used
  unchanged.
- Segments are synthesized in parallel (default 4 workers), each with a bounded
  per-segment timeout and one retry. The 60 s whole-scene timeout is no longer
  consumed by a single hung term.
- The displayed narration and whiteboard text are never modified.

Alternative strategies:

- Azure AI Speech: licensed production adapter with SSML language switching.
  Uses `ar-EG-SalmaNeural` plus an English voice, or an optional multilingual
  voice with `<lang xml:lang>` spans. Requires `AZURE_SPEECH_KEY` and
  `AZURE_SPEECH_REGION`; the real benchmark is **BLOCKED** until credentials
  exist.
- Edge multilingual Ava/Emma: one voice for both languages. It is included in
  the sample benchmark for comparison, but the primary locale is `en-US`; it is
  not assumed to be a native Egyptian voice.
- Arabic-letter phonetic spelling: rejected; it does not guarantee correct
  English pronunciation and can silently change technical words.

## 3. Real 35-second Arabic sample

Job: `arabic-eg-sample-v7-20261120`

`artifacts/jobs/arabic-eg-sample-v7-20261120/final/final.mp4`

- 35.0 s total (30 s lesson + 2.5 s intro + 2.5 s outro), 734,713 bytes.
- Manifest narrator: `pronunciation_aware`; renderer:
  `deterministic-whiteboard-6`.
- Scene 1: 14.59 s audio / 14.84 s video; scene 2: 14.75 s audio / 15.0 s
  video.
- Quality report: all checks pass.
- Representative frame:
  `artifacts/provider_validation/mixed_script_v7_20261120/frames/final_15s.png`.
- The frame shows English `fraction`, `numerator`, `denominator`, `undefined`,
  `3/4` inside a right-aligned Arabic layout, with LTR equation/identifier
  regions and no tofu.
- Human listening: **PENDING**.

## 4. Benchmark samples

Reproducible generator: `scripts/run_audio_quality_benchmark.py`

Output: `artifacts/audio_quality/benchmark-v1-20261120/`

Candidates:

1. `edge-salma-single` — legacy single-voice Salma behavior.
2. `edge-salma-aria-segmented` — Arabic Salma + English Aria, with glossary
   segmentation.
3. `edge-ava-multilingual` — one multilingual Edge voice.
4. `edge-emma-multilingual` — one multilingual Edge voice.
5. `kokoro-en-reference` — English Kokoro reference.
6. `azure-salma-ssml` — licensed Azure SSML; **BLOCKED** without credentials.

The benchmark text covers natural explanation, technical terms inside Arabic,
long English phrases, acronyms, mathematics, numbers/units, questions, and a
long paragraph. Full text is stored in `report.json`.

The earlier fixed human-evaluation benchmark is
`artifacts/audio_quality/human-eval-v1b-20261121/`. The current same-voice
benchmark of record is
`artifacts/audio_quality/natural-egyptian-single-voice-v1/`, documented in
`docs/natural_egyptian_narration_report.md`. Both pages have playable samples
and rating forms; human listening remains PENDING.

Measured comparison (same 134-word Arabic benchmark text):

| Candidate | Duration | Silence | Max pause | Latency | Status |
|---|---:|---:|---:|---:|---|
| Edge Salma single, before trim (v1) | 80.616 s | 31.8% | 1.20 s | 15.1 s | generated |
| Edge Salma + Aria segmented, before trim (v1) | 120.744 s | 51.3% | 1.64 s | 83.6 s | generated |
| Edge Salma single, trimmed (v2) | 77.530 s | 29.0% | 1.14 s | 8.0 s | generated |
| Edge Salma + Aria segmented, trimmed (v2) | 79.285 s | 27.3% | 1.12 s | 62.5 s | generated |
| Edge Shakir (male Egyptian), trimmed (v2) | 67.030 s | 29.3% | 1.16 s | 27.8 s | generated |
| Edge Ava multilingual (v2) | 64.210 s | 24.7% | 0.58 s | 7.5 s | generated |
| Edge Emma multilingual (v2) | 70.190 s | 20.7% | 0.64 s | 8.3 s | generated |
| Kokoro English reference (v2) | 47.342 s | 27.3% | 0.66 s | 28.0 s | generated |
| Azure Salma SSML | — | — | — | — | BLOCKED: no credentials |

The before/after trimmed comparison proves the chunk-silence defect and its
fix. It does **not** prove dialect or pronunciation quality.

### Pronunciation review table

Every row is **UNVERIFIED** until a human listens. The expected IPA is metadata,
not proof of actual pronunciation.

| Term | Expected IPA | Spoken form | Result |
|---|---|---|---|
| Neural Network | ˈnʊrəl ˈnɛtwɜːrk | Neural Network | UNVERIFIED |
| Gradient Descent | ˈɡreɪdiənt dɪˈsɛnt | Gradient Descent | UNVERIFIED |
| Backpropagation | ˌbækprɒpəˈɡeɪʃən | Backpropagation | UNVERIFIED |
| Convolution | ˌkɒnvəˈluːʃən | Convolution | UNVERIFIED |
| Kernel | ˈkɜːrnəl | Kernel | UNVERIFIED |
| Feature Map | ˈfiːtʃər mæp | Feature Map | UNVERIFIED |
| Activation Function | ˌæktɪˈveɪʃən ˈfʌŋkʃən | Activation Function | UNVERIFIED |
| Loss Function | lɔːs ˈfʌŋkʃən | Loss Function | UNVERIFIED |
| Learning Rate | ˈlɜːrnɪŋ reɪt | Learning Rate | UNVERIFIED |
| Tensor | ˈtɛnsər | Tensor | UNVERIFIED |
| Matrix | ˈmeɪtrɪks | Matrix | UNVERIFIED |
| Vector | ˈvɛktər | Vector | UNVERIFIED |
| Embedding | ɪmˈbɛdɪŋ | Embedding | UNVERIFIED |
| Transformer | trænsˈfɔːrmər | Transformer | UNVERIFIED |
| Attention Mechanism | əˈtɛnʃən ˈmɛkəˌnɪzəm | Attention Mechanism | UNVERIFIED |
| Epoch | ˈiːpɒk | Epoch | UNVERIFIED |
| Batch Size | bætʃ saɪz | Batch Size | UNVERIFIED |
| Overfitting | ˌoʊvərˈfɪtɪŋ | Overfitting | UNVERIFIED |
| Underfitting | ˌʌndərˈfɪtɪŋ | Underfitting | UNVERIFIED |
| CNN | — | C N N | UNVERIFIED |
| API | — | A P I | UNVERIFIED |

## 5. Human listening checklist

Use the same checklist for every candidate:

- [ ] Does the Arabic sound Egyptian rather than MSA or another dialect?
- [ ] Is the prosody conversational and varied, not news-reader monotone?
- [ ] Are English terms pronounced with correct English stress and vowels?
- [ ] Are acronyms spelled clearly?
- [ ] Is the switch between Arabic and English acceptable, or does it sound
      like two speakers?
- [ ] Are pauses natural, without long dead air?
- [ ] Are numbers, fractions, and math read correctly?
- [ ] Is there any clipping, clicking, or abrupt cut?
- [ ] Is the voice consistent across chapters?
- [ ] Would this be acceptable in a paid educational course?

Record pass/fail and the reviewer name/date. Until then, the status is
**PENDING**.

## 5.1 Structured narration benchmark (2026-11-21)

Benchmark: `artifacts/audio_quality/natural-narration-redesign-v1/`  
Canonical script SHA-256:
`5411a8b60d597834665646befa9aee0dd6cbd694711bf3fc1fee98a26b970c68`

| Candidate | Duration | Silence | Max pause | Speech source |
|---|---:|---:|---:|---|
| Edge Salma canonical | 157.49 s | 27.8% | 1.24 s | canonical |
| Edge Salma terminology | 164.75 s | 27.4% | 1.20 s | Arabic terminology |
| Edge Shakir terminology | 143.81 s | 27.2% | 1.36 s | Arabic terminology |
| Edge Salma terminology + phonetic | 164.14 s | 27.1% | 1.24 s | terminology + Egyptian layer |
| Azure Salma terminology + IPA | BLOCKED | — | — | terminology |

The exact silence/RMS/peak values and speech hashes are in `report.json` and
`report.md`. The terminology samples contain no remaining known glossary terms
in the spoken text. The canonical sample is the control.

Human listening remains **PENDING**. Automated metrics do not prove naturalness
or pronunciation correctness. Final integrated suite: **854 passed**.

## 5.2 Egyptian pronunciation benchmark (2026-11-21)

Directory: `artifacts/audio_quality/egyptian-pronunciation-v2/`  
Script SHA-256:
`006c19d1a8ae096858912e95b10e3d8313b32ab9a3787e8379b17b33b57d1174`

| Candidate | Duration | Silence | Max pause | Status |
|---|---:|---:|---:|---|
| Edge Salma baseline | 114.02 s | 28.4% | 1.26 s | generated |
| Edge Salma safe lexicon | 114.46 s | 28.4% | 1.24 s | generated |
| Edge Salma extended lexicon | 114.10 s | 28.4% | 1.28 s | generated |
| Edge Salma diacritized | 114.18 s | 28.4% | 1.24 s | generated |
| Edge Salma ta-marbuta | 114.24 s | 28.3% | 1.24 s | generated |
| Edge Shakir safe lexicon | 101.54 s | 30.3% | 1.24 s | generated |
| Azure Salma same-voice | — | — | — | BLOCKED |

Every generated candidate has a full-script WAV, a connected difficult-speech
WAV, and eight isolated-word WAVs. The page records exact mispronounced words.
Human listening remains **PENDING**. Full details:
`docs/egyptian_pronunciation_quality_report.md`.

## 5.3 Dedicated Egyptian model comparison (2026-11-21)

| Model | Full-script sample | Status |
|---|---|---|
| NAMAA-Egyptian-TTS (Chatterbox 0.5B) | 57.88 s | generated on hosted CPU duplicate |
| VoiceTut-TTS (OmniVoice 0.6B) | smoke only | full BLOCKED_RUNTIME; CPU RTF ~88–97 |
| Egyptian Chatterbox fine-tune | — | BLOCKED_HOSTED (demo build error) |
| Edge Salma baseline | 114.46 s | generated |
| Azure Salma | — | BLOCKED_CONFIGURATION |

Benchmark: `artifacts/audio_quality/egyptian-tts-model-eval-v1/`.  
Report: `docs/egyptian_tts_model_evaluation_report.md`.

## 5.4 Next-generation Egyptian model comparison (2026-11-21)

| Candidate | Duration | RTF | Status |
|---|---:|---:|---|
| Edge Salma core | 35.00 s | 0.389 | baseline |
| NAMAA core | 19.54 s | 10.604 CPU | too fast, peak 0.0 dBFS |
| KemeTone core (82M, Apache-2.0) | 23.95 s | 0.611 CPU | leading candidate |

Benchmark: `artifacts/audio_quality/egyptian-tts-next-generation-v1/`.  
Report: `docs/egyptian_tts_next_generation_evaluation.md`.  
KemeTone requires diacritized Arabic and cannot handle Latin/digits. Human
listening remains **PENDING**.

## 6. Licensing notes

- Edge TTS is useful for experimentation; its commercial license grant is not
  documented. Do not treat it as production-cleared.
- Azure AI Speech `ar-EG-SalmaNeural` is the licensed production equivalent.
  Pricing and quota are documented by Microsoft. Credentials were not supplied.
- The Azure adapter uses no hidden vendor SDK: it posts SSML to the documented
  REST endpoint and supports bounded retries/timeouts.
- Piper `ar_JO-kareem` remains an MSA/Jordanian fallback, not an Egyptian
  production voice.

## 7. Latency, cost, and resources

- Edge Salma single: 8.0 s for 77.5 s audio (RTF 0.10); no provider charge.
- Edge segmented: 62.5 s for 79.3 s audio (RTF 0.79); this includes many
  separate term calls. It is slower but practical for 5/10-minute videos.
- Kokoro English: 28.0 s for 47.3 s audio (RTF 0.59), local CPU.
- Azure list price: $15 per 1M neural characters. A 2,777-character Arabic
  5-minute script is roughly $0.042 at list; a 10-minute script roughly $0.08.
  Free tier: 0.5M characters/month. Real Azure cost is not measured.
- Laptop snapshot during English 10-minute planning: 6.7% CPU, 78 MB RSS;
  8 cores, 14 GB RAM, 204 GB free disk. FFmpeg spikes were not captured in that
  instantaneous sample.

## 8. What is proven and what is pending

| Claim | Status |
|---|---|
| Glossary segmentation implemented | Implemented / unit tested |
| English terms routed to English voice | Implemented / unit tested |
| Edge chunk silence trimmed | Implemented / unit tested |
| Azure SSML adapter | Implemented / unit tested with mocked SSML; real call BLOCKED |
| Real Edge samples generated | Yes, under unique benchmark ID |
| Real audio listened to by a human | **NO — PENDING** |
| Pronunciation judged correct by a human | **NO — PENDING** |
| Naturalness judged acceptable | **NO — PENDING** |
| 5/10-minute videos regenerated with new audio | Yes: Arabic v5/v2, English v7/v5b |
| Structured spoken/visible narration | Implemented / unit tested |
| Arabic terminology speech plan | Implemented / unit tested / benchmark generated |
| Calmer narration pace (0.95) | Implemented / unit tested / applied in samples |
| 30-minute videos regenerated | Yes: English v5 1804.273 s, Arabic v2 1803.271 s |

## 9. Remaining risks

- A separate English voice for terms can sound like a speaker switch and is no
  longer the default. The one-voice terminology plan and multilingual options
  still need listening evaluation.
- The glossary covers the requested ML terms, but the source-specific glossary
  (fractions, geometry, rates) is handled by the existing long-form terminology
  list and is not yet merged into the pronunciation glossary.
- Egyptian Arabic authenticity cannot be established with waveform statistics.
- Azure SSML with Salma and English `<phoneme>` tags is not confirmed by a real
  Azure call; IPA phone support for English phones in an `ar-EG` voice must be
  tested with credentials.
