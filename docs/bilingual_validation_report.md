# Bilingual Validation Report — English and Egyptian Arabic

**Date:** 2026-11-20
**Languages:** `en`, `ar-EG`
**Planning:** OpenCode Go / `deepseek-v4.1-flash`
**Primary English TTS:** Kokoro `af_heart`
**Primary Arabic TTS:** edge-tts `ar-EG-SalmaNeural`

## 1. Language architecture

- Canonical language module: `core/languages.py`.
- API/job validation rejects unsupported values; `ar` is accepted only as a
  legacy alias for `ar-EG`.
- Language persists in job records, lesson preferences, scene contracts,
  long-form plans/manifests/quality reports, and cache keys.
- Planning prompts include explicit Egyptian Arabic dialect guidance; scripts
  must not be word-for-word translations.
- Scene cache key includes `scene.language`; planning fingerprints include the
  language through the planner request; long-form plan digest includes it.
- Short-form and long-form resume both preserve the submitted language.

## 2. Frontend

- Narration language selector with exactly two options:
  - English (`en`)
  - `العربية المصرية` (`ar-EG`, RTL option label)
- Selection persists in `localStorage["lecture-job-language"]`, is shown in the
  review panel and job details, and is sent as `language` in `POST /api/jobs`.
- Unsupported values return HTTP 400.
- Browser test: uploaded a PDF, selected `ar-EG`, and confirmed the selector and
  review UI; the final Arabic MP4 confirms the backend path.
- `[hidden]` CSS bug fixed so long-form-only fields actually hide.

## 3. Egyptian Arabic TTS

Selected: **edge-tts `ar-EG-SalmaNeural`**, 24 kHz mono MP3, no API key, online.
Measured sample: 10.8 s; 12/12 short requests succeeded; RTF 0.26–0.65.
Bounded retries were added after intermittent `NoAudioReceived`.

Fallback: Piper `ar_JO-kareem-medium` (offline, 22.05 kHz) is **MSA/Jordanian**,
not Egyptian; it is not used as the Egyptian primary.

Rejected: Google Cloud (`ar-XA` MSA only), OpenAI TTS (no dialect), ElevenLabs
(no `ar-EG`), MMS-TTS (MSA, non-commercial), XTTS-v2 (non-commercial, heavy).
Commercial caveat: edge-tts Edge Read Aloud has no documented commercial license
grant; Azure AI Speech `ar-EG-SalmaNeural` is the licensed equivalent.

## 4. Arabic speech normalization

`speech_text_v2` adds Arabic forms for fractions (`1/2` → نصف, `3/4` → ثلاثة
أرباع), roots, powers, percentages, coordinates, and operators. Identifiers and
equations remain in standard notation. English behavior is unchanged.

Arabic pacing uses a measured word-rate profile. The stable Edge TTS rate for
natural Egyptian Arabic prose is ≈1.58–1.70 words/s. Scripts budget at 1.6
words/s, require at least 95% of the allowed range, cap short scenes at three
key points, and run a deterministic compaction pass if the model overshoots.
Long-form chapters rebalance their runtime targets against already measured
chapters, so the final total is driven by real audio rather than static word
estimates.

## 5. Arabic RTL rendering

- Installed `arabic-reshaper` and `python-bidi`; Pillow in this environment has
  Raqm, so logical text is passed to Pillow with `direction="rtl"` and
  `language="ar"` to avoid double-shaping.
- Noto Naskh Arabic is selected for pure Arabic scenes; equations keep mono
  DejaVu.
- Mixed Arabic/English elements use a dual-script face (FreeSerif) because the
  installed Noto Arabic families have no Latin glyphs. This prevents tofu boxes
  around terms such as `numerator`, `denominator`, and `equivalent fractions`.
- Per-element `language`, `direction`, `alignment`, `semantic_role`, and
  `explanation` are supported by both runtime and planning contracts, with
  automatic inference when omitted.
- Diagram labels are re-fonted from their own text, so `3/4` no longer inherits
  an Arabic-only face.
- Arabic titles and body text are right-aligned; bullets move to the right;
  progressive character slicing is disabled for Arabic to preserve joining.
- Hard-coded English fraction-bar captions are localized in Arabic mode.
- English source section titles are suppressed in Arabic video footers.
- Equations remain in LTR boxes and are not reversed.

## 6. Real benchmark results

### Mixed-script evidence

- Synthetic frame set:
  `artifacts/provider_validation/mixed_script_sample_v1/frames/`
- Real Arabic chapter frames:
  `artifacts/provider_validation/mixed_script_v4h_20261120/frames/`
  and `artifacts/provider_validation/mixed_script_v4i_20261120/frames/`
- The real frames show `fraction`, `numerator`, `denominator`,
  `equivalent fractions`, and equations inside right-aligned Arabic layouts.
  Equations stay LTR; diagram labels such as `3/4` render correctly.
- Detailed implementation notes: `docs/mixed_script_rendering.md`.

### English

| Milestone | Job | Actual | Status |
|---|---|---:|---|
| 5 min historical | `longform-5min-v5-20261120` | 284.513 s | warning |
| 10 min historical | `longform-10min-v3-20261120` | 570.205 s | warning |
| 30 min historical | `longform-30min-v4-20261120` | 1661.372 s | historical failure |
| **30 min v5 (new)** | `longform-en-30min-v5-20261121` | **1804.273 s** | **duration pass** |
| 5 min v6 (previous audio) | `longform-en-5min-v6-20261120` | 294.313 s | duration pass |
| **5 min v7 (new audio)** | `longform-en-5min-v7-20261120` | **291.413 s** | **duration pass** |
| 10 min v4 (previous audio) | `longform-en-10min-v4-20261120` | 593.505 s | duration pass |
| **10 min v5b (new audio)** | `longform-en-10min-v5b-20261120` | **599.604 s** | **duration pass** |
| **5 min visual-polish v1** | `visual-polish-en-5min-v1-20261121` | **293.837 s** | **duration pass; 1280×720/24** |

### Egyptian Arabic

| Milestone | Job | Actual | Delta | Status |
|---|---|---:|---:|---|
| 36 s sample | `arabic-eg-sample-v5-20261120` | 28.266 s | — | pass (OCR warning) |
| 5 min v2 | `longform-ar-5min-v2-20261120` | 357.613 s | +57.613 s | failed duration |
| 5 min v3 | `longform-ar-5min-v3-20261120` | 353.312 s | +53.312 s | failed duration |
| 5 min v4e | `longform-ar-5min-v4e-20261120` | 240.613 s | −59.387 s | failed duration |
| 5 min v4f | `longform-ar-5min-v4f-20261120` | 268.712 s | −31.288 s | failed duration |
| 5 min v4i (previous audio) | `longform-ar-5min-v4i-20261120` | 301.613 s | +1.613 s | duration pass |
| **5 min v5 (new audio)** | `longform-ar-5min-v5-20261120` | **291.812 s** | **−8.188 s** | **duration pass** |
| 10 min v1 (previous audio) | `longform-ar-10min-v1-20261120` | 601.504 s | +1.504 s | duration pass |
| **10 min v2 (new audio)** | `longform-ar-10min-v2-20261120` | **595.785 s** | **−4.215 s** | **duration pass** |
| 30 min v1 historical | `longform-ar-30min-v1-20261120` | 4/30 chapters | — | failed at ch05; superseded |
| **30 min v2 (new)** | `longform-ar-30min-v2-20261121` | **1803.271 s** | **+3.271 s** | **duration pass** |
| **5 min visual-polish v1** | `visual-polish-ar-5min-v1-20261121` | **309.536 s** | **+9.536 s** | **duration pass; 1280×720/24** |

Arabic sample MP4:
`artifacts/jobs/arabic-eg-sample-v5-20261120/final/final.mp4`
(694,864 bytes, SHA-256 `729e4301…abe7e`), H.264 640×360 12 fps, AAC 48 kHz
stereo, decode zero errors, mean −25.8 dB / peak −7.2 dB.

English 5-minute v6 MP4:
`artifacts/jobs/longform-en-5min-v6-20261120/final/final.mp4`
(6,604,920 bytes, SHA-256
`cb2333b442fe49e9da3216942906c2a34a0afe33a7c912f8d658b42b4996edde`),
294.313 s, 5 chapters / 15 scenes, full decode zero errors,
`duration.total` pass.

English 10-minute v4 MP4:
`artifacts/jobs/longform-en-10min-v4-20261120/final/final.mp4`
(13,332,333 bytes, SHA-256
`214237766ca82468d4d3150a32ecb15f4cc7f441181916421fee052783d2d0ac`),
593.505 s, 10 chapters / 30 scenes, full decode zero errors,
`duration.total` pass; quality warning because 6 provenance records need
review.



English 30-minute v5 MP4 (fresh):
`artifacts/jobs/longform-en-30min-v5-20261121/final/final.mp4`
(40,451,663 bytes, SHA-256
`abb356113844bd035d170e68d7996837dffa32c1e93750455252f22867b760f5`),
1804.273 s, 30 chapters / 89 scenes, full decode zero errors, duration pass.

Arabic 30-minute v2 MP4 (fresh):
`artifacts/jobs/longform-ar-30min-v2-20261121/final/final.mp4`
(37,938,510 bytes, SHA-256
`c36ceb5c863cc9cf20154cbec8c56efbeb9ef6d66e855a6d2d64402eacc90352`),
1803.271 s, 30 chapters / 90 scenes, full decode zero errors, duration pass.

Arabic 5-minute v5 MP4 (new audio):
`artifacts/jobs/longform-ar-5min-v5-20261120/final/final.mp4`
(6,091,032 bytes, SHA-256
`9f58bdcf4bfb5e247841ece8ab8408573ec1ef333efbb62244d485d9beb581be`),
291.812 s, 5 chapters / 15 scenes, full decode zero errors, duration pass.

Arabic 10-minute v2 MP4 (new audio):
`artifacts/jobs/longform-ar-10min-v2-20261120/final/final.mp4`
(12,634,205 bytes, SHA-256
`54a444bb4fbe829df7c02f21912acc51f50c73f16bb136869a0afdab767416ff`),
595.785 s, 10 chapters / 29 scenes, full decode zero errors, duration pass.


English 10-minute v5b MP4 (new audio):
`artifacts/jobs/longform-en-10min-v5b-20261120/final/final.mp4`
(13,443,725 bytes, SHA-256
`e559d35ff8926d2395ec2042eb11f8a4ce654c34fadb2060f5cccb82a4c42abd`),
599.604 s, 10 chapters / 30 scenes, full decode zero errors, duration pass.

English 5-minute v7 MP4 (new audio):
`artifacts/jobs/longform-en-5min-v7-20261120/final/final.mp4`
(6,567,150 bytes, SHA-256
`3b59125c9723abff4f780ae20255609538e1817fb727ff6e687edb580d224b89`),
291.413 s, 5 chapters / 15 scenes, full decode zero errors, duration pass.

Arabic 5-minute v4i MP4:
`artifacts/jobs/longform-ar-5min-v4i-20261120/final/final.mp4`
(6,188,144 bytes, SHA-256
`3de6632310efa587183ec9785576ab6f8de3cba5c41f750cd5d64be8446ffaaa`),
301.613 s, H.264 640×360 12 fps, AAC 48 kHz stereo, full decode zero errors,
mean −19.5 dB / peak −1.5 dB, 5 chapters / 15 scenes, A/V duration difference
0.076 s. Quality status is `warning` only because two provenance records need
human review; `duration.total`, `media.decode`, `media.streams`, and
`audio.levels` all pass.

Arabic 10-minute v1 MP4:
`artifacts/jobs/longform-ar-10min-v1-20261120/final/final.mp4`
(12,270,199 bytes, SHA-256
`78113ade1da7d2e001f0b796d4047390f18bde2b951ef3cb3da2ccb0ac520e34`),
601.504 s, H.264 640×360 12 fps, AAC 48 kHz stereo, full decode zero errors,
mean −19.6 dB / peak −1.5 dB, 10 chapters / 30 scenes, A/V duration difference
0.063 s. `duration.total`, all chapter checks, `media.decode`, `media.streams`,
and `audio.levels` pass; the aggregate status is `warning` because 10
provenance records need human review.

Audio samples:
- `artifacts/tts_comparison/edge-ar-EG-salma.wav` / `.mp3`
- `artifacts/tts_comparison/kokoro-af_heart.wav`
- `artifacts/tts_comparison/piper-ljspeech-high.wav`
- `artifacts/tts_comparison/flite.wav`

## 7. Provenance

Arabic 5-minute v4i aggregate: 39 source-supported, 40 derived, 2 illustrative,
2 unsupported, 0 source-ID errors. The two unsupported records are an Arabic
equivalent-fractions example and a decimal-trailing-zero statement; they require
human review. The decimal-equivalence and spoken-arithmetic classifiers were
extended after that run, so later jobs should classify arithmetic of the form
`1.25 زائد 0.4 يساوي 1.65` and `0.5 زي 0.50` as derived.

Arabic 10-minute v1 aggregate: 10 unsupported records out of the reported
claims, mostly Arabic equivalent-fraction examples and circle
circumference/area calculations. They are flagged for human review; the run is
not marked provenance-clean.

English 5-minute v6 aggregate: 50 source-supported, 48 derived, 2 illustrative,
2 unsupported. The unsupported records are pedagogical elaborations
("each digit's position tells you its value" and "the answer is sixteen"), not
fabricated source claims.

Provenance classification now handles chained arithmetic equalities, spoken
Egyptian Arabic equality/addition words, decimal equivalence, and attaches
source context to true derived calculations instead of classifying them as
unsupported. False equations remain unsupported. Tests cover derived circle
formulas, false equations, diagram derivations, and spoken Arabic arithmetic.

## 8. Tests

```text
683 passed, 3 dependency-deprecation warnings
compileall: pass
node --check app.js / i18n.js: pass
git diff --check: pass
```

New tests: language normalization/rejection, PDF language validation, API
language rejection, Arabic speech normalization, Arabic shaping/RTL drawing,
mixed-script element metadata, dual-script font selection, explicit metadata
precedence, Edge TTS voice identity, Arabic pacing, script compaction, long-form
duration rebalancing, spoken Arabic arithmetic provenance, RTL caption
localization.

Browser verification: uploaded `foundations_math.pdf`, selected `العربية
المصرية` and 1800 seconds, and confirmed the review panel showed
`العربية المصرية` and `1800 s`. Screenshot:
`artifacts/provider_validation/browser_ar_1800_review_20261120.png`.

## 9. Limitations

- Arabic 5-minute v4i passes at 301.613 s (+1.613 s) and 10-minute v1 passes
  at 601.504 s (+1.504 s). Both quality statuses remain `warning` because
  provenance records need human review.
- Arabic 30-minute `longform-ar-30min-v1-20261120` failed at chapter 5 with an
  invalid semantic fraction-bar plan (`selected_partitions` exceeded
  `partitions`). Chapters 1-4 are preserved. The requested 30-minute video was
  not produced; it is **NOT RUN**, not passed.
- English 30-minute historical artifact is 1661.372 s (27:41), which is 7.7%
  short and fails the aggregate duration policy. It is preserved, not rewritten.
- edge-tts is online and has unresolved commercial terms; Azure is required for
  licensed production.
- Mixed-script frames show English terms embedded in right-aligned Arabic, but a
  few diagram placeholders and footer truncations still need human visual
  review. The 5/10-minute artifacts were rendered with renderer 5; a
  supplementary Arabic line containing ASCII digits/`×` rendered tofu. Renderer
  6 fixes the font selection and requires a fresh run for clean frames.
- 2 Arabic v4i and 10 Arabic 10-minute provenance records need human review;
  historical English 30-minute has 29 unsupported records.
- No human listening or pedagogical review has been performed.
