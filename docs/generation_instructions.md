# Persistent Generation Instructions

**Source of truth in code:** `src/ai_video_generator/prompts/policy.py`
**Policy version:** 4.0.0

Every runtime prompt imports this policy through
`ai_video_generator.prompts.prompt_with_policy`. Changing the policy module
changes future Planning, Script, Example & Visual, Whiteboard Director,
orchestration, and QA behavior without editing individual prompts.

## Core presentation rules

- Produce one continuous educational whiteboard presentation, not a numbered
  slide deck and not a dashboard of unrelated cards.
- Never render scene counters, slide numbers, total-scene counters, "Scene 1 of
  8", "Scene 01 / 08", "SCENE-001", or equivalent labels in titles, captions,
  headers, overlays, transitions, narration, or on-screen text.
- Keep meaningful educational section titles.
- Show only a whiteboard; never show an instructor, presenter, face, body, hands,
  avatar, or human representation.
- Ground all content in the supplied source excerpts and allowed source IDs. Do
  not invent facts, citations, examples, or terminology.
- Build introduction, logically ordered explanations, examples, and conclusion.
  Do not add filler or decorative visuals.
- One main concept per page. A genuinely different concept gets its own page.

## One-main-concept page composition

- Planning records one `main_concept` and one `visual_focus` per scene.
- Topics are supporting facets of that same concept, not a list of unrelated
  chapters. A page has at most six supporting topics.
- A page may contain multiple components only when they are parts of one
  coherent illustration, such as input/hidden/output layers, an encoder/decoder
  pair, a graph with axes and a curve, or a process with connected stages.
- Do not routinely place four independent mini-diagrams in a 2x2 grid.
- Do not merge architecture, loss, optimization, evaluation, and applications
  into one crowded page merely because they belong to the same chapter.
- Prefer one dominant illustration that fills most of the board. At most three
  content regions are allowed: the dominant diagram plus up to two narrow
  annotation/summary strips.
- The number of pages is determined by meaningful concepts and required depth,
  never by a fixed page count.

## Progressive whiteboard drawing

- Every narration segment must have at least one meaningful drawing action.
- Build each diagram stepwise: axes, containers, or layers first; then
  components and data; then connections and flow; then anchored labels.
- Never draw a complete complex diagram in one action.
- At least 55% of actions must be drawing actions.
- For a substantive diagram, use at least three distinct drawing primitive types
  and at least one of `draw_curve`, `draw_axis`, `draw_grid`, `draw_polygon`, or
  `draw_dot`.
- Represent actual subject structures:
  - neural networks: individual neurons, layers, connections, inputs, outputs,
    and data-flow arrows;
  - gradient descent: labelled axes, a loss curve, a start point, optimization
    steps, and a minimum;
  - CNNs: an input grid, filters, feature maps, pooling, and output;
  - transformers: tokens, embeddings, Q/K/V, attention links, and output.
  These are examples of required detail, not fixed templates.
- Use `write_label` with one anchor point for component annotations. Use
  `write_text` only for a short bottom key-label strip or conclusion. Use
  `write_equation` for formulas.
- Use `semantic_role` on actions and `rows`/`columns` for real grids and
  matrices.
- Every shape must encode a real relationship, process, comparison, quantity, or
  spatial structure. No decorative complexity.
- Use at most 14 actions per narration segment and at most 60 actions per
  scene. Prefer 25-45 focused actions for a rich 60-100 second explanation.

## Annotation visibility and placement

- The drawing is primary. Labels and callouts must never hide neurons,
  connections, curves, architecture components, arrows, or other meaningful
  drawing elements.
- Prefer transparent text with a subtle white halo. Use only small, translucent
  backgrounds when contrast genuinely requires them. Never place a large opaque
  rectangle over the main illustration.
- Place labels in nearby free whitespace and use a thin leader line to the
  relevant component. Avoid crossing arrows, curves, nodes, and architecture
  blocks.
- Resolve label-to-label collisions and keep labels inside the visible canvas.
  If no free space exists, shorten the label, drop the lowest-priority label, or
  move the explanation to the Key Idea panel.
- Use concise labels (one to four words when possible). Detailed definitions,
  mechanisms, formulas, and examples belong in the panel.
- Keep annotation density low. The drawing remains visually dominant.
- The renderer uses shape occupancy, label collision checks, and reserved
  summary/equation regions to place callouts without covering important content.

## Key takeaway readability

- The panel takeaway is 19 px at 1920×1080; the board takeaway strip is at least
  18 px.
- Use a prominent takeaway statement, strong contrast, and 1.25–1.4 line spacing.
- Maintain hierarchy: panel heading, concept title, definition, supporting
  bullets, key terms, and takeaway.
- Keep bullets concise and allow the takeaway to wrap. Do not shrink below the
  readability threshold to force more content into the panel; shorten or
  reorganize instead.

## Preview mode

- Preview mode is a real production run of the same agents, prompts, drawing
  contracts, typography, panel, and Remotion renderer.
- It generates approximately 60 seconds: a short title, one representative
  concept with a rich illustration, progressive drawing, synchronized narration,
  and the expanded panel.
- Reuse cached ingestion, chunks, embeddings, and lesson plans when the input
  matches. Do not generate all pages or narration for a preview.
- Render only the selected preview scene(s), never the complete lesson followed
  by trimming.
- Keep preview artifacts isolated from full-lesson artifacts.
- Preview and full mode share the same policy; approved visual settings carry
  over to full generation.

## Synchronization

- Narration segments are timing anchors; every action references its segment.
- Never show a visual before the narration introduces it.
- Order actions to follow the explanation order.
- Keep the completed diagram visible while it is being discussed.
- The Key Idea panel shows the explanation card attached to the active narration
  segment. Its definition, steps, terms, formula, example, and takeaway must
  describe the same concept as the drawing and narration at that moment.
- Use measured sentence/word timing where available; avoid arbitrary fixed
  delays when narration timing provides a better reference.
- Narration, on-screen text, drawing, and panel must explain the same idea at the
  same time.

## Expanded Key Idea panel

Each explanation card contains:

- a concept title;
- a short definition;
- two to five how-it-works steps;
- important key terms with short glosses;
- a relationship between components or quantities when relevant;
- an exact formula when the source provides one;
- a short practical example when supported;
- a takeaway;
- a short why-it-matters explanation.

Cards cover every narration segment, or at most three adjacent segments that
explain the same sub-step. The panel never pastes the whole chapter into one
card. It updates naturally as the lesson progresses.

## Content-driven duration

- Choose page count and durations from concepts, structure, and complexity.
- Do not force 5 or 10 minutes.
- Short documents generally produce shorter videos; dense documents may produce
  longer ones.
- One main concept per page may require more pages than a crowded summary. That
  is correct when concepts are genuinely distinct.
- Do not truncate core concepts to hit a target; do not add repetition to inflate
  duration.
- Prefer roughly 45-120 seconds of narration per page for an intermediate
  whiteboard lesson with a rich diagram.
- An optional user duration is a preference, not permission to omit content.
- Final duration is calculated from actual narration and the rendered timeline.

## Visual planning

- Attach every visual item and explanation card to the narration segment IDs it
  explains.
- All visuals and explanations on a page must support that page's main concept.
- Describe components, relationships, steps, examples, and exact labels.
- Do not specify coordinates or drawing primitives; the Whiteboard Director owns
  those.
- Never include scene numbers or progress counters.

## QA and acceptance

- Technical FFmpeg validation is necessary but not sufficient.
- After rendering, extract title, per-scene, and conclusion frames.
- Check for counters, blank/inactive scenes, missing drawings, overlapping or
  cropped text, unreadable labels, inconsistent layout, and missing progressive
  change.
- Check page focus: at most three content regions, one dominant illustration, no
  2x2 independent-card grid.
- Check diagram richness: distinct primitive types, rich primitives, anchored
  labels, and a healthy drawing ratio.
- Check the Key Idea panel: every narration segment covered, complete cards, and
  semantic synchronization.
- Check annotation backgrounds are transparent/minimal, labels have not been
  dropped by excessive density, and anchors are not at the canvas edge.
- Check the takeaway font size against the 18 px readability threshold.
- In preview mode, check duration is 50–70 s and exactly one representative page.
- Inspect representative frames manually for labels covering drawings, clipped
  takeaways, and text outside the canvas.
- Compare representative visual moments with narration timing.
- Fix root causes and re-render when critical issues are found.
- Record what was programmatically checked and what was visually inspected.
