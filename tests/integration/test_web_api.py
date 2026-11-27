"""API and frontend smoke tests using the real FastAPI application."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ai_video_generator.api.app import create_app
from ai_video_generator.core.settings import load_settings
from ai_video_generator.services.web_jobs import WebJobManager

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = REPO_ROOT / "examples" / "mini_lesson.pdf"
LONG_FIXTURE = (
    REPO_ROOT
    / "benchmarks"
    / "long_form"
    / "v1"
    / "source"
    / "foundations_math_30min_full.pdf"
)


class BlockingProcess:
    pid = 999999

    def __init__(self) -> None:
        self.returncode = None
        self._event = threading.Event()

    def wait(self, timeout: float | None = None) -> int:
        self._event.wait()
        return self.returncode or 0


def _settings(tmp_path: Path):
    settings = load_settings(config_dir=REPO_ROOT / "config", project_root=REPO_ROOT)
    return settings.model_copy(
        update={
            "storage": settings.storage.model_copy(
                update={
                    "root": tmp_path / "artifacts",
                    "temp_root": tmp_path / "work",
                    "registry_path": tmp_path / "artifacts" / "registry.json",
                }
            )
        }
    )


def _client(tmp_path: Path):
    settings = _settings(tmp_path)
    commands: list[list[str]] = []

    def launcher(command: list[str], _log_file: Path):
        commands.append(command)
        return BlockingProcess()

    manager = WebJobManager(
        settings,
        repo_root=REPO_ROOT,
        launcher=launcher,
        demo_available=True,
    )
    app = create_app(settings=settings, manager=manager, web_root=REPO_ROOT / "web")
    return TestClient(app), manager, commands


def test_frontend_and_config_are_served(tmp_path):
    client, _manager, _commands = _client(tmp_path)

    index = client.get("/")
    assert index.status_code == 200
    assert "Lecture" in index.text
    assert client.get("/assets/app.js").status_code == 200
    config = client.get("/api/config").json()
    assert config["max_upload_bytes"] > 0
    assert config["demo_available"] is True
    assert config["languages"] == ["en", "ar-EG"]
    assert "api_key" not in json.dumps(config).lower()


def test_unsupported_language_is_rejected(tmp_path):
    client, _manager, _commands = _client(tmp_path)
    with FIXTURE.open("rb") as handle:
        uploaded = client.post(
            "/api/uploads",
            files={"file": ("mini_lesson.pdf", handle, "application/pdf")},
        )
    upload_id = uploaded.json()["upload_id"]
    response = client.post(
        "/api/jobs",
        json={
            "upload_id": upload_id,
            "pages": "1",
            "duration": 30,
            "max_scenes": 1,
            "language": "fr",
            "level": "beginner",
        },
    )
    assert response.status_code == 400
    assert "unsupported language" in response.json()["error"].lower()


def test_long_form_duration_uses_chapter_runner_and_exposes_presets(tmp_path):
    _client_obj, manager, commands = _client(tmp_path)
    upload = manager.save_upload("long.pdf", LONG_FIXTURE.read_bytes())
    job = manager.create_pdf_job(
        upload_id=upload["upload_id"],
        pdf_path=manager.upload_path(upload["upload_id"]),
        page_ranges="1-30",
        title="Long lesson",
        duration=300,
        max_scenes=2,
        language="en",
        level="beginner",
    )

    assert job["kind"] == "long_form"
    assert job["config"]["long_form"] is True
    assert len(commands) == 1
    command = commands[0]
    assert any("run_long_form_video.py" in item for item in command)
    assert "--max-scenes" not in command
    config = manager.config()
    assert 300 in config["duration_options"]
    assert 1800 in config["duration_options"]


def test_long_form_job_exposes_chapter_progress(tmp_path):
    _client_obj, manager, _commands = _client(tmp_path)
    upload = manager.save_upload("long.pdf", LONG_FIXTURE.read_bytes())
    job = manager.create_pdf_job(
        upload_id=upload["upload_id"],
        pdf_path=manager.upload_path(upload["upload_id"]),
        page_ranges="1-30",
        title="Long lesson",
        duration=1800,
        max_scenes=2,
        language="en",
        level="beginner",
    )
    record = json.loads(
        (manager.jobs_dir / f"{job['web_job_id']}.json").read_text(encoding="utf-8")
    )
    workflow_dir = Path(record["workflow_dir"])
    workflow_dir.mkdir(parents=True, exist_ok=True)
    (workflow_dir / "long_form_manifest.json").write_text(
        json.dumps(
            {
                "chapters": [
                    {
                        "chapter_id": "ch01",
                        "sequence": 1,
                        "title": "First",
                        "status": "completed",
                        "target_duration_seconds": 60,
                        "duration_seconds": 58,
                    },
                    {
                        "chapter_id": "ch02",
                        "sequence": 2,
                        "title": "Second",
                        "status": "pending",
                        "target_duration_seconds": 60,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    data = manager.get_job(job["web_job_id"])

    assert len(data["chapters"]) == 2
    assert data["completed_chapters"] == 1
    assert data["pending_chapters"] == 1
    assert data["total_chapters"] == 2




def test_auto_duration_is_content_driven_and_not_thirty_minutes(tmp_path):
    client, manager, commands = _client(tmp_path)
    with FIXTURE.open("rb") as handle:
        uploaded = client.post(
            "/api/uploads",
            files={"file": ("mini_lesson.pdf", handle, "application/pdf")},
        ).json()
    response = client.post(
        "/api/jobs",
        json={
            "upload_id": uploaded["upload_id"],
            "pages": "1-3",
            "title": "Auto duration",
            "max_scenes": 2,
            "language": "en",
            "level": "beginner",
        },
    )
    assert response.status_code == 200
    job = response.json()
    assert job["kind"] == "pdf"
    config = job["config"]
    assert config["duration_mode"] == "auto"
    assert config["duration"] < 300
    assert config["duration"] != 1800
    assert config["estimated_duration_seconds"] < 300


def test_pdf_upload_inspection_and_job_creation(tmp_path):
    client, _manager, commands = _client(tmp_path)
    with FIXTURE.open("rb") as handle:
        uploaded = client.post(
            "/api/uploads",
            files={"file": ("mini_lesson.pdf", handle, "application/pdf")},
        )
    assert uploaded.status_code == 200
    payload = uploaded.json()
    assert payload["page_count"] == 3
    assert payload["warnings"]
    assert len(payload["pages"]) == 3

    created = client.post(
        "/api/jobs",
        json={
            "upload_id": payload["upload_id"],
            "pages": "1-2",
            "title": "Fractions",
            "duration": 20,
            "max_scenes": 1,
            "language": "en",
            "level": "beginner",
        },
    )
    assert created.status_code == 200
    job = created.json()
    assert job["status"] in {"queued", "running"}
    assert job["web_job_id"]
    assert len(commands) == 1
    assert "--reuse-planning" not in commands[0]

    duplicate = client.post(
        "/api/jobs",
        json={
            "upload_id": payload["upload_id"],
            "pages": "1-2",
            "title": "Fractions",
            "duration": 20,
            "max_scenes": 1,
            "language": "en",
            "level": "beginner",
        },
    )
    assert duplicate.status_code == 200
    assert duplicate.json()["web_job_id"] == job["web_job_id"]
    assert len(commands) == 1

    listed = client.get("/api/jobs").json()
    assert listed["count"] == 1
    fetched = client.get(f"/api/jobs/{job['web_job_id']}")
    assert fetched.status_code == 200
    assert fetched.json()["title"] == "Fractions"


def test_upload_rejects_non_pdf_and_invalid_page_range(tmp_path):
    client, manager, _commands = _client(tmp_path)
    invalid = client.post(
        "/api/uploads",
        files={"file": ("notes.txt", b"not a pdf", "text/plain")},
    )
    assert invalid.status_code == 400

    with FIXTURE.open("rb") as handle:
        payload = client.post(
            "/api/uploads",
            files={"file": ("mini_lesson.pdf", handle, "application/pdf")},
        ).json()
    response = client.post(
        "/api/jobs",
        json={
            "upload_id": payload["upload_id"],
            "pages": "9-10",
            "duration": 20,
            "max_scenes": 1,
        },
    )
    assert response.status_code == 400


def test_completed_job_video_and_quality_endpoints(tmp_path):
    client, manager, _commands = _client(tmp_path)
    with FIXTURE.open("rb") as handle:
        upload = client.post(
            "/api/uploads",
            files={"file": ("mini_lesson.pdf", handle, "application/pdf")},
        ).json()

    media_id = "web-api-video"
    media_dir = manager.settings.storage_root / "jobs" / media_id
    final_dir = media_dir / "final"
    final_dir.mkdir(parents=True)
    video = final_dir / "final.mp4"
    video.write_bytes(b"fake-mp4")
    (media_dir / "job.json").write_text(
        json.dumps(
            {
                "job_id": media_id,
                "scene_ids": ["scene-001"],
                "total_scenes": 1,
                "completed_scenes": 1,
                "validated_scenes": 1,
                "status": "completed",
                "stage": "completed",
                "progress_percent": 100,
            }
        )
    )
    workflow_dir = manager.settings.storage_root / "pdf_runs" / "web-completed"
    workflow_dir.mkdir(parents=True)
    quality = {
        "job_id": media_id,
        "status": "passed",
        "checks": [
            {"name": "video.final", "status": "pass", "message": "exists"}
        ],
        "coverage": {"scene_cache_hits": 1, "lesson_scenes": 1},
    }
    (workflow_dir / "quality_report.json").write_text(json.dumps(quality))

    web_job_id = "api-completed"
    manager._write_record(
        {
            "schema_version": "1.0",
            "web_job_id": web_job_id,
            "kind": "pdf",
            "title": "Completed API job",
            "status": "completed",
            "stage": "completed",
            "progress_percent": 100,
            "created_at": "2026-11-18T00:00:00+00:00",
            "updated_at": "2026-11-18T00:00:01+00:00",
            "fingerprint": "completed",
            "config": {"upload_id": upload["upload_id"]},
            "source": {"filename": "mini_lesson.pdf", "page_ranges": "1-2"},
            "media_job_id": media_id,
            "workflow_dir": str(workflow_dir),
            "exit_code": 0,
            "error": None,
        }
    )

    job = client.get(f"/api/jobs/{web_job_id}").json()
    assert job["status"] == "completed"
    assert job["video_url"].endswith("/video")
    assert job["quality_status"] == "passed"
    rendered = json.dumps(job)
    assert "workflow_dir" not in rendered
    assert '"job_dir"' not in rendered
    assert '"command"' not in rendered
    assert "/mnt/" not in rendered
    video_response = client.get(f"/api/jobs/{web_job_id}/video")
    assert video_response.status_code == 200
    assert video_response.content == b"fake-mp4"
    quality_response = client.get(f"/api/jobs/{web_job_id}/quality")
    assert quality_response.status_code == 200
    assert quality_response.json()["status"] == "passed"
    (manager.logs_dir / f"{web_job_id}.log").write_text(
        f"failed under {REPO_ROOT}/artifacts/jobs/example\n"
    )
    log_response = client.get(f"/api/jobs/{web_job_id}/log")
    assert log_response.status_code == 200
    assert str(REPO_ROOT) not in log_response.text
    assert "[workspace]" in log_response.text


def test_demo_job_uses_cached_lesson_command(tmp_path):
    client, _manager, commands = _client(tmp_path)
    response = client.post("/api/demo-jobs")
    assert response.status_code == 200
    job = response.json()
    assert job["kind"] == "demo"
    assert len(commands) == 1
    assert "run_lesson_pipeline.py" in " ".join(commands[0])
    assert "examples/demo_lesson/planning" in " ".join(commands[0])


def test_job_resume_endpoint_uses_persisted_job_command(tmp_path):
    client, manager, commands = _client(tmp_path)
    with FIXTURE.open("rb") as handle:
        upload = client.post(
            "/api/uploads",
            files={"file": ("mini_lesson.pdf", handle, "application/pdf")},
        ).json()
    created = client.post(
        "/api/jobs",
        json={
            "upload_id": upload["upload_id"],
            "pages": "1-2",
            "title": "Resume me",
            "duration": 20,
            "max_scenes": 1,
        },
    ).json()
    web_job_id = created["web_job_id"]
    record = manager._read_record(web_job_id)
    media_dir = manager.settings.storage_root / "jobs" / record["media_job_id"]
    media_dir.mkdir(parents=True)
    (media_dir / "job.json").write_text(
        json.dumps(
            {
                "job_id": record["media_job_id"],
                "scene_ids": ["scene-001"],
                "total_scenes": 1,
                "status": "failed",
                "stage": "failed",
            }
        )
    )
    record.update(status="failed", stage="failed", error="test failure")
    manager._write_record(record)
    manager._processes.clear()

    resumed = client.post(f"/api/jobs/{web_job_id}/resume")
    assert resumed.status_code == 200
    assert resumed.json()["status"] in {"queued", "running"}
    assert len(commands) == 2
    assert "resume_job.py" in " ".join(commands[-1])


class ControlledProcess(BlockingProcess):
    def __init__(self) -> None:
        super().__init__()
        self.returncode = None

    def terminate(self) -> None:
        self.returncode = 143
        self._event.set()


def test_worker_queue_concurrency_and_cancellation(tmp_path):
    settings = _settings(tmp_path)
    processes: list[ControlledProcess] = []

    def launcher(command: list[str], _log_file: Path):
        process = ControlledProcess()
        processes.append(process)
        return process

    manager = WebJobManager(
        settings,
        repo_root=REPO_ROOT,
        launcher=launcher,
        demo_available=True,
        max_concurrent_jobs=1,
    )
    uploaded = manager.save_upload(
        "mini_lesson.pdf", FIXTURE.read_bytes()
    )
    path = manager.upload_path(uploaded["upload_id"])
    first = manager.create_pdf_job(
        upload_id=uploaded["upload_id"],
        pdf_path=path,
        page_ranges="1-2",
        title="First queued job",
        duration=20,
        max_scenes=1,
        language="en",
        level="beginner",
    )
    second = manager.create_pdf_job(
        upload_id=uploaded["upload_id"],
        pdf_path=path,
        page_ranges="1-2",
        title="Second queued job",
        duration=21,
        max_scenes=1,
        language="en",
        level="beginner",
    )

    assert first["status"] in {"starting", "running"}
    assert len(processes) == 1
    second_record = manager.get_job(second["web_job_id"])
    assert second_record["status"] == "queued"
    assert second_record["queue_position"] == 1

    cancelled = manager.cancel_job(second["web_job_id"])
    assert cancelled["status"] == "cancelled"

    running = manager.cancel_job(first["web_job_id"])
    assert running["status"] in {"running", "cancelled"}
    for _ in range(30):
        if manager.get_job(first["web_job_id"])["status"] == "cancelled":
            break
        import time

        time.sleep(0.05)
    final = manager.get_job(first["web_job_id"])
    assert final["status"] == "cancelled"
    assert final["error"]


def test_worker_restart_dispatches_queued_and_marks_orphan_running(tmp_path):
    settings = _settings(tmp_path)
    commands: list[list[str]] = []

    def launcher(command: list[str], _log_file: Path):
        commands.append(command)
        return BlockingProcess()

    manager = WebJobManager(
        settings,
        repo_root=REPO_ROOT,
        launcher=launcher,
        demo_available=True,
        max_concurrent_jobs=1,
    )
    manager._write_record(
        {
            "schema_version": "1.0",
            "web_job_id": "restart-queued",
            "kind": "demo",
            "title": "Queued restart",
            "status": "queued",
            "stage": "queued",
            "progress_percent": 0,
            "created_at": "2026-11-18T00:00:00+00:00",
            "updated_at": "2026-11-18T00:00:00+00:00",
            "fingerprint": "restart-queued",
            "config": {},
            "source": {},
            "media_job_id": "web-restart-queued",
            "command": ["python", "fake.py", "restart-queued"],
            "exit_code": None,
            "error": None,
        }
    )
    manager._write_record(
        {
            "schema_version": "1.0",
            "web_job_id": "restart-orphan",
            "kind": "demo",
            "title": "Orphan",
            "status": "running",
            "stage": "running",
            "progress_percent": 10,
            "created_at": "2026-11-18T00:00:01+00:00",
            "updated_at": "2026-11-18T00:00:01+00:00",
            "fingerprint": "restart-orphan",
            "config": {},
            "source": {},
            "media_job_id": "web-restart-orphan",
            "pid": 999999,
            "exit_code": None,
            "error": None,
        }
    )

    restarted = WebJobManager(
        settings,
        repo_root=REPO_ROOT,
        launcher=launcher,
        demo_available=True,
        max_concurrent_jobs=1,
    )

    assert restarted.get_job("restart-queued")["status"] in {"starting", "running"}
    assert len(commands) == 1
    orphan = restarted.get_job("restart-orphan")
    assert orphan["status"] == "interrupted"
    assert "persisted artifacts" in orphan["error"]


def test_optional_token_auth_and_security_headers(tmp_path, monkeypatch):
    client, _manager, _commands = _client(tmp_path)
    monkeypatch.setenv("AIVG_WEB_API_TOKEN", "test-token")
    unauth = client.get("/api/config")
    assert unauth.status_code == 401
    assert client.get("/api/health").status_code == 200
    authorized = client.get(
        "/api/config",
        headers={"authorization": "Bearer test-token"},
    )
    assert authorized.status_code == 200
    assert authorized.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in authorized.headers["content-security-policy"]
