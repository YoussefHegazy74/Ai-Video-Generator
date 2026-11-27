# Video Visual Polish — Engineering Report

**Date:** 2026-11-21  
**Branch:** `integration/full-team-integration`  
**HEAD:** `b99c481` (unchanged; no commits or pushes)  
**Parallel mission:** Natural Narration Redesign continues independently in the
same working tree with strict file ownership.

## 1. Agent assignments and ownership

| Agent | Role | Owned files |
|---|---|---|
| Agent A | Renderer and layout | `integrations/deterministic_whiteboard_provider.py` (renderer regions only), `whiteboard/board_layout.py`, `whiteboard/layout_contract.py`, `whiteboard/text_metrics.py`, `tests/unit/test_whiteboard_visual_polish.py` |
| Agent B | Animation and assembly | `video/assembly.py`, `core/constants.py` (transition enum), `config/video_generation.yaml`, `tests/unit/test_assembly_transitions_polish.py` |
| Agent C | Narration pace | `integrations/narration_pace.py`, `tests/unit/test_narration_pace.py` |
| Agent D | Visual QA | `scripts/verify_visual_polish.py`, `scripts/run_visual_polish_benchmark.py`, `tests/unit/test_visual_polish_qa.py`, `artifacts/visual_quality/video-visual-polish-v1/` |
| Team Lead | Integration | narration contracts, prompt/schema, provider factory, cache keys, docs, final samples |

The detailed ownership plan is
`artifacts/mission_completion/parallel_missions_ownership.md`.

## 2. Removed overlays and their source

### Assembly footer

`VideoAssemblyService._create_scene_overlay()` drew:

- An opaque dark navy rectangle over the bottom `max(54, height // 10)` pixels.
- A chapter/section title line.
- `Scene X of Y` at the right edge.
- A dark-blue progress strip when `show_progress` was enabled.

At 640×360 the minimum bar height was 54 px, i.e. 15% of the frame.

Current behavior:

- `AssemblyOptions.show_scene_titles` defaults to `False`.
- `AssemblyOptions.show_progress` defaults to `False` and is a no-op.
- The overlay is only added when `show_scene_titles` is explicitly true.
- The legacy opt-in overlay is a compact top-left title chip; it never draws a
  footer, chapter title, scene counter, progress line, or progress dot.
- `config/video_generation.yaml` sets both flags to false.

### Renderer progress UI

`DeterministicWhiteboardProvider._render_frame()` drew:

- A rounded progress track at `render_height - 38 * scale`.
- A filled accent progress bar proportional to frame progress.
- A blue cursor dot.

Current behavior: all three are removed. The 5% bottom reserve for the bar was
replaced with a 2.5% clipping guard (`RENDER_BOTTOM_CLIP_GUARD_FRACTION =
0.025`, `RENDER_SAFE_BOTTOM = 0.975`). Educational content now uses the
reclaimed band.

## 3. Renderer and layout improvements

- Content boundary uses the reclaimed bottom area instead of the old progress
  strip.
- Title divider stays near the title instead of stretching down to low content.
- Text indentation and fit bounds are corrected for both LTR and RTL.
- Region slots are proportional and clamp at the render safe bottom.
- Supplementary text and legacy text paths are bottom-clamped.
- Arabic/dual-script text measurement now selects the same font and RTL wrapping
  as the renderer.
- Renderer version bumped to `deterministic-whiteboard-7`.

No diagram semantics, narration, source provenance, or whiteboard planning
contract changed.

## 4. Transitions

`TransitionStyle` now supports:

- `cut`
- `fade_black`
- `fade_white` (new default)

`fade_white` fades each clip edge to/from the canonical whiteboard background
`#F8FAFC`. It is non-overlapping: no clip is trimmed, no narration is
overlapped, and audio duration is unchanged. Crossfades remain intentionally
unsupported because they trim narration.

Verified with a real 1.0 s native 1280×720/24 fps render:

- input 24 frames, output 24 frames
- duration 1.0 s
- A/V delta 0.0 s
- no frame duplication or upscale

## 5. Resolution, FPS, and encoding

Observed defaults and real sample output:

| Setting | Value |
|---|---|
| Resolution | 1280×720 |
| FPS | 24 |
| Video | H.264 (`libx264`), yuv420p, CRF 20, veryfast |
| Audio | AAC, 48 kHz, stereo, 192 kb/s |
| Container | MP4 with `+faststart` |

Odd width/height values are rejected because H.264 yuv420p requires even
dimensions. 24 fps is real frame generation, not duplication: the 1.0 s probe
reported 24 decoded frames.

A lower-cost 640×360/12 fps profile remains available through the existing
width/height/fps settings for constrained hardware.

## 6. Narration pace

Module: `integrations/narration_pace.py` (`narration_pace_v1`).

- Default factor `0.95` = 5% slower speech.
- Edge/Azure: `rate="-5%"`.
- Kokoro: `speed=0.95`.
- Piper: `length_scale=1.052632`.
- Independent Arabic and English overrides.
- Unsupported providers get no fake time-stretch.
- Settings and environment variables:
  `narration_pace_factor`, `narration_pace_factor_ar`,
  `narration_pace_factor_en`, `AIVG_TTS_NARRATION_PACE_FACTOR*`.

The provider factory composes the configured baseline rate instead of
overwriting it. Cache identity includes the exact factor and version.

Timing implications:

- The measured audio duration remains the source of truth for scene length.
- Long-form chapter targets are rebalanced from measured audio.
- The 5% pace change is not implemented by FFmpeg stretching, so pitch and voice
  identity are preserved.

## 7. New benchmark jobs and sample paths

| Job | Language | Requested | Actual | Resolution | Status |
|---|---|---:|---:|---|---|
| `visual-polish-en-quick-v1-20261121` | English | 45 s | 56.085 s | 1280×720 @ 24 | **PASS** |
| `visual-polish-ar-quick-v1-20261121` | Arabic | 45 s | 48.405 s | 1280×720 @ 24 | **PASS** |
| `visual-polish-ar-5min-v1-20261121` | Arabic | 300 s | 309.536 s | 1280×720 @ 24 | **PASS** |
| `visual-polish-en-5min-v1-20261121` | English | 300 s | 293.837 s | 1280×720 @ 24 | **PASS** |

Quick sample MP4s:

- `artifacts/jobs/visual-polish-en-quick-v1-20261121/final/final.mp4`
  (1,580,503 bytes, SHA-256
  `6bb82f96c460b23a131e1a87d3b232238f216a51f10f059a7373f127973757af`,
  A/V delta 0.002 s).
- `artifacts/jobs/visual-polish-ar-quick-v1-20261121/final/final.mp4`
  (1,243,204 bytes, SHA-256
  `af6ab315ac8bcdff38c2cd77d3a97a1ba55508e915441680aa7e1cc5ca5f738e`,
  A/V delta 0.03 s).

English 5-minute chaptered sample:

- `artifacts/jobs/visual-polish-en-5min-v1-20261121/final/final.mp4`
- 293.837 s (−6.163 s; quality status `warning` only for 4 unsupported
  provenance records, duration pass).
- 5 chapters / 15 scenes.
- 7,691,264 bytes, SHA-256
  `1e72cde1c321c782417180cb55aa2543ef2c40fa5708105da8fff6d9aae1eaec`.
- Audio: 23.8% silence, 0.72 s maximum pause, −18.19 dBFS RMS, −1.44 dBFS peak.
- Full FFmpeg decode clean; visual verifier pass; no footer or progress strip.

Arabic 5-minute chaptered sample:

- `artifacts/jobs/visual-polish-ar-5min-v1-20261121/final/final.mp4`
- 309.536 s (+9.536 s; quality status `warning` only for 4 unsupported
  provenance records, duration pass).
- 5 chapters / 15 scenes.
- 7,375,970 bytes, SHA-256
  `6919dcdd31ba49423528b174eebfa62c815df0c475d7705b2de63f6f52f81ec5`.
- Audio: 25.5% silence, 1.28 s maximum pause, −19.25 dBFS RMS, −1.51 dBFS peak.
- Full FFmpeg decode clean; visual verifier pass with no footer or progress
  strip; single narrator `single_voice_pronunciation` across all scenes.

Both quick samples fully decode and pass the visual verifier with no objective
defects.

## 8. Representative frames

Post-polish quick English:

- `artifacts/visual_quality/video-visual-polish-v1/quick-en-post-polish/video-01-visual-polish-en-quick-v1-20261121/contact_sheet.png`
- `.../frames/frame-10pct.png` through `frame-85pct.png`
- `.../frames/frame-*-bottom-band.png`

Post-polish quick Arabic:

- `artifacts/visual_quality/video-visual-polish-v1/quick-ar-post-polish/video-01-visual-polish-ar-quick-v1-20261121/contact_sheet.png`
- `.../frames/frame-10pct.png` through `frame-85pct.png`

Post-polish chaptered Arabic 5-minute:

- `artifacts/visual_quality/video-visual-polish-v1/ar-5min-post-polish/video-01-visual-polish-ar-5min-v1-20261121/contact_sheet.png`
- `.../frames/frame-10pct.png` through `frame-85pct.png`
- `.../extra_frames/sheet.png` shows the intended white fade at a chapter
  boundary; adjacent frames contain full content, so it is a transition, not a
  blank render.

Pre-polish baseline:

- `artifacts/visual_quality/video-visual-polish-v1/baseline-pre-polish-20261121T1251Z/baseline_contact_sheet.png`

The pre-polish English baseline showed:

- 4/4 frames with an opaque dark footer band, 15% of height, full width.
- 4/4 frames with a progress strip, 43.1–69.1% width.
- Visible `Scene X of Y` text in the crops.

The post-polish samples show:

- No dark footer band.
- No progress strip or progress dot.
- Full-frame educational content.
- Correct Arabic RTL and English LTR mixed rendering.
- Equations remain LTR and readable.

## 9. Tests

New tests:

- `tests/unit/test_whiteboard_visual_polish.py` — 20 tests covering English,
  Arabic RTL, mixed script, equations, diagrams, bottom-band text, and both
  resolutions.
- `tests/unit/test_assembly_transitions_polish.py` — 13 tests covering overlay
  removal, no-op progress, `fade_white`, duration/audio invariance, even
  dimensions, and 1280×720/24 fps.
- `tests/unit/test_narration_pace.py` — 59 tests covering provider mappings,
  language independence, bounds, and cache identity.
- `tests/unit/test_visual_polish_qa.py` — 13 tests covering dark-footer,
  progress-strip, clean-frame, report-schema, and CLI failures.

Focused runs:

```text
tests/unit/test_whiteboard_visual_polish.py                         20 passed
tests/unit/test_assembly_transitions_polish.py                      13 passed
tests/unit/test_visual_polish_qa.py                                 13 passed
tests/unit/test_narration_pace.py                                   59 passed
combined renderer/assembly/QA focused suite                        219 passed
```

Final integrated suite: **854 passed, 3 dependency-deprecation warnings**.
`compileall`, JavaScript syntax checks, and `git diff --check` pass.

## 10. Performance measurements

- Quick English 56.085 s video: 1.58 MB, 1280×720/24, 225 kb/s total.
- Quick Arabic 48.405 s video: 1.24 MB, 1280×720/24.
- Visual verifier runtime: about 1.2 s per video for probe + 8 frames.
- A native 1.0 s/24-frame assembly render preserves exactly 24 frames.
- Arabic 5-minute chaptered render: 15:07:13 to about 15:22 local wall time,
  including planning, TTS, 5 chapter renders, assembly, and verification.
- 1280×720/24 rendering used roughly 5–6 CPU cores in FFmpeg bursts and stayed
  within the laptop's memory/disk limits.
- No 30-minute generation was run during visual development.

Resource state before the 5-minute sample: 203 GB disk free, 8.3 GB RAM
available, 8 CPU cores, no other project render running.

## 11. Remaining issues

- Human review of the English 5-minute frames is pending.
- The 85% verifier sample lands on a white `fade_white` chapter boundary in the
  Arabic 5-minute video. Adjacent frames are full; the transition is intentional
  but should be reviewed for perceived blankness.
- Human visual review of the new frames is pending; automated checks cannot
  judge pedagogical clarity.
- Mixed Arabic/Latin text still uses the existing dual-script font fallback;
  glyph styling is functional but not a matched type family.
- Overcrowded text regions can still shrink to the minimum font and ellipsize.
- Diagram geometry at exact normalized `0.0`/`1.0` can still clip its stroke.
- The old renderer bottom-margin advisory still uses `SAFE_BOTTOM=0.84`; it may
  warn conservatively for content in the reclaimed band even though the
  renderer now clips only at `RENDER_SAFE_BOTTOM=0.975`.
- Duplicate short math `exact_text` bullets were removed at the runtime adapter
  level. This was verified in the Arabic quick sample but needs a final review
  in the chaptered sample.

## 12. Cross-mission integration status

The visual mission and narration redesign are compatible:

- The visual mission did not change narration text, TTS voice selection, or
  terminology decisions.
- The narration redesign did not change renderer layout, transitions, or
  assembly options.
- Shared cache identity now includes both renderer version and narration
  versions, so old audio/video is not silently reused after either change.
- The single-voice default and human-review PENDING status are unchanged.
- Edge remains experimental; Azure remains the licensed path and is still
  BLOCKED on credentials.

Both missions can continue together.

## 13. Reproduction commands

Visual verifier:

```bash
PYTHONPATH=src .venv/bin/python scripts/verify_visual_polish.py \
  artifacts/jobs/visual-polish-en-quick-v1-20261121/final/final.mp4 \
  --output-dir artifacts/visual_quality/video-visual-polish-v1/<new-run> \
  --label post-polish --expected-width 1280 --expected-height 720 \
  --expected-fps 24
```

Quick sample generation:

```bash
PYTHONPATH=src AIVG_LLM_PROVIDER=opencode_go \
.venv/bin/python scripts/run_pdf_to_video.py \
  --pdf benchmarks/long_form/v1/source/foundations_math_30min_full.pdf \
  --pages 1-2 --duration 45 --language en --max-scenes 2 \
  --job-id <unique-id> --output-dir artifacts/jobs/<unique-id> \
  --width 1280 --height 720 --fps 24 --plain-logs
```

Chaptered 5-minute sample:

```bash
PYTHONPATH=src AIVG_LLM_PROVIDER=opencode_go \
.venv/bin/python scripts/run_long_form_video.py \
  --pdf benchmarks/long_form/v1/source/foundations_math_30min_full.pdf \
  --duration 300 --language ar-EG \
  --job-id <unique-id> --output-dir artifacts/long_form/<unique-id> \
  --width 1280 --height 720 --fps 24 --plain-logs
```
