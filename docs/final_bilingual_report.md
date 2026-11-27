# Bilingual Long-Form Engineering Report

**Date:** 2026-11-20
**Repository:** `/mnt/data/AI-Video-Generation`
**Branch:** `integration/full-team-integration`
**HEAD:** `b99c481`
**Planning provider:** OpenCode Go / `deepseek-v4.1-flash`
**English TTS:** Kokoro `af_heart` (primary), Piper `en_US-ljspeech-high` (fallback)
**Arabic TTS:** edge-tts `ar-EG-SalmaNeural` (primary), Piper `ar_JO-kareem` (MSA fallback only)

## 1. Executive summary

The existing PDF → lesson plan → script → semantic whiteboard → deterministic
Pillow renderer → TTS → FFmpeg pipeline was preserved and extended. No second
pipeline, branch reset, history rewrite, or historical-artifact overwrite was
performed.

Delivered in this pass:

- Egyptian Arabic 5-minute fresh audio passes duration: **291.812 s vs 300 s**
  (−8.188 s).
- Egyptian Arabic 10-minute fresh audio passes duration: **595.785 s vs 600 s**
  (−4.215 s), with 10 chapters / 29 scenes, full decode, and audio levels
  verified.
- English 5-minute fresh audio passes duration: **291.413 s vs 300 s**
  (−8.587 s), with 5 chapters / 15 scenes, full decode, and audio levels
  verified.
- English 10-minute fresh audio passes duration: **599.604 s vs 600 s**
  (−0.396 s), with 10 chapters / 30 scenes, full decode, and audio levels
  verified.
- Edge chunk silence was trimmed and segmented English term pronunciation was
  added; the 134-word benchmark's segmented silence fell from 51.3% to 27.3%.
- Mixed Arabic/English whiteboard mode: per-element `language`, `direction`,
  `alignment`, `semantic_role`, and `explanation`; dual-script font fallback;
  English technical terms preserved inside RTL Arabic layouts.
- Duration calibration root causes fixed: contradictory prompt rates, missing
  minimum-length recovery, over-aggressive compaction, and static chapter
  allocation. Chapters now rebalance against measured completed media.
- Spoken Egyptian Arabic arithmetic and decimal-equivalence provenance
  classification.
- Browser verification of `العربية المصرية` + 1800 seconds in the review panel.

Still open:

- **Arabic 30-minute fresh run passes:** 1803.271 s vs 1800 s (+3.271 s),
  30 chapters / 90 scenes, full decode clean. The earlier fraction-bar failure
  is fixed.
- **English 30-minute fresh run passes:** 1804.273 s vs 1800 s (+4.273 s),
  30 chapters / 89 scenes, full decode clean. The historical 1661 s result is
  superseded.
- Edge TTS commercial licensing is unresolved; Azure AI Speech is the licensed
  equivalent and needs credentials.
- Human listening, visual, and pedagogical review is pending.

## 2. Architecture preserved

The following existing components remain the foundation:

- PDF ingestion/extraction and source excerpts.
- Lesson planner, script agent, semantic whiteboard agent, visual agent, and
  scene packager.
- Deterministic whiteboard compiler and Pillow renderer.
- Narration provider abstraction and speech normalization.
- FFmpeg assembly, loudness normalization, decode validation, quality report.
- FastAPI backend, static frontend, accounts/ownership/CSRF.
- Long-form chapter execution, checkpoints, resume, provenance.

Changes are additive contracts, prompts, calibration, and rendering behavior.

## 3. Language selection and API

- Canonical module: `core/languages.py`.
- Supported codes: `en`, `ar-EG`. `ar` is accepted only as a legacy alias.
- The website exposes exactly English and `العربية المصرية`.
- Both languages expose the same duration presets: 30 s, 1, 2, 5, 10, and 30
  minutes. The architecture caps long-form at 1800 s; durations beyond 30
  minutes are not currently supported.
- The selected language is validated by the API, persisted in the job record,
  included in the payload, and carried into planning, cache keys, scenes,
  long-form plans/manifests, quality reports, and resume.
- Browser evidence: uploaded a PDF, selected `ar-EG` and 1800 s, and confirmed
  the review showed `العربية المصرية` and `1800 s`.
  Screenshot: `artifacts/provider_validation/browser_ar_1800_review_20261120.png`.

## 4. Bilingual planning and content

- Egyptian Arabic prompts require natural dialect, not literal translation.
- English technical terms are preserved in Arabic narration and on screen.
- The deterministic long-form planner derives a terminology glossary from the
  source (`fraction`, `numerator`, `denominator`, ...). The glossary is passed
  to every chapter through style guidance, so decisions survive chapters and
  resume.
- Script prompt `1.4.15` enforces Arabic word budgets, requires genuine
  explanation or a worked example when narration is short, and adds spoken-style
  rules: natural Egyptian connectors, varied openings, sentence-length limits,
  and no textbook MSA filler.
- Semantic whiteboard prompt `2.0.8` preserves standard English terms, adds
  short Arabic clarifications, forbids translating equations/code/identifiers,
  and explicitly bounds `selected_partitions` by `partitions`.

## 5. Mixed-script rendering

See `docs/mixed_script_rendering.md` for the full design.

Key points:

- Planning and runtime contracts accept per-element language/direction/
  alignment/semantic-role/explanation metadata, with `auto` defaults for
  backward compatibility.
- Runtime inference is per element, not per scene.
- Pillow/libraqm handles Arabic shaping and bidi; logical text is not
  double-shaped.
- Pure Arabic uses Noto Naskh Arabic. Mixed Arabic/English uses a dual-script
  face (FreeSerif on this machine) because the installed Noto Arabic families
  have no Latin glyphs.
- Diagram labels are re-fonted from their own text so `3/4` no longer renders
  as tofu.
- Equations and code stay LTR; Arabic prose, bullets, captions, and labels are
  right-aligned.
- Renderer version `deterministic-whiteboard-6` invalidates old cached renders.
- Arabic long-form chapter overlays are disabled because the duplicated RTL
  footer often clipped.

Visual contact sheets:
`artifacts/provider_validation/contact_sheet_20261121/contact_sheet.png` (5/10 min)
and `artifacts/provider_validation/contact_sheet_30min_20261121/contact_sheet.png`
(30 min).

Real frames:

- `artifacts/provider_validation/mixed_script_v5_20261120/frames/`
- `artifacts/provider_validation/mixed_script_v7_20261120/frames/`
- `artifacts/provider_validation/mixed_script_v4h_20261120/frames/`
- `artifacts/provider_validation/mixed_script_v4i_20261120/frames/`
- `artifacts/provider_validation/mixed_numeric_fix_v6/frames/`

The v5/v7 frames were rendered by `deterministic-whiteboard-6` and show English
terms inside right-aligned Arabic, LTR equations, correct `3/4` labels, and no
footer overlay. Human visual review is still pending.

## 6. Audio quality and technical pronunciation

Dedicated report: `docs/audio_quality_report.md`.

Implemented:

- Versioned technical glossary `technical_terms_v1` with canonical spelling,
  spoken form, IPA metadata, aliases, and language.
- Whole-word, longest-first term recognition; identifiers are never rewritten.
- Egyptian Arabic narration is synthesized by Salma; recognized English terms
  are synthesized by an English voice (Aria) and stitched with matched loudness,
  8 ms fades, and a 60 ms pause.
- Acronyms are spelled (CNN → C N N), not transliterated.
- The Edge adapter no longer concatenates MP3 chunks with their embedded edge
  silence. Each chunk is converted to PCM, trimmed, and joined with a 140 ms
  sentence pause.
- Azure AI Speech SSML adapter with language switching is implemented and
  unit-tested; the real benchmark is **BLOCKED** until `AZURE_SPEECH_KEY` and
  `AZURE_SPEECH_REGION` are supplied.
- Automated audio audit: `scripts/audit_narration_audio.py`.
- Pronunciation benchmark: `scripts/run_audio_quality_benchmark.py`.

Before/after on the same 134-word mixed script:

| Strategy | Before trim | After trim |
|---|---:|---:|
| Salma single | 80.616 s, 31.8% silence | 77.530 s, 29.0% silence |
| Salma + Aria segmented | 120.744 s, 51.3% silence | 79.285 s, 27.3% silence |

The Arabic 5/10-minute v5/v2 videos used the historical segmented strategy. The
current default is `single`: one voice identity with no Salma+Aria switching;
it is not claimed to fix English pronunciation. See
`docs/natural_egyptian_narration_report.md`. All new 5/10-minute videos use
renderer 6. Results: Arabic 5 min 291.812 s, Arabic
10 min 595.785 s, English 5 min 291.413 s, English 10 min 599.604 s — all
duration passes with full decode. Arabic silence fell from ~30% / 1.58 s maximum
pause to ~26% / 1.16 s on the 10-minute run.

**Human listening is PENDING.** Automated metrics and a successful TTS request
do not prove dialect authenticity, naturalness, or English pronunciation.
The benchmark pronunciation table is explicitly UNVERIFIED.

A fixed human-evaluation benchmark and playable rating page were added:

- `artifacts/audio_quality/human-eval-v1b-20261121/index.html`
- `docs/final_voice_selection_report.md`

The earlier page compared Edge Salma, Edge Shakir, Ava/Emma multilingual, and
Salma+Aria segmented. The new same-voice benchmark excludes segmented synthesis
and is described in `docs/natural_egyptian_narration_report.md`. No winner is
selected automatically.

## 7. TTS providers and licensing

English:

- Kokoro `af_heart`: Apache-2.0 weights, offline, best free quality.
- Piper `en_US-ljspeech-high`: offline fallback.
- Flite: last-resort fallback.

Egyptian Arabic:

- edge-tts `ar-EG-SalmaNeural`: 24 kHz mono, online, no API key. The adapter
  retries transient `NoAudioReceived` failures three times and never falls back
  to an English voice.
- Piper `ar_JO-kareem`: Jordanian/MSA, not Egyptian. Technical fallback only.
- Azure AI Speech `ar-EG-SalmaNeural` is the licensed production equivalent.
  Credentials were not supplied, so it was not run.
- Edge Read Aloud has no documented commercial license grant. This is a product
  blocker for monetized use.

Details: `docs/tts_provider_report.md`.

## 8. Duration calibration

Measured v5 Arabic chapter balance:

| Chapter | Plan target | Runtime target | Measured |
|---|---:|---:|---:|
| ch01 | 69.315 | 69.315 | 63.360 |
| ch02 | 56.164 | 57.614 | 56.618 |
| ch03 | 58.904 | 60.761 | 63.360 |
| ch04 | 55.890 | 56.396 | 53.866 |
| ch05 | 59.726 | 62.796 | 64.362 |

Final fresh results:

| Language | 5 min | 10 min | 30 min |
|---|---|---|---|
| English | 291.413 s, −8.587 s | 599.604 s, −0.396 s | 1804.273 s, +4.273 s |
| Arabic | 291.812 s, −8.188 s | 595.785 s, −4.215 s | 1803.271 s, +3.271 s |

All are `duration.total` passes with full FFmpeg decode. Arabic 30 min has 30
chapters / 90 scenes; English 30 min has 30 chapters / 89 scenes.

Aggregate policy (unchanged): warning `max(10 s, 2%)`, failure `max(30 s, 5%)`.
Per-scene 3 s tolerance remains.

## 8.1 Visual-polish samples (2026-11-21)

Additional 1280×720/24 fps samples were generated to validate the new renderer
and assembly path. They are separate from the 5/10/30-minute parity matrix
above and do not replace those artifacts.

| Sample | Language | Requested | Actual | Path |
|---|---|---:|---:|---|
| Quick English | en | 45 s | 56.085 s | `artifacts/jobs/visual-polish-en-quick-v1-20261121/final/final.mp4` |
| Quick Arabic | ar-EG | 45 s | 48.405 s | `artifacts/jobs/visual-polish-ar-quick-v1-20261121/final/final.mp4` |
| Chaptered Arabic 5 min | ar-EG | 300 s | 309.536 s | `artifacts/jobs/visual-polish-ar-5min-v1-20261121/final/final.mp4` |

The Arabic 5-minute sample has 5 chapters / 15 scenes, 25.5% silence, 1.28 s
maximum pause, −19.25 dBFS RMS, full decode, and a visual verifier pass with no
footer or progress strip. Human listening and visual review remain PENDING.

Narration now defaults to a 0.95 speech-rate factor (5% slower) and the
structured spoken/visible narration split described in
`docs/natural_narration_redesign_report.md`.

## 9. Provenance

- Arabic 5 min v5: 2 unsupported; Arabic 10 min v2: 9 unsupported.
- English 5 min v7: 2 unsupported; English 10 min v5b: 11 unsupported.
- Arabic 30 min v2: 22 unsupported; English 30 min v5: 33 unsupported.
- Spoken Arabic arithmetic (`1.25 زائد 0.4 يساوي 1.65`) and decimal equivalence
  (`0.5 زي 0.50`) classify as derived when true. False equations remain
  unsupported.
- All unsupported records remain flagged for human review; the 30-minute quality
  reports are `warning`, not a clean provenance pass.
- Arabic v4i: 39 source-supported, 40 derived, 2 illustrative, 2 unsupported,
  0 source-ID errors.
- Unsupported v4i records: an Arabic equivalent-fractions example and a
  decimal-trailing-zero statement. Both are flagged for human review.
- Historical English 30-minute still has 29 unsupported records; not rewritten.

## 10. Visual quality

Verified:

- Mixed Arabic/English lines render without tofu.
- English terms remain LTR inside RTL Arabic.
- Equations remain LTR in dark boxes.
- Fraction labels `3/4`, `2/4` render correctly.
- Arabic bullets and text are right-aligned.
- No double shaping with Raqm.

Known visual issues:

- Some semantic diagrams render as empty rectangles/placeholders.
- Footer truncation/ellipsis is visible in some chapter frames; Arabic long-form
  overlays are now disabled for future runs.
- Historical 5/10-minute artifacts rendered with renderer 5 had one Arabic
  supplementary line with tofu digits/`×`. The fresh v5/v7/v2/v5b 5/10-minute
  videos use renderer 6 and do not show that defect in inspected frames.
- The 30-minute run exposed a semantic compiler failure at chapter 5: a
  fraction-bar plan supplied `selected_partitions` outside `0..partitions`.
  The chapter fails validation instead of drawing an incorrect fraction. A
  retry/clamping policy or a label-derived fraction correction is still needed
  before the 30-minute benchmark can complete.
- Human visual review of every chapter is pending.

## 11. Testing

```text
854 passed, 3 dependency-deprecation warnings
compileall: pass
node --check app.js / i18n.js: pass
git diff --check: pass
```

Added coverage includes language validation, Arabic normalization, RTL shaping,
mixed-script metadata, dual-script font selection, script compaction, long-form
duration rebalancing, spoken Arabic arithmetic provenance, and browser-visible
language selection.

## 12. Provider usage

| Run | Requests | List cost (USD) |
|---|---:|---:|
| English 5 min v7 | 50 | 0.0304 |
| English 10 min v5b | 100 | 0.0579 |
| Arabic 5 min v5 | 53 | 0.0351 |
| Arabic 10 min v2 | 102 | 0.0636 |
| English 30 min v5 | 304 | 0.1648 |
| Arabic 30 min v2 | 315 | 0.1836 |

Costs are OpenCode Go list estimates recorded by the provider adapter; they are
not invoices. The failed 30-minute partial did not write a final usage summary.

## 13. Benchmark matrix

| Language | 5 min | 10 min | 30 min | Beyond 30 min |
|---|---|---|---|---|
| English | **291.413 s (pass, −8.587 s)** | **599.604 s (pass, −0.396 s)** | **1804.273 s (pass, +4.273 s)** | Not supported (1800 s cap) |
| Egyptian Arabic | **291.812 s (pass, −8.188 s)** | **595.785 s (pass, −4.215 s)** | **1803.271 s (pass, +3.271 s)** | Not supported (1800 s cap) |

Unrun or failed cells are not marked PASS.

## 14. Blockers and human review

- Arabic and English 30-minute parity now passes with fresh full videos.
  The earlier Arabic fraction-bar failure is fixed at schema, prompt, and
  compiler levels; a planning-only regression was verified before the full run.
- Human listening review of Arabic dialect, prosody, and English term
  pronunciation is **PENDING**. The benchmark pronunciation table is
  UNVERIFIED.
- The Azure `ar-EG-SalmaNeural` SSML benchmark is **BLOCKED** on
  `AZURE_SPEECH_KEY` / `AZURE_SPEECH_REGION`; Edge remains experimental with
  unresolved commercial terms.
- Human visual review of renderer 6 frames, empty diagrams, and caption
  truncation.
- Human pedagogical review of scripts, examples, and provenance.

## 15. Git and data safety

- No commit, push, reset, clean, rebase, or branch switch.
- Historical artifacts preserved; every new benchmark uses a unique job ID.
- Generated media and model weights remain outside Git.
- Credentials are not present in reports or tracked files.

Final changed-path count and status are reported in the session response.
