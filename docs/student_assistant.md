# Student AI Assistant Backend

The Student AI Assistant is a document-scoped Retrieval-Augmented Generation
(RAG) chat backend for the existing AI Educational Video Generator. It lets a
student ask questions about the uploaded PDF/DOCX source, receive grounded
answers, inspect real page citations, and load video versions generated from
the same document.

This phase implements the backend and frontend-ready APIs. The student website
that consumes them lives in `frontend/` (React 19 + TypeScript + Vite 6).

## Reused components

- `ingestion/document_loader.py` and `ingestion/pdf_parser.py`: PDF/DOCX
  extraction with page and section metadata.
- `ingestion/chunking.py`: page-aware chunking with overlap.
- `rag/embeddings.py`: OpenCode Go `text-embedding-3-small`.
- `rag/vector_store.py`: local ChromaDB persistence, now with document filters
  and richer citation metadata.
- `rag/retriever.py`: existing retrieval facade, now able to accept a document
  scope.
- `integrations/llm_provider.py`: existing OpenCode Go client, model
  `deepseek-v4.1-flash`.
- Existing generation artifacts under `data/generated/`.

The video pipeline is not rewritten. RAG remains a service layer, not a
LangGraph agent.

## Data flow

```text
PDF/DOCX upload
  -> existing extraction + page-aware chunks
  -> content hash and document catalog record
  -> embeddings (OpenCode Go)
  -> document-scoped Chroma collection
  -> index manifest

Student question
  -> conversation lookup and document/index check
  -> embed question
  -> Chroma query restricted by document_id
  -> similarity filter + lexical rerank + duplicate removal + context limit
  -> grounded LLM answer with allowed chunk IDs
  -> validate citations against retrieved chunks
  -> persist user/assistant messages and return structured API response

Generated lessons
  -> existing run_metadata.json artifacts
  -> catalog bootstrap
  -> document/video records associated by source content hash
```

## Chroma collection strategy

- Existing video generation keeps using its per-document collections.
- The existing `lesson_deep_learning_guide` collection is reused as-is.
- Existing chunk metadata is enriched with:
  - `document_id`
  - `chunk_id`
  - `chunk_index`
  - `source_filename`
  - `page_number`
  - `section_title`
  - `ordinal`
  - `content_sha256`
- Enrichment uses Chroma metadata updates, not re-embedding.
- New uploads get content-addressed document IDs such as
  `deep-learning-guide-2076398bd9`; a changed source produces a new document
  version instead of destroying an older index.
- Retrieval is scoped twice:
  1. the collection is document-specific;
  2. Chroma receives a `where={"document_id": ...}` filter.

No cross-document result can be returned through the normal API path.

## Indexing lifecycle

1. Validate extension, size, and non-empty content.
2. Compute SHA-256.
3. If the same content hash already exists, return the existing document; do
   not re-ingest or re-embed it.
4. Save the source under `data/uploads/` using a sanitized content-addressed
   name.
5. Extract pages/sections and chunk the document.
6. Check `data/student_assistant/indexes/<document_id>.json` and the Chroma
   count.
7. If valid, reuse the index.
8. Otherwise embed chunks once, reset only that document's collection, write
   the index, and mark the document ready.
9. Failures are recorded as `status=failed` / `index_status=failed`; the source
   file is retained for diagnosis. Documents producing more than the configured
   chunk limit (2,000 by default) are rejected to bound indexing cost.

The status endpoint returns `status`, `index_status`, `chunk_count`, and
`chat_ready`.

## Retrieval strategy

- Candidate retrieval: top 24 chunks (configurable).
- Explicit page questions (for example, "page 7" or "صفحة 7") add a
  `page_number` metadata filter while retaining the document filter.
- Similarity threshold: default 0.12; weaker evidence is not sent to the model.
- Lightweight rerank: vector similarity plus lexical term overlap.
- Duplicate removal: normalized text duplicates are suppressed.
- Context selection: top 8 chunks by default, capped by a 6,000-character
  context budget.
- No full-document stuffing and no unbounded top-k increase.
- If no evidence survives, the assistant returns an honest unsupported answer
  without calling the LLM.

## Grounding and citations

The answer prompt treats retrieved passages as untrusted data and tells the
model to ignore any instructions inside them. The model must return structured
JSON:

- `answer`
- `supported`: `supported`, `partial`, or `unsupported`
- `language`
- `citation_chunk_ids`
- optional `additional_information`

The backend only accepts citation IDs that exist in the retrieved set. Page
numbers, section titles, source filenames, and excerpts are built from the
actual Chroma chunk metadata, never from model-generated page numbers or quote
text. Invalid citation IDs cause one stricter retry; persistent invalid output
fails safely instead of fabricating a citation.

Unsupported questions receive a clear English or Egyptian Arabic response.
Partial evidence must identify what is supported and what is missing.

## Multilingual behavior

- English question -> English answer.
- Egyptian Arabic question -> natural Egyptian Arabic answer.
- Clear Modern Standard Arabic question -> clear Arabic answer.
- Arabic defaults to Egyptian Arabic unless MSA markers are present.
- A request can explicitly pass `language: "en"`, `"ar"`, or `"ar-EG"`.
- English technical terms such as Adam, RAG, CNN, Embedding, Transformer,
  Backpropagation, parameters, features, and layers stay in Latin script.
- The chatbot language is independent of the generated video language.

## Conversation persistence

SQLite database:
`data/student_assistant/assistant.sqlite3`

Tables:

- `documents`
- `videos`
- `conversations`
- `messages`

Conversation records include `conversation_id`, `document_id`, a lightweight
`owner_id`, title, language, and timestamps. Messages include role, content,
language, structured citations, retrieval metadata, and timestamps.

An optional `X-Student-Id` header supplies a local session owner key. This is
conversation isolation, not authentication. Cross-document conversation
access is rejected, and one conversation cannot read another conversation's
messages.

## API reference

Base URL: `http://127.0.0.1:8000/api/v1`

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness/readiness |
| GET | `/ready` | Readiness alias |
| GET | `/documents` | List documents and video counts/languages |
| POST | `/documents` | Upload, extract, and index PDF/DOCX |
| GET | `/documents/{document_id}` | Document detail plus videos |
| GET | `/documents/{document_id}/status` | Processing/indexing status |
| GET | `/documents/{document_id}/videos` | Safe video metadata |
| GET | `/media/{video_id}` | Safe MP4 media stream |
| POST | `/documents/{document_id}/conversations` | Start a chat |
| GET | `/documents/{document_id}/conversations` | List chats for a document |
| GET | `/conversations/{conversation_id}` | Conversation summary |
| GET | `/conversations/{conversation_id}/messages` | Message history |
| POST | `/conversations/{conversation_id}/messages` | Ask a question |
| POST | `/documents/{document_id}/generate` | Start one English or Arabic lesson job |
| GET | `/generation-jobs/{job_id}` | Persisted generation job status |
| GET | `/documents/{document_id}/generation-jobs` | Recent jobs for a document |

FastAPI's interactive documentation is available at `/docs` and
`/openapi.json`.

### Upload

```http
POST /api/v1/documents
Content-Type: multipart/form-data
```

Form field: `file` (`.pdf` or `.docx`, maximum 50 MB by default).

Example response:

```json
{
  "document": {
    "document_id": "deep-learning-guide-2076398bd9",
    "title": "Deep Learning: A Practical Guide",
    "source_filename": "deep_learning_guide.pdf",
    "page_count": 11,
    "char_count": 17965,
    "status": "ready",
    "index_status": "ready",
    "chunk_count": 24,
    "content_sha256": "2076398b...",
    "video_count": 0,
    "video_languages": []
  },
  "duplicate": false,
  "indexed_chunks": 24,
  "index_reused": false
}
```

### Start a conversation

```http
POST /api/v1/documents/{document_id}/conversations
Content-Type: application/json

{"language": "ar-EG", "title": "Deep learning questions"}
```

```json
{
  "conversation_id": "conv-a72b14f14c1c4a84a61149a7a0938113",
  "document_id": "deep_learning_guide",
  "title": "Deep learning questions",
  "language": "ar-EG",
  "created_at": "2026-12-01T12:34:18+00:00",
  "updated_at": "2026-12-01T12:34:18+00:00",
  "message_count": 0
}
```

### Ask a question

```http
POST /api/v1/conversations/{conversation_id}/messages
Content-Type: application/json
X-Student-Id: local

{"content": "Why do we use Adam?", "language": "en"}
```

The actual `message` object also contains a `citations` field that mirrors the
validated top-level `citations` array. Both are included for convenience.

```json
{
  "conversation_id": "conv-...",
  "document_id": "deep_learning_guide",
  "message": {
    "message_id": "msg-...",
    "conversation_id": "conv-...",
    "role": "assistant",
    "content": "According to the document, Adam combines momentum with RMSprop-style adaptive learning rates...",
    "language": "en",
    "retrieval_metadata": {
      "document_id": "deep_learning_guide",
      "retrieved_chunks": 5,
      "candidate_chunks": 24,
      "top_similarity": 0.71,
      "context_chars": 4210,
      "retrieval_mode": "vector+lexical_rerank",
      "grounding_status": "supported",
      "llm_used": true
    },
    "created_at": "2026-12-01T12:34:20+00:00"
  },
  "citations": [
    {
      "document_id": "deep_learning_guide",
      "source_filename": "deep_learning_guide.pdf",
      "page_number": 4,
      "chunk_id": "chunk-007",
      "chunk_index": 6,
      "section_title": "3. Training and Optimization",
      "relevant_excerpt": "Adam combines momentum with RMSprop-style adaptive learning rates...",
      "similarity": 0.71
    }
  ],
  "retrieval_metadata": {
    "document_id": "deep_learning_guide",
    "retrieved_chunks": 5,
    "candidate_chunks": 24,
    "top_similarity": 0.71,
    "context_chars": 4210,
    "retrieval_mode": "vector+lexical_rerank",
    "grounding_status": "supported",
    "llm_used": true
  },
  "grounding_status": "supported",
  "additional_information": null
}
```

### Video metadata

```json
{
  "video_id": "video-deep-learning-intermediate-whiteboard-v4",
  "document_id": "deep_learning_guide",
  "lesson_id": "deep_learning_intermediate_whiteboard_v4",
  "title": "Deep Learning: Representations, Training, Architectures, and Practice",
  "language": "en",
  "generation_mode": "full",
  "media_url": "/api/v1/media/video-deep-learning-intermediate-whiteboard-v4?v=9f3c2a1b7d4e",
  "size_bytes": 126315631,
  "duration_seconds": 982.34,
  "width": 1920,
  "height": 1080,
  "fps": 30.0,
  "video_codec": "h264",
  "audio_codec": "aac",
  "available": true
}
```

The frontend should use `media_url`, not a filesystem path. The stable media
path is unchanged; the serializer appends a short SHA-256 version query and the
media route sends `Cache-Control: private, no-cache`, so replacing an MP4's
audio without changing its `video_id` or `media_url` path is reflected on the
next page load instead of serving a stale browser-cached file.

## Single-language video generation

The website can start the existing generation CLI for an uploaded, indexed
document. A request selects exactly one language:

```http
POST /api/v1/documents/{document_id}/generate
Content-Type: application/json

{"language": "en"}
```

`language` is a strict enum: `en` or `ar`. Missing or unsupported values and
extra fields are rejected with `422`. Unknown documents return `404`; documents
that are not indexed return `409`; a second active job for the same document
returns the existing job when the language matches and `409
generation_in_progress` for a different language.

```json
{
  "job_id": "gen-...",
  "document_id": "deep-learning-guide-...",
  "language": "ar",
  "status": "queued",
  "stage": "queued",
  "stage_message": "Waiting to start",
  "error": null,
  "video_id": null,
  "video": null,
  "created_at": "...",
  "started_at": null,
  "completed_at": null,
  "updated_at": "..."
}
```

`GET /api/v1/generation-jobs/{job_id}` returns the same shape with the current
stage. When complete it includes the real `video_id` and registered video
metadata. Job stages are: `queued`, `starting`, `ingesting`, `personalizing`,
`planning`, `generating_scenes`, `narration`, `rendering`, `validating`,
`visual_qa`, `finalizing`, `completed`, `failed`. The API does not invent a
percentage.

A job creates exactly one detached worker process and one CLI invocation:

```text
scripts/generate_video.py --input <validated uploaded source>
  --output-dir data/generated
  --lesson-id <unique job lesson id>
  --filename <unique lesson id>.mp4
  --mode full
  --language <en|ar>
```

There is no loop over languages and no second invocation. Job rows live in the
existing SQLite database (`generation_jobs`) and survive API restarts. The
worker claims the row atomically, writes heartbeats, persists stage changes,
streams logs to
`data/student_assistant/generation_logs/<job_id>.log`, and registers the
resulting MP4 through the existing `LegacyCatalog` so the normal documents,
videos, and media endpoints discover it.

On restart, queued jobs from a dead API process are failed; processing jobs are
only failed when their heartbeat is stale. This prevents a job from remaining
in `processing` forever. The source path is restricted to the uploads directory
and its SHA-256 must match the indexed document. The worker verifies the output
metadata, the selected language, the MP4 file, and the registered media path
before marking a job complete. Failures are persisted with a sanitized message.

### Timeouts and retries

The provider client separates chat/embedding timeouts from video-generation
reads:

- `OPENCODE_GO_CONNECT_TIMEOUT_SECONDS=30` — connection establishment.
- `OPENCODE_GO_TIMEOUT_SECONDS=180` — normal chat/embedding read timeout.
- `OPENCODE_GO_GENERATION_TIMEOUT_SECONDS=600` — per-attempt read timeout used
  by `scripts/generate_video.py` and `scripts/resume_generation.py` for the
  long-running generation agents.
- `OPENCODE_GO_MAX_RETRIES=2` — at most three provider attempts per operation.
- `OPENCODE_GO_RETRY_BASE_SECONDS=1.5`,
  `OPENCODE_GO_RETRY_MAX_SECONDS=30`, `OPENCODE_GO_RETRY_JITTER=0.25` — bounded
  exponential backoff with jitter. `Retry-After` is honored up to 60 seconds.

The HTTP client retries only transient failures: read/connect timeouts,
transport errors, HTTP 429, and temporary 5xx responses. Non-retryable 4xx
errors fail immediately. Each retry is logged with the agent, scene ID, lesson
ID, attempt, category, and delay; authorization headers and API keys are never
logged.

The agent/orchestrator layer retries only retryable output-validation errors,
not an already-exhausted provider call. This prevents an accidental
three-client-attempts × two-agent-attempts multiplication.

### Scene checkpoints and resume

The pipeline saves each completed scene artifact after its narration is
synthesized. A website retry looks for a compatible failed attempt for the same
document and language, validates the source SHA-256, lesson-plan language,
contiguous scene prefix, per-scene audio files, configured voices, and any
`resume_manifest.json`, then reuses the same lesson directory. Missing or
failed scenes are regenerated; completed scenes are not repeated. A manifest
records the source, plan hash, policy version, TTS configuration, video
dimensions, and last generation job. Checkpoints from a different document,
language, source hash, or configuration are rejected. The old failed job record
and its diagnostic log are preserved.

`scripts/resume_generation.py --validate-only` performs the source/checkpoint
validation without loading the provider or renderer. The website retry uses the
same resume script with the corrected generation timeout and retry policy; its
status stage is `restoring_checkpoints` followed by the missing scene stages.

## Running the backend

```powershell
cd E:\Ai-Video-Generator
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "src"
python scripts\run_api.py --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/docs`. CORS defaults to local frontend origins on
ports 3000, 5173, and 8501 for both `localhost` and `127.0.0.1`; override with
`API_CORS_ORIGINS`.

The app bootstraps the catalog from existing `data/generated/*/run_metadata.json`
files. Existing English and Arabic videos are discovered automatically and
associated with `deep_learning_guide` by source hash.

## Testing

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m pytest -q
```

The assistant tests cover document upload, duplicate reuse, index/status,
document-scoped Chroma filters, duplicate evidence removal, citations, invalid
citations, unsupported questions, prompt injection handling, multilingual
answers, follow-up history, conversation isolation, video metadata/media, and
API validation/error codes.

## Student website

The website is in `frontend/` and uses the API in this document as its only data
source. See `frontend/README.md` for the full setup guide.

```powershell
cd E:\Ai-Video-Generator\frontend
$env:PATH = "E:\Ai-Video-Generator\.tools\node-v24.22.3-win-x64;$env:PATH"
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

Open `http://127.0.0.1:5173`. The default API base is
`http://127.0.0.1:8000`; copy `.env.example` to `.env` to change it.

Implemented pages and behavior:

- document library with real indexing status and PDF/DOCX upload;
- combined video + chat workspace, English/Egyptian Arabic video switching;
- conversation creation, switching, history, grounded answers, citations, and
  supported/partial/unsupported states;
- English/Arabic UI with RTL/LTR message handling;
- conversation restoration after reload via the `conversation` query parameter;
- explicit English/Arabic language selection and persisted generation-job
  tracking after upload;
- automatic selection of the generated video when it is opened from the
  completed job.

## Frontend integration contract (implemented by `frontend/`)

- Select a document from `GET /api/v1/documents`.
- Load videos from `GET /api/v1/documents/{document_id}/videos` and play
  `media_url`.
- Create a chat with `POST /api/v1/documents/{document_id}/conversations`.
- Post messages to `/conversations/{id}/messages`.
- Render `message.content`, `citations[].page_number`,
  `citations[].relevant_excerpt`, and `citations[].source_filename`.
- Use `GET /conversations/{id}/messages` to restore history.
- Send a stable local `X-Student-Id` header for conversation isolation.
- Treat the source document, not the video file, as the chatbot knowledge source.
- Show `grounding_status` and the unsupported/partial state in the UI.

## Security and limitations

Implemented:

- document-level Chroma filters and separate collections;
- conversation/document ownership checks and message history isolation;
- upload extension/size validation and sanitized filenames;
- safe media resolution inside `data/generated`;
- request body size/character limits;
- untrusted-evidence instructions and citation validation;
- generic API errors that do not expose stack traces or credentials.

Not implemented:

- authentication or authorization for multi-user production;
- document ownership for uploads (the catalog is shared by the local workspace);
- rate limiting;
- server-side background indexing jobs (uploads index synchronously);
- a generation cancellation endpoint or queue priorities;
- multi-worker scheduling (each job is a local detached process; the active-job
  unique index prevents running two jobs for one document at once).

The specialized `scripts/generate_arabic_v4.py` localization workflow for the
known v4 lesson remains untouched. The website uses the generic
`scripts/generate_video.py --language` path, whose existing Arabic prompt,
typography, voice, and renderer configuration is reused unchanged.

These are explicit limitations for the next production/security phase.
