# Lumina Learn frontend

The student-facing website for the AI Educational Video Generator. It is a
React 19 + TypeScript + Vite 6 application that uses the verified FastAPI
backend at `/api/v1` as its only data source.

## What it does

- **Library** — lists real uploaded documents with indexing status, page/chunk
  counts, dates, and available video languages. PDF/DOCX uploads are indexed by
  the backend; unsupported files and network failures are reported inline.
- **Explicit lesson generation** — after upload, a "Generate Your Lesson" panel
  lets the student select exactly one language (English or Arabic) and start one
  persisted generation job. Repeated clicks are disabled/idempotent, job status
  and stages are polled, and the panel restores after navigation or reload.
- **Learning workspace** — plays the generated whiteboard lesson for the
  selected document, switches between English and Egyptian Arabic versions, and
  exposes every available version without hardcoded IDs.
- **Student AI Assistant** — creates/switches conversations, loads history,
  sends English/Arabic/follow-up questions, shows grounded answers, grounding
  status, page citations, section titles, excerpts, and relevance.
- **English/Arabic UI** — the interface switches between LTR and RTL; chat
  bubbles follow the language of each message, so English technical terms stay
  LTR inside Arabic answers. Video language and answer language are separate
  controls.
- **Persistence** — the student identity and last conversation are stored in
  `localStorage`; the conversation ID is kept in the URL so a reload restores
  the conversation.

Uploading a document indexes it for chat; it never starts generation
automatically. The student chooses one language and explicitly clicks "Generate
Lesson". The backend launches one detached worker for that one job, and the
worker invokes the existing `scripts/generate_video.py` CLI once with
`--language en` or `--language ar`. There is no loop over languages, no fake
percentage, and no "Video Ready" state until the real video is registered by
the backend. The RAG assistant stays available while a job is queued or
processing.

## Configure the API

```powershell
cd E:\Ai-Video-Generator\frontend
Copy-Item .env.example .env
```

`.env`:

```dotenv
VITE_API_BASE_URL=http://127.0.0.1:8000
```

The default is already `http://127.0.0.1:8000`, so this step is optional.
The backend must allow the frontend origin. Its default CORS list includes
`http://localhost:5173` and `http://127.0.0.1:5173`. For another origin, set
`API_CORS_ORIGINS` before starting the backend.

## Run locally

From the repository root, start the backend:

```powershell
cd E:\Ai-Video-Generator
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "src"
python scripts\run_api.py --host 127.0.0.1 --port 8000
```

In a second PowerShell window, start the frontend:

```powershell
cd E:\Ai-Video-Generator\frontend
$env:PATH = "E:\Ai-Video-Generator\.tools\node-v24.22.3-win-x64;$env:PATH"
npm install   # first run only
npm run dev -- --host 127.0.0.1 --port 5173
```

Open `http://127.0.0.1:5173`.

## Build and test

```powershell
cd E:\Ai-Video-Generator\frontend
$env:PATH = "E:\Ai-Video-Generator\.tools\node-v24.22.3-win-x64;$env:PATH"
npm run test
npm run build
```

`npm run test` runs Vitest + Testing Library. `npm run build` type-checks with
TypeScript and writes the production bundle to `frontend/dist`. Mocked data is
used only in isolated component/API-client tests; the running application uses
the real FastAPI backend.

## Backend endpoints used

| Purpose | Endpoint |
| --- | --- |
| Health / readiness badge | `GET /api/v1/health` |
| Document library | `GET /api/v1/documents` |
| Upload and index | `POST /api/v1/documents` (multipart) |
| Document detail + videos | `GET /api/v1/documents/{document_id}` |
| Indexing status | `GET /api/v1/documents/{document_id}/status` |
| Video metadata | `GET /api/v1/documents/{document_id}/videos` |
| Video stream | `GET /api/v1/media/{video_id}` |
| Create conversation | `POST /api/v1/documents/{document_id}/conversations` |
| List conversations | `GET /api/v1/documents/{document_id}/conversations` |
| Conversation history | `GET /api/v1/conversations/{conversation_id}/messages` |
| Ask a question | `POST /api/v1/conversations/{conversation_id}/messages` |
| Start one language job | `POST /api/v1/documents/{document_id}/generate` |
| Job status | `GET /api/v1/generation-jobs/{job_id}` |
| Recent jobs | `GET /api/v1/documents/{document_id}/generation-jobs` |

Every request sends a stable `X-Student-Id` header generated in the browser.
The selected document ID is scoped to the workspace and passed explicitly to
every conversation request, so chat cannot cross documents.

## Generation integration details

`src/components/GenerationPanel.tsx` owns the explicit language choice, the
single start request, stage polling, persistence, retry, and the completed
"Watch lesson" action. `src/api/client.ts` sends exactly one
`{"language": "en" | "ar"}` field. The job ID is stored per document in
`localStorage`, so returning to the page restores queued/processing/completed/
failed status. Network errors while polling keep the existing job ID and retry;
they never expose the form or create a second job. A failed job only allows a
new request after its terminal state and a deliberate retry.

The completed action opens `/documents/<id>?video=<video_id>`, and
`VideoStage` selects that exact registered video, including Arabic versions
stored as either `ar` or `ar-EG`. Use the backend job/document APIs for real
state; do not add simulated progress or metrics.

A failed job displays a checkpoint note. When the student retries, the backend
reuses only compatible completed scene checkpoints for that document/language;
the UI shows `Restoring completed scenes` before continuing from the first
missing scene. Provider transport retries and output-validation retries are
separate and bounded in the backend; the frontend never retries by silently
starting a second job.
