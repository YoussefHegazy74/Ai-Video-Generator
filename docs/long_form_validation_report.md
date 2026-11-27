# Long-Form Validation Report

**Date:** 2026-11-20
**Scope:** 5, 10, and 30-minute chapter-based educational videos with local
Kokoro narration.
**Provider:** OpenCode Go / `deepseek-v4.1-flash` for planning.
**Renderer:** deterministic Pillow whiteboard; FFmpeg assembly.
**Status:** 5-minute and 10-minute milestones verified with real MP4s. The
30-minute milestone produced a real 27:41 MP4 and is **partially met**: duration
is 7.7% short of 1800 s because the authored source cannot support 30 minutes at
the measured voice pace without repetition or padding.

## Source material

The tests use a project-authored, deterministic workbook:

- `benchmarks/long_form/v1/source/foundations_math.pdf` (10 pages) for the
  5-minute and 10-minute lessons.
- `benchmarks/long_form/v1/source/foundations_math_30min_full.pdf` (30 pages,
  4,244 words) for the 30-minute lesson.
- Generator: `scripts/create_long_form_source.py` (`--extended`, `--split20`,
  `--split30`, `--full30`).

The workbook content is original project test material, not scraped text. It
has not been human-pedagogically reviewed.

## 5-minute milestone

| Field | Value |
| --- | --- |
| Job | `longform-5min-v5-20261120` |
| Requested | 300 s |
| Measured | **284.513 s** (4:44.5) |
| Delta | -15.487 s (5.2%, warning) |
| Chapters | 5 |
| Scenes | 11 |
| Narration | Kokoro `af_heart`, 4,367 characters, 284.33 s |
| MP4 | `artifacts/jobs/longform-5min-v5-20261120/final/final.mp4` |
| Bytes | 6,356,258 |
| SHA-256 | `964d2e5754b71d3c415059569debd19c5bfd0db3ba07127c1eccf82015dfa763` |
| Streams | H.264 640×360 12 fps; AAC 48 kHz stereo |
| Decode | Full FFmpeg decode, zero errors |
| Loudness | mean -18.2 dB, peak -1.5 dB |
| Quality | warning (total duration), no per-scene blocking failures |

Chapter durations: 64.96, 56.11, 60.93, 49.77, 52.69 s.

## 10-minute milestone

| Field | Value |
| --- | --- |
| Job | `longform-10min-v3-20261120` |
| Requested | 600 s |
| Measured | **570.205 s** (9:30.2) |
| Delta | -29.795 s (4.97%, warning; within the 5% failure limit) |
| Chapters | 10 |
| Scenes | 30 |
| Narration | Kokoro `af_heart`, 8,640 characters, 569.83 s |
| MP4 | `artifacts/jobs/longform-10min-v3-20261120/final/final.mp4` |
| Bytes | 12,834,966 |
| SHA-256 | `0b5d19c637aa058e0a2b0ef114b5c746c38084a6ba0a8b9ac873de8815b6309b` |
| Streams | H.264 640×360 12 fps; AAC 48 kHz stereo |
| Decode | Full FFmpeg decode, zero errors |
| Loudness | mean -18.2 dB, peak -1.3 dB |
| Quality | warning (total duration), no per-scene blocking failures |

The 10-minute lesson covers all ten workbook chapters; it is not the five-minute
lesson stretched. Chapter durations: 62.36, 57.69, 63.96, 49.28, 61.70, 51.03,
66.22, 53.35, 48.60, 55.96 s.

Frames were extracted at 10%, 50%, and 90% of every chapter under
`artifacts/long_form/longform-10min-v3-20261120/frames/`. Representative review
found readable boards and correct fraction/decimal/rate formulas. A flowchart
node-label overflow was found and fixed for subsequent runs.

## 30-minute milestone

| Field | Value |
| --- | --- |
| Job | `longform-30min-v4-20261120` |
| Source | 30-page full workbook (4,244 words) |
| Requested | 1800 s |
| Measured | **1661.372 s** (27:41.4) |
| Delta | -138.628 s (7.7%, **failed** the 5% aggregate limit) |
| Chapters | 30 |
| Scenes | 89 |
| Narration | Kokoro `af_heart`, 25,093 characters, 1660.32 s |
| MP4 | `artifacts/jobs/longform-30min-v4-20261120/final/final.mp4` |
| Bytes | 37,402,943 |
| SHA-256 | `302a197cdd26fc5db8e61030a5df05f01ff39399a04fce97470bc289be2d1ca3` |
| Streams | H.264 640×360 12 fps; AAC 48 kHz stereo |
| A/V duration delta | 0.127 s |
| Decode | Full FFmpeg decode, zero errors |
| Loudness | mean -18.2 dB, peak -1.3 dB |
| Quality | **failed** on total duration only; all chapters decoded and passed stream/audio checks |

The run is a genuine 30-chapter, 89-scene, source-grounded lesson covering
fractions, decimals, percentages, ratios, equations, coordinates, area, circles,
and speed. It is **not** a stretched 10-minute lesson. The shortfall is a source
density limitation: 4,244 authored words at the measured ~2.55 words/second
support about 27.7 minutes. No repetition, padding, or slowed audio was used.

Provenance aggregate: 326 source-supported, 240 derived, 9 illustrative, 29
unsupported, 0 source-ID errors. Sixteen unsupported records contain numeric
calculations (mostly π/area and coordinate derivations); they require human
review and are not presented as source facts.

Recovery: 30 chapters were generated across four process starts. Chapters 1-5
survived a chapter-6 label failure and were reused; final assembly was retried
after the loudness command exceeded the old 60 s timeout. No completed chapter
was regenerated.

## Duration contract

- Per-scene failure tolerance remains **3.0 s**; it was not changed.
- Long-form aggregate warning: **max(10 s, 2%)**.
- Long-form aggregate failure: **max(30 s, 5%)**.
- Long-form chapters pre-synthesize narration with the configured voice and use
  the measured WAV duration as the scene target.
- Short scenes are capped at 35 s for long-form chapters.

## Narration quality

- Kokoro `af_heart` at 24 kHz, speed 1.0.
- Speech normalization handles fractions, roots, powers, coordinate pairs,
  percentages, and units (`speech_text_v1`).
- Final assembly applies EBU R128 `loudnorm=I=-16:TP=-1.5:LRA=11`.
- Comparison samples: `artifacts/tts_comparison/kokoro-af_heart.wav`,
  `piper-ljspeech-high.wav`, `flite.wav`.
- **Human listening review is pending.** Automated metrics cannot establish
  naturalness.

## Recovery evidence

- 5-minute generation resumed after a chapter planning failure; completed
  chapters were preserved.
- 10-minute generation resumed across planner-contract failures; chapters 1-4
  were not regenerated when chapter 5 failed.
- 30-minute generation uses the same persisted state and per-chapter reuse.
- Cache invalidation is covered by unit tests for source/plan/provider changes.

## Known limitations

- 5-minute and 10-minute lessons are 5% and 5.0% under the requested duration;
  the aggregate quality gate reports warnings.
- 30-minute duration depends on content density; final delta is reported, not
  padded or retimed.
- Some VisualDesignAgent `exact_text` labels (e.g., “miles”, “hours”) appear as
  short supplementary bullets and add visual noise.
- Flowchart label fitting was corrected after the 10-minute run; the 30-minute
  run uses the corrected renderer.
- No human pedagogical or listening review has been performed.

## Egyptian Arabic verification

| Field | Value |
| --- | --- |
| Job | `arabic-eg-sample-v5-20261120` |
| Requested | 36 s |
| Measured | **28.266 s** |
| Language | `ar-EG` |
| TTS | edge-tts `ar-EG-SalmaNeural`, 24 kHz |
| MP4 | `artifacts/jobs/arabic-eg-sample-v5-20261120/final/final.mp4` |
| Bytes | 694,864 |
| SHA-256 | `729e43013d51a2612d469ef4e1f74182d54e2ae3666e9fd305e817688c7abe7e` |
| Streams | H.264 640×360 12 fps; AAC 48 kHz stereo |
| Decode | zero errors |
| Quality | warning (OCR page 3 only) |

The plan, objectives, scene title, and narration are Egyptian Arabic. The video
frame shows shaped RTL Arabic with a right-aligned heading and fraction diagram.
The legacy English source section title was suppressed for Arabic scene footers.

A 5-minute Arabic long-form job (`longform-ar-5min-v1-20261120`) is being
resumed after an edge-tts `NoAudioReceived` failure; retries and chapter resume
are enabled. English 5/10/30-minute artifacts are unchanged.

### Arabic limitations

- edge-tts is online and has unresolved commercial terms; Azure is the
  production-licensed equivalent.
- Piper Arabic is MSA/Jordanian, not Egyptian; it is not selected as primary.
- Arabic board text currently uses Noto Naskh Arabic and RTL alignment; mixed
  equations need human visual review.
- No human Arabic listening or pedagogical review has been performed.

### Egyptian Arabic 5-minute long-form

| Field | Value |
| --- | --- |
| Job | `longform-ar-5min-v2-20261120` |
| Language | `ar-EG` |
| Requested | 300 s |
| Measured | **357.613 s** (5:57.6) |
| Delta | +57.613 s (19.2%, **failed** the 5% aggregate limit) |
| Chapters | 5 |
| Scenes | 15 |
| TTS | edge-tts `ar-EG-SalmaNeural` |
| MP4 | `artifacts/jobs/longform-ar-5min-v2-20261120/final/final.mp4` |
| Bytes | 7,355,687 |
| SHA-256 | `526f8d1ca8dd6fd76b01c0002e2eab16207cc670069b8e0d96934b2ef0b322ee` |
| Streams | H.264 640×360 12 fps; AAC 48 kHz stereo |
| Decode | zero errors |
| Loudness | mean −19.5 dB, peak −1.5 dB |
| Quality | failed on duration; 13 provenance records need review |

The chapter plans, narration, board captions, bullets, and footer are Egyptian
Arabic. RTL shaping and right-aligned bullets work. Equations remain in
left-to-right boxes. The duration overrun is a script-length/pacing issue, not a
silent pad; the measured Edge voice pace is 1.4–1.66 words/s and the Arabic
script budget still produced 19% too much narration. Further work should lower
the Arabic per-scene word budget or split overlong Arabic chapters, not increase
the duration tolerance.
