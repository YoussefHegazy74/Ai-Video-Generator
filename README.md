# AI Educational Video Generator

An AI-powered educational workspace that turns a PDF or DOCX chapter into a narrated whiteboard lesson and a document-grounded student assistant.

The same source document powers both experiences: the generated video and the RAG chat. This keeps the lesson and the answers tied to the uploaded material instead of relying on generic model memory.

## Problem

Educational content usually arrives as a long PDF or DOCX file. Static documents are hard to navigate, do not provide visual explanations, and cannot answer questions while a student is studying. Generic chat assistants can answer questions, but their answers are often detached from the source document and cannot show reliable page-level evidence.

This project addresses that gap by combining:

- source-grounded lesson generation;
- narrated, deterministic whiteboard videos;
- document-scoped question answering with citations;
- one student-facing workspace for both.

## Main Features

### AI Educational Video Generator

- Upload a PDF or DOCX document.
- Extract and chunk the content while preserving page and section metadata.
- Generate a structured lesson plan and narration.
- Build progressive whiteboard scenes and synchronized explanation cards.
- Synthesize narration with Edge TTS.
- Render a deterministic MP4 with Remotion.
- Generate English and Arabic lesson versions.
- Persist generation jobs and resume from completed scene checkpoints.

### RAG Student Assistant

- Ask questions about the selected document.
- Retrieve relevant chunks from a document-specific Chroma collection.
- Generate an answer from retrieved evidence only.
- Return page, section, chunk, and excerpt citations.
- Show grounding status: supported, partial, or unsupported.
- Persist owner-scoped conversations in SQLite.

### Student Website

- Document library with indexing status and available video languages.
- Explicit one-language lesson generation.
- Real generation stages and job restoration after reload.
- Video playback inside the lesson workspace.
- Embedded document assistant with citations.
- English LTR and Arabic RTL layouts.

## Architecture

```text
Student website (React + TypeScript + Vite)
        |
        v
FastAPI backend
        |
        +--> Document ingestion (PDF/DOCX -> page-aware chunks)
        |           |
        |           v
        |     OpenCode Go embeddings -> ChromaDB
        |           |
        |           +--> RAG retrieval -> grounded answer + citations
        |
        +--> LangGraph workflow
                    |
                    +--> Personalization -> Planning -> Script
                    +--> Visual Design -> Whiteboard Director
                    +--> Scene Packager -> Scene JSON
                    +--> Edge TTS narration
                    +--> Remotion deterministic renderer
                    +--> MP4 validation + visual QA
```

RAG is the retrieval and knowledge layer. It is not a LangGraph agent. The language model writes text and planning content; Remotion renders the final video frames from structured scene instructions.

## Technologies

| Area | Technology |
| --- | --- |
| Backend | Python 3.13, FastAPI, Uvicorn, Pydantic |
| AI orchestration | LangGraph, LangChain Core |
| Language model | OpenCode Go (`deepseek-v4.1-flash` default) |
| Embeddings | OpenCode Go (`text-embedding-3-small` default) |
| Document ingestion | PyMuPDF, python-docx |
| Vector storage | ChromaDB (local, cosine similarity) |
| Retrieval | Document-scoped vector search plus lexical reranking |
| Narration | Edge TTS 7.3.1, optional Windows SAPI fallback |
| Video rendering | Remotion 4.0.547, React 19, TypeScript |
| Frontend | React 19, TypeScript, Vite 6 |
| Persistence | SQLite and local lesson artifacts |
| Tests | pytest, Vitest, Testing Library |

The current Arabic v4 production uses an approved Zariyah Fusha soundtrack. Generated videos and audio are not committed to this repository.

## Repository Structure

```text
.
├── src/ai_video_generator/
│   ├── agents/             # LangGraph nodes and specialized agents
│   ├── api/                # FastAPI routes, schemas, serializers
│   ├── assistant/          # RAG chat, citations, jobs, SQLite repository
│   ├── ingestion/          # PDF/DOCX loading, parsing, chunking
│   ├── integrations/       # OpenCode Go provider and retries
│   ├── localization/       # Arabic/English narration helpers
│   ├── rag/                # embeddings, retriever, Chroma store
│   ├── tts/                # Edge TTS and fallback
│   ├── video/              # scene contracts, Remotion payload, validation, QA
│   └── whiteboard/         # layout and drawing primitives
├── frontend/               # React/Vite student website
├── remotion/               # Remotion composition and render entry point
├── scripts/                # API, generation, resume, QA entry points
├── tests/                  # Unit and integration tests
├── docs/                   # Architecture and implementation notes
├── config/                 # Safe YAML configuration templates
├── presentation/           # Final project presentation
├── data/                   # Local runtime data (ignored; markers only)
├── requirements.txt
├── .env.example
└── README.md
```

## Prerequisites

- Python 3.13
- Node.js 24.x and npm
- FFmpeg (the project can use the `imageio-ffmpeg` binary; a system FFmpeg also works)
- Google Chrome or Chromium for Remotion rendering
- An OpenCode Go API key for generation, embeddings, and chat

The exact model names, timeouts, and local paths are configured in `.env`.

## Installation

From `E:\Ai-Video-Generator` (or your clone location):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set at least:

```dotenv
OPENCODE_GO_API_KEY=your_key_here
```

Never commit `.env`. The repository includes only `.env.example`, which contains variable names and safe placeholder values.

## Backend

```powershell
$env:PYTHONPATH = "src"
python scripts\run_api.py --host 127.0.0.1 --port 8000
```

- API: `http://127.0.0.1:8000`
- API docs: `http://127.0.0.1:8000/docs`
- Health: `http://127.0.0.1:8000/api/v1/health`

## Frontend

In a second terminal:

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev -- --host 127.0.0.1 --port 5173
```

Open `http://127.0.0.1:5173`.

The frontend expects the backend at `http://127.0.0.1:8000` by default, as configured in `frontend/.env.example`.

## Remotion

The backend invokes Remotion automatically during video generation. To install its dependencies manually:

```powershell
cd remotion
npm install
```

The renderer is a deterministic React/Remotion composition, not a generative text-to-video model.

## Generating a Lesson

The repository does not include uploaded PDFs or generated videos. Add your own document under `data/uploads/` or pass an absolute path.

Preview generation:

```powershell
$env:PYTHONPATH = "src"
python scripts\generate_video.py `
  --mode preview `
  --input data\uploads\your_document.pdf `
  --output-dir data\generated `
  --language en `
  --audience intermediate `
  --style whiteboard
```

Full lesson generation:

```powershell
python scripts\generate_video.py `
  --mode full `
  --input data\uploads\your_document.pdf `
  --output-dir data\generated `
  --language en
```

The API/website path is recommended for normal use. The CLI is useful for development and reproducible generation.

## Tests

Backend:

```powershell
$env:PYTHONPATH = "src"
python -m pytest -q
```

Frontend:

```powershell
cd frontend
npm test
npm run build
```

Tests that require the local sample PDF upload fixture or generated videos are skipped automatically when those artifacts are absent. Add your own sample document under `data/uploads/` to run the upload-dependent tests locally.

## Presentation

The final capstone presentation is:

```text
presentation/AI_Educational_Video_Generator_Presentation.pptx
```

It is editable and includes speaker notes.

## Configuration and Provider Notes

- Generation, embeddings, and chat use the OpenCode Go provider.
- No OpenAI API key is required by the current implementation.
- Edge TTS is the primary narration provider; Windows SAPI is an optional local fallback.
- ChromaDB, SQLite, uploads, generated videos, and lesson artifacts stay local.
- `data/generated/`, `data/uploads/`, `data/vector_store/`, `data/student_assistant/`, and experimental audio-refinement directories are excluded from Git.
- The app is a local/single-node implementation. It does not include production authentication or a distributed job queue.

## Current Limitations

- No production account system; the demo uses a browser-scoped student ID.
- Single-host API, worker, SQLite, and ChromaDB deployment.
- PDF and DOCX input only.
- RAG answers can be partial or unsupported; citations improve grounding but do not guarantee correctness.
- Arabic narration timing is constrained by the fixed visual timeline; the current production uses modest speed adjustment on some segments.
- Generated media and uploaded source documents are intentionally not part of the repository.

## License

No license file is included in this repository. Add one before redistributing the project.
