# AI Technical Study Guide

**Project:** AI Educational Video Generator  
**Repository:** `YoussefHegazy74/Ai-Video-Generator`  
**Branch:** `release/ai-educational-video-generator`  
**Document purpose:** Technical study and defense reference for the implemented AI system  
**Source of truth:** Current source code, tests, configuration, and stored artifacts in this repository  
**Verified test state:** 391 unit tests and 24 integration tests passing at the time of this update  
**Scope:** AI architecture, document understanding, retrieval, planning, multi-agent generation, TTS/localization, deterministic rendering, and the Student Assistant. Application/UI implementation is intentionally out of scope.

> **Verification note:** The system was not subjected to a live human quality evaluation while producing this guide. Statements marked **Implemented** are supported by source code and tests. Statements about real semantic answer quality, visual pedagogical quality, or Arabic pronunciation quality remain **Not independently verified** unless a live/human evaluation is later performed.

---

## How to use this guide

- **Implemented** means the behavior exists in the current source code or stored artifacts.
- **Legacy** means the code remains for compatibility but is not the active full lesson-generation path.
- **Limitation** means the current implementation has a real constraint or unverified quality risk.
- **Potential risk** means live model behavior could expose the issue, but it has not been proven by a controlled experiment.

Simple architecture diagrams:

```text
PDF/DOCX
  → text extraction
  → page/section chunks
  → embeddings
  → ChromaDB knowledge layer
       ├─ Adaptive Planner context (direct full document or hierarchical analysis)
       │    → lesson plan
       │    → per-scene Script / Visual / Whiteboard agents
       │    → Scene JSON
       │    → Edge TTS
       │    → Remotion
       │    → MP4 validation + visual QA
       └─ Student Assistant RAG
            → query embedding
            → document-scoped retrieval
            → grounded answer + citations
```

The document is the source of truth. The LLM generates structured text and planning decisions; ordinary deterministic code handles parsing, contracts, audio assembly, and rendering.

---

# Chapter 1 — Project Overview and AI Architecture

## 1.1 The problem

Educational material usually arrives as a long PDF or DOCX. A static document contains facts, but it does not provide a guided explanation, visual teaching, or a way to ask a follow-up question grounded in the same source.

The project turns one educational document into two connected AI outputs:

1. A narrated whiteboard lesson generated from the document.
2. A document-scoped question-answering assistant that retrieves evidence from the same document.

## 1.2 Input and output

**Input:** one PDF or DOCX educational document.

**Primary output:** a deterministic whiteboard MP4 with narration and structured visual scenes.

**Secondary output:** grounded answers with source citations from the same document.

**Important:** the website is only a demonstration interface. It is not part of the AI architecture discussed here.

## 1.3 High-level AI architecture

```text
Source document
  → Ingestion: PDF/DOCX text extraction
  → Chunking: page-aware chunks with source metadata
  → Embeddings: semantic vector representation
  → ChromaDB: document-scoped vector knowledge store
       ├─ Adaptive Planner context
       │    ├─ Direct mode: all chunks when the full document fits
       │    └─ Hierarchical mode: every section/batch analyzed, then consolidated
       │         → PlanningAgent
       │         → ScriptAgent / VisualDesignAgent / WhiteboardDirectorAgent
       │         → ScenePackager
       │         → Edge TTS
       │         → Remotion renderer
       │         → MP4 validation + visual QA
       └─ Student Assistant
            → retrieval + reranking
            → grounded answer + validated citations
```

## 1.4 Components and boundaries

| Component | AI responsibility | Deterministic responsibility |
|---|---|---|
| PDF/DOCX ingestion | None | Text extraction, page reconstruction, section detection |
| Chunking | None | Page-aware chunks and metadata |
| Embedding service | Semantic representation | Batch transport and vector storage |
| ChromaDB | Vector search | Persistence, collection isolation, metadata filters |
| Planner context builder | Chooses full vs hierarchical access | Budgeting, coverage bookkeeping, batching |
| PlanningAgent | Lesson structure and scene briefs | Schema/ID validation |
| ScriptAgent | Narration and key points | Source-ID and duration validation |
| VisualDesignAgent | Visual items and explanation cards | Contract validation |
| WhiteboardDirectorAgent | Board layout and drawing actions | Coordinate/schema/reference validation |
| ScenePackager | None | Canonical ScenePackage assembly |
| Edge TTS | Speech synthesis | Audio duration and boundary measurement |
| Remotion renderer | None | Frame generation from structured JSON |
| Visual QA | None | Frame sampling, structural checks, counter detection |
| Student Assistant | Grounded answer generation | Retrieval filtering, citation ID validation |

## 1.5 What the AI does not do

- It does not fine-tune the language model on the uploaded document.
- It does not pass every raw document to the model in every mode.
- It does not use a generative text-to-video model.
- It does not let the renderer interpret free-form LLM prose.
- It does not guarantee factual correctness merely because a citation ID exists.

---

# Chapter 2 — Document Ingestion and Processing

## 2.1 PDF extraction

Relevant module: `src/ai_video_generator/ingestion/pdf_parser.py`.

`parse_pdf` opens the PDF with PyMuPDF and extracts text using:

```python
raw = doc[index].get_text("text")
```

The extractor preserves page numbers and detects section headings using a numeric-heading pattern and a small known-heading list. It also treats a first page containing `Contents` as front matter.

What is extracted:

- page text,
- page number,
- page-level section title when a heading is detected,
- PDF metadata,
- a document title from metadata, first page text, or filename stem.

What is **not** extracted:

- images,
- diagrams,
- tables as structured tables,
- captions,
- page layout/reading order,
- formulas as structured equations,
- OCR text from scanned pages.

A scanned PDF therefore typically yields no usable chunks. A mixed PDF can silently lose all scanned pages while preserving the text pages.

## 2.2 DOCX extraction

Relevant function: `parse_docx` in `pdf_parser.py`.

The DOCX path reads `document.paragraphs`, uses Word heading styles and the numeric-heading detector for section titles, and groups paragraphs into deterministic pseudo-pages of roughly 2,500 characters.

Consequences:

- “Page numbers” for DOCX are pseudo-pages, not necessarily Word pages.
- Tables, images, text boxes, headers, footers, and footnotes are not extracted.
- DOCX title is derived from the filename stem, not from document metadata.
- A long paragraph sequence can have sections that do not align with visible Word page breaks.

## 2.3 Cleaning and normalization

Relevant module: `src/ai_video_generator/ingestion/content_normalizer.py`.

Cleaning operations include:

- removal of lines matching a `... | Page N` header pattern,
- bullet normalization,
- replacement of replacement characters (`\ufffd`) with quotes,
- whitespace normalization,
- paragraph splitting.

The normalizer keeps paragraph breaks for chunking. It does not perform OCR, layout analysis, or semantic table reconstruction.

For speech, `normalize_for_speech` replaces operators and symbols:

```text
->  to
=>  to
*   times
/   divided by
^   to the power of
=   equals
+   plus
%   percent
_   space
~   approximately
&   and
```

This is helpful for narration but can change the meaning of code, paths, units, or formulas. The current code does not distinguish technical spans from ordinary prose.

## 2.4 Section detection

The PDF detector recognizes:

- numbered headings such as `1. What is Deep Learning?`,
- a small set of known headings such as `Glossary` and `Frequently Asked Questions`.

It does not reliably detect:

- unnumbered headings,
- bold/styled headings with no numeric prefix,
- headings split across lines,
- headings in scanned images,
- multi-column reading order.

When section detection fails, pages may all use the previous section or `Document`. Because later Planner context grouping is section-based, this can collapse an entire document into one section.

## 2.5 Chunking

Relevant module: `src/ai_video_generator/ingestion/chunking.py`.

Current strategy:

- split within each page,
- target size about **1,000 characters**,
- overlap about **120 characters**,
- sentence-aware splitting where possible,
- never merge chunks across page boundaries,
- short pages remain short chunks.

Each chunk stores:

```text
chunk_id
document_id
page_number
section_title
text
char_count
token_estimate
ordinal
metadata:
  document_id
  chunk_id
  chunk_index
  source_filename
  page_number
  section_title
  ordinal
```

The page-level strategy preserves citation provenance, but a concept spanning multiple pages is split across chunks. The overlap is short relative to the 1,000-character target.

## 2.6 Current ingestion limitations

- No OCR fallback.
- No figure, table, or caption understanding.
- No reading-order or multi-column layout analysis.
- Formula and code preservation is not guaranteed through normalization and TTS.
- DOCX page numbers are synthetic.
- Headings are heuristic.
- Text-only extraction can exclude the most educational part of a visual STEM document.

---

# Chapter 3 — Embeddings and Vector Database

## 3.1 What an embedding is

An embedding maps text to a numeric vector. Texts that are semantically similar tend to have vectors that are close in the embedding space. The project uses embeddings to find source chunks that are relevant to a question or to a content-derived section query.

## 3.2 Actual embedding configuration

Relevant files:

- `src/ai_video_generator/rag/embeddings.py`
- `src/ai_video_generator/integrations/llm_provider.py`
- `src/ai_video_generator/core/settings.py`

Default embedding model:

```text
text-embedding-3-small
```

Provider:

```text
OpenCode Go OpenAI-compatible endpoint
```

The embedding service calls the provider in batches. The embedding model is separate from the chat model.

## 3.3 Vector storage

Relevant module: `src/ai_video_generator/rag/vector_store.py`.

ChromaDB runs locally. A collection is created per document, using a sanitized/truncated document ID. Each stored record includes:

- chunk text,
- chunk ID,
- document ID,
- chunk index,
- source filename,
- page number,
- section title,
- ordinal,
- content hash,
- embedding vector.

Cosine distance is used. The retriever converts distance to similarity approximately as:

```text
similarity = max(0, 1 - distance)
```

## 3.4 Document isolation

Document isolation has two layers:

1. A separate Chroma collection per document.
2. A `document_id` metadata filter in retrieval.

The planner and assistant should never query another document’s evidence. The student assistant also checks the conversation/document owner scope before retrieval.

## 3.5 Indexing workflow

`DocumentIndexer.index_document`:

1. loads the document,
2. chunks it,
3. validates the chunk count against the configured maximum,
4. checks an existing manifest/content hash/chunk count,
5. embeds all chunks when reindexing is needed,
6. resets the document collection,
7. stores chunks and vectors,
8. writes an index manifest,
9. marks the document ready.

The manifest contains document ID, content hash, source filename, chunk count, collection name, embedding model, and indexing time.

**Important limitation:** index validity checks content hash and chunk count, but does not currently verify that the stored embedding model/dimension matches the current model. A model change could reuse an incompatible collection unless the index is rebuilt.

## 3.6 Embedding limitations

There is no labeled retrieval benchmark in the repository. The project has not measured recall, precision, or nDCG for `text-embedding-3-small` on its documents. Tests use constant fake vectors in several places, so passing tests do not prove semantic retrieval quality.

---

# Chapter 4 — RAG and Dynamic Retrieval

## 4.1 RAG in this project

Retrieval-Augmented Generation means retrieving source evidence before asking the model to answer or plan. The project uses RAG for:

- the Student Assistant’s document-grounded answers,
- dynamic section-based queries in the selective context layer,
- source traceability and citations.

## 4.2 Student Assistant retrieval pipeline

Relevant modules:

- `src/ai_video_generator/assistant/retrieval.py`
- `src/ai_video_generator/assistant/answering.py`
- `src/ai_video_generator/assistant/chat.py`

Pipeline:

```text
student question
  → optional follow-up query construction
  → query embedding
  → ChromaDB top candidates (default 24)
  → similarity filtering (default minimum 0.12)
  → exact-text duplicate removal
  → lexical-overlap rerank
  → context selection (default top 8, at most 6,000 characters)
  → answer prompt with allowed chunk IDs
  → JSON answer
  → citation ID validation
  → support-term check
  → citation/source payload
```

The default configuration is in `src/ai_video_generator/assistant/config.py`:

```text
top_k = 8
candidate_k = 24
min_similarity = 0.12
context_chars = 6,000
max_history_messages = 8
max_citations = 6
```

## 4.3 Dynamic lesson-side queries

Relevant legacy/fallback module: `src/ai_video_generator/agents/planning/context.py`.

The previous fixed query:

```text
deep learning concepts neural networks training architectures
regularization evaluation applications challenges
```

was removed from the active generation path.

The selective context implementation now:

1. groups chunks into contiguous sections,
2. extracts content terms,
3. uses the section title + key terms + first sentence as a query,
4. retrieves a small number of chunks per section,
5. ranks by vector similarity and lexical overlap,
6. selects evidence with section coverage and redundancy controls.

This legacy selection layer is not the active full-generation Planner path after the adaptive-context change. It remains available for compatibility and tests. The Student Assistant still uses its own retrieval pipeline.

## 4.4 Why dynamic queries matter

A fixed query assumes a domain. A section-based query is derived from the actual uploaded content and can adapt to embedded systems, networks, biology, or other fields. It does not eliminate retrieval errors, especially when headings are poor or a section has multiple concepts.

## 4.5 Retrieval limitations

- Similarity threshold `0.12` is permissive.
- No cross-encoder or semantic reranker is used.
- Lexical reranking uses exact token overlap; synonyms and paraphrases can be missed.
- The assistant selects at most 6,000 characters of evidence.
- A page/section citation can be real while the claim is only partially supported.
- PDF/DOCX extraction may already have removed important non-text evidence.
- The Planner’s adaptive modes do not depend on retrieval recall for full-document access, but the Assistant still does.

---

# Chapter 5 — Adaptive Full-Document Understanding

This chapter describes the most important recent change.

## 5.1 Original problem

The earlier Planner path used `build_planner_context` and imposed:

- maximum **36 chunks**,
- maximum **32,000 characters**,
- a per-section chunk cap,
- a selected-evidence prompt.

The document was parsed, chunked, and embedded, but the Planner’s language-model input contained only the selected subset plus a compact outline. Important content could therefore be excluded before lesson planning.

The limitation was not that parsing or indexing failed. It was that the model never saw the omitted content.

## 5.2 Why not always send the whole document?

A single LLM request has a finite context window shared by:

- system instructions,
- document/evidence text,
- JSON structure,
- preferences and outline,
- expected output,
- safety margin.

Large documents may exceed that window. A responsible system must either fit the full content or process it in a controlled hierarchy. It must not silently truncate.

## 5.3 Provider and application budgets

The configured model metadata reported:

```text
Model: deepseek-v4.1-flash
Provider context window: 1,000,000 tokens
Provider output limit: 384,000 tokens
```

The application deliberately configures:

```text
OpenCode Go max output tokens: 16,384
Planner safety reserve: 16,000 tokens
Planner prompt overhead reserve: 20,000 tokens
Token estimator: approximately 3 characters per token
```

The exact values are implemented in:

- `src/ai_video_generator/core/settings.py`
- `src/ai_video_generator/agents/planning/budget.py`

The provider limit and application limit must not be confused. The provider context is 1,000,000 tokens; the project reserves output and prompt space before deciding what fits.

## 5.4 Direct full-document mode

Relevant module: `src/ai_video_generator/agents/planning/adaptive_context.py`.

Direct mode is selected when the full document payload fits the conservative budget.

The payload contains:

- all chunks in original ordinal order,
- every chunk ID,
- page number,
- section title,
- source text,
- the complete section outline.

No 36-chunk limit is applied. No retrieval selection is required for Planner access.

The model receives all chunks in one request. The Planner can still choose which content becomes scenes; full access does not mean every sentence must appear in the final lesson.

For the existing 24-chunk Deep Learning sample, direct mode processed 24/24 chunks and estimated only about 8,462 tokens for the document payload.

## 5.5 Hierarchical mode

If the full payload does not fit, `analyze_document` performs Stage A section analysis.

### Stage A — Section analysis

- Every section is processed.
- A large section is split into ordered batches.
- Each batch is checked against the token budget.
- The model extracts structured educational information:
  - concepts and sub-concepts,
  - definitions,
  - explanations,
  - formulas,
  - examples,
  - procedures,
  - comparisons,
  - prerequisites,
  - warnings and exceptions,
  - terminology,
  - important details.
- Every extracted item must reference source chunk IDs from its batch.
- Page numbers are derived from the cited chunks, not trusted from model output.
- A failed batch raises a visible error; it is not skipped.

Relevant file: `src/ai_video_generator/agents/planning/document_analysis.py`.

### Stage B — Consolidation

The batch analyses are merged deterministically in section order. All section identities, chunk IDs, concepts, and page references are retained. The result is written to:

```text
<lesson_dir>/document_analysis.json
```

The cache is reused only if the document ID and full chunk set match. If the consolidated representation does not fit the Planner budget, the job fails visibly rather than truncating important content.

### Stage C — Planning

`PlanningAgent` receives the consolidated analysis and plans the lesson from it. The Planner can cite source chunks from the complete analyzed document. Downstream scene briefs retain exact source chunk text for the chunks cited by the plan.

## 5.6 Coverage validation

Relevant module: `src/ai_video_generator/agents/planning/coverage.py`.

The coverage report records:

- processed chunks,
- total chunks,
- unprocessed chunks,
- plan-represented chunk IDs,
- covered sections,
- uncovered sections,
- covered concepts,
- uncovered concepts,
- intentionally excluded sections and concepts.

It is written to:

```text
<lesson_dir>/planner_coverage.json
```

The Planner may declare `coverage.excluded_sections` with reasons. The coverage report separates these intentional exclusions from genuinely uncovered material.

Coverage status values include:

```text
complete
complete_with_exclusions
partial
processing_failed
```

A coverage report is not a correctness proof. It proves what was processed and what was represented in the plan, not that every claim is factually true.

## 5.7 Comparison

| Aspect | Old bounded context | Direct mode | Hierarchical mode |
|---|---|---|---|
| Planner document access | Selected subset | All chunks | Consolidated section analysis |
| Chunk limit | 36 maximum | No 36-chunk cap | Every chunk through batches |
| Character limit | 32,000 | Full payload if budget fits | Section batches within budget |
| Selection phase | Retrieval + ranking | None required | Section/batch analysis |
| Coverage | Best effort; not plan-checked | All chunks passed | Every chunk processed; coverage report |
| Large document | Could omit content | Falls back to hierarchical | Explicit hierarchical processing |
| Main risk | Missing content | Prompt budget rejection | Extraction detail loss / consolidation size |

## 5.8 Current limitations

- Stage A caps the concept array at 40 items per batch.
- Hierarchical extraction can lose details during LLM summarization.
- The consolidated representation can itself exceed the Planner budget; the pipeline then fails visibly.
- The Planner has a maximum of 18 scenes, so full document access does not imply every concept appears in the final lesson.
- Direct mode is still bounded by the provider/application request limits.
- No live semantic quality benchmark was run for this guide.

---

# Chapter 6 — LangGraph and AI Agents

## 6.1 The graph

Relevant module: `src/ai_video_generator/agents/orchestration/workflow_orchestrator.py`.

Current graph:

```text
START
  → ingest
  → personalize
  → plan
  → scene
  → tts
  → render → validate → qa → END
        ↑       │
        └───────┘
      if more scenes
```

The `scene` node invokes:

1. ScriptAgent,
2. VisualDesignAgent,
3. WhiteboardDirectorAgent,
4. ScenePackager.

After TTS, the graph conditionally loops to the next scene or renders.

## 6.2 State

`PipelineState` carries:

- document and chunks,
- embeddings/store,
- preferences,
- lesson plan,
- scene index,
- scene artifacts,
- previous whiteboard plan,
- video/render/validation/QA paths,
- language/audience/analogy configuration,
- generation mode,
- planner coverage.

The state is typed and explicit. Agents exchange contracts rather than free-form chat.

## 6.3 Why LangGraph

The workflow has:

- multiple stages,
- a conditional per-scene loop,
- persistent artifacts,
- retries,
- validation gates,
- checkpoint/resume.

A simple one-call prompt cannot express the planning, per-scene generation, audio, rendering, and validation boundaries with the same control.

## 6.4 Agentic but bounded

This is an agentic workflow in the sense that specialized LLM-driven steps plan and generate structured content under a graph. It is not an autonomous agent swarm:

- no agent chooses its own tools,
- no agent controls the renderer,
- no agent bypasses contracts,
- the graph owns order and state,
- validation gates decide what can continue.

## 6.5 Error handling

- Provider transport errors use bounded retries in `OpenCodeGoClient`.
- Agent output validation has a small retry budget.
- JSON/schema/reference errors are surfaced as typed errors.
- Failed sections in hierarchical analysis are not silently ignored.
- Scene checkpoints allow resume after failure.

---

# Chapter 7 — Personalization and Lesson Planning

## 7.1 PersonalizationAgent

Relevant module: `src/ai_video_generator/agents/personalization/personalization_agent.py`.

Audience levels:

```text
beginner
intermediate
advanced
```

Analogy configuration:

```text
none
football
cooking
gaming
```

The historical field name `teaching_style` is retained for compatibility, but it now stores the analogy style. `whiteboard` is not a selectable analogy style. The visual format is always whiteboard.

Guidance:

- **none**: direct technical explanations; practical examples only where useful.
- **football/cooking/gaming**: analogies only when they genuinely clarify source content.
- Every style preserves:
  - whiteboard-only visuals,
  - no presenter/face/avatar,
  - progressive drawings,
  - no scene/slide numbers,
  - source fidelity.

Custom guidance is appended through the existing `custom_guidance` field. It is not independently fact-checked.

## 7.2 PlanningAgent

Relevant module: `src/ai_video_generator/agents/planning/planning_agent.py`.

Input in adaptive mode:

- full document payload (direct), or
- consolidated document analysis (hierarchical),
- audience/language/analogy guidance,
- content profile,
- duration/scene instructions.

Output schema:

```text
lesson_title
scenes:
  title
  objective
  main_concept
  visual_focus
  topics
  target_duration_seconds
  source_chunk_ids
optional coverage:
  excluded_sections:
    section
    reason
```

The Planner must cite real selected/analyzed chunk IDs. It cannot invent IDs.

## 7.3 Scene distribution

`estimate_content_profile` uses total word count to suggest a scene count and duration range. The absolute limit is **18 scenes**. Scene durations are clamped to practical bounds and can be scaled to a requested total.

Full-document access improves available evidence; it does not remove the 18-scene cap or guarantee that every concept becomes a scene.

## 7.4 Planning constraints and limitations

- One main concept per scene.
- Each scene needs a visual focus.
- Source IDs are validated.
- Coverage is reported after planning.
- Schema validation does not prove factual accuracy.
- The Planner can omit important content; coverage makes omissions visible, not impossible.

---

# Chapter 8 — Scene Generation and Whiteboard Visual Planning

## 8.1 ScriptAgent

Input: one `ScenePlanningInput` containing the scene brief, selected pages, source excerpts, and preferences.

Output: `SceneScript` with narration segments, key points, source IDs, language, and duration estimates.

The script agent does not receive the full document; it receives the source excerpts attached to its scene by the Planner. Therefore, scene-local grounding depends on the Planner’s source selection.

Validation checks:

- scene ID consistency,
- source IDs belong to the allowed scene sources,
- positive duration,
- duration/pacing warnings,
- language consistency.

Validation does not prove that the narration is entailed by the source.

## 8.2 VisualDesignAgent

Outputs:

- dominant visual item,
- explanation cards,
- key terms,
- examples,
- exact text,
- source IDs.

Validation checks schema, references, segment coverage, and structural consistency. It does not semantically verify that a diagram explains the concept.

## 8.3 WhiteboardDirectorAgent

Inputs:

- scene brief,
- script,
- optional previous whiteboard plan,
- visual plan.

Outputs:

- board regions,
- ordered drawing actions,
- handwriting cues,
- highlights,
- continuity decisions.

Supported primitives include:

```text
write_text
write_equation
write_label
draw_line
draw_arrow
draw_rectangle
draw_circle
draw_path
draw_curve
draw_polygon
draw_grid
draw_axis
draw_dot
erase
```

Coordinate space is normalized 0.0–1.0.

## 8.4 Validation rules

The orchestrator enforces/checks:

- content regions,
- dominant illustration size,
- no 2×2 independent-card grid,
- minimum and maximum drawing actions,
- minimum fraction of drawing actions,
- distinct primitive types,
- rich primitive presence,
- anchored labels,
- unanchored text limits,
- every narration segment has visual actions,
- actions per segment limits,
- continuity/carry-over references.

**Limitation:** these are structural and style rules. They can force a diagram-centric response for non-diagrammatic material, and they do not guarantee semantic visual correctness.

## 8.5 ScenePackage

`ScenePackager` deterministically combines:

- scene brief,
- script,
- whiteboard plan,
- visual plan,
- source excerpts,
- timing timeline.

The resulting `ScenePackage` is the provider-neutral contract passed to rendering. It contains no provider prompts or API fields.

## 8.6 Progressive reveal

Every drawing action references a `segment_id`. The renderer maps actions to measured audio sentence boundaries so labels/drawings appear with the narration. If sentence boundaries are unavailable, actions are distributed within the segment; synchronization becomes coarser.

## 8.7 Domain-neutral versus domain-specific

The clean architecture is domain-neutral: chunks, sections, source IDs, and structured visual actions can represent any subject. In practice, the drawing policy and validation contain ML-centric examples (neurons, loss curves, CNNs, transformers) and require rich primitives for substantive pages. This can bias or over-constrain unfamiliar domains.

---

# Chapter 9 — Text-to-Speech and Localization

## 9.1 Active lesson-generation path

The active full-generation path uses `EdgeTTSService` from:

```text
src/ai_video_generator/tts/edge_tts_provider.py
```

It synthesizes one audio file per narration segment with the configured Edge voice.

Default voices from settings:

```text
English: en-US-AriaNeural
Arabic: ar-EG-ShakirNeural
```

The service measures audio duration via mutagen. Edge TTS can return sentence boundaries used for visual synchronization.

## 9.2 Fallback

If Edge TTS fails and fallback is `windows_sapi`, Windows SAPI synthesizes a WAV. SAPI does not provide the same sentence boundaries; synchronization becomes less precise.

## 9.3 Narration segmentation

Each narration segment is a synchronization unit. TTS produces one audio file per segment. The renderer builds the timeline from actual audio durations and sentence boundaries.

## 9.4 Arabic path

For standard lesson generation, Arabic language selection changes planning/script/visual prompts using the Arabic policy and typography rules. Technical Latin terms are preserved in the script.

The active lesson-generation TTS path still uses one Arabic Edge voice. The project also contains a separate mixed-language Arabic pipeline:

```text
MixedLanguageTTSService
ArabicLocalizer
```

It can synthesize Arabic spans with an Arabic voice and English technical spans with an English voice. It is used by a specialized Arabic refinement script, not by the normal lesson-generation path. The stored Arabic v4 artifact in this repository (`deep_learning_intermediate_whiteboard_v4_ar`) was produced by this mixed-language refinement pipeline, not by the standard one-voice path. Do not describe the mixed pipeline as the standard lesson-generation default.

## 9.5 Arabic/Arabic technical term caveat

The script can preserve Latin technical terms, but a single Arabic voice may pronounce English acronyms/model names inconsistently. A human listening evaluation has not been recorded in the repository.

## 9.6 Speech normalization

`normalize_for_speech` changes operators and symbols before synthesis. This can be wrong for code, URLs, file paths, units, or formulas. The current path does not classify technical spans.

---

# Chapter 10 — Deterministic Video Rendering

## 10.1 Remotion’s role

Relevant modules:

- `src/ai_video_generator/video/render_payload.py`
- `src/ai_video_generator/video/remotion_renderer.py`

`build_render_props` converts the lesson plan, scene packages, and actual TTS audio timing into render props. The Remotion renderer runs locally and outputs an MP4.

## 10.2 Scene JSON to frames

The renderer receives:

- scene scripts and segments,
- whiteboard actions with normalized coordinates,
- reveal timing,
- explanation cards,
- audio segment paths and durations,
- sentence boundaries,
- typography/theme data.

It draws labels, diagrams, cards, and handwriting progressively. The LLM is not invoked during rendering.

## 10.3 Synchronization

Audio segment durations determine frame counts. Actions map to sentence boundaries; cards update by active segment. If boundaries are absent, fallback distribution is used.

## 10.4 Validation

Technical validation checks:

- file exists and is non-trivial,
- duration,
- video codec,
- audio codec,
- width/height,
- frame rate.

Visual QA samples early/mid/late frames per scene and checks activity, progressive change, panel coverage, counters, and structural layout metrics. It explicitly cannot replace human review of typography, overlap, educational meaning, or diagram relevance.

## 10.5 Deterministic versus generative video

A generative text-to-video model would synthesize pixels from a prompt. This project instead:

- writes structured scene instructions,
- synthesizes narration,
- draws vector primitives and text deterministically,
- renders frames.

This improves inspectability and reproducibility, but limits visual richness to the supported primitives and renderer layout.

---

# Chapter 11 — Student Assistant and RAG Question Answering

## 11.1 Separate pipeline

The Student Assistant is separate from lesson planning. It uses:

```text
document scoped Chroma collection
  → query embedding
  → top candidates
  → similarity filter
  → duplicate removal
  → lexical rerank
  → context budget
  → grounded answer prompt
  → citation validation
```

## 11.2 Answer construction

The prompt contains:

- student question,
- requested language,
- recent conversation history,
- retrieved evidence with chunk IDs/page/section,
- allowed citation IDs,
- grounding rules.

The answer schema includes:

```text
answer
supported: supported | partial | unsupported
language
citation_chunk_ids
additional_information
```

If no evidence exists, the service returns an honest unsupported message without calling the LLM.

## 11.3 Citation validation

- Citation IDs must be in the retrieved evidence.
- IDs are deduplicated.
- A term-overlap check keeps citations that share non-stopword tokens with answer/question.
- If supported/partial has no valid citation, generation fails and a citation-reminder retry is attempted.

This is keyword-level support, not entailment. `additional_information` is not source-validated.

## 11.4 Limitations

- Low similarity threshold can admit irrelevant evidence.
- No semantic reranker or NLI verification.
- Context is capped at 6,000 characters.
- Retrieval cannot recover content that ingestion never extracted.
- A real citation ID does not prove the claim is correct.

---

# Chapter 12 — Evaluation, Validation, and Limitations

## 12.1 Tests

Verified test state for this guide:

```text
391 unit tests passed
24 integration tests passed
```

Tests cover:

- contracts and schemas,
- source-ID validation,
- orchestration and resume,
- job lifecycle,
- API behavior,
- visual/technical validation,
- planner context, direct/hierarchical modes, batching, coverage,
- assistant retrieval/grounding behavior.

## 12.2 What structural tests prove

They prove that:

- formats parse,
- contracts validate,
- the graph executes expected steps,
- coverage reports are produced,
- failures are surfaced,
- deterministic components behave consistently.

## 12.3 What they do not prove

They do not establish:

- factual accuracy of LLM content,
- coverage quality of a real large document,
- retrieval recall/precision on a domain corpus,
- educational quality,
- visual semantic relevance,
- Arabic pronunciation/translation quality,
- behavior on scanned or figure-heavy PDFs.

## 12.4 Verified versus potential limitations

**Verified limitations**

- Text-only ingestion; no OCR/figure/table understanding.
- Current whiteboard prompt/validation has ML/diagram-centric examples.
- Stage A hierarchical extraction has bounded output per batch.
- Consolidated analysis can exceed the Planner budget; it then fails visibly.
- Planner maximum is 18 scenes.
- Student citation support is heuristic.
- The standard lesson path uses single-voice Edge TTS, not the separate mixed-language pipeline.
- No live semantic quality benchmark.

**Potential risks**

- LLM hallucination despite source IDs.
- Retrieval quality degradation across domains.
- Poor Arabic pronunciation of technical terms.
- Visuals that are structural but pedagogically irrelevant.
- Contradictory source material resolved arbitrarily.
- Custom guidance conflicting with source fidelity.

## 12.5 Coverage versus correctness

`planner_coverage.json` answers:

- Which chunks were processed?
- Which sections/concepts are represented in the plan?
- Which were intentionally excluded?
- Which were not represented at all?

It does not answer:

- Is every claim correct?
- Is every diagram semantically appropriate?
- Is the Arabic translation natural and accurate?

---

# Chapter 13 — Technical Discussion Preparation

### Q1. Why RAG?

Because an LLM’s memory may not contain the uploaded document. RAG retrieves document evidence so the assistant can answer with source traceability and say when evidence is missing.

### Q2. Why embeddings?

Embeddings retrieve semantically related passages even when the student’s wording differs from the source. Keyword matching alone misses paraphrases.

### Q3. Why ChromaDB?

It is a local persistent vector store with per-document collections and metadata filtering. It keeps the capstone self-contained and supports citations by chunk ID/page/section.

### Q4. Why LangGraph?

The workflow has planning, a per-scene loop, TTS, rendering, validation, and checkpoint/resume. LangGraph makes state, ordering, and conditional transitions explicit instead of hiding them in one large prompt.

### Q5. Why multiple agents?

Each step has a different contract and failure mode. Separate planning, narration, visual design, and whiteboard direction can be validated, retried, and inspected independently. The system is bounded by the graph, not an autonomous swarm.

### Q6. Why adaptive full-document understanding?

The old Planner received at most 36 chunks and 32,000 characters. Important content could be absent before planning. Adaptive mode gives the Planner all chunks when possible; otherwise it analyzes every section in batches and consolidates before planning.

### Q7. Why not always send every document in one request?

The model has a 1,000,000-token provider context, but the application reserves output and safety space. A large document, JSON overhead, and instructions can exceed the safe budget. The system uses direct mode only after preflight and uses hierarchical mode otherwise. It never silently truncates.

### Q8. What happens when the context window is exceeded?

The payload is not sent as one oversized request. Hierarchical analysis processes every section/batch. If the consolidated analysis is still too large, the job fails visibly rather than dropping content.

### Q9. How do we know all chunks were processed?

Direct mode passes all chunks. Hierarchical mode tracks every batch’s chunk IDs and raises if any expected chunk is missing. `planner_coverage.json` records processed chunks, plan-represented chunks, and uncovered sections/concepts.

### Q10. Does coverage guarantee factual correctness?

No. Coverage proves processing and representation, not entailment. Source IDs and citations provide traceability but not a proof that a claim is supported.

### Q11. Why JSON between AI and rendering?

The renderer needs deterministic, validated structure: scene IDs, segment IDs, drawing actions, timings, and cards. Free-form prose would be ambiguous, hard to validate, and unsafe to render directly.

### Q12. Why deterministic rendering?

The project is an educational video generator, not a generative text-to-video model. Structured vector/text scenes can be inspected, re-rendered consistently, checkpointed, and validated technically.

### Q13. How are Arabic technical terms handled?

The Arabic prompts preserve Latin technical terms and use RTL typography policy. The active lesson-generation path uses a single Arabic Edge voice; the separate mixed-language Arabic refinement pipeline can route English terms to an English voice but is not the standard lesson-generation path. The stored Arabic v4 artifact was produced by that refinement pipeline.

### Q14. What are the current limitations?

- no OCR/figure/table understanding,
- heuristic section detection and page-level chunks,
- bounded hierarchical extraction,
- potential consolidated-analysis budget failure,
- 18-scene maximum,
- heuristic citation support,
- single-voice Arabic in the standard lesson path,
- no live semantic/educational quality benchmark,
- visual QA is structural, not semantic.

### Q15. What is the most honest one-sentence summary?

The system uses a source-grounded, structured, multi-agent AI pipeline with adaptive full-document planning and deterministic rendering; it is strong in architecture and traceability, but it does not yet guarantee comprehensive factual or pedagogical quality on arbitrary real-world documents.

---

## Appendix — Key code map

| Concern | Path |
|---|---|
| PDF/DOCX parsing | `src/ai_video_generator/ingestion/pdf_parser.py` |
| Text cleaning | `src/ai_video_generator/ingestion/content_normalizer.py` |
| Chunking | `src/ai_video_generator/ingestion/chunking.py` |
| Embeddings | `src/ai_video_generator/rag/embeddings.py` |
| Chroma store | `src/ai_video_generator/rag/vector_store.py` |
| Student retrieval | `src/ai_video_generator/assistant/retrieval.py` |
| Grounded answers | `src/ai_video_generator/assistant/answering.py` |
| Legacy selective context | `src/ai_video_generator/agents/planning/context.py` |
| Adaptive context | `src/ai_video_generator/agents/planning/adaptive_context.py` |
| Token budget | `src/ai_video_generator/agents/planning/budget.py` |
| Hierarchical analysis | `src/ai_video_generator/agents/planning/document_analysis.py` |
| Coverage report | `src/ai_video_generator/agents/planning/coverage.py` |
| Planning agent | `src/ai_video_generator/agents/planning/planning_agent.py` |
| LangGraph orchestration | `src/ai_video_generator/agents/orchestration/workflow_orchestrator.py` |
| Personalization | `src/ai_video_generator/agents/personalization/personalization_agent.py` |
| Script agent | `src/ai_video_generator/agents/scripting/script_agent.py` |
| Visual design | `src/ai_video_generator/agents/visual_design/visual_design_agent.py` |
| Whiteboard director | `src/ai_video_generator/agents/whiteboard/whiteboard_director_agent.py` |
| Scene packaging | `src/ai_video_generator/agents/scene_packaging/scene_packager_agent.py` |
| TTS | `src/ai_video_generator/tts/edge_tts_provider.py` |
| Mixed Arabic TTS | `src/ai_video_generator/localization/tts.py` |
| Render props | `src/ai_video_generator/video/render_payload.py` |
| Remotion renderer | `src/ai_video_generator/video/remotion_renderer.py` |
| MP4 validation | `src/ai_video_generator/video/validation.py` |
| Visual QA | `src/ai_video_generator/video/visual_qa.py` |
| Settings | `src/ai_video_generator/core/settings.py` |

---

**End of guide.**
