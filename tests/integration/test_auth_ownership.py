"""Authentication, authorization, and legacy-owner migration acceptance tests."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ai_video_generator.api.app import create_app
from ai_video_generator.core.settings import load_settings
from ai_video_generator.services.auth import AuthStore
from ai_video_generator.services.backup import BackupError, create_backup, restore_backup
from ai_video_generator.services.ownership_migration import (
    OwnershipMigrationError,
    apply_ownership_migration,
    plan_ownership_migration,
)
from ai_video_generator.services.web_jobs import (
    WebJobError,
    WebJobManager,
    WebJobNotFound,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = REPO_ROOT / "examples" / "mini_lesson.pdf"
PASSWORD = "correct horse battery staple"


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


def _app(tmp_path: Path, *, registration: bool = True, mode: str = "accounts"):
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
    store = AuthStore(tmp_path / "artifacts" / "web" / "auth.db")
    app = create_app(
        settings=settings,
        manager=manager,
        web_root=REPO_ROOT / "web",
        auth_mode=mode,
        auth_store=store,
    )
    return app, manager, store, commands


def _login(client: TestClient, email: str, password: str = PASSWORD) -> str:
    response = client.post(
        "/api/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200, response.text
    return response.json()["csrf_token"]


def _register(
    client: TestClient, email: str, password: str = PASSWORD
) -> str:
    response = client.post(
        "/api/auth/register", json={"email": email, "password": password}
    )
    assert response.status_code == 200, response.text
    return _login(client, email, password)


def _csrf(client: TestClient) -> dict[str, str]:
    value = client.cookies.get("lecture_csrf")
    assert value
    return {"x-csrf-token": value}


def _upload(client: TestClient) -> dict:
    with FIXTURE.open("rb") as handle:
        response = client.post(
            "/api/uploads",
            headers=_csrf(client),
            files={"file": ("mini_lesson.pdf", handle, "application/pdf")},
        )
    assert response.status_code == 200, response.text
    return response.json()


def test_anonymous_access_and_registration_disabled_by_default(tmp_path, monkeypatch):
    monkeypatch.delenv("AIVG_WEB_REGISTRATION_ENABLED", raising=False)
    app, _manager, _store, _commands = _app(tmp_path, registration=False)
    client = TestClient(app)

    assert client.get("/api/config").status_code == 200
    assert client.get("/api/jobs").status_code == 401
    disabled = client.post(
        "/api/auth/register",
        json={"email": "user@example.test", "password": PASSWORD},
    )
    assert disabled.status_code == 403
    assert "disabled" in disabled.text.lower()
    assert client.get("/api/auth/me").json()["authenticated"] is False


def test_registration_login_logout_and_csrf(tmp_path, monkeypatch):
    monkeypatch.setenv("AIVG_WEB_REGISTRATION_ENABLED", "true")
    app, manager, store, _commands = _app(tmp_path)
    client = TestClient(app)

    csrf = _register(client, "alice@example.test")
    assert len(csrf) > 20
    me = client.get("/api/auth/me").json()
    assert me["authenticated"] is True
    assert me["user"]["email"] == "alice@example.test"
    assert "password" not in json.dumps(me).lower()

    upload = _upload(client)
    created = client.post(
        "/api/jobs",
        headers=_csrf(client),
        json={
            "upload_id": upload["upload_id"],
            "pages": "1-2",
            "title": "Alice private lesson",
            "duration": 20,
            "max_scenes": 1,
        },
    )
    assert created.status_code == 200, created.text
    job_id = created.json()["web_job_id"]
    record = manager._read_record(job_id)
    assert record["owner_id"].startswith("usr_")

    # Missing CSRF is rejected before the action executes.
    no_csrf = client.post(f"/api/jobs/{job_id}/cancel")
    assert no_csrf.status_code == 403

    logged_out = client.post("/api/auth/logout", headers=_csrf(client))
    assert logged_out.status_code == 200
    assert client.get("/api/jobs").status_code == 401
    assert store.get_session(client.cookies.get("lecture_session")) is None


def test_session_expiration_and_generic_login_errors(tmp_path, monkeypatch):
    monkeypatch.setenv("AIVG_WEB_REGISTRATION_ENABLED", "true")
    app, _manager, store, _commands = _app(tmp_path)
    client = TestClient(app)
    _register(client, "expire@example.test")

    past = "2000-01-01T00:00:00+00:00"
    with store._lock:
        store._connection.execute("UPDATE sessions SET expires_at=?", (past,))
    assert client.get("/api/jobs").status_code == 401

    wrong = client.post(
        "/api/auth/login",
        json={"email": "expire@example.test", "password": "wrong-password"},
    )
    missing = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.test", "password": "wrong-password"},
    )
    assert wrong.status_code == missing.status_code == 401
    assert wrong.json()["detail"] == missing.json()["detail"] == (
        "invalid email or password"
    )


def test_login_rate_limit_blocks_repeated_failures(tmp_path, monkeypatch):
    monkeypatch.setenv("AIVG_WEB_REGISTRATION_ENABLED", "true")
    app, _manager, _store, _commands = _app(tmp_path)
    client = TestClient(app)
    _register(client, "limit@example.test")
    client.post("/api/auth/logout", headers=_csrf(client))

    for _ in range(5):
        response = client.post(
            "/api/auth/login",
            json={"email": "limit@example.test", "password": "nope-nope-nope"},
        )
        assert response.status_code == 401
    blocked = client.post(
        "/api/auth/login",
        json={"email": "limit@example.test", "password": PASSWORD},
    )
    assert blocked.status_code == 429


def test_cross_user_jobs_artifacts_and_controls_are_indistinguishable(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("AIVG_WEB_REGISTRATION_ENABLED", "true")
    app, _manager, _store, _commands = _app(tmp_path)
    alice = TestClient(app)
    bob = TestClient(app)
    _register(alice, "alice@example.test")
    _register(bob, "bob@example.test")

    upload = _upload(alice)
    created = alice.post(
        "/api/jobs",
        headers=_csrf(alice),
        json={
            "upload_id": upload["upload_id"],
            "pages": "1",
            "title": "Alice only",
            "duration": 20,
            "max_scenes": 1,
        },
    )
    assert created.status_code == 200
    job_id = created.json()["web_job_id"]

    assert alice.get(f"/api/jobs/{job_id}").status_code == 200
    assert alice.get("/api/jobs").json()["count"] == 1
    assert bob.get("/api/jobs").json()["count"] == 0

    for suffix in ("", "/quality", "/log", "/figures", "/figures/fig-p1-1", "/video"):
        response = bob.get(f"/api/jobs/{job_id}{suffix}")
        assert response.status_code == 404, (suffix, response.text)
        assert response.json() == {"error": "not found"}

    for action in ("cancel", "resume", "rebuild"):
        response = bob.post(
            f"/api/jobs/{job_id}/{action}", headers=_csrf(bob)
        )
        assert response.status_code == 404, (action, response.text)
        assert response.json() == {"error": "not found"}

    # A job ID is not an upload authorization token.
    stolen = bob.post(
        "/api/jobs",
        headers=_csrf(bob),
        json={
            "upload_id": upload["upload_id"],
            "pages": "1",
            "duration": 20,
            "max_scenes": 1,
        },
    )
    assert stolen.status_code == 404

    # The owner can still use the same control surface.
    assert alice.get(f"/api/jobs/{job_id}/log").status_code == 200


def test_proxy_mode_uses_trusted_header_owner(tmp_path):
    app, manager, _store, _commands = _app(tmp_path, mode="proxy")
    client = TestClient(app)
    assert client.get("/api/config").status_code == 401
    headers = {"x-authenticated-user": "proxy-alice"}
    assert client.get("/api/config", headers=headers).status_code == 200
    created = client.post("/api/demo-jobs", headers=headers)
    assert created.status_code == 200, created.text
    assert manager._read_record(created.json()["web_job_id"])["owner_id"] == (
        "proxy-alice"
    )
    other = TestClient(app)
    assert (
        other.get(
            f"/api/jobs/{created.json()['web_job_id']}",
            headers={"x-authenticated-user": "proxy-bob"},
        ).status_code
        == 404
    )


def test_upload_and_figure_path_traversal_are_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("AIVG_WEB_REGISTRATION_ENABLED", "true")
    app, manager, _store, _commands = _app(tmp_path)
    client = TestClient(app)
    _register(client, "paths@example.test")
    for upload_id in ("../etc/passwd", "..", "/tmp/evil", "a/b"):
        response = client.post(
            "/api/jobs",
            headers=_csrf(client),
            json={
                "upload_id": upload_id,
                "pages": "1",
                "duration": 20,
                "max_scenes": 1,
            },
        )
        assert response.status_code in {400, 404}
    with pytest.raises(WebJobError):
        manager.upload_path("../escape")
    with pytest.raises(WebJobError):
        manager.figure_path("safe-job", "../../etc/passwd")


def test_legacy_ownership_migration_is_dry_run_backed_up_and_conflict_safe(
    tmp_path,
):
    storage = tmp_path / "artifacts"
    jobs = storage / "web" / "jobs"
    uploads = storage / "uploads" / "web"
    jobs.mkdir(parents=True)
    uploads.mkdir(parents=True)
    legacy_path = jobs / "legacy-web.json"
    legacy = {
        "schema_version": "1.0",
        "web_job_id": "legacy-web",
        "kind": "pdf",
        "status": "completed",
        "config": {"upload_id": "a" * 32},
    }
    legacy_path.write_text(json.dumps(legacy) + "\n")
    legacy_upload = uploads / f"{'a' * 32}.json"
    legacy_upload.write_text(
        json.dumps({"upload_id": "a" * 32, "filename": "legacy.pdf"}) + "\n"
    )
    missing_upload_id = "b" * 32
    (uploads / f"{missing_upload_id}.pdf").write_bytes(b"%PDF-1.4\nlegacy")
    missing_job = jobs / "legacy-missing-sidecar.json"
    missing_job.write_text(
        json.dumps(
            {
                "web_job_id": "legacy-missing-sidecar",
                "kind": "pdf",
                "status": "completed",
                "config": {"upload_id": missing_upload_id},
            }
        )
        + "\n"
    )
    owned_path = jobs / "other-web.json"
    owned_path.write_text(
        json.dumps(
            {
                "web_job_id": "other-web",
                "owner_id": "usr_other",
                "config": {},
            }
        )
        + "\n"
    )

    plan = plan_ownership_migration(storage, target_owner="usr_alice")
    assert set(plan.legacy_jobs) == {"legacy-web", "legacy-missing-sidecar"}
    assert plan.conflicting_jobs == {"other-web": "usr_other"}
    assert plan.legacy_uploads == ("a" * 32,)
    assert plan.missing_upload_sidecars == (missing_upload_id,)
    assert "owner_id" not in json.loads(legacy_path.read_text())
    assert not (storage / "backups").exists()

    with pytest.raises(OwnershipMigrationError, match="another owner"):
        apply_ownership_migration(
            storage, target_owner="usr_alice", dry_run=False
        )
    assert "owner_id" not in json.loads(legacy_path.read_text())

    # Migrating only the selected legacy job avoids the unrelated conflict.
    result = apply_ownership_migration(
        storage,
        target_owner="usr_alice",
        web_job_ids={"legacy-web", "legacy-missing-sidecar"},
        dry_run=False,
    )
    assert result["applied"] is True
    assert Path(result["backup_dir"], "migration_backup_manifest.json").is_file()
    assert json.loads(legacy_path.read_text())["owner_id"] == "usr_alice"
    assert json.loads(legacy_upload.read_text())["owner_id"] == "usr_alice"
    migrated_missing = json.loads(
        (uploads / f"{missing_upload_id}.json").read_text()
    )
    assert migrated_missing["owner_id"] == "usr_alice"
    assert migrated_missing["migrated_sidecar"] is True
    backup_manifest = json.loads(
        Path(result["backup_dir"], "migration_backup_manifest.json").read_text()
    )
    assert backup_manifest["missing_sidecars"][0]["upload_id"] == missing_upload_id
    assert json.loads(owned_path.read_text())["owner_id"] == "usr_other"


def test_backup_and_restore_enforce_owner(tmp_path):
    storage = tmp_path / "source"
    job = storage / "jobs" / "job-1"
    job.mkdir(parents=True)
    (job / "job.json").write_text(json.dumps({"job_id": "job-1"}))
    web = storage / "web" / "jobs" / "web-1.json"
    web.parent.mkdir(parents=True)
    web.write_text(
        json.dumps({"web_job_id": "web-1", "owner_id": "usr_alice"})
    )
    backup = tmp_path / "backup"
    with pytest.raises(BackupError, match="owner"):
        create_backup(
            storage_root=storage,
            backup_dir=backup,
            job_id="job-1",
            web_job_id="web-1",
            owner_id="usr_bob",
        )
    create_backup(
        storage_root=storage,
        backup_dir=backup,
        job_id="job-1",
        web_job_id="web-1",
        owner_id="usr_alice",
    )
    with pytest.raises(BackupError, match="owner"):
        restore_backup(
            backup_dir=backup,
            target_storage_root=tmp_path / "target",
            owner_id="usr_bob",
        )
    dry = restore_backup(
        backup_dir=backup,
        target_storage_root=tmp_path / "target",
        owner_id="usr_alice",
    )
    assert dry["valid"] is True


def _write_review_job(tmp_path: Path, manager: WebJobManager, owner: str) -> str:
    wrapper = tmp_path / "artifacts" / "pdf_runs" / "review-web"
    figures = wrapper / "figures"
    figures.mkdir(parents=True)
    from PIL import Image

    image = Image.new("RGB", (120, 80), (210, 90, 50))
    image.save(figures / "fig-p1-1.png")
    import hashlib

    digest = hashlib.sha256((figures / "fig-p1-1.png").read_bytes()).hexdigest()
    (figures / "figures.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "figures": [
                    {
                        "figure_id": "fig-p1-1",
                        "page_number": 1,
                        "width": 120,
                        "height": 80,
                        "sha256": digest,
                        "path": "fig-p1-1.png",
                    }
                ],
            }
        )
    )
    association = {
        "figure_id": "fig-p1-1",
        "page_number": 1,
        "status": "probable",
        "caption": "A small source figure",
        "section_title": "Fractions",
        "excerpt_source_id": "src-p1",
        "scene_ids": ["scene-001"],
        "evidence": ["single figure on page"],
        "recommended_use": "explain_with_generated_diagram",
        "figure_sha256": digest,
        "source_excerpt": "A fraction is part of a whole.",
        "decision": {
            "figure_id": "fig-p1-1",
            "usage": "preserve_for_review",
            "layout": "auto",
            "reviewed": False,
            "reason": "Probable association; review first.",
        },
    }
    (figures / "figure_associations.json").write_text(
        json.dumps(
            {
                "schema_version": "1.1",
                "lesson_id": "lesson-review",
                "source_pdf_sha256": "a" * 64,
                "associations": [association],
            }
        )
    )
    (figures / "figure_decisions.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "lesson_id": "lesson-review",
                "source_pdf_sha256": "a" * 64,
                "decisions": [association["decision"]],
            }
        )
    )
    record = {
        "schema_version": "1.0",
        "web_job_id": "review-web",
        "kind": "pdf",
        "owner_id": owner,
        "title": "Review job",
        "status": "completed",
        "stage": "completed",
        "progress_percent": 100,
        "created_at": "2026-11-18T00:00:00+00:00",
        "updated_at": "2026-11-18T00:00:00+00:00",
        "fingerprint": "review-web",
        "config": {"upload_id": "b" * 32, "pages": "1"},
        "source": {"filename": "review.pdf"},
        "media_job_id": None,
        "workflow_dir": str(wrapper),
        "log_file": str(manager.logs_dir / "review-web.log"),
        "exit_code": 0,
        "error": None,
    }
    manager._write_record(record)
    return "review-web"


def test_figure_review_is_owner_scoped_csrf_protected_and_conservative(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("AIVG_WEB_REGISTRATION_ENABLED", "true")
    app, manager, store, _commands = _app(tmp_path)
    alice = TestClient(app)
    bob = TestClient(app)
    _register(alice, "figalice@example.test")
    _register(bob, "figbob@example.test")
    alice_id = alice.get("/api/auth/me").json()["user"]["user_id"]
    job_id = _write_review_job(tmp_path, manager, alice_id)

    listed = alice.get(f"/api/jobs/{job_id}/figures")
    assert listed.status_code == 200
    assert listed.json()["figures"][0]["status"] == "probable"
    assert listed.json()["figures"][0]["usage"] == "preserve_for_review"
    assert bob.get(f"/api/jobs/{job_id}/figures").status_code == 404

    payload = {
        "usage": "display_source_figure",
        "layout": "source_with_caption",
        "reviewed": False,
        "reason": "Try rendering",
        "scene_id": "scene-001",
    }
    no_csrf = alice.post(
        f"/api/jobs/{job_id}/figures/fig-p1-1/decision", json=payload
    )
    assert no_csrf.status_code == 403
    unreviewed = alice.post(
        f"/api/jobs/{job_id}/figures/fig-p1-1/decision",
        headers=_csrf(alice),
        json=payload,
    )
    assert unreviewed.status_code == 400
    assert "review" in unreviewed.text.lower()

    payload["reviewed"] = True
    payload["reason"] = "User confirmed the figure belongs to this scene."
    approved = alice.post(
        f"/api/jobs/{job_id}/figures/fig-p1-1/decision",
        headers=_csrf(alice),
        json=payload,
    )
    assert approved.status_code == 200, approved.text
    decisions = json.loads(
        (
            Path(manager._read_record(job_id)["workflow_dir"])
            / "figures"
            / "figure_decisions.json"
        ).read_text()
    )
    assert decisions["decisions"][0]["usage"] == "display_source_figure"
    assert decisions["decisions"][0]["reviewed"] is True

    cross_user = bob.post(
        f"/api/jobs/{job_id}/figures/fig-p1-1/decision",
        headers=_csrf(bob),
        json=payload,
    )
    assert cross_user.status_code == 404


def test_worker_restart_preserves_owner_and_scopes_recovered_jobs(tmp_path):
    settings = _settings(tmp_path)
    commands: list[list[str]] = []

    def launcher(command: list[str], _log_file: Path):
        commands.append(command)
        return BlockingProcess()

    from ai_video_generator.services.web_jobs import WebJobManager

    manager = WebJobManager(
        settings, repo_root=REPO_ROOT, launcher=launcher, demo_available=True
    )
    manager._write_record(
        {
            "schema_version": "1.0",
            "web_job_id": "owned-restart",
            "kind": "demo",
            "owner_id": "usr_alice",
            "title": "Owned restart",
            "status": "running",
            "stage": "running",
            "progress_percent": 50,
            "created_at": "2026-11-18T00:00:00+00:00",
            "updated_at": "2026-11-18T00:00:00+00:00",
            "fingerprint": "owned-restart",
            "config": {},
            "source": {},
            "media_job_id": "owned-restart",
            "pid": 999999,
            "exit_code": None,
            "error": None,
        }
    )
    restarted = WebJobManager(
        settings, repo_root=REPO_ROOT, launcher=launcher, demo_available=True
    )
    recovered = restarted.get_job("owned-restart", owner_id="usr_alice")
    assert recovered["status"] == "interrupted"
    assert recovered["owner_id"] == "usr_alice"
    with pytest.raises(WebJobNotFound):
        restarted.get_job("owned-restart", owner_id="usr_bob")


def test_password_and_session_secrets_are_never_stored_plaintext(tmp_path):
    store = AuthStore(tmp_path / "auth.db")
    user = store.register("hash@example.test", PASSWORD)
    token, session = store.create_session(user)
    with store._lock:
        row = store._connection.execute(
            "SELECT password_hash, salt, iterations FROM users WHERE email=?",
            ("hash@example.test",),
        ).fetchone()
        session_row = store._connection.execute(
            "SELECT session_hash, csrf_token FROM sessions"
        ).fetchone()
    assert row["password_hash"] != PASSWORD
    assert len(row["password_hash"]) == 64
    assert row["iterations"] >= 300_000
    assert row["salt"] != row["password_hash"]
    assert session_row["session_hash"] != token
    assert len(session_row["session_hash"]) == 64
    assert session_row["csrf_token"] == session.csrf_token
    assert PASSWORD not in json.dumps(dict(row))


def test_scene_set_owner_is_persisted_in_media_job_manifest():
    from ai_video_generator.models.generation_job import GenerationJob
    from ai_video_generator.video.generation_contract import (
        SceneSet,
        SceneSpec,
        VisualSpec,
    )

    scene = SceneSpec(
        scene_id="owner-scene",
        scene_index=0,
        title="Owned scene",
        learning_objective="Persist owner.",
        narration="Ownership survives into media manifests.",
        visual=VisualSpec(instructions=["Show ownership."]),
        target_duration_seconds=10.0,
    )
    scene_set = SceneSet(owner_id="usr_alice", scenes=[scene])
    job = GenerationJob.for_scene_set("owned-job", scene_set)
    assert job.owner_id == "usr_alice"
    assert job.model_dump(mode="json")["owner_id"] == "usr_alice"
