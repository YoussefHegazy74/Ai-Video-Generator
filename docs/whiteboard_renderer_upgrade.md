# Deterministic Whiteboard Renderer Upgrade

**Date:** 2026-11-17
**Renderer:** `deterministic-whiteboard-2`
**Branch:** `integration/full-team-integration`

## 1. Architecture before and after

**Before**

- `SceneRuntimeAdapter` carried only `text_elements` and drawing-step strings.
- `DeterministicWhiteboardProvider._render_frame` rendered title/text/equation,
  a cursor, and a progress bar.
- Whiteboard `draw_line`, `draw_arrow`, `draw_rectangle`, `draw_circle`,
  `draw_path`, `erase`, labels, regions, and highlight styles were dropped at the
  runtime boundary or ignored.
- Text revealed by a global element count, not by action timing.

**After**

- `VisualSpec` has optional, backward-compatible `drawing_actions` and
  `highlight_cues` fields. Existing scenes without them use the legacy renderer.
- `SceneRuntimeAdapter` maps every whiteboard action (type, normalized points,
  region, color, stroke width, label, text, order, segment anchor) into
  `DrawingActionSpec`.
- Reveal windows are derived deterministically from the planning timeline:
  actions are ordered within their anchored narration segment; explicit action
  or handwriting durations are honored, otherwise the segment is divided equally.
  Planning estimates are still estimates, not audio truth.
- The renderer draws geometry, labels, text, equations, highlights, and progressive
  animation. It supersamples frames at 2x for outputs up to 960 px wide and
  renders natively at larger widths for performance.
- Text actions use region-based vertical slots and a bottom-safe area so content
  cannot overlap or disappear under the assembly scene/progress overlay.
- The legacy text-only path remains for old scene sets.

## 2. Action support matrix

| Contract action | Status | Renderer behavior |
| --- | --- | --- |
| `write_text` | **Fully supported** | Region-slot layout, wrapped text, progressive character reveal, bullet, emphasis underline |
| `write_equation` | **Fully supported** | Dark equation box, wrapped mono text, progressive reveal |
| `draw_line` | **Fully supported** | Progressive line interpolation |
| `draw_arrow` | **Fully supported** | Progressive shaft plus arrowhead |
| `draw_rectangle` | **Fully supported** | Progressive outline around two opposite points |
| `draw_circle` | **Fully supported** | Bounding-box points, or axis-aligned center+radius points used by live plans; progressive arc |
| `draw_path` | **Fully supported** | Progressive polyline; closed paths can be filled by a marker highlight |
| `erase` | **Partially supported** | Background-colored progressive stroke; cannot restore occluded vector content |
| labels (`DrawingAction.label`) | **Fully supported** | Wrapped label with background, clamped to canvas, revealed after the shape |
| `marker` highlight | **Fully supported** | Translucent bbox, or translucent polygon for closed paths |
| `underline` highlight | **Fully supported** | Under target bbox |
| `circle` highlight | **Fully supported** | Outline around target bbox |
| `box` highlight | **Fully supported** | Rounded outline around target bbox |
| Handwriting cues | **Partially supported** | Cue mode/duration controls progressive text reveal; no stroke-level handwriting |
| Continuity carry-over | **Not supported** | Renderer is scene-local; previous carried actions are not rasterized into the next scene |
| Polygon | **Via `draw_path`** | No separate action type; closed path supported as outline |
| Arc | **Not in contract** | No action type; circle action exposes partial arc during reveal |
| Dashed/dotted lines | **Not representable** | No dash-pattern field in the contract; not invented |
| Filled shapes | **Not in contract** | Only marker highlight fills closed paths/bboxes |
| Unknown action type | **Error** | Raises `ValueError`, never silently ignored |

Contract semantics note: `draw_circle` point meaning was previously undefined.
The renderer supports both bounding-box semantics (both axes differ) and the
axis-aligned center+radius convention observed in live plans. This is documented
and deterministic.

## 3. Files changed

- `src/ai_video_generator/video/generation_contract.py`
  - `DrawingPoint`, `DrawingRegion`, `DrawingActionSpec`, `HighlightSpec`
  - optional `VisualSpec.drawing_actions` / `highlight_cues`
- `src/ai_video_generator/agents/orchestration/runtime_adapter.py`
  - full action/region/color/label/timing mapping, highlight windows, title dedupe
- `src/ai_video_generator/integrations/deterministic_whiteboard_provider.py`
  - geometry renderer, labels, highlights, text slots/safe area, supersampling,
    progressive local timing, legacy fallback, renderer version 2
- `tests/unit/test_whiteboard_geometry_renderer.py` (11 visual tests)
- `tests/unit/test_runtime_adapter.py`, `tests/unit/test_deterministic_whiteboard_renderer.py`
- README, architecture/pipeline/roadmap/contract docs, tests README

## 4. Tests

```text
python -m pytest -q                 494 passed
python -m compileall -q ...         passed
import walk                         passed (113 modules)
git diff --check                    passed
```

New visual tests cover circle/ellipse, live center-radius circles, line/arrow,
rectangle/polygon, fraction circle with polygon marker highlight, labels,
all four highlight styles, drawing order, clipping/safe region, deterministic
repeated rendering, legacy text-only scenes, and unsupported action errors.

## 5. Performance

Measured on the live geometric scene, 30 frames after warm-up:

| Output | Before (text-only, 1x) | After (geometry) |
| --- | --- | --- |
| 640x360 | ~1.3 ms/frame | ~24 ms/frame (2x supersample) |
| 1280x720 | not measured | ~7.9 ms/frame (native) |

The 640 px path deliberately supersamples for anti-aliasing; the 1280 px path
renders native to avoid a 4x pixel cost. A 20 s, 12 fps video (~244 frames) took
roughly 11 s including encoding and assembly. Memory stays at one frame plus a
small highlight overlay; no GPU is required.

## 6. Live Groq E2E

The live lesson (`artifacts/live-groq-e2e-1/lesson_plan.15s.json`) was planned
with **real Groq calls** (`openai/gpt-oss-120b`, 3 successful calls plus 2
transient retries). The resulting plan contained:

- `draw_circle` (center+radius),
- two `draw_line` radius lines,
- two `write_text` labels for numerator/denominator,
- `write_equation` `2/8`,
- an underline highlight.

The final media run reused those **live planning artifacts** with the final
renderer and made **0 additional LLM calls**:

```bash
python scripts/run_lesson_pipeline.py \
  --lesson-plan artifacts/live-groq-e2e-1/lesson_plan.15s.json \
  --planning-dir artifacts/live-groq-geometry/planning \
  --job-id live-groq-geometry-3 \
  --width 640 --height 360 --fps 12
```

Final MP4:
`artifacts/jobs/live-groq-geometry-3/final/final.mp4`

| Property | Value |
| --- | --- |
| Size | 428,826 bytes |
| Duration | 20.373 s |
| Video | H.264, 640x360, 12 fps, 20.333 s |
| Audio | AAC, 48 kHz, stereo, 20.373 s |
| Decode | clean |
| Volume | mean -25.6 dB, max -5.2 dB |
| Scene | 15.333 s, validated, 0 blocking failures |
| Assembly | intro 2.5 s + scene + outro 2.5 s verified |

**Frames inspected** at 0.8, 7, 10, 14, and 18 s. The final scene visibly contains
the circle, radius lines, numerator/denominator labels, `2/8` equation, title,
cursor, progress bar, and underline highlight. The equation is above the
assembly overlay; the duplicate title is gone.

**Visual limitations:** the live Whiteboard Director produced one circle and two
radius lines rather than four equal slices. The renderer faithfully renders the
actions; it does not invent missing slices. The diagram is sparse but the
requested geometry is visible. Labels use the renderer's own font layout; no
external fonts or image models are used.

## 7. Remaining limitations

- Stroke-level handwriting simulation is not implemented; text reveals
  character-by-character.
- No dash/dot patterns, arcs, separate polygon action, or filled shapes in the
  agent contract. Closed paths can be filled only through marker highlights.
- Erase is a background-colored stroke, not vector restoration.
- Cross-scene continuity carry-over is not rasterized.
- Circle semantics are dual-mode (bbox or axis-aligned center+radius); a
  non-axis-aligned center+radius pair is treated as a bounding box.
- The live demo plan itself is sparse; improving diagram planning prompt quality
  is separate work.


## Semantic diagram and layout validation

Whiteboard plans can now declare optional `diagrams` metadata (objects,
relationships, partitions, labels, highlights, invariants) and a
`layout_contract`. Deterministic validation checks circle partitions, fraction
bars, flowcharts, coordinate graphs, geometry relationships, and safe-area
placement before rendering. Circle diameters are mapped through the screen-circle
aspect correction; labels use preferred positions plus collision-aware fallback.
Legacy plans without metadata keep the previous renderer behavior and receive
explicit warnings when content enters the reserved bottom band.
