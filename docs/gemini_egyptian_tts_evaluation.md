# Gemini 3.8 Flash TTS — Egyptian Arabic Evaluation

**Date:** 2026-11-21 (isolated evaluation); 2026-11-22 (integration follow-up)  
**Repository:** `/mnt/data/AI-Video-Generation`  
**Branch:** `integration/full-team-integration`  
**HEAD:** `b99c481` (unchanged; no commits or pushes)  
**Evaluation directory:** `artifacts/audio_quality/gemini-egyptian-tts-v1/`

**Final status:** `AUDIO_GENERATED_HUMAN_LISTENING_REQUIRED`

## 1. Official model and API verification

Official documentation checked:

- https://ai.google.dev/gemini-api/docs/pricing
- https://ai.google.dev/gemini-api/docs/speech-generation
- https://ai.google.dev/gemini-api/docs/rate-limits
- https://aistudio.google.com/

Verified:

- `gemini-3.8-flash-tts` is a documented Gemini Developer API TTS model.
- The TTS guide lists **Egyptian Arabic** as supported for both
  `gemini-3.8-flash-tts` and `gemini-3.8-flash-lite-tts`.
- The pricing page lists the TTS **Free Tier input and output as free of
  charge**. Paid Tier prices are $0.50 / 1M text tokens and $9.00 / 1M audio
  tokens through 2026-12-31, equivalent to about $0.00225 per 10 s of audio.
- The model returns complete 24 kHz mono 16-bit WAV on unary requests.
- The API accepts `speech_config: [{"voice": ...}]` for single-speaker audio.
- The voice catalog, filtered to `ar-EG`, returned **92 voices** with Egyptian
  accent metadata.
- Exact free-tier RPM/RPD/TPM values are not printed on the public rate-limits
  page; the page directs users to the active AI Studio rate-limit dashboard.
  No quota error occurred in this test.

## 2. Free-tier result

The test used `GEMINI_API_KEY` from the existing local `.env`. The key was
never printed, logged, or written to an artifact.

- No billing upgrade, paid endpoint, or account setting was changed.
- Three short requests were made: one initial request plus the two permitted
  comparison requests.
- All three succeeded without quota or authentication errors.
- The documented TTS Free Tier is free of charge for input and output.
- The API key alone does not expose the project's billing status, so "billing
  is disabled" cannot be independently proven from this test. What is proven:
  the documented free-tier TTS model was used and no paid endpoint was called.

## 3. Voice selection

The voice catalog was filtered to `language_code=["ar-EG"]`; 92 voices were
returned. Selected voices:

| Label | Voice ID | Catalog description |
|---|---|---|
| Male instructional | `ar-eg-training-8` | 30-year-old Instructional Video Host from Egypt; warm and engaging |
| Female tutor | `ar-eg-tutor-11` | 46-year-old Writing Tutor from Egypt; engaging and empathic |

A third request reused `ar-eg-training-8` with a style instruction to say the
English phrase as the Arabic term `تعلم الآلة`.

## 4. Generated audio

Exact input script (same for all three):

> خلينا نفهم مع بعض يعني إيه Machine Learning. تخيل إن عندك برنامج عايزه
> يتعلم يفرق بين صور القطط وصور الكلاب. بدل ما تكتب له كل القواعد بنفسك،
> إنت بتديله أمثلة كتير، وهو بيبدأ يلاحظ الأنماط والعلاقات الموجودة في
> البيانات. ومع الوقت، يقدر يستخدم اللي اتعلمه علشان يتوقع إذا كانت الصورة
> فيها قطة ولا كلب. ودي ببساطة الفكرة الأساسية من تعلم الآلة.

Script SHA-256:
`c89f5066b1d6098521ef3863ecef7e085235fbe4121d3eb1fd2a834df2e83a6b`

| Sample | Voice | Duration | Generation | Sample rate | Channels | SHA-256 |
|---|---|---:|---:|---:|---:|---|
| `voice-training-8.wav` | `ar-eg-training-8` | 25.640 s | 10.341 s | 24 kHz | mono | `7ba0ab5787006adfbb399969bd6ce905009caaf1822102bd83e33f2440e5a6d9` |
| `voice-tutor-11.wav` | `ar-eg-tutor-11` | 27.920 s | 9.731 s | 24 kHz | mono | `cb17f17b6624ffac9c19eb960deadc2a6eb46e7b1ea4b5e4662c4640960fb40b` |
| `voice-training-8-arabic-term.wav` | `ar-eg-training-8` + Arabic-term style | 26.320 s | 9.610 s | 24 kHz | mono | `a56bf820c96dc8881993efd4175b4de3bad5da19c4e09ae3e88b209fd20df182` |

All files are valid 16-bit PCM WAV, 24 kHz mono, and fully decodable.

Audio measurements:

| Sample | Silence | Max pause | RMS | Peak | Clipping |
|---|---:|---:|---:|---:|---:|
| training-8 | 24.8% | 0.72 s | −18.68 dBFS | −1.72 dBFS | 0 |
| tutor-11 | 25.3% | 0.64 s | −17.98 dBFS | −1.67 dBFS | 0 |
| training-8 Arabic-term style | 24.6% | 0.70 s | −19.23 dBFS | −0.97 dBFS | 0 |

Measured speech rate over the 61-word script is 2.18–2.38 words/s, which is
moderate and suitable for teaching, pending listening.

## 5. ASR diagnostics

`faster-whisper small` Arabic was used only as a diagnostic, not as a quality
judge.

### training-8

> خليني نفهم مع بعض يعني إيه ماشين لورننج تخيل إن عندك برنامج عايزه يتعلم
> يفرق بنصور الأطت وصور الكلاب بدل ما تكتب له كل القوات بنفسك انت بتديله
> أمسلة كتير وهو بيبدأ يلاحظ الأنماط والعلاقة الموجودة في البيانات ومع الوقت
> يقدر يستخدم لتعلمه علشان يتوقع إذا كانت الصورة فيها أطة ولا كلب وده ببسطة
> الفكرة الأساسية من تعلم الإعلة

Observed issues: `خليني` vs `خلينا`; `Machine Learning` appears in English
(`ماشين لورننج`); `بنصور الأطت` vs `بين صور القطط`; `القوات` vs `القواعد`;
`أمسلة` vs `أمثلة`; `الإعلة` vs `الآلة`.

### tutor-11

> خلينا نفهم مع بعض يعني اي مشيين لرننج اتخيل ان عندك برنامج عايزوا يتعلم
> يفرق بين صور الأطت وصور الكلاب بدل ما تكتب له كل القواعد بنسك انت بتديله
> امسيلا كتير وهو بيبدأ يلاحظ الانماط والعلاقات اللي موجودة في البيانات ومع
> الوقت يقدر يستخدم اللي تعلمه علشان يتوقع اذا كانت الصورة فيها قطة ولا كلب
> ودي بساطة الفكرة الأساسية من تعلم العالة

Observed issues: `Machine Learning` in English; `بنسك` vs `بنفسك`;
`امسيلا` vs `أمثلة`; `العالة` vs `الآلة`. The opening `خلينا نفهم` is closer.

### training-8 with Arabic-term style

> خلينا نفهم مع بعض يعني اي مشيين لرننج ... ودي بساطة الفكرة الأساسية من
> تعلم العالة

The style instruction did **not** replace the English term. The ASR still
contains an English-shaped “Machine Learning”. Other ASR divergences include
`الاناط` vs `الأنماط`, `اطة` vs `قطة`, and `العالة` vs `الآلة`. The model treats
`text` as a verbatim transcript; a style field cannot rewrite the transcript.
The approved mixed-script policy keeps standard English terms, so no rewrite is
required. An Arabic-only script (for example `تعلّم الآلة`) works only when the
transcript itself is Arabic-only.

ASR is not authoritative for dialect or exact pronunciation; it is used only to
confirm intelligible connected speech and to flag gross word errors.

## 6. Egyptian dialect, naturalness, and expression

What can be said from metadata and ASR:

- All samples are Arabic speech with Arabic language probability 1.0.
- The selected voices are documented `ar-EG` Egyptian voices.
- Speech is connected and intelligible at a moderate duration.
- Both voices have style metadata for warm, educational delivery.
- No clipping and reasonable pauses.

What requires human listening:

- Whether the accent is genuinely Egyptian rather than generic Arabic.
- Whether `خلينا`/`النهارده` and the technical words are pronounced naturally.
- Whether the male/female voices sound warm rather than acted.
- Whether the ASR substitutions reflect real TTS errors or ASR errors.
- Whether the English term is acceptable or must be replaced in the script.

The user selected the male voice after listening to the short samples. The
3 minute 45 second integration take is a new recording and has not yet been
approved.

## 7. Limitations for long-form narration

- The isolated evaluation used a single short paragraph (25–28 s). Long-form
  stability was not tested there; the follow-up generated 225.24 s.
- At evaluation time the project still had an Arabic-only narration rule. The
  samples speak `Machine Learning` in English. The approved follow-up policy
  now allows standard English technical terms inside Egyptian Arabic, so this
  is no longer treated as a defect. Edge still uses the deterministic glossary.
- No SSML/phoneme pronunciation control was used; the model is prompt/style
  driven.
- Free-tier limits are account-specific and not published as fixed RPM/RPD on
  the docs page; the long-form test planned two requests and made two.
- Human listening of the original three samples was completed by the user; the
  long-form take remains **PENDING** human review.

## 8. Reproducible test script

`scripts/run_gemini_egyptian_tts_eval.py` reads `GEMINI_API_KEY` from the
environment or local `.env`, makes at most three short requests, refuses to
overwrite an existing output directory, and writes WAV + metadata + page.

```bash
PYTHONPATH=src .venv/bin/python scripts/run_gemini_egyptian_tts_eval.py \
  --output-dir artifacts/audio_quality/gemini-egyptian-tts-v1-run2 \
  --requests 3
```

Do not run it with a paid billing setup. The existing artifact directory was
not overwritten.

## 9. Comparison page

```bash
cd artifacts/audio_quality/gemini-egyptian-tts-v1
python -m http.server 8770
# http://127.0.0.1:8770/
```

The page includes:

- Three playable samples with the exact input script.
- Model and voice IDs, style, duration, sample rate, file hash.
- 8 rating dimensions: Egyptian authenticity, word pronunciation, consonants,
  naturalness, expression, pace, English-term handling, overall.
- Incorrect-word and comments fields.
- No automatic winner.
- Browser smoke test: 3 cards, 3 audio players, 3 forms, zero console errors.

Human listening is **PENDING**.

## 10. Is another test justified?

The original recommendation was to test an Arabic-only script and then a short
connected lesson. The user listened to the samples and selected
`ar-eg-training-8`; the follow-up integration and 3–5 minute test are recorded
in section 15 and in
[`docs/gemini_arabic_tts_integration_report.md`](gemini_arabic_tts_integration_report.md).

The Arabic language policy now permits standard English technical terms inside
Egyptian Arabic narration. Gemini receives the canonical mixed script; the
deterministic English-to-Arabic glossary remains the Edge behavior and can still
be selected explicitly.

## 11. Validation

- All three WAV files decode and contain speech (ASR language `ar`, probability
  1.0).
- No clipping; peak levels −1.72, −1.67, and −0.97 dBFS.
- HTML page browser smoke test: 3 cards, 3 audio players, 3 forms, zero console
  errors.
- `compileall` and `node --check eval.js` pass.
- Full project suite: **877 passed**, 3 dependency warnings, run before this
  evaluation image; no production code was changed by this mission.

## 12. Production status at evaluation time

**No production integration in the isolated evaluation.** The default Arabic
narrator, dictionary, renderer, English path, and frontend were not changed.

- No provider fallback was added.
- No API key or `.env` content was exposed.
- No paid billing, upgrade, or paid endpoint was used.
- No 30-minute video was generated.

The later integration changes only the Arabic selection; see section 15.

## 13. Exact audio path and play command

Primary sample:

```text
/mnt/data/AI-Video-Generation/artifacts/audio_quality/gemini-egyptian-tts-v1/voice-training-8.wav
```

Play with:

```bash
ffplay -autoexit /mnt/data/AI-Video-Generation/artifacts/audio_quality/gemini-egyptian-tts-v1/voice-training-8.wav
```

If `ffplay` is unavailable, open the HTML page and use the browser player.

## 14. Final status

`AUDIO_GENERATED_HUMAN_LISTENING_REQUIRED`

The provider generated valid, intelligible Arabic speech on the documented free
tier. It is **not** production-approved. The original Arabic-only test script
spoke “Machine Learning” in English; the integration follow-up adopts the
approved mixed-script policy instead of rewriting every technical term.

## 15. Integration follow-up (2026-11-22)

The selected male voice `ar-eg-training-8` is now the Arabic provider through
`narrator_ar: gemini_tts`. English Kokoro is unchanged. The long-form test
produced **225.24 s** of valid 24 kHz mono audio in two chunked requests, with
no retry and no fallback.

- Audio:
  `artifacts/audio_quality/gemini-egyptian-tts-integration-v1/gemini-arabic-longform.wav`
- Metadata:
  `artifacts/audio_quality/gemini-egyptian-tts-integration-v1/metadata.json`
- Integration report:
  [`docs/gemini_arabic_tts_integration_report.md`](gemini_arabic_tts_integration_report.md)
- ASR remains diagnostic only; human listening is still **PENDING**.
- No 30-minute video was generated.
