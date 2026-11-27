# Gemini Arabic TTS Integration Report

**Date:** 2026-11-22  
**Repository:** `/mnt/data/AI-Video-Generation`  
**Branch:** `integration/full-team-integration`  
**HEAD:** `b99c481` (unchanged; no commits or pushes)  
**Selected model:** `gemini-3.8-flash-tts`  
**Selected voice:** `ar-eg-training-8` (male Egyptian instructional voice)  
**Status:** `AUDIO_GENERATED_HUMAN_LISTENING_REQUIRED`

## 1. Summary

The selected Gemini male Egyptian voice is now the configured Arabic narrator.
English narration still uses the existing Kokoro path through `narrator: auto`.
The Arabic selection is explicit (`narrator_ar: gemini_tts`), with no silent
fallback to Edge, Azure, a hosted Space, or a paid endpoint.

A representative **3 minute 45 second** lesson was generated as valid 24 kHz
mono WAV in **two** free-tier requests. It is available for human review; it is
not production-approved.

## 2. Integration changes

- Added `GeminiTTSNarrator` in
  `src/ai_video_generator/integrations/gemini_tts.py`.
- Reused the exact verified request shape from
  `scripts/run_gemini_egyptian_tts_eval.py`: Interactions API `v1beta`,
  `gemini-3.8-flash-tts`, verbatim text, `speech_metadata.style`, and
  `speech_config: [{"voice": "ar-eg-training-8"}]`.
- Added `narrator_ar` so Arabic provider selection does not alter the English
  `narrator` setting.
- Added `preserve_english_terms` to Arabic speech planning. Gemini receives the
  canonical mixed script; the deterministic English-to-Arabic glossary remains
  available for Edge.
- Added sentence-aware Arabic question-mark chunking (`؟`).
- Added `scripts/run_gemini_arabic_longform.py` for reproducible long-form
  generation.
- No renderer, frontend, English Kokoro provider, or existing Arabic provider
  was removed or redesigned.

## 3. Configuration

Shipped configuration, excluding secrets:

```yaml
provider:
  whiteboard:
    narrator: auto          # English/global path: Kokoro -> Piper -> ...
    narrator_ar: gemini_tts # selected Arabic provider
    gemini_tts_model: gemini-3.8-flash-tts
    gemini_tts_api_version: v1beta
    gemini_tts_voice_ar: ar-eg-training-8
    gemini_tts_chunk_chars: 2200
    gemini_tts_chunk_pause_ms: 180
    gemini_tts_max_chunks: 8
    gemini_tts_request_interval_seconds: 4.0
    gemini_tts_timeout_seconds: 300.0
```

Credentials:

- The key is read from `GEMINI_API_KEY` or the already-loaded
  `provider.gemini_api_key`.
- It is never logged, written to an artifact, or included in cache identity.
- A missing key makes `available()` false and synthesis raises
  `TtsUnavailableError`; there is no fallback.

The style string is:

> warm Egyptian teacher explaining a technical concept to a student, natural
> conversational Egyptian Arabic, moderate pace, clear and confident delivery;
> keep standard English technical terms in English

## 4. Arabic language policy

- Main explanation is Egyptian colloquial Arabic.
- Standard English technical terms stay in English when they are the name
  students need to recognize.
- Each term is explained in Arabic rather than translated mechanically.
- No complete English sentence is inserted.
- Terminology is consistent across the lesson.

For Gemini, `RuntimeSceneOptions.preserve_english_terms=True` and the legacy
provider fallback keep the canonical mixed script. For Edge, the existing
deterministic glossary behavior is unchanged. This avoids applying the old
“translate every English term” rule to a voice that pronounces mixed script
naturally.

## 5. Free-tier use

Official documentation checked:

- https://ai.google.dev/gemini-api/docs/pricing
- https://ai.google.dev/gemini-api/docs/speech-generation
- https://ai.google.dev/gemini-api/docs/rate-limits

The pricing page lists Gemini 3.8 Flash TTS **Free Tier input and output as
free of charge**. The exact RPM/RPD/TPM values are account-specific and are shown
in AI Studio; no public fixed numbers are printed.

Estimated before generation:

| Measure | Estimate |
|---|---:|
| Script characters | 3,239 |
| Script words | 566 |
| Estimated input tokens | 810 |
| Estimated audio duration | 246.1 s |
| Estimated audio tokens | 6,153 |
| Requests | 2 |

Actual:

| Measure | Actual |
|---|---:|
| Generated duration | 225.24 s |
| Requests | 2 |
| Quota errors | 0 |
| Retries | 0 |
| Paid endpoint used | No |
| Fallback provider used | No |
| Billing upgrade | No |

The API key alone does not expose the project's billing status, so “billing is
disabled” cannot be independently proven from this test. What is proven: the
documented free-tier TTS model was used, no paid endpoint was called, and no
billing setting was changed.

## 6. Long-form test

Script:

- 566 words, 3,239 characters.
- Egyptian Arabic explanation of Machine Learning, data, labels, features,
  models, neural networks, loss, gradient descent, learning rate, epochs,
  batches, overfitting, and validation.

Audio:

| Property | Value |
|---|---|
| File | `gemini-arabic-longform.wav` |
| Duration | 225.240 s |
| Sample rate | 24,000 Hz |
| Channels | 1 |
| Sample width | 16-bit PCM |
| File size | 10,811,564 bytes |
| SHA-256 | `4a31ac8e63305df519a06eb569b5248cd4154d8ad55c68fe035d43844f8b062b` |
| Script SHA-256 | `f176b6bf3729289962941b8c8b523d95224761cb03d6914af7930d84c87ef786` |

Preserved first take (valid but 176.52 s, below the three-minute floor):
`gemini-arabic-longform-take1-176s.wav`.

## 7. Chunk boundaries

The narrator split the lesson into two sentence-aware chunks:

| Chunk | Characters | Starts | Ends |
|---|---:|---|---|
| 0 | 2,115 | `أهلاً بيكم في درس النهارده...` | `...ويعدل الـ Weights شوية كل مرة.` |
| 1 | 1,111 | `عدد الـ Epochs الكبير أوي...` | `...يتوقع صح في مواقف جديدة.` |

The join is at a complete sentence boundary. A 0.26 s pause was measured at
147.78–148.04 s, consistent with the configured 180 ms join plus trimmed
margins. The overall maximum pause was 0.94 s. ASR around the join shows
`شوية كل مرة` followed directly by `عدد الـ Epochs...`; no repeated or missing
words were detected at the boundary.

Chunking is bounded by `gemini_tts_max_chunks: 8`; exceeding it raises instead
of splitting further or bypassing quotas.

## 8. Audio validation

| Metric | Value |
|---|---:|
| Silence ratio | 25.08% |
| Maximum pause | 0.94 s |
| RMS | −19.42 dBFS |
| Peak | −1.34 dBFS |
| Clipping | 0.0 |
| Speech rate | 2.51 words/s |

The WAV decodes with `pcm_s16le`, 24 kHz, mono, and the measured duration matches
the 225.24 s metadata.

## 9. ASR diagnostic

`faster-whisper small` (Arabic) produced 109 segments with language probability
1.0. It is a diagnostic, not a quality judgment.

- Lexical sequence ratio against the script: 0.601. The recognizer struggles
  with Egyptian dialect and Arabic-script renderings of English terms.
- It retained several Latin terms: `Gradient Descent`, `Learning Rate`,
  `Batches`, `Test Set`, `Overfitting`, `Validation Set`, `Bias`.
- It rendered others phonetically in Arabic script, for example
  `المشين لرننج` (Machine Learning), `الفيترز` (Features), `الماضل` (Model),
  `الويتس` (Weights), `الاكتوشن فنكشن` (Activation Function), and
  `اللاص فنكشن` (Loss Function).
- Full ASR initially appeared to omit a phrase around 84 s. A targeted
  re-transcription with an expected-phrase prompt recovered
  `جوه كل طبقة في Weights و Bias وفيه كمان Activation Function`.
- A targeted check at 192.5–201 s recovered the data-quality sentence
  `لو الأمثلة كلها قطط بيضاء وكلاب سوداء...`.

These spot checks are saved in `asr-spotchecks.json`. They reduce the chance of
a real omission but do not replace human listening.

## 10. Human listening checklist

Human review is **PENDING**. Listen for:

- Egyptian dialect authenticity, not Modern Standard Arabic.
- Natural pronunciation of English terms inside Arabic sentences.
- Warm, conversational teaching delivery rather than recitation.
- Pace and pauses, especially at 147.8 s.
- Exact wrong, missing, or repeated words.
- Whether `Weights`, `Bias`, `Epochs`, and `Batches` are understandable.

Do not approve the voice from ASR or metadata alone.

## 11. Tests

- Full suite: **891 passed**, 3 dependency warnings.
- Focused TTS/adapter suite before the live run: **88 passed**; the added
  planning-wiring test brought the focused Gemini file to 11 passed.
- Changed modules compile with `py_compile`.
- Added tests cover:
  - verified model, API version, voice, style, and request shape;
  - the selected male voice in factory/cache identity;
  - Arabic sentence chunking and audio concatenation;
  - quota error with one attempt and no fallback;
  - missing-key availability and typed failure;
  - Arabic `؟` sentence boundaries;
  - mixed Arabic/English term preservation;
  - English Kokoro selection remaining unchanged;
  - the existing Edge wrapper remaining available when explicitly selected.

## 12. Whiteboard synchronization

No renderer redesign was made. In the production path the deterministic
whiteboard provider synthesizes each scene's narration, probes the resulting WAV,
and uses the measured duration (plus the existing 0.25 s tail) for the scene.
That preserves timing from the actual audio rather than an estimate.

The long-form test is narration-only, so it does not include a whiteboard render.
No 30-minute video was generated or claimed.

## 13. Known limitations

- Free-tier quotas are account-specific; two requests worked, but this is not a
  claim of unlimited generation.
- The model has no documented native speech-rate control in this adapter; pace
  is guided only by the style string. No time-stretching was applied.
- Long-form stability beyond 3:45 was not tested.
- The chunk join uses trimming plus a fixed 180 ms pause. It is natural at the
  measured boundary, but different scripts may need listening review.
- ASR is weak on Egyptian dialect and cannot prove pronunciation quality.
- The production video pipeline was not run end-to-end for a 30-minute lesson.

## 14. Playback

```bash
ffplay -autoexit /mnt/data/AI-Video-Generation/artifacts/audio_quality/gemini-egyptian-tts-integration-v1/gemini-arabic-longform.wav
```

Artifacts:

```text
artifacts/audio_quality/gemini-egyptian-tts-integration-v1/
  gemini-arabic-longform.wav
  gemini-arabic-longform-take1-176s.wav
  metadata.json
  report.json
  script.txt
  chunks.json
  asr.json
  asr-spotchecks.json
```

## 15. Status

`AUDIO_GENERATED_HUMAN_LISTENING_REQUIRED`

No production approval is claimed. The integration is complete enough for
human listening and review; any final approval depends on that review.
