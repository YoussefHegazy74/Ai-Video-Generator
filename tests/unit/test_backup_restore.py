"""Tests for portable hash-verified job backup and restore."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ai_video_generator.services.backup import (
    BackupError,
    create_backup,
    restore_backup,
    verify_backup,
)


def _fixture(root: Path) -> None:
    job = root / "jobs" / "job-1"
    (job / "final").mkdir(parents=True)
    (job / "final" / "final.mp4").write_bytes(b"video-bytes")
    (job / "job.json").write_text(json.dumps({"job_id": "job-1", "status": "completed"}))
    upload = root / "uploads" / "web" / "upload-1.pdf"
    upload.parent.mkdir(parents=True)
    upload.write_bytes(b"%PDF-1.4\nfixture")
    workflow = root / "pdf_runs" / "web-1" / "figures"
    workflow.mkdir(parents=True)
    (workflow / "figure_decisions.json").write_text(
        json.dumps({"decisions": []})
    )
    web = root / "web" / "jobs" / "web-1.json"
    web.parent.mkdir(parents=True)
    web.write_text(
        json.dumps(
            {
                "web_job_id": "web-1",
                "config": {"upload_id": "upload-1"},
                "media_job_id": "job-1",
                "workflow_dir": str(root / "pdf_runs" / "web-1"),
            }
        )
    )


def test_backup_verify_and_restore(tmp_path):
    source = tmp_path / "source"
    _fixture(source)
    backup = tmp_path / "backup"
    create_backup(
        storage_root=source,
        backup_dir=backup,
        job_id="job-1",
        web_job_id="web-1",
    )

    verification = verify_backup(backup)
    assert verification.valid is True
    assert verification.entries >= 5

    dry = restore_backup(
        backup_dir=backup,
        target_storage_root=tmp_path / "restored",
        dry_run=True,
    )
    assert dry["conflicts"] == []
    assert not (tmp_path / "restored" / "jobs" / "job-1").exists()

    applied = restore_backup(
        backup_dir=backup,
        target_storage_root=tmp_path / "restored",
        dry_run=False,
    )
    assert applied["restored"]
    assert (tmp_path / "restored" / "jobs" / "job-1" / "final" / "final.mp4").read_bytes() == b"video-bytes"
    assert (tmp_path / "restored" / "web" / "jobs" / "web-1.json").is_file()
    assert (
        tmp_path
        / "restored"
        / "pdf_runs"
        / "web-1"
        / "figures"
        / "figure_decisions.json"
    ).is_file()


def test_backup_detects_tampering_and_restore_conflicts(tmp_path):
    source = tmp_path / "source"
    _fixture(source)
    backup = tmp_path / "backup"
    create_backup(
        storage_root=source,
        backup_dir=backup,
        job_id="job-1",
        web_job_id="web-1",
    )
    (backup / "jobs" / "job-1" / "final" / "final.mp4").write_bytes(b"tampered")
    verification = verify_backup(backup)
    assert verification.valid is False
    assert verification.mismatched

    # Fresh valid backup for conflict test.
    backup2 = tmp_path / "backup2"
    create_backup(
        storage_root=source,
        backup_dir=backup2,
        job_id="job-1",
    )
    target = tmp_path / "restored"
    restore_backup(
        backup_dir=backup2,
        target_storage_root=target,
        dry_run=False,
    )
    with pytest.raises(BackupError, match="already contains"):
        restore_backup(
            backup_dir=backup2,
            target_storage_root=target,
            dry_run=False,
        )


def test_backup_never_copies_env_or_credentials(tmp_path):
    source = tmp_path / "source"
    _fixture(source)
    (source / ".env").write_text("SECRET=value\n")
    backup = tmp_path / "backup"
    create_backup(storage_root=source, backup_dir=backup, job_id="job-1")
    assert not (backup / ".env").exists()
    assert "SECRET" not in (backup / "backup_manifest.json").read_text()
