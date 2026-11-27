# Mixed-Script Whiteboard Rendering (Arabic + English)

**Date:** 2026-11-20
**Scope:** Egyptian Arabic (`ar-EG`) videos generated from English source material.
**Goal:** Natural Egyptian Arabic narration while preserving English technical
terms, identifiers, equations, and code on the whiteboard.

## 1. Content model

The existing scene contracts were extended; no second rendering pipeline was
added.

`video/generation_contract.py`:

- `TextElement` now accepts:
  - `language`: `auto` | `en` | `ar-EG` | `math` | `code` | `mixed`
  - `direction`: `auto` | `ltr` | `rtl`
  - `alignment`: `auto` | `left` | `right` | `center`
  - `semantic_role`: short label such as `technical_heading`
  - `explanation`: optional Arabic clarification
- `DrawingActionSpec` accepts the same fields.

Planning contracts also accept the metadata:

- `whiteboard/drawing_instructions.py::DrawingAction`
- `whiteboard/semantic_plan.py::SemanticStep` and the provider-facing JSON
  schema.

All fields default to `auto`, so existing plans and cached artifacts remain
readable. `from_dict` accepts old payloads without the new keys and round-trips
payloads that include them.

## 2. Metadata resolution

`agents/orchestration/runtime_adapter.py::_text_metadata` resolves each element
independently:

1. Explicit planning metadata wins.
2. Otherwise infer from the element text and kind:
   - Arabic + Latin -> `mixed`, RTL.
   - Arabic only -> `ar-EG`, RTL.
   - Latin only -> `en`, LTR.
   - equation -> `math`, LTR.
   - code -> `code`, LTR.
3. Alignment follows direction unless explicitly set.
4. Semantic role follows the element kind unless explicitly set.

The scene itself is never forced into one direction.

## 3. Prompt behavior

- Script prompt `1.4.13`:
  - Egyptian Arabic narration, not literal translation.
  - English terminology, identifiers, equations, and code stay unchanged.
  - Arabic word budgets use a measured 1.6 words/s planning rate with
    deterministic rebalancing against real chapter durations.
  - Short Arabic scenes define at most three key points.
- Semantic whiteboard prompt `2.0.7`:
  - Preserve standard English terms on screen.
  - Add short Arabic clarifications where useful, e.g.
    `Gradient Descent (طريقة لتقليل الخطأ)`.
  - Never translate identifiers, API names, code, or formulas.
  - Steps may declare `language`, `direction`, `alignment`, `semantic_role`,
    and `explanation`.
- Long-form plan glossary:
  - `LongFormLessonPlan.terminology` is derived deterministically from the
    source pages.
  - The glossary is passed to every chapter through `style_guidance`, so
    terminology decisions survive chapter boundaries and resume.

## 4. Rendering

`video/text_rendering.py`:

- Pillow/libraqm is used when available. Logical Arabic text is passed with
  `direction="rtl"` and `language="ar"`; no double shaping.
- A fallback reshaper/bidi path exists only for Pillow builds without Raqm.
- `load_font(..., mixed=True)` selects a dual-script face. The installed Noto
  Naskh/Sans Arabic faces have no Latin glyphs, so mixed text uses FreeSerif
  (both Arabic and Latin). Pure Arabic keeps Noto Naskh.
- Fallback order keeps DejaVu Sans available on systems without FreeSerif.

`integrations/deterministic_whiteboard_provider.py`:

- Per-element direction and alignment are honored.
- English-only labels and equations stay LTR even inside an Arabic scene.
- Arabic titles, body text, bullets, labels, captions, and supplementary text
  are right-aligned.
- Character-by-character reveal is disabled for Arabic so glyph joining is
  never broken.
- Diagram labels are re-fonted from the label text, so `3/4`, `numerator`, and
  similar labels never inherit an Arabic-only face.
- The renderer version is `deterministic-whiteboard-6`; changing mixed-script
  font behavior invalidates cached renders.

`video/assembly.py`:

- Arabic chapter title cards and scene overlays use RTL layout and dual-script
  fonts instead of the default LTR font.

## 5. Cache and resume compatibility

- Prompt versions changed (`script 1.4.13`, `semantic 2.0.7`), so planning
  fingerprints differ.
- Renderer version changed (`deterministic-whiteboard-6`).
- Scene cache keys already include scene language.
- Long-form plan digests include the language and the terminology list is part
  of the chapter style guidance.
- Resume keeps the same plan, glossary, and chapter IDs; old artifacts are not
  overwritten.

## 6. Tests

- Arabic-only, English-only, and mixed text metadata.
- Explicit metadata wins over inference.
- Mixed Arabic/English wrapping without crashing.
- Long technical term plus equation stays visible.
- Dual-script font selection for mixed text and Noto for pure Arabic.
- Equations/code remain LTR.
- Backward-compatible schema defaults.
- Deterministic script compaction preserves key points.
- Glossary derivation is deterministic across languages.

## 7. Real frame evidence

Synthetic mixed-script frames:

- `artifacts/provider_validation/mixed_script_sample_v1/frames/`

Frames extracted from real Arabic long-form chapters:

- `artifacts/provider_validation/mixed_script_v4h_20261120/frames/`
- `artifacts/provider_validation/mixed_script_v4i_20261120/frames/`
- `artifacts/provider_validation/mixed_script_ar10min_20261120/frames/`

The real frames show English terms (`numerator`, `denominator`, `equivalent
fractions`, `greatest common factor`) embedded in right-aligned Arabic lines,
Arabic explanations, LTR equation boxes, and correctly rendered fraction labels
(`2/4`, `3/4`).

## 8. Remaining issues

- Human visual review of mixed frames is still required.
- FreeSerif is a functional dual-script fallback, not a matched Arabic/Latin
  type family. A production deployment should vendor a better paired family
  (for example Noto Naskh Arabic + Noto Sans) and render script runs separately.
- The semantic agent is allowed to emit metadata but still relies on runtime
  inference for most elements.
- Arabic diagram labels with only digits/symbols previously rendered as tofu;
  fixed in the renderer, pending a fresh real-video confirmation.
