<div align="center">

# AI Educational Video Generator

**Turn a PDF or DOCX chapter into a narrated whiteboard lesson — then study it with a document-grounded AI assistant.**

[![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/) [![FastAPI](https://img.shields.io/badge/FastAPI-0.139-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/) [![React 19](https://img.shields.io/badge/React-19-087EA4?style=flat-square&logo=react&logoColor=white)](https://react.dev/) [![TypeScript](https://img.shields.io/badge/TypeScript-5.9-3178C6?style=flat-square&logo=typescript&logoColor=white)](https://www.typescriptlang.org/) [![LangGraph](https://img.shields.io/badge/LangGraph-1.2-1C3C3C?style=flat-square)](https://langchain-ai.github.io/langgraph/) [![ChromaDB](https://img.shields.io/badge/ChromaDB-1.1-FF6B35?style=flat-square)](https://www.trychroma.com/) [![Remotion](https://img.shields.io/badge/Remotion-4.0-0B84F3?style=flat-square)](https://www.remotion.dev/)

[Overview](#overview) · [Features](#features) · [Screenshots](#product-tour) · [Architecture](#system-architecture) · [Getting started](#getting-started) · [Presentation](#project-presentation)

</div>

## Overview

Educational material often arrives as a long PDF or DOCX chapter. Reading it is passive, static documents cannot explain a concept visually, and a general-purpose chatbot is rarely anchored to the exact source the student is studying.

This project turns one source document into two connected learning experiences:

- **A generated whiteboard lesson** — planned, scripted, narrated, and rendered as an MP4 in English or Arabic.
- **A document-scoped RAG assistant** — answers follow-up questions using retrieved passages and shows the page and section each answer came from.

The student-facing web application is branded **Lumina Learn**. The same page-aware index powers both the lesson planner and the chat assistant, so the video and the answers remain tied to the uploaded document.

> Uploading a document indexes it for chat. Video generation is always an explicit, language-specific action.

## Features

### AI Educational Video Generator

- **PDF and DOCX ingestion** with page, section, and source metadata preserved.
- **Page-aware chunking and embeddings** stored in a document-specific ChromaDB collection.
- **AI-assisted lesson planning** that selects and sequences the source material.
- **Per-scene generation** using script, visual design, and whiteboard-director agents.
- **Progressive whiteboard scenes** with synchronized explanation cards and drawing actions.
- **Narration with Edge TTS**, with an optional local Windows SAPI fallback.
- **Deterministic Remotion rendering** into a 1920x1080 MP4.
- **English and Egyptian Arabic lesson generation**, one selected language per job.
- **Automatic lesson length** based on the source and plan, with optional CLI overrides.
- **Persisted generation jobs** with real stage updates, reload recovery, and scene-checkpoint reuse.
- **MP4 validation and visual QA** before a video is registered in the workspace.

### RAG Student Assistant

- **Document-grounded question answering** from the selected source only.
- **Semantic retrieval** from ChromaDB, followed by lexical reranking, similarity filtering, and duplicate removal.
- **Grounded answer generation** from selected evidence and allowed chunk IDs.
- **Validated citations** with page number, section title, source filename, excerpt, and relevance.
- **Grounding status** for supported, partial, and unsupported answers.
- **Conversation history** persisted in SQLite and restored from the URL or browser session.
- **English and Arabic interaction**, including Egyptian Arabic, with technical terms preserved in Latin script.
- **Strict document isolation**; retrieval and conversations do not cross document boundaries.

### One Learning Workspace

- A document library with indexing status, page/chunk counts, and available video languages.
- An explicit **Generate Your Lesson** flow with a single language choice.
- Video playback and version switching beside the assistant.
- A responsive interface with English LTR and Arabic RTL presentation.
- No fabricated progress: the UI reports persisted backend job states and real video metadata.

## Product Tour

### Library and document upload

![Lumina Learn library with document upload](docs/images/student-library.png)

The library shows the indexed source, its chat readiness, and every generated video language. Adding a document only starts extraction and indexing; it does not silently start a video job.

![Document upload panel](docs/images/document-upload.png)

*The upload close-up: PDF or DOCX, indexed for chat before any video is generated.*

### Guided lesson generation

![Lesson generation panel with English and Arabic choices](docs/images/lesson-generation.png)

The student chooses exactly one language and starts one persisted job. The panel restores after navigation or reload and reports actual backend stages while the worker runs.

### Lesson workspace

![Lesson workspace with a generated whiteboard video and the student assistant](docs/images/lesson-workspace.png)

The workspace combines the rendered lesson, source identity, video versions, and the document assistant. English and Arabic versions can be selected without changing the knowledge source.

### Grounded RAG chat with citations

<p align="center">
  <img src="docs/images/rag-citations.png" width="460" alt="Student AI Assistant answer with supported grounding status and page citations" />
</p>

Answers cite the exact retrieved chunks, including page and section. When the evidence is incomplete, the assistant says so instead of presenting unsupported content as sourced fact.

## System Architecture

![AI Educational Video Generator system architecture](docs/images/architecture.svg)

There are three distinct responsibilities:

| Layer | Responsibility |
| --- | --- |
| **Document knowledge** | Extract PDF/DOCX content, create page-aware chunks, embed them with OpenCode Go, and store vectors in document-scoped ChromaDB collections. |
| **Lesson generation** | A LangGraph state machine personalizes and plans the lesson, runs the per-scene agent loop, synthesizes narration with Edge TTS, renders with Remotion, validates the MP4, and runs visual QA. |
| **Student assistant** | RAG retrieves document-scoped evidence, generates a grounded answer, validates citations, and returns page/section sources. It is a service layer, not a LangGraph agent. |

The language model writes plans, scripts, explanations, and answers. Remotion turns structured scene instructions into deterministic frames from a React composition; it is not a text-to-video model.

## How It Works

1. **Upload a PDF or DOCX.** The FastAPI backend validates the file, hashes its content, saves it locally, and creates a document record.
2. **Build the knowledge base.** The document is split into page-aware chunks with section metadata. OpenCode Go creates embeddings, and ChromaDB stores a document-scoped vector collection. Duplicate uploads reuse the existing index.
3. **Choose a language.** The student selects English or Arabic and explicitly starts one generation job. A document can have separate English and Arabic versions.
4. **Plan the lesson.** LangGraph runs ingestion, personalization, and planning. The planner uses retrieved chunks from the same document to shape the lesson.
5. **Generate each scene.** For every scene, a script agent writes narration, a visual-design agent defines the explanation, and a whiteboard-director agent produces the layout and drawing actions. Scene packaging produces the structured scene JSON.
6. **Synthesize narration.** Edge TTS generates scene audio. Completed scenes are checkpointed so a compatible retry can reuse them.
7. **Render and validate.** Remotion renders the MP4, then the pipeline validates duration, resolution, frame rate, audio, and visual QA before registering the video.
8. **Watch and ask.** The lesson appears in the workspace. The RAG assistant uses the same document index to answer questions and return source citations.

## Technology Stack

| Area | Technologies |
| --- | --- |
| **Runtime** | Python 3.13, Node.js 24.x |
| **Backend** | FastAPI, Uvicorn, Pydantic |
| **AI orchestration** | LangGraph, LangChain Core |
| **LLM and embeddings** | OpenCode Go (`deepseek-v4.1-flash`, `text-embedding-3-small`) |
| **Document ingestion** | PyMuPDF, python-docx |
| **RAG and vector storage** | ChromaDB, cosine similarity, vector search plus lexical reranking |
| **Narration** | Edge TTS, optional Windows SAPI fallback |
| **Video rendering** | Remotion 4.0.547, React 19, TypeScript, FFmpeg |
| **Frontend** | React 19, TypeScript 5.9, Vite 6 |
| **Persistence** | SQLite, local JSON lesson artifacts, local media files |
| **Testing** | pytest, Vitest, Testing Library |

## Repository Structure

```text
.
├── src/ai_video_generator/
│   ├── agents/          # LangGraph agents: planning, script, visual design, whiteboard
│   ├── api/             # FastAPI routes, schemas, and serializers
│   ├── assistant/       # RAG chat services, documents, jobs, SQLite repository
│   ├── ingestion/       # PDF/DOCX loading, normalization, page-aware chunking
│   ├── integrations/    # OpenCode Go provider and bounded retries
│   ├── localization/    # Arabic/English lesson localization helpers
│   ├── rag/             # embeddings, retriever, ChromaDB store
│   ├── tts/             # Edge TTS and fallback handling
│   ├── video/           # scene contracts, render payload, validation, visual QA
│   └── whiteboard/      # layout and drawing primitives
├── frontend/            # React/Vite student website and tests
├── remotion/            # Remotion composition and render entry point
├── scripts/             # API, generation, resume, worker, and QA entry points
├── tests/               # Unit and integration tests
├── docs/                # Existing architecture and implementation notes
│   └── images/          # README screenshots and architecture diagram
├── config/              # Safe YAML configuration templates
├── presentation/        # Project discussion presentation
├── data/                # Local runtime data (ignored; directory markers only)
├── requirements.txt
├── .env.example
└── README.md
```

## Getting Started

### Prerequisites

- **Python 3.13**
- **Node.js 24.x with npm**
- **Google Chrome or Chromium** for Remotion rendering
- **FFmpeg** — the project resolves the `imageio-ffmpeg` binary automatically; a system FFmpeg also works
- **An OpenCode Go API key** for lesson generation, embeddings, and chat

### Clone the repository

```powershell
git clone https://github.com/YoussefHegazy74/Ai-Video-Generator.git
cd Ai-Video-Generator
git switch release/ai-educational-video-generator
```

### Backend setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set at least:

```dotenv
OPENCODE_GO_API_KEY=<your-opencode-go-key>
```

The provider URL, model, embedding model, and timeouts already have working defaults in `.env.example`. For video rendering, update the Windows executable paths to match your machine:

```dotenv
NODE_BIN="C:/Program Files/nodejs/node.exe"
NPM_CMD="C:/Program Files/nodejs/npm.cmd"
CHROME_EXECUTABLE="C:/Program Files/Google/Chrome/Application/chrome.exe"
```

Never commit `.env`. The repository contains only `.env.example` with placeholder values.

### Install Remotion dependencies

The backend calls Remotion automatically during generation. Install its dependencies once:

```powershell
cd remotion
npm install
cd ..
```

### Start the backend

```powershell
$env:PYTHONPATH = "src"
python scripts\run_api.py --host 127.0.0.1 --port 8000
```

- API: `http://127.0.0.1:8000`
- Swagger UI: `http://127.0.0.1:8000/docs`
- Health check: `http://127.0.0.1:8000/api/v1/health`

### Start the frontend

In a second PowerShell window:

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev -- --host 127.0.0.1 --port 5173
```

Open `http://127.0.0.1:5173`. The frontend defaults to the backend at `http://127.0.0.1:8000`; change `VITE_API_BASE_URL` in `frontend/.env` if needed.

### Run the tests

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

Some integration tests skip automatically when the local sample upload or generated video artifacts are absent. Those files are intentionally not committed.

### Optional: generate from the command line

With dependencies installed, the CLI exposes the same underlying pipeline:

```powershell
$env:PYTHONPATH = "src"
python scripts\generate_video.py `
  --mode preview `
  --input data\uploads\your_document.pdf `
  --output-dir data\generated `
  --language en
```

Use `--mode full` for a complete lesson. The web workflow is recommended for normal use.

## Project Presentation

[**Open the project discussion presentation**](presentation/AI_Educational_Video_Generator_Presentation.pptx)

The PowerPoint deck contains **30 slides with speaker notes**. It is included in the repository and can be downloaded from GitHub and opened in PowerPoint or a compatible presentation app; it is not required to run the application.

## Design Decisions

- **RAG is not an agent.** It is the retrieval and grounding layer used by the assistant and by lesson planning.
- **Rendering is deterministic.** Remotion renders React frames from structured scene instructions; no generative video model is used.
- **One language per job.** English and Arabic versions are distinct generated assets, not machine-translated subtitles.
- **Real state only.** The UI polls persisted generation jobs and refuses to show a completed video until the backend registers the rendered MP4.
- **Source transparency.** Chunks retain page and section metadata so citations and lesson content can point back to the uploaded document.

## Current Limitations

- The application is a local, single-node implementation. It does not include production authentication, role management, or a distributed job queue.
- The browser-scoped student ID isolates local conversations; it is **not** an authentication mechanism.
- Generation depends on OpenCode Go availability and quota. Long lessons can take several minutes and require substantial local disk space.
- Input is limited to PDF and DOCX.
- RAG answers can be partial or unsupported. Citations improve traceability but do not guarantee that every explanation is complete.
- The visual timeline is fixed by the rendered scene durations; unusually long Arabic narration may need rate or layout review.
- Generated videos, audio, uploads, ChromaDB data, SQLite databases, and lesson artifacts are intentionally excluded from Git.

## Future Improvements

- Add production authentication, multi-tenant access control, and per-user storage quotas.
- Move generation jobs to a durable queue with object storage for media and artifacts.
- Support additional source formats and richer document layouts.
- Add more voices, languages, and accessibility features such as captions and transcripts.
- Add evaluation dashboards for retrieval quality, citation accuracy, and lesson quality.
- Add CI checks and a deployment configuration for a hosted environment.

## Further Reading

- [Student AI Assistant backend and API](docs/student_assistant.md)
- [Scene JSON contract](docs/scene_contract.md)
- [Generation instructions and policy](docs/generation_instructions.md)
- [Frontend behavior and setup](frontend/README.md)

## License

No license file is included in this repository. Add a license before redistributing the project.
