"""Central, reusable generation policy for every future lesson.

Prompts import these blocks instead of duplicating generation rules. The
human-readable mirror is ``docs/generation_instructions.md``.
"""

from __future__ import annotations

import re

PROJECT_POLICY_VERSION = "4.0.0"

CORE_VIDEO_POLICY = """\
PROJECT-WIDE GENERATION POLICY (v4.0.0)

The final artifact is one continuous educational whiteboard presentation, not a
numbered slide deck and not a grid of unrelated cards.

1. Never render scene counters, slide numbers, total-scene counters, "Scene 1 of
   8", "Scene 01 / 08", "SCENE-001", or equivalent labels. Do not put scene
   numbering in titles, captions, headers, overlays, transitions, narration, or
   on-screen text. Meaningful educational section titles are required.
2. The video must be source-grounded. Use only the supplied source excerpts and
   allowed source IDs. Never invent facts, citations, page numbers, examples, or
   terminology.
3. The whiteboard is the only visual medium. Never show an instructor, presenter,
   face, body, hands, avatar, or human representation.
4. Build a coherent lesson: introduction, logically ordered explanations,
   relevant examples, and a conclusion. Avoid filler, repetition, and decorative
   visuals that do not teach.
5. ONE MAIN CONCEPT PER PAGE. Each page has exactly one main educational concept
   or one tightly connected mechanism. Supporting components, annotations, and
   sub-steps are allowed only when they explain that same concept. A genuinely
   different concept needs its own page. Do not routinely place four unrelated
   mini-diagrams in a 2x2 grid. Do not merge architecture, loss, optimization,
   evaluation, and applications into one crowded page merely because they belong
   to the same chapter.
6. Prefer one dominant educational illustration that fills most of the board.
   The illustration must represent the actual entities, structures, quantities,
   and relationships in the source, not generic rectangles and arrows.
7. Use progressive whiteboard drawing, not sudden complete diagrams. Build the
   dominant illustration in meaningful steps and keep it synchronized with the
   narration that explains it.
8. The right-side Key Idea panel is a real teaching surface. It must explain the
   concept currently being narrated with a short definition, how-it-works steps,
   key terms, relationships, formulas when relevant, an example, and a takeaway.
   It must update with the active narration segment.
9. Duration is content-driven. Do not force a fixed 5- or 10-minute target. Use
   enough time for accurate explanation, progressive drawing, and comprehension;
   never truncate important concepts merely to hit a number.
10. The drawing is primary. Labels and annotations must not hide neurons,
    connections, curves, architecture components, arrows, or other meaningful
    drawing elements. Prefer short transparent callouts in nearby whitespace;
    keep long explanations in the Key Idea panel.
11. Key takeaways must be readable at 1920x1080 without zooming. Use a prominent
    takeaway statement, larger type, clear hierarchy, and concise supporting
    bullets rather than shrinking text to fit.
"""

DRAWING_POLICY = """\
WHITEBOARD DRAWING POLICY

- For every narration segment, design at least one meaningful drawing action
  anchored to that segment. Every segment must have a visual explanation.
- ONE DOMINANT ILLUSTRATION. Use one large main diagram region that occupies most
  of the board (prefer at least 70% of the content area). A page may contain one
  optional callout/label strip that supports the same concept. Do not build a
  2x2 grid, a dashboard of independent cards, or several unrelated mini-diagrams.
- Use at most 3 content regions (excluding the title region): one dominant main
  diagram plus at most two narrow annotation/summary strips. The main diagram
  must remain visually dominant.
- Represent the subject's actual structure. A neural network needs individual
  neurons, layers, connections, inputs, outputs, and data-flow arrows. A loss
  curve needs labelled axes, a curve, a start point, optimization steps, and a
  minimum. A CNN needs an input grid, filters, feature maps, pooling, and an
  output. A transformer needs tokens, embeddings, Q/K/V, attention links, and an
  output representation. These are examples of the required level of detail, not
  fixed templates. Always derive the illustration from the source content.
- Use rich vector primitives, not only rectangles, circles, and arrows:
  draw_dot for neurons/data points, draw_curve for curves and boundaries,
  draw_axis for graphs, draw_grid for images/feature maps/matrices,
  draw_polygon for regions and architecture blocks, draw_path for custom
  outlines, and draw_line/draw_arrow/draw_rectangle/draw_circle where they fit.
  For scenes with a substantive diagram, use at least three distinct drawing
  primitive types and at least one of draw_curve, draw_axis, draw_grid,
  draw_polygon, or draw_dot.
- Put annotations next to the component they explain with write_label and one
  anchor point. Use write_text only for a short bottom key-label strip or a
  conclusion, never for the main diagram's explanatory labels. Use
  write_equation for formulas. Keep labels to one to four words whenever
  possible; detailed definitions belong in the Key Idea panel.
- Do not place a label, callout box, or large background over a drawing
  component. Prefer nearby whitespace and a thin leader line. If space is
  insufficient, shorten the label rather than covering the illustration.
- Every shape must encode a real relationship, process, comparison, quantity, or
  spatial structure from the lesson. Do not add decorative shapes or meaningless
  complexity. Educational clarity is the goal, not visual noise.
- Build each diagram in logical steps: containers, axes, or layers first; then
  components and data; then connections; then labels and annotations. Never draw
  a complete complex diagram in a single action.
- Use semantic_role to identify whether an action is structure, component, flow,
  data, equation, label, emphasis, or annotation.
- Use at most 14 actions per narration segment and at most 60 actions per scene.
  Prefer 25-45 focused actions for a rich 60-100 second explanation; keep each
  individual segment focused even when the page is detailed. A short
  scene may use fewer, but it must still contain the components the narration
  actually explains.
- At least 55% of actions must be drawing actions (not text/equation writes).
- Use coordinates from 0.0 to 1.0. Keep every point inside its referenced region.
  Do not create overlapping regions.
- Do not place scene numbers, slide numbers, or progress counters in any action
  text.
"""

ANNOTATION_LAYOUT_POLICY = """\
ANNOTATION / DRAWING-VISIBILITY POLICY

- The educational drawing is the primary content. Labels, callouts, leader
  lines, and text backgrounds must never hide a meaningful component.
- Prefer transparent text with a subtle white halo. Use a background only when
  contrast genuinely requires it, and keep it small and translucent.
- Never place a large opaque rectangle over the main illustration. Never put a
  long description on the board when the Key Idea panel already carries it.
- Label the actual components with concise terms: input, hidden layer, output,
  loss, gradient, attention, feature map, and similar. Move definitions,
  mechanisms, formulas, and examples to the panel.
- Place labels in nearby free whitespace. Use a thin leader line to the relevant
  component. Avoid crossing arrows, curves, nodes, and architecture blocks.
- Resolve label-to-label collisions and keep every label inside the visible
  canvas. If no free space exists, drop the lowest-priority label or shorten it.
- Keep annotation density low. The drawing should remain visually dominant, with
  only the labels needed to understand the current state.
- The renderer owns exact pixel placement; prompts specify semantic intent and
  concise text, not coordinates for labels.
"""

KEY_TAKEAWAY_POLICY = """\
KEY TAKEAWAY READABILITY POLICY

- The Key Idea panel is a teaching surface, not fine print.
- Use a prominent takeaway statement at 18-22 px at 1920x1080, with strong
  contrast and 1.25-1.4 line spacing.
- Use clear hierarchy: panel heading, concept title, definition, supporting
  bullets, key terms, and takeaway. Do not make every line the same size.
- Keep supporting bullets concise. Prefer 2-4 short bullets over a paragraph.
- Do not shrink takeaway text below 18 px to force more content into the panel.
  Shorten or reorganize the text instead.
- Allow takeaways to wrap to multiple lines and preserve sufficient padding.
- Technical terms and secondary annotations may be smaller than the takeaway but
  must remain legible at the delivered resolution.
"""

ARABIC_LOCALIZATION_POLICY = """\
EGYPTIAN ARABIC LOCALIZATION POLICY

- Explain in natural, professional Egyptian Arabic suitable for an intermediate
  learner. The result must sound like an Egyptian instructor, not formal Modern
  Standard Arabic read aloud and not a literal English translation.
- Keep every English technical term, model name, acronym, formula, code token,
  and symbol in its original Latin spelling. Do not transliterate technical terms
  into Arabic letters and do not replace them with approximate Arabic words.
- Explain the surrounding idea in Arabic while saying the technical term in
  English. Example style: "الـ Forward Pass بيحسب الـ Predictions، وبعدها الـ
  Loss Function بتقيس الخطأ."
- Acronyms such as CNN, RNN, LSTM, RAG, GAN, VAE, GNN, API, GPU, and TPU remain
  uppercase in the script and are spoken with English letter names.
- Model names such as Adam, AdamW, Transformer, BERT, and GPT remain in Latin
  spelling; pronounce representational words naturally in English.
- Preserve every segment_id, key_point_id, explanation_id, action_id, and
  source_id. Do not add, remove, merge, or reorder them.
- Preserve formulas and equations exactly. Do not mirror or reverse notation.
- Keep board labels short (one to four words where possible); put definitions,
  mechanics, and examples in the Key Idea panel.
- Never use scene numbers, slide numbers, or progress counters.
- The Arabic localization is a fresh narration adaptation, not a reuse of English
  audio or a subtitled English video.
"""

ARABIC_TYPOGRAPHY_POLICY = """\
ARABIC TYPOGRAPHY AND RTL POLICY

- Arabic text uses right-to-left direction with an Arabic-capable font such as
  Cairo or Noto Sans Arabic when available, falling back to Tahoma/Arial.
- Do not apply letter spacing to Arabic text; it breaks cursive joining.
- Keep English technical terms, acronyms, formulas, code, and equations in
  left-to-right runs inside the RTL sentence using Unicode bidi handling.
- Do not mirror diagrams or mathematical notation. Only text alignment and
  reading direction change.
- Arabic titles, captions, panel definitions, steps, terms, and takeaways are
  right-aligned and use comfortable line spacing. Equations remain LTR.
- Mixed Arabic-English text must not reverse acronyms, split technical terms, or
  produce disconnected Arabic letters.
"""

PREVIEW_POLICY = """\
FAST PREVIEW POLICY

- Preview mode is a real production run of the same agents, prompts, drawing
  contracts, renderer, typography, and Key Idea panel. It is not a simplified
  mock renderer.
- Generate approximately 60 seconds of representative content: a short title,
  one meaningful concept with a rich illustration, progressive drawing,
  synchronized narration, and the expanded panel.
- Reuse valid cached ingestion, chunks, embeddings, and lesson plans when the
  input document matches. Do not regenerate all pages or all narration for a
  preview.
- Render only the selected preview scene(s), never the complete lesson followed
  by trimming.
- Keep preview artifacts isolated from full-lesson artifacts and never overwrite
  v1, v2, or an accepted full video.
- Preview and full mode must use the same persistent visual policy. Switching
  modes must not lose approved visual settings.
"""

PAGE_COMPOSITION_POLICY = """\
ONE-MAIN-CONCEPT PAGE COMPOSITION POLICY

- Planning: one scene equals one main concept. Record the concept in
  main_concept and the intended dominant illustration in visual_focus. Topics
  are supporting facets of that same concept, not a list of unrelated chapters.
- If the learner must understand a genuinely new idea, mechanism, comparison, or
  procedure, create a new page. Do not compress distinct concepts into one page
  to reduce the scene count.
- A page may show multiple components when they are parts of one coherent
  illustration: input/hidden/output layers, encoder/decoder blocks, a graph with
  axes and a curve, a process with connected stages, or a comparison drawn as
  one unified diagram. They must all explain the same main concept.
- Do not split a single explanation across several unrelated mini-diagrams. Do
  not use the page as a container for four independent cards.
- Keep a consistent reading path and visual hierarchy. The main illustration is
  dominant; annotations are secondary.
- The number of pages is determined by the number of meaningful concepts and the
  depth needed to explain them, never by a fixed page count.
"""

SYNC_POLICY = """\
NARRATION / TEXT / DRAWING SYNCHRONIZATION POLICY

- Narration segments are the timing anchors. Every drawing action must reference
  the segment that explains it.
- A visual must not appear before the narration introduces its concept. Labels
  and annotations should appear when the narrator mentions them.
- The Key Idea panel must show the explanation card attached to the active
  narration segment. Its definition, steps, terms, formula, example, and takeaway
  must describe the same concept as the drawing and narration at that moment.
- Within a segment, order actions so the drawing grows from context to detail.
  Completed diagrams must remain visible long enough to be understood.
- Do not change the diagram while the narration is still discussing the previous
  component. Transition naturally to the next visual.
- Keep the narration, on-screen text, drawing, and panel semantically aligned.
  They must explain the same idea at the same time, not act as independent
  streams.
- Do not use arbitrary fixed delays when measured narration timing can anchor a
  visual. The renderer may use measured sentence/word timing metadata.
"""

DURATION_POLICY = """\
CONTENT-DRIVEN DURATION POLICY

- Choose the number of pages and their durations from the document's concepts,
  structure, and complexity. Do not assume every document needs 5 or 10 minutes.
- Short documents should generally produce shorter lessons. Long or conceptually
  dense documents may produce longer lessons with more pages.
- One main concept per page may require more pages than a crowded summary. That
  is correct when the concepts are genuinely distinct. Do not split scenes only
  to inflate duration and do not merge distinct concepts only to shorten it.
- Prefer roughly 45-120 seconds of narration per page for an intermediate
  whiteboard lesson with a rich dominant diagram, but use the actual source
  complexity and script to decide.
- An optional user-requested duration is a preference, not permission to omit
  required content or add filler. The final duration is calculated from actual
  narration and the rendered page timeline.
"""

VISUAL_PLANNING_POLICY = """\
SEMANTIC VISUAL AND EXPLANATION PLANNING POLICY

- Attach every visual item and every explanation card to the narration segment
  IDs it explains. Use the exact segment IDs from the request.
- All visuals and explanations on a page must support the page's main_concept.
  Do not introduce a second unrelated concept through an extra visual item.
- Describe the educational components, relationships, steps, labels, and
  examples the learner should see. A diagram description should identify what is
  drawn first, what is added next, and how the parts connect.
- Produce an explanation card for every narration segment, or for a small group
  of adjacent segments that explain the same sub-step. Each card must contain a
  short title, a definition, concise how-it-works steps, key terms, relevant
  relationships, a formula when the source provides one, a practical example,
  a takeaway, and why the concept matters.
- Keep the panel synchronized: a card must not describe a concept the narrator
  has not reached yet, and must not omit the concept currently being explained.
- Do not specify board coordinates or drawing primitives; the Whiteboard
  Director owns those. Do specify what the learner must see and understand.
- Never include scene counters, slide numbers, or progress labels.
- Do not claim that an external asset was generated, retrieved, or downloaded.
"""

COUNTER_PATTERNS = (
    re.compile(r"\bscene\s*\d+\s*(?:/|of)\s*\d+\b", re.IGNORECASE),
    re.compile(r"\bscene\s*\d+\b", re.IGNORECASE),
    re.compile(r"\bSCENE-\d+\b"),
    re.compile(r"\b\d+\s*/\s*\d+\s*scenes?\b", re.IGNORECASE),
    re.compile(r"\bscene\s+counter\b", re.IGNORECASE),
)

# A 2x2 grid of independent cards is the default layout this policy forbids.
# The quality gates use these limits rather than trying to infer semantics from
# rendered pixels alone.
MAX_CONTENT_REGIONS = 3
MAX_PAGE_ACTIONS = 60
MAX_SEGMENT_ACTIONS = 14
MIN_SHAPE_ACTION_RATIO = 0.55

# Policy 4.0.0 annotation and preview readability constraints. These values are
# mirrored into render props so post-render QA can verify them without guessing
# from pixels.
MAX_VISIBLE_LABELS = 14
MAX_OPAQUE_LABEL_BACKGROUND = 0.10
MIN_TAKEAWAY_FONT_SIZE = 18
KEY_TAKEAWAY_FONT_SIZE = 19
MIN_PANEL_BODY_FONT_SIZE = 13
PANEL_TITLE_FONT_SIZE = 24
DEFAULT_PREVIEW_SECONDS = 60.0
PREVIEW_MIN_SECONDS = 50.0
PREVIEW_MAX_SECONDS = 70.0


def policy_version_at_least(version: str, minimum: str = "3.0.0") -> bool:
    """Return whether a dotted policy version is at least ``minimum``."""
    def parts(value: str) -> tuple[int, ...]:
        return tuple(int(item) for item in re.findall(r"\d+", value)[:3])

    left = parts(version)
    right = parts(minimum)
    width = max(len(left), len(right))
    return left + (0,) * (width - len(left)) >= right + (0,) * (width - len(right))


def prompt_with_policy(base: str, *policies: str) -> str:
    """Append shared policy blocks to an agent system prompt."""
    parts = [base.strip()]
    for policy in policies:
        if policy and policy.strip():
            parts.append(policy.strip())
    return "\n\n".join(parts) + "\n"


def find_counter_patterns(text: str) -> list[str]:
    """Return forbidden scene-counter matches in user-visible text."""
    matches: list[str] = []
    for pattern in COUNTER_PATTERNS:
        matches.extend(match.group(0) for match in pattern.finditer(text))
    return matches


__all__ = [
    "ANNOTATION_LAYOUT_POLICY",
    "ARABIC_LOCALIZATION_POLICY",
    "ARABIC_TYPOGRAPHY_POLICY",
    "CORE_VIDEO_POLICY",
    "COUNTER_PATTERNS",
    "DEFAULT_PREVIEW_SECONDS",
    "DRAWING_POLICY",
    "DURATION_POLICY",
    "KEY_TAKEAWAY_FONT_SIZE",
    "KEY_TAKEAWAY_POLICY",
    "MAX_CONTENT_REGIONS",
    "MAX_OPAQUE_LABEL_BACKGROUND",
    "MAX_PAGE_ACTIONS",
    "MAX_SEGMENT_ACTIONS",
    "MAX_VISIBLE_LABELS",
    "MIN_PANEL_BODY_FONT_SIZE",
    "MIN_SHAPE_ACTION_RATIO",
    "MIN_TAKEAWAY_FONT_SIZE",
    "PAGE_COMPOSITION_POLICY",
    "PANEL_TITLE_FONT_SIZE",
    "PREVIEW_MAX_SECONDS",
    "PREVIEW_MIN_SECONDS",
    "PREVIEW_POLICY",
    "PROJECT_POLICY_VERSION",
    "SYNC_POLICY",
    "VISUAL_PLANNING_POLICY",
    "find_counter_patterns",
    "policy_version_at_least",
    "prompt_with_policy",
]
