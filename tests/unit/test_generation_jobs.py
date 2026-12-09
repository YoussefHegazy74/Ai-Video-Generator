"""Single-language generation job API and worker tests.

All pipeline work is faked. No LLM, embedding, TTS, renderer, or subprocess is
invoked by this module.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
import textwrap
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from ai_video_generator.assistant.config import AssistantConfig
from ai_video_generator.assistant.documents import LegacyCatalog
from ai_video_generator.assistant.generation import (
    GenerationService,
    build_generation_outputs,
)
from ai_video_generator.assistant.generation_worker import GenerationWorker
from ai_video_generator.assistant.indexer import DocumentIndexer
from ai_video_generator.assistant.models import DocumentRecord
from ai_video_generator.assistant.repository import AssistantRepository
from ai_video_generator.assistant.service import AssistantServices
from ai_video_generator.core.settings import Settings
from ai_video_generator.main import create_app


class FakeEmbeddings:
    def __init__(self, dimension: int = 8) -> None:
        self.dimension = dimension

    def embed_query(self, text: str) -> list[float]:
        return [1.0] + [0.0] * (self.dimension - 1)

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[1.0] + [0.0] * (self.dimension - 1) for _ in texts]


class FakeLLM:
    def generate(self, request):  # noqa: ANN001 - test double
        raise AssertionError("No provider call is allowed in generation tests")

    def close(self) -> None:
        return None


def _settings(tmp_path: Path) -> Settings:
    base = Settings.load()
    settings = replace(
        base,
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        uploads_dir=tmp_path / "data" / "uploads",
        generated_dir=tmp_path / "data" / "generated",
        artifacts_dir=tmp_path / "data" / "artifacts",
        chroma_dir=tmp_path / "data" / "vector_store",
    )
    settings.ensure_directories()
    return settings


def _config(tmp_path: Path, settings: Settings) -> AssistantConfig:
    return AssistantConfig(
        data_dir=tmp_path / "assistant",
        db_path=tmp_path / "assistant" / "assistant.sqlite3",
        index_dir=tmp_path / "assistant" / "indexes",
        uploads_dir=settings.uploads_dir,
        generated_dir=settings.generated_dir,
        chroma_dir=settings.chroma_dir,
        max_upload_bytes=50 * 1024 * 1024,
        max_message_chars=4_000,
        top_k=6,
        candidate_k=12,
        min_similarity=0.0,
        context_chars=6_000,
        max_history_messages=8,
        max_citations=4,
    )


def _services(
    tmp_path: Path,
    spawn_worker,
    *,
    now=None,
) -> AssistantServices:
    settings = _settings(tmp_path)
    config = _config(tmp_path, settings)
    services = AssistantServices.build(
        settings=settings,
        config=config,
        llm=FakeLLM(),
        embeddings=FakeEmbeddings(),
        bootstrap_legacy=False,
        generation_worker=spawn_worker,
    )
    if now is not None:
        services.generation_service = GenerationService(
            settings,
            config,
            services.repository,
            spawn_worker=spawn_worker,
            now=now,
        )
    return services


def _client(tmp_path: Path, spawn_worker):
    services = _services(tmp_path, spawn_worker)
    app = create_app(settings=services.settings, services=services)
    return TestClient(app), services


def _ready_document(
    services: AssistantServices, *, document_id: str = "generation-guide"
) -> DocumentRecord:
    source = services.settings.uploads_dir / f"{document_id}.pdf"
    source.write_bytes(b"fake educational document bytes")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    document = DocumentRecord(
        document_id=document_id,
        content_sha256=digest,
        source_filename=f"{document_id}.pdf",
        stored_path=f"data/uploads/{document_id}.pdf",
        title="Generation Guide",
        page_count=2,
        char_count=100,
        status="ready",
        index_status="ready",
        chunk_count=4,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    return services.repository.upsert_document(document)


class SpawnRecorder:
    def __init__(self, *, delay_seconds: float = 0.0) -> None:
        self.job_ids: list[str] = []
        self.delay_seconds = delay_seconds
        self.release = threading.Event()

    def __call__(self, job_id: str) -> None:
        self.job_ids.append(job_id)
        if self.delay_seconds:
            time.sleep(self.delay_seconds)


def test_english_request_creates_exactly_one_english_job(tmp_path: Path) -> None:
    spawn = SpawnRecorder()
    client, services = _client(tmp_path, spawn)
    with client:
        document = _ready_document(services)
        response = client.post(
            f"/api/v1/documents/{document.document_id}/generate",
            json={"language": "en"},
        )
        assert response.status_code == 202, response.text
        payload = response.json()
        assert payload["language"] == "en"
        assert payload["audience_level"] == "intermediate"
        assert payload["teaching_style"] == "none"
        assert payload["custom_guidance"] == ""
        assert payload["status"] == "queued"
        assert payload["job_id"].startswith("gen-")
        assert len(spawn.job_ids) == 1
        jobs = services.repository.list_generation_jobs(document.document_id)
        assert len(jobs) == 1
        assert jobs[0].language == "en"
        assert jobs[0].audience_level == "intermediate"
        assert jobs[0].teaching_style == "none"
        assert jobs[0].custom_guidance == ""
        assert services.repository.list_videos(document.document_id) == []


def test_arabic_request_creates_exactly_one_arabic_job(tmp_path: Path) -> None:
    spawn = SpawnRecorder()
    client, services = _client(tmp_path, spawn)
    with client:
        document = _ready_document(services)
        response = client.post(
            f"/api/v1/documents/{document.document_id}/generate",
            json={"language": "ar"},
        )
        assert response.status_code == 202, response.text
        payload = response.json()
        assert payload["language"] == "ar"
        assert len(spawn.job_ids) == 1
        jobs = services.repository.list_generation_jobs(document.document_id)
        assert len(jobs) == 1
        assert jobs[0].language == "ar"
        # A single request must never queue or launch the other language.
        assert all(job.language == "ar" for job in jobs)


def test_generation_request_persists_personalization_configuration(
    tmp_path: Path,
) -> None:
    spawn = SpawnRecorder()
    client, services = _client(tmp_path, spawn)
    with client:
        document = _ready_document(services)
        response = client.post(
            f"/api/v1/documents/{document.document_id}/generate",
            json={
                "language": "en",
                "audience_level": "advanced",
                "teaching_style": "football",
                "custom_guidance": "Use a match-build-up example.\nKeep it concise.",
            },
        )
        assert response.status_code == 202, response.text
        payload = response.json()
        assert payload["audience_level"] == "advanced"
        assert payload["teaching_style"] == "football"
        assert (
            payload["custom_guidance"]
            == "Use a match-build-up example.\nKeep it concise."
        )
        job = services.repository.get_generation_job(payload["job_id"])
        assert job is not None
        assert job.audience_level == "advanced"
        assert job.teaching_style == "football"
        assert (
            job.custom_guidance
            == "Use a match-build-up example.\nKeep it concise."
        )


def test_legacy_whiteboard_request_normalizes_to_no_analogies(
    tmp_path: Path,
) -> None:
    spawn = SpawnRecorder()
    client, services = _client(tmp_path, spawn)
    with client:
        document = _ready_document(services)
        response = client.post(
            f"/api/v1/documents/{document.document_id}/generate",
            json={"language": "en", "teaching_style": "whiteboard"},
        )
        assert response.status_code == 202, response.text
        payload = response.json()
        assert payload["teaching_style"] == "none"
        job = services.repository.get_generation_job(payload["job_id"])
        assert job is not None
        assert job.teaching_style == "none"


def test_invalid_personalization_configuration_is_rejected(
    tmp_path: Path,
) -> None:
    spawn = SpawnRecorder()
    client, services = _client(tmp_path, spawn)
    with client:
        document = _ready_document(services)
        path = f"/api/v1/documents/{document.document_id}/generate"
        invalid_requests = [
            {"language": "en", "audience_level": "expert"},
            {"language": "en", "teaching_style": "   "},
            {"language": "en", "custom_guidance": "x" * 2001},
        ]
        for payload in invalid_requests:
            response = client.post(path, json=payload)
            assert response.status_code == 422, response.text
        assert spawn.job_ids == []
        assert services.repository.list_generation_jobs(document.document_id) == []


def test_active_job_with_different_configuration_is_not_reused(
    tmp_path: Path,
) -> None:
    spawn = SpawnRecorder()
    client, services = _client(tmp_path, spawn)
    with client:
        document = _ready_document(services)
        path = f"/api/v1/documents/{document.document_id}/generate"
        first = client.post(path, json={"language": "en"})
        assert first.status_code == 202
        conflict = client.post(
            path,
            json={
                "language": "en",
                "audience_level": "advanced",
                "teaching_style": "gaming",
            },
        )
        assert conflict.status_code == 409, conflict.text
        assert conflict.json()["code"] == "generation_in_progress"
        assert len(spawn.job_ids) == 1


def test_no_request_can_launch_both_languages(tmp_path: Path) -> None:
    spawn = SpawnRecorder()
    client, services = _client(tmp_path, spawn)
    with client:
        document = _ready_document(services)
        assert (
            client.post(
                f"/api/v1/documents/{document.document_id}/generate",
                json={"language": "en"},
            ).status_code
            == 202
        )
        assert len(spawn.job_ids) == 1
        conflict = client.post(
            f"/api/v1/documents/{document.document_id}/generate",
            json={"language": "ar"},
        )
        assert conflict.status_code == 409, conflict.text
        assert conflict.json()["code"] == "generation_in_progress"
        assert len(spawn.job_ids) == 1
        jobs = services.repository.list_generation_jobs(document.document_id)
        assert [job.language for job in jobs] == ["en"]


def test_missing_unsupported_and_unknown_document_are_rejected(
    tmp_path: Path,
) -> None:
    spawn = SpawnRecorder()
    client, services = _client(tmp_path, spawn)
    with client:
        document = _ready_document(services)
        missing = client.post(
            f"/api/v1/documents/{document.document_id}/generate", json={}
        )
        assert missing.status_code == 422
        unsupported = client.post(
            f"/api/v1/documents/{document.document_id}/generate",
            json={"language": "fr"},
        )
        assert unsupported.status_code == 422
        extra = client.post(
            f"/api/v1/documents/{document.document_id}/generate",
            json={"language": "en", "generate_both": True},
        )
        assert extra.status_code == 422
        unknown = client.post(
            "/api/v1/documents/does-not-exist/generate",
            json={"language": "en"},
        )
        assert unknown.status_code == 404
        assert spawn.job_ids == []
        assert (
            services.repository.list_generation_jobs(document.document_id) == []
        )


def test_non_ready_document_is_rejected(tmp_path: Path) -> None:
    spawn = SpawnRecorder()
    client, services = _client(tmp_path, spawn)
    with client:
        source = services.settings.uploads_dir / "pending.pdf"
        source.write_bytes(b"pending bytes")
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        services.repository.upsert_document(
            DocumentRecord(
                document_id="pending-doc",
                content_sha256=digest,
                source_filename="pending.pdf",
                stored_path="data/uploads/pending.pdf",
                title="Pending",
                page_count=1,
                char_count=10,
                status="processing",
                index_status="indexing",
                chunk_count=0,
                created_at=datetime.now(timezone.utc).isoformat(),
            )
        )
        response = client.post(
            "/api/v1/documents/pending-doc/generate",
            json={"language": "en"},
        )
        assert response.status_code == 409
        assert response.json()["code"] == "document_not_indexed"
        assert spawn.job_ids == []


def test_duplicate_active_same_language_is_reused_without_second_launch(
    tmp_path: Path,
) -> None:
    spawn = SpawnRecorder()
    client, services = _client(tmp_path, spawn)
    with client:
        document = _ready_document(services)
        path = f"/api/v1/documents/{document.document_id}/generate"
        first = client.post(path, json={"language": "en"})
        second = client.post(path, json={"language": "en"})
        assert first.status_code == 202
        assert second.status_code == 202
        assert first.json()["job_id"] == second.json()["job_id"]
        assert len(spawn.job_ids) == 1
        assert (
            len(services.repository.list_generation_jobs(document.document_id))
            == 1
        )


def test_job_status_progress_and_video_payload_are_persisted(
    tmp_path: Path,
) -> None:
    spawn = SpawnRecorder()
    client, services = _client(tmp_path, spawn)
    with client:
        document = _ready_document(services)
        job_id = client.post(
            f"/api/v1/documents/{document.document_id}/generate",
            json={"language": "en"},
        ).json()["job_id"]

        assert services.repository.claim_generation_job(job_id, 12345)
        assert services.repository.update_generation_job_progress(
            job_id,
            stage="rendering",
            stage_message="Rendering the video",
        )
        processing = client.get(f"/api/v1/generation-jobs/{job_id}")
        assert processing.status_code == 200
        assert processing.json()["status"] == "processing"
        assert processing.json()["stage"] == "rendering"
        assert processing.json()["started_at"] is not None

        video_path = services.settings.generated_dir / "fake-existing.mp4"
        video_path.write_bytes(b"mp4")
        from ai_video_generator.assistant.models import VideoRecord

        video = services.repository.upsert_video(
            VideoRecord(
                video_id="video-existing",
                document_id=document.document_id,
                lesson_id="existing",
                title="Existing lesson",
                language="en",
                generation_mode="full",
                source_filename=document.source_filename,
                stored_path=video_path.name,
                media_url="/api/v1/media/video-existing",
                size_bytes=3,
                duration_seconds=10.0,
                width=1920,
                height=1080,
                fps=30.0,
                video_codec="h264",
                audio_codec="aac",
                sha256="hash",
                available=True,
            )
        )
        assert services.repository.complete_generation_job(
            job_id, video.video_id
        )
        completed = client.get(f"/api/v1/generation-jobs/{job_id}")
        assert completed.status_code == 200
        payload = completed.json()
        assert payload["status"] == "completed"
        assert payload["video_id"] == "video-existing"
        assert payload["video"]["language"] == "en"
        assert payload["completed_at"] is not None
        listed = client.get(
            f"/api/v1/documents/{document.document_id}/generation-jobs"
        )
        assert listed.status_code == 200
        assert listed.json()[0]["job_id"] == job_id
        assert client.get("/api/v1/generation-jobs/not-there").status_code == 404


def test_api_remains_responsive_while_a_worker_is_running(
    tmp_path: Path,
) -> None:
    started = threading.Event()
    release = threading.Event()

    def slow_spawn(job_id: str) -> None:
        def work() -> None:
            started.set()
            release.wait(timeout=5)

        threading.Thread(target=work, daemon=True).start()

    client, services = _client(tmp_path, slow_spawn)
    with client:
        document = _ready_document(services)
        response = client.post(
            f"/api/v1/documents/{document.document_id}/generate",
            json={"language": "en"},
        )
        assert response.status_code == 202
        assert started.wait(timeout=2)
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        release.set()


def test_completed_and_failed_jobs_survive_api_restart(tmp_path: Path) -> None:
    spawn = SpawnRecorder()
    client, services = _client(tmp_path, spawn)
    completed_job_id: str
    failed_job_id: str
    with client:
        document = _ready_document(services)
        path = f"/api/v1/documents/{document.document_id}/generate"
        completed_job_id = client.post(path, json={"language": "en"}).json()[
            "job_id"
        ]
        assert services.repository.claim_generation_job(completed_job_id, 1)
        assert services.repository.complete_generation_job(
            completed_job_id, "video-restart"
        )
        # A second job can only be created after the first is terminal.
        failed_job_id = client.post(path, json={"language": "ar"}).json()[
            "job_id"
        ]
        assert services.repository.claim_generation_job(failed_job_id, 2)
        assert services.repository.fail_generation_job(
            failed_job_id, "Pipeline failed during validation."
        )

    # New service instances and a new app over the same SQLite database.
    settings = _settings(tmp_path)
    config = _config(tmp_path, settings)
    services2 = AssistantServices.build(
        settings=settings,
        config=config,
        llm=FakeLLM(),
        embeddings=FakeEmbeddings(),
        bootstrap_legacy=False,
        generation_worker=SpawnRecorder(),
    )
    app2 = create_app(settings=settings, services=services2)
    with TestClient(app2) as client2:
        completed = client2.get(
            f"/api/v1/generation-jobs/{completed_job_id}"
        )
        failed = client2.get(f"/api/v1/generation-jobs/{failed_job_id}")
        assert completed.status_code == 200
        assert completed.json()["status"] == "completed"
        assert failed.status_code == 200
        assert failed.json()["status"] == "failed"
        assert "validation" in failed.json()["error"].lower()


def test_stale_processing_job_is_failed_not_left_processing(tmp_path: Path) -> None:
    spawn = SpawnRecorder()
    settings = _settings(tmp_path)
    config = _config(tmp_path, settings)
    services = AssistantServices.build(
        settings=settings,
        config=config,
        llm=FakeLLM(),
        embeddings=FakeEmbeddings(),
        bootstrap_legacy=False,
        generation_worker=spawn,
    )
    document = _ready_document(services)
    job = services.repository.create_generation_job(
        document_id=document.document_id,
        language="en",
        lesson_id="lesson_stale",
        output_filename="lesson_stale.mp4",
        log_path=str(tmp_path / "assistant" / "logs" / "stale.log"),
    )
    assert services.repository.claim_generation_job(job.job_id, 999)

    future = datetime.now(timezone.utc) + timedelta(minutes=10)
    stale_service = GenerationService(
        settings,
        config,
        services.repository,
        spawn_worker=spawn,
        now=lambda: future,
        stale_after_seconds=30,
    )
    recovered = stale_service.get_job(job.job_id)
    assert recovered.status == "failed"
    assert "stopped responding" in (recovered.error or "")


def test_legacy_generation_jobs_receive_personalization_defaults(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "legacy.sqlite3"
    connection = sqlite3.connect(db_path)
    connection.executescript(
        """
        CREATE TABLE documents (document_id TEXT PRIMARY KEY);
        CREATE TABLE generation_jobs (
            job_id TEXT PRIMARY KEY,
            document_id TEXT NOT NULL,
            language TEXT NOT NULL,
            status TEXT NOT NULL,
            stage TEXT NOT NULL,
            stage_message TEXT NOT NULL,
            error_message TEXT,
            video_id TEXT,
            lesson_id TEXT NOT NULL,
            output_filename TEXT NOT NULL,
            log_path TEXT NOT NULL,
            worker_pid INTEGER,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            started_at TEXT,
            completed_at TEXT,
            heartbeat_at TEXT
        );
        INSERT INTO documents (document_id) VALUES ('legacy-doc');
        INSERT INTO generation_jobs (
            job_id, document_id, language, status, stage, stage_message,
            lesson_id, output_filename, log_path, created_at, updated_at
        ) VALUES (
            'gen-legacy', 'legacy-doc', 'en', 'failed', 'failed', 'Failed',
            'lesson-legacy', 'lesson-legacy.mp4', 'legacy.log',
            '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'
        );
        """
    )
    connection.close()

    repository = AssistantRepository(db_path)
    repository.initialize()
    job = repository.get_generation_job("gen-legacy")
    assert job is not None
    assert job.audience_level == "intermediate"
    assert job.teaching_style == "none"
    assert job.custom_guidance == ""


def _worker_environment(
    tmp_path: Path,
    *,
    audience_level: str = "intermediate",
    teaching_style: str = "none",
    custom_guidance: str = "",
):
    settings = _settings(tmp_path)
    config = _config(tmp_path, settings)
    repository = AssistantRepository(config.db_path)
    repository.initialize()
    source = settings.uploads_dir / "worker-source.pdf"
    source.write_bytes(b"worker source bytes")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    document = repository.upsert_document(
        DocumentRecord(
            document_id="worker-document",
            content_sha256=digest,
            source_filename="worker-source.pdf",
            stored_path="data/uploads/worker-source.pdf",
            title="Worker Document",
            page_count=1,
            char_count=20,
            status="ready",
            index_status="ready",
            chunk_count=2,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
    )
    job_id = "gen-worker-success"
    lesson_id, filename = build_generation_outputs(
        document.document_id, "ar", job_id
    )
    job = repository.create_generation_job(
        document_id=document.document_id,
        language="ar",
        lesson_id=lesson_id,
        output_filename=filename,
        log_path=str(tmp_path / "assistant" / "logs" / f"{job_id}.log"),
        job_id=job_id,
        audience_level=audience_level,
        teaching_style=teaching_style,
        custom_guidance=custom_guidance,
    )
    catalog = LegacyCatalog(
        settings,
        repository,
        DocumentIndexer(settings, config, repository, FakeEmbeddings()),
    )
    return settings, config, repository, document, job, catalog


def test_planning_prompt_respects_selected_language() -> None:
    from ai_video_generator.agents.planning import planning_system_prompt

    english = planning_system_prompt("en")
    arabic = planning_system_prompt("ar")
    assert "Keep the plan in English" in english
    assert "Keep the plan in Arabic" in arabic
    assert "Keep the plan in English" not in arabic


def test_worker_success_registers_one_video_for_selected_language(
    tmp_path: Path,
) -> None:
    settings, config, repository, document, job, catalog = _worker_environment(
        tmp_path
    )
    calls: list[list[str]] = []

    def fake_runner(command, cwd, environment, on_line) -> int:
        calls.append(command)
        assert "--language" in command
        assert command[command.index("--language") + 1] == "ar"
        lesson_dir = settings.generated_dir / job.lesson_id
        lesson_dir.mkdir(parents=True)
        video_path = settings.generated_dir / job.output_filename
        video_path.write_bytes(b"fake-mp4")
        (lesson_dir / "run_metadata.json").write_text(
            json.dumps(
                {
                    "status": "success",
                    "language": "ar",
                    "input": {"sha256": document.content_sha256},
                    "lesson": {
                        "lesson_id": job.lesson_id,
                        "title": "درس تجريبي",
                        "language": "ar",
                    },
                    "video": {
                        "path": str(video_path),
                        "size_bytes": 8,
                        "width": 1920,
                        "height": 1080,
                        "fps": 30.0,
                        "video_codec": "h264",
                        "audio_codec": "aac",
                    },
                    "validation": {"valid": True, "duration_seconds": 12.0},
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        on_line("[1/6] Ingesting and chunking PDF")
        on_line("[4/6] Scene 1/2: مقدمة")
        on_line("[6/6] Building Remotion props and rendering MP4")
        on_line("SUCCESS")
        return 0

    worker = GenerationWorker(
        settings,
        config,
        repository,
        command_runner=fake_runner,
        catalog_factory=lambda: (catalog, None),
    )
    assert worker.run(job.job_id) == 0
    assert len(calls) == 1
    completed = repository.get_generation_job(job.job_id)
    assert completed is not None
    assert completed.status == "completed"
    assert completed.video_id is not None
    videos = repository.list_videos(document.document_id)
    assert len(videos) == 1
    assert videos[0].video_id == completed.video_id
    assert videos[0].language == "ar"
    assert videos[0].document_id == document.document_id
    assert videos[0].stored_path == job.output_filename
    assert (settings.generated_dir / videos[0].stored_path).is_file()


def test_worker_passes_personalization_configuration_to_cli(
    tmp_path: Path,
) -> None:
    settings, config, repository, document, job, catalog = _worker_environment(
        tmp_path,
        audience_level="advanced",
        teaching_style="cooking",
        custom_guidance="Use a kitchen example.",
    )
    calls: list[list[str]] = []

    def fake_runner(command, cwd, environment, on_line) -> int:
        calls.append(command)
        assert command[command.index("--audience") + 1] == "advanced"
        assert command[command.index("--style") + 1] == "cooking"
        assert (
            command[command.index("--custom-guidance") + 1]
            == "Use a kitchen example."
        )
        lesson_dir = settings.generated_dir / job.lesson_id
        lesson_dir.mkdir(parents=True)
        video_path = settings.generated_dir / job.output_filename
        video_path.write_bytes(b"fake-mp4")
        (lesson_dir / "run_metadata.json").write_text(
            json.dumps(
                {
                    "status": "success",
                    "language": job.language,
                    "input": {"sha256": document.content_sha256},
                    "lesson": {
                        "lesson_id": job.lesson_id,
                        "title": "Configured lesson",
                        "language": job.language,
                    },
                    "video": {
                        "path": str(video_path),
                        "size_bytes": 8,
                        "width": 1920,
                        "height": 1080,
                        "fps": 30.0,
                        "video_codec": "h264",
                        "audio_codec": "aac",
                    },
                    "validation": {"valid": True, "duration_seconds": 10.0},
                }
            ),
            encoding="utf-8",
        )
        on_line("[1/6] fake ingest")
        on_line("[4/6] Scene 1/1: fake scene")
        on_line("[6/6] fake render")
        on_line("SUCCESS")
        return 0

    worker = GenerationWorker(
        settings,
        config,
        repository,
        command_runner=fake_runner,
        catalog_factory=lambda: (catalog, None),
    )
    assert worker.run(job.job_id) == 0
    assert calls


def _minimal_plan_payload(language: str = "en") -> dict:
    return {
        "lesson_id": "lesson_resume",
        "title": "Resume lesson",
        "selected_pages": [{"start_page": 1, "end_page": 1}],
        "preferences": {
            "audience_level": "intermediate",
            "language": language,
            "teaching_style": "whiteboard",
        },
        "scenes": [
            {
                "scene_id": "scene-001",
                "sequence": 1,
                "title": "Resume scene",
                "objective": "Explain the source.",
                "main_concept": "One concept.",
                "visual_focus": "One diagram.",
                "topics": ["concept"],
                "target_duration_seconds": 30.0,
                "source_excerpts": [
                    {
                        "source_id": "src-1",
                        "reference": {
                            "document_id": "resume-doc",
                            "page_number": 1,
                            "section_title": "Document",
                        },
                        "text": "Resume source text.",
                    }
                ],
            }
        ],
    }


def _failed_checkpoint_job(
    services,
    document,
    *,
    language="en",
    audience_level="intermediate",
    teaching_style="whiteboard",
    custom_guidance="",
):
    lesson_id = "lesson_resume"
    output_filename = f"{lesson_id}.mp4"
    lesson_dir = services.settings.generated_dir / lesson_id
    lesson_dir.mkdir(parents=True, exist_ok=True)
    plan = _minimal_plan_payload(language)
    plan["preferences"]["audience_level"] = audience_level
    plan["preferences"]["teaching_style"] = teaching_style
    (lesson_dir / "lesson_plan.json").write_text(
        json.dumps(plan), encoding="utf-8"
    )
    (lesson_dir / "scene_artifacts").mkdir(exist_ok=True)
    job = services.repository.create_generation_job(
        document_id=document.document_id,
        language=language,
        lesson_id=lesson_id,
        output_filename=output_filename,
        log_path=str(services.config.data_dir / "logs" / "resume.log"),
        job_id=f"gen-failed-{language}",
        audience_level=audience_level,
        teaching_style=teaching_style,
        custom_guidance=custom_guidance,
    )
    assert services.repository.fail_generation_job(
        job.job_id, "PipelineError: scene-009 ReadTimeout"
    )
    return job, lesson_dir


def test_retry_reuses_latest_failed_checkpoint_job(tmp_path, monkeypatch) -> None:
    spawn = SpawnRecorder()
    client, services = _client(tmp_path, spawn)
    with client:
        document = _ready_document(services)
        previous, lesson_dir = _failed_checkpoint_job(services, document)
        selection = SimpleNamespace(
            artifacts=(object(),),
            next_scene_index=1,
            previous_whiteboard=None,
            manifest=None,
            adopted_legacy=True,
        )
        calls: list[dict] = []

        def fake_load(**kwargs):
            calls.append(kwargs)
            return selection

        monkeypatch.setattr(
            "ai_video_generator.assistant.generation.load_resume_checkpoints",
            fake_load,
        )
        response = client.post(
            f"/api/v1/documents/{document.document_id}/generate",
            json={"language": "en"},
        )
        assert response.status_code == 202, response.text
        new_job = services.repository.get_generation_job(
            response.json()["job_id"]
        )
        assert new_job is not None
        assert new_job.lesson_id == previous.lesson_id
        assert new_job.output_filename == previous.output_filename
        assert new_job.job_id != previous.job_id
        assert new_job.audience_level == "intermediate"
        assert new_job.teaching_style == "none"
        assert new_job.custom_guidance == ""
        assert calls and calls[0]["source_path"].name == "generation-guide.pdf"
        assert len(spawn.job_ids) == 1
        assert lesson_dir.is_dir()


def test_retry_with_changed_personalization_does_not_reuse_checkpoints(
    tmp_path, monkeypatch
) -> None:
    spawn = SpawnRecorder()
    client, services = _client(tmp_path, spawn)
    with client:
        document = _ready_document(services)
        previous, _ = _failed_checkpoint_job(
            services,
            document,
            teaching_style="football",
            custom_guidance="Use a football example.",
        )

        def should_not_run(**kwargs):
            raise AssertionError("changed configuration must not be resumed")

        monkeypatch.setattr(
            "ai_video_generator.assistant.generation.load_resume_checkpoints",
            should_not_run,
        )
        response = client.post(
            f"/api/v1/documents/{document.document_id}/generate",
            json={"language": "en"},
        )
        assert response.status_code == 202, response.text
        new_job = services.repository.get_generation_job(
            response.json()["job_id"]
        )
        assert new_job is not None
        assert new_job.lesson_id != previous.lesson_id
        assert new_job.teaching_style == "none"
        assert new_job.custom_guidance == ""


def test_retry_for_other_language_does_not_reuse_checkpoints(
    tmp_path, monkeypatch
) -> None:
    spawn = SpawnRecorder()
    client, services = _client(tmp_path, spawn)
    with client:
        document = _ready_document(services)
        previous, _ = _failed_checkpoint_job(services, document, language="en")

        def should_not_run(**kwargs):
            raise AssertionError("cross-language checkpoint lookup must not run")

        monkeypatch.setattr(
            "ai_video_generator.assistant.generation.load_resume_checkpoints",
            should_not_run,
        )
        response = client.post(
            f"/api/v1/documents/{document.document_id}/generate",
            json={"language": "ar"},
        )
        assert response.status_code == 202, response.text
        new_job = services.repository.get_generation_job(
            response.json()["job_id"]
        )
        assert new_job is not None
        assert new_job.lesson_id != previous.lesson_id


def test_retry_skips_checkpoint_source_with_existing_mp4(
    tmp_path, monkeypatch
) -> None:
    spawn = SpawnRecorder()
    client, services = _client(tmp_path, spawn)
    with client:
        document = _ready_document(services)
        previous, _ = _failed_checkpoint_job(services, document)
        (services.settings.generated_dir / previous.output_filename).write_bytes(
            b"already-rendered"
        )
        monkeypatch.setattr(
            "ai_video_generator.assistant.generation.load_resume_checkpoints",
            lambda **kwargs: (_ for _ in ()).throw(
                AssertionError("existing video source must not be reused")
            ),
        )
        response = client.post(
            f"/api/v1/documents/{document.document_id}/generate",
            json={"language": "en"},
        )
        assert response.status_code == 202, response.text
        new_job = services.repository.get_generation_job(
            response.json()["job_id"]
        )
        assert new_job is not None
        assert new_job.lesson_id != previous.lesson_id


def test_worker_resume_path_invokes_hardened_resume_cli(tmp_path) -> None:
    settings, config, repository, document, job, catalog = _worker_environment(
        tmp_path
    )
    lesson_dir = settings.generated_dir / job.lesson_id
    lesson_dir.mkdir(parents=True)
    (lesson_dir / "lesson_plan.json").write_text(
        json.dumps(_minimal_plan_payload("ar")), encoding="utf-8"
    )
    seen: list[list[str]] = []

    def fake_runner(command, cwd, environment, on_line) -> int:
        seen.append(command)
        assert "resume_generation.py" in command[1]
        assert "--lesson-dir" in command
        assert "--expected-source-sha256" in command
        assert "--output-dir" not in command
        video_path = settings.generated_dir / job.output_filename
        video_path.write_bytes(b"fake-mp4")
        (lesson_dir / "run_metadata.json").write_text(
            json.dumps(
                {
                    "status": "success",
                    "language": job.language,
                    "input": {"sha256": document.content_sha256},
                    "lesson": {
                        "lesson_id": job.lesson_id,
                        "title": "Resumed lesson",
                        "language": job.language,
                    },
                    "video": {
                        "path": str(video_path),
                        "size_bytes": 8,
                        "width": 1920,
                        "height": 1080,
                        "fps": 30.0,
                        "video_codec": "h264",
                        "audio_codec": "aac",
                    },
                    "validation": {"valid": True, "duration_seconds": 12.0},
                }
            ),
            encoding="utf-8",
        )
        on_line("[resume] Reusing checkpoint scene-001 (10.0s audio)")
        on_line("[1/1] Generating scene-001: One")
        on_line("[render] Building Remotion props and rendering MP4")
        on_line("SUCCESS")
        return 0

    worker = GenerationWorker(
        settings,
        config,
        repository,
        command_runner=fake_runner,
        catalog_factory=lambda: (catalog, None),
    )
    assert worker.run(job.job_id) == 0
    assert len(seen) == 1
    completed = repository.get_generation_job(job.job_id)
    assert completed is not None and completed.status == "completed"


def test_worker_subprocess_invokes_existing_cli_with_one_language(
    tmp_path: Path, monkeypatch
) -> None:
    settings, config, repository, document, job, catalog = _worker_environment(
        tmp_path,
        audience_level="beginner",
        teaching_style="gaming",
        custom_guidance="Use a level example.",
    )
    fake_cli = tmp_path / "fake_generate_video.py"
    fake_cli.write_text(
        textwrap.dedent(
            """
            import argparse
            import hashlib
            import json
            from pathlib import Path

            parser = argparse.ArgumentParser()
            parser.add_argument("--input", required=True)
            parser.add_argument("--output-dir", required=True)
            parser.add_argument("--lesson-id", required=True)
            parser.add_argument("--filename", required=True)
            parser.add_argument("--mode", default="full")
            parser.add_argument("--language", required=True)
            parser.add_argument("--audience", default="intermediate")
            parser.add_argument("--style", default="none")
            parser.add_argument("--custom-guidance", default="")
            args, unknown = parser.parse_known_args()

            source = Path(args.input)
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            lesson_dir = Path(args.output_dir) / args.lesson_id
            lesson_dir.mkdir(parents=True, exist_ok=True)
            video_path = Path(args.output_dir) / args.filename
            video_path.write_bytes(b"fake-mp4")
            (lesson_dir / "invocation.json").write_text(
                json.dumps(
                    {
                        "input": str(source),
                        "language": args.language,
                        "audience": args.audience,
                        "style": args.style,
                        "custom_guidance": args.custom_guidance,
                    }
                ),
                encoding="utf-8",
            )
            (lesson_dir / "run_metadata.json").write_text(
                json.dumps(
                    {
                        "status": "success",
                        "language": args.language,
                        "input": {"sha256": digest},
                        "lesson": {
                            "lesson_id": args.lesson_id,
                            "title": "Dry run lesson",
                            "language": args.language,
                        },
                        "video": {
                            "path": str(video_path),
                            "size_bytes": 8,
                            "width": 1920,
                            "height": 1080,
                            "fps": 30.0,
                            "video_codec": "h264",
                            "audio_codec": "aac",
                        },
                        "validation": {"valid": True, "duration_seconds": 10.0},
                    }
                ),
                encoding="utf-8",
            )
            print("[1/6] fake ingest", flush=True)
            print("[4/6] Scene 1/1: fake scene", flush=True)
            print("[6/6] fake render", flush=True)
            print("SUCCESS", flush=True)
            """
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("GENERATION_CLI_SCRIPT", str(fake_cli))

    worker = GenerationWorker(
        settings,
        config,
        repository,
        catalog_factory=lambda: (catalog, None),
    )
    assert worker.run(job.job_id) == 0

    lesson_dir = settings.generated_dir / job.lesson_id
    invocation = json.loads(
        (lesson_dir / "invocation.json").read_text(encoding="utf-8")
    )
    assert invocation["language"] == "ar"
    assert invocation["audience"] == "beginner"
    assert invocation["style"] == "gaming"
    assert invocation["custom_guidance"] == "Use a level example."
    completed = repository.get_generation_job(job.job_id)
    assert completed is not None and completed.status == "completed"
    videos = repository.list_videos(document.document_id)
    assert len(videos) == 1
    assert videos[0].language == "ar"


def test_worker_failure_persists_safe_error_and_no_video(tmp_path: Path) -> None:
    settings, config, repository, document, job, catalog = _worker_environment(
        tmp_path
    )

    def failing_runner(command, cwd, environment, on_line) -> int:
        lesson_dir = settings.generated_dir / job.lesson_id
        lesson_dir.mkdir(parents=True)
        (lesson_dir / "error.json").write_text(
            json.dumps(
                {
                    "status": "failed",
                    "type": "RuntimeError",
                    "message": (
                        "render failed at C:\\private\\secret\\file.mp4 "
                        "api_key=super-secret-token"
                    ),
                }
            ),
            encoding="utf-8",
        )
        on_line("[6/6] Building Remotion props and rendering MP4")
        return 1

    worker = GenerationWorker(
        settings,
        config,
        repository,
        command_runner=failing_runner,
        catalog_factory=lambda: (catalog, None),
    )
    assert worker.run(job.job_id) == 1
    failed = repository.get_generation_job(job.job_id)
    assert failed is not None
    assert failed.status == "failed"
    assert failed.stage == "failed"
    assert failed.error
    assert "super-secret-token" not in failed.error
    assert "C:\\private" not in failed.error
    assert repository.list_videos(document.document_id) == []


def test_existing_rag_endpoints_remain_available_after_generation_start(
    tmp_path: Path,
) -> None:
    spawn = SpawnRecorder()
    client, services = _client(tmp_path, spawn)
    with client:
        document = _ready_document(services)
        assert (
            client.post(
                f"/api/v1/documents/{document.document_id}/generate",
                json={"language": "en"},
            ).status_code
            == 202
        )
        assert client.get("/api/v1/documents").status_code == 200
        status = client.get(
            f"/api/v1/documents/{document.document_id}/status"
        )
        assert status.status_code == 200
        assert status.json()["chat_ready"] is True
        conversation = client.post(
            f"/api/v1/documents/{document.document_id}/conversations",
            json={"title": "Still available"},
        )
        assert conversation.status_code == 201
