# Narration Provider Evaluation and Selection

**Date:** 2026-11-21 (updated; original evaluation 2026-11-20)  
**Arabic provider update (2026-11-22):** Egyptian Arabic now defaults to Gemini
3.8 Flash TTS with `ar-eg-training-8` (`narrator_ar: gemini_tts`). The Edge
sections below are retained as the prior evaluation and remain selectable with
`narrator_ar: edge_tts`. See
[`docs/gemini_arabic_tts_integration_report.md`](gemini_arabic_tts_integration_report.md).

**Decision:** Kokoro-82M (`af_heart`) is the primary local English narrator.
Piper `en_US-ljspeech-high` is the offline English fallback. Flite remains a
last resort. The prior Egyptian Arabic default was `edge-tts`
`ar-EG-SalmaNeural`; Piper `ar_JO-kareem` is only an MSA fallback, not an
Egyptian voice.

## Why local neural TTS

The project already renders locally and must work without a paid account or
cloud key. Cloud TTS options (OpenAI, ElevenLabs, Google Cloud, Azure) provide
excellent quality but require credentials, billing, and network availability.
They are documented as future adapters, not enabled by default.

## Comparison

| Engine | License | Offline | Approx. install | Quality | RTF on this laptop |
| --- | --- | --- | --- | --- | --- |
| **Kokoro-82M `af_heart`** | Apache-2.0 weights | Yes | 311 MB model + 27 MB voices | Best free option | ~0.39-0.5 |
| **Piper `en_US-ljspeech-high`** | Engine GPL-3.0; LJSpeech voice public domain | Yes | 109 MB voice | Clear, flatter prosody | ~0.23 |
| edge-tts | Code LGPLv3; service/voices have no clear programmatic license | No | small | Very good | ~0.08 |
| espeak-ng | GPL-3.0 | Yes | 2 MB (data present) | Robotic | ~0.0015 |
| Coqui XTTS-v2 | Code MPL-2.0; weights non-commercial | Yes | ~2 GB + torch | Dated | Not installable on Python 3.14 |

Measured on the project laptop with the same educational paragraph:

| Voice | Audio duration | Wall time | Sample rate | Mean / peak |
| --- | --- | --- | --- | --- |
| Kokoro `af_heart` | 9.92 s | 5.17 s | 24 kHz mono | -24.7 / -6.5 dB |
| Piper `en_US-ljspeech-high` | 10.37 s | 3.09 s | 22.05 kHz mono | -17.9 / -0.0 dB |
| FFmpeg flite | 9.48 s | <1 s | 22.05 kHz mono | -19.9 / -2.1 dB |

Samples for human listening:
`artifacts/tts_comparison/kokoro-af_heart.wav`,
`artifacts/tts_comparison/piper-ljspeech-high.wav`,
`artifacts/tts_comparison/flite.wav`.

**Human listening review is pending.** Automated metrics cannot establish
naturalness.

## Mathematical speech

Kokoro and Piper do not understand LaTeX. `integrations/speech_text.py`
(`speech_text_v2`) converts:

- `1/5` → “one fifth”, `3/4` → “three quarters”
- `\frac{a}{b}` → “a over b”
- `x^2` → “x squared”, `x^3` → “x cubed”
- `\sqrt{25}` / `√25` → “the square root of 25”
- `(3,4)` → “3 comma 4”
- `×`, `*`, `÷`, `+`, `=`, `%` → spoken operators
- `km/h`, `mph`, `cm`, `kg` → spoken units

The normalized text is used only for audio; displayed narration is unchanged.
The version is part of the cache key so changing normalization invalidates
incompatible audio.

## Configuration

| Setting | Default | Environment |
| --- | --- | --- |
| Narrator (English/global) | `auto` (Kokoro → Piper → SAPI → flite) | `AIVG_TTS_NARRATOR` |
| Narrator (Arabic) | `gemini_tts` (`ar-eg-training-8`) | `AIVG_TTS_NARRATOR_AR` |
| Gemini TTS model | `gemini-3.8-flash-tts` | `AIVG_TTS_GEMINI_MODEL` |
| Gemini TTS voice | `ar-eg-training-8` | `AIVG_TTS_GEMINI_VOICE_AR` |
| Kokoro model | `models/kokoro/kokoro-v1.0.onnx` | `AIVG_TTS_KOKORO_MODEL_PATH` |
| Kokoro voices | `models/kokoro/voices-v1.0.bin` | `AIVG_TTS_KOKORO_VOICES_PATH` |
| Kokoro voice | `af_heart` | `AIVG_TTS_KOKORO_VOICE` |
| Kokoro speed | `0.95` effective (`1.0` baseline × 0.95 pace) | `AIVG_TTS_KOKORO_SPEED` |
| Narration pace | `0.95` (5% slower) | `AIVG_TTS_NARRATION_PACE_FACTOR` |
| Arabic pace override | inherits default | `AIVG_TTS_NARRATION_PACE_FACTOR_AR` |
| English pace override | inherits default | `AIVG_TTS_NARRATION_PACE_FACTOR_EN` |
| Piper model | `models/piper/en_US-ljspeech-high.onnx` | `AIVG_TTS_PIPER_MODEL_PATH` |
| Piper speaker | `0` | `AIVG_TTS_PIPER_SPEAKER` |
| Piper length scale | `1.0` | `AIVG_TTS_PIPER_LENGTH_SCALE` |

Models are downloaded separately; see `models/README.md`. They are ignored by
Git.

## Audio processing

Final long-form assembly applies EBU R128 loudness normalization
(`loudnorm=I=-16:TP=-1.5:LRA=11`) and AAC 160 kb/s at 48 kHz stereo. The quality
report records mean/peak dB, full decode, stream presence, and duration.

## Limitations

- Kokoro/Piper run on CPU; a 30-minute lesson takes several minutes to narrate.
- No human listening or pronunciation review has been performed.
- Cloud providers are not implemented because no credentials were supplied.
- Voice cloning and per-word timestamps are not supported.

## Egyptian Arabic narration (ar-EG)

### Candidate comparison

| Provider / voice | Egyptian dialect | Commercial licensing | Status |
|---|---|---|---|
| Azure `ar-EG-SalmaNeural` | Native Egyptian female | Azure terms; $15/1M neural chars, 0.5M free | Production adapter implemented; real run BLOCKED |
| Azure `ar-EG-ShakirNeural` | Native Egyptian male | Same as above | Available alternative |
| edge-tts `ar-EG-SalmaNeural` | Native Egyptian female | No documented programmatic/commercial grant | Experimental/current default |
| edge-tts `ar-EG-ShakirNeural` | Native Egyptian male | Same Edge caveat | Benchmark sample generated; male alternative |
| Piper `ar_JO-kareem` | Jordanian/MSA | Voice data unclear | Technical fallback only |
| Google Cloud Arabic | `ar-XA` MSA only | Commercial | Rejected: not Egyptian |
| OpenAI TTS | Arabic but no Egyptian locale | Commercial | Rejected: no dialect control |
| ElevenLabs | `ar` but no verified Egyptian locale | Commercial | Rejected: not validated |
| Multilingual Edge Ava/Emma | Supports `ar-EG` via auto-detect | Same Edge caveat | Comparison only; not assumed native Egyptian |

### Experimental default pending human evaluation: edge-tts `ar-EG-SalmaNeural`

- Microsoft Egyptian Arabic neural voice, 24 kHz mono MP3.
- No API key; `edge-tts` package, online only.
- Measured here: 10.8 s sample, 12/12 short requests succeeded; RTF 0.26–0.65.
- Weakness: the Edge Read Aloud service has no documented commercial license
  grant. For monetised production, use Azure AI Speech `ar-EG-SalmaNeural`
  (0.5M chars/month free tier, then roughly $15 per 1M characters).
- The adapter never falls back to an English voice. It retries transient
  `NoAudioReceived` failures up to three times, then raises a typed error.
- Per-sentence MP3 chunks are converted to PCM, edge silence is trimmed, and a
  140 ms sentence pause is inserted. Direct MP3 concatenation was the cause of
  1.0–1.6 s dead gaps between sentences in earlier videos.
- Historical segmented wrapper: technical English terms routed to
  `en-US-AriaNeural`; this changes speaker identity inside a sentence and is
  **no longer the default**. The current default is `single` voice. See
  `docs/natural_egyptian_narration_report.md` for same-voice experiments.

### Licensed production adapter: Azure AI Speech

- Implemented `AzureSpeechNarrator` in
  `integrations/narration_synthesizer.py`.
- Uses the documented REST endpoint with SSML. No vendor SDK is required.
- Supports `ar-EG-SalmaNeural` plus `en-US-AriaNeural`, or an optional
  multilingual voice with `<lang xml:lang="ar-EG">` and `en-US` spans.
- Credentials: `AZURE_SPEECH_KEY` and `AZURE_SPEECH_REGION`. They are read from
  the environment and never logged.
- Official pricing checked 2026-11-20: neural TTS $15 per 1M characters,
  free tier 0.5M characters/month, commercial use permitted under Azure terms.
  Treat pricing as a documented assumption, not a live billing quote.
- Microsoft's published language-support table lists no speaking-style support
  for the `ar-EG` Salma/Shakir neural voices. The adapter therefore does not
  send an unverified emotional `<mstts:express-as>` style. It sends rate-only
  `<prosody>` for the calmer pace and preserves delivery intent as metadata.
- **Real Azure benchmark is BLOCKED**: no credentials were supplied. The
  adapter and SSML are unit-tested; no audio is claimed from Azure.

### Fallback: Piper `ar_JO-kareem-medium`

- Offline, 22.05 kHz, 61 MB voice, RTF 0.22–0.38 in testing.
- Jordanian MSA, not Egyptian: it reads Egyptian colloquial spellings literally
  with MSA case endings. It is a technical fallback only.
- Voice-data license is unclear; do not treat it as a commercial clearance.

### Dedicated Egyptian models (2026-11-21)

| Model | License | Hosted status | Full-script sample |
|---|---|---|---|
| NAMAA-Egyptian-TTS (Chatterbox 0.5B) | MIT | Public GPU Space quota errors; CPU duplicate worked | **57.88 s generated** |
| VoiceTut-TTS (OmniVoice 0.6B) | Apache-2.0 | One short call succeeded, later `error/data:null` | Smoke only; full **BLOCKED_RUNTIME** |
| Egyptian Chatterbox fine-tune | Apache-2.0 | Demo `BUILD_ERROR` | **BLOCKED_HOSTED** |

Adapters are implemented in `integrations/hosted_egyptian_tts.py` and are
optional (`narrator_ar: namaa_space | voicetut_space`). They never fall back to
Edge. The current Arabic default is Gemini (`narrator_ar: gemini_tts`). Full
evaluation:
`docs/egyptian_tts_model_evaluation_report.md`.

### KemeTone — leading next-generation CPU candidate (2026-11-21)

`Rabe3/kemetone` is an 82M Kokoro/StyleTTS2 Egyptian fine-tune under
Apache-2.0. It includes an Egyptian G2P with `ج→g`, `ق→ʔ`, `ث→t`, `ذ→z`, and
`ظ→zˤ` plus exception lexicons.

Measured locally on CPU:

- Fixed 65-word core script: **23.95 s audio**, **14.64 s wall**, RTF ≈ 0.611.
- Edge Salma same script: 35.0 s; NAMAA: 19.54 s (too fast, peak 0.0 dBFS).
- Requires diacritized input; Latin/digits are unsupported.
- Single female voice, 24 kHz.
- The checkpoint needs a `weight_norm` key remap
  (`parametrizations.weight.original0/1` → `weight_g/weight_v`) for the current
  Kokoro runtime; without it the decoder produces noise. ASR verified the
  corrected sample contains connected Egyptian speech.

It is the leading candidate for listening, not production-approved. Full report:
`docs/egyptian_tts_next_generation_evaluation.md`.

### Rejected / not selected

- Google Cloud TTS: only `ar-XA` MSA, no Egyptian locale.
- OpenAI TTS: Arabic supported but voices optimised for English, no dialect.
- ElevenLabs: Arabic is supported, and the public voice library includes
  Egyptian-accent community voices, but there is no documented `ar-EG` locale
  in the TTS API and no Egyptian voice has been verified here. It is not
  integrated and remains BLOCKED_CONFIGURATION (no key; no account changes).
- MMS-TTS Arabic: generic/MSA, CC-BY-NC-4.0.
- XTTS-v2: non-commercial CPML, ~2 GB weights + torch, not Egyptian.
- Habibi-TTS EGY / Qwen3-TTS EGY: promising but 1.35–4.5 GB and not validated
  on this laptop; not introduced without measurement.

### Arabic speech normalization

`speech_text_v2` renders fractions (`1/2` → نصف, `3/4` → ثلاثة أرباع), roots
(`√25` → الجذر التربيعي لـ 25), powers (`x^2` → x تربيع), percentages
(`25%` → 25 في المية), and operators (`+`/`-`/`×`/`÷`/`=`) in Egyptian Arabic.
Variable names, equations, and code keep their standard LTR notation.

### Egyptian pronunciation lexicon (2026-11-21)

`egyptian_lexicon_v1` adds reviewed speech-only forms for everyday Egyptian
words. The production default is now `pronunciation_strategy: lexicon` (safe):

- `النهارده` → `إنَّهَارْدَة` (confirmed human report; Egyptian IPA
  `/il.na.haːɾ.da/`, `[ɪnːɑˈhɑɾdɑ]`).
- `دلوقتي`, `إزاي`, `عشان`, and `الفكرة` are reference-verified.
- Suspected forms such as `الطريقة`, `النتيجة`, and `محتاجين` are available only
  in `lexicon_extended` for listening evaluation.

Edge exposes no SSML phoneme API through the adapter, so spelling/diacritics are
the only lever; they cannot override MSA letter-to-sound rules for `ج` or `ق` if
the voice uses them. Azure's `<sub>`/`<phoneme>` path remains the licensed
option but is BLOCKED on credentials.

Benchmark:
`artifacts/audio_quality/egyptian-pronunciation-v2/`.  
Report: `docs/egyptian_pronunciation_quality_report.md`.

### Arabic sample

- `artifacts/provider_validation/arabic-eg-sample-v5/frames/`
- `artifacts/jobs/arabic-eg-sample-v5-20261120/final/final.mp4` (28.266 s)
- `artifacts/tts_comparison/edge-ar-EG-salma.wav` / `.mp3`
- **Human listening review is pending.**

### Arabic duration calibration

Measured chapter-level Edge TTS output on the real 5-minute runs:

| Run | Words | Video seconds | Words/s |
|---|---:|---:|---:|
| v3, chapter 1 | 119 | 75.946 | 1.57 |
| v4e, chapter 1 | 80 | 49.621 | 1.61 |
| v4e, chapter 2 | 69 | 43.882 | 1.57 |
| v4e, chapter 3 | 82 | 52.373 | 1.57 |
| v4i, chapter 1 | 108 | 63.360 | 1.70 |
| v4i, chapter 2 | 94 | 56.618 | 1.66 |
| v4i, chapter 3 | 96 | 63.360 | 1.52 |
| v4i, chapter 4 | 86 | 53.866 | 1.60 |
| v4i, chapter 5 | 106 | 64.362 | 1.65 |

The stable measured rate is about **1.58 words/s** for natural Egyptian Arabic
prose with sentence pauses. The script planner therefore budgets at **1.6
words/s**, requires at least 95% of the maximum word budget, and caps short
scenes at three key points. A deterministic compaction pass removes trailing
elaboration if a model response still exceeds the budget, then revalidates the
script. This is a length guard, not a voice-speed change. The separate
`narration_pace_v1` policy now defaults to a 0.95 speech-rate factor (5% slower),
so Edge receives `rate="-5%"`, Kokoro `speed=0.95`, and Piper
`length_scale=1.052632`. No audio is time-stretched and pitch is unchanged.

The aggregate long-form acceptance policy is unchanged:

- warning when `|delta| > max(10 s, 2%)`
- failure when `|delta| > max(30 s, 5%)`

